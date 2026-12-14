"""Turn a LiDAR Scanner bundle (what the iPhone app saves) into a Kairos campus.json.

The bundle is a folder, or a .zip of one, holding:

    building.json        building, floors, scan sessions with compass samples, room tags, stair links
    rooms/<id>.json      one scanned room: walls, doors, openings, windows, floor outline, objects
    raw/                 RoomPlan's own JSON and USDZ per room (backup only; not read here)

See docs/bundle-format.md for every field. The steps follow the spec:
flatten, face north, square up, share walls, trim overlaps, place doors, stack floors.
"""

from __future__ import annotations

import json
import math
import re
import statistics
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

from . import geometry as g

SCHEMA_VERSION = "0.1.0"

KAIROS_TYPES = ["classroom", "corridor", "stair", "restroom", "admin", "entry",
                "library", "cafeteria", "gym", "service", "other"]
TYPE_LABELS = {"classroom": "Classroom", "corridor": "Corridor", "stair": "Stair", "restroom": "Restroom",
               "admin": "Office", "entry": "Entry", "library": "Library", "cafeteria": "Cafeteria",
               "gym": "Gym", "service": "Service", "other": "Room"}
ID_CODES = {"corridor": "CORR", "stair": "STAIR", "restroom": "WC", "entry": "ENTRY", "service": "SVC"}
OPEN_TYPES = {"corridor", "entry"}

SHARED_WALL_GAP = 0.5      # m: parallel walls of two rooms closer than this are one wall
SHARED_WALL_OVERLAP = 0.3  # m: ...if they also run side by side at least this far
DOOR_REACH = 0.6           # m: how far from a door the room on its other side may be
PAIR_WIDTH = 1.4           # m: doors wider than this are double doors
MIN_OVERLAP_AREA = 0.3     # m2: smaller overlaps between rooms are ignored
STAIR_RISE, STAIR_GOING = 0.17, 0.28  # m per step, for estimating stair walking length


@dataclass
class Space:
    scan_id: str
    order: int
    floor: str
    type: str
    number: str | None
    name: str
    poly: list[g.Point]
    door_tags: dict
    doors: list[dict]          # door/opening surfaces from the scan, in plan coordinates
    wall_height: float | None
    kairos_id: str = ""
    rect: g.Rectilinear | None = None

    @property
    def label(self) -> str:
        if self.number:
            return f"Room {self.number}"
        return self.name or f"A {TYPE_LABELS[self.type].lower()} on {self.floor}"


@dataclass
class Result:
    campus: dict
    problems: list[str] = field(default_factory=list)   # things to fix, worded for a person
    notes: list[str] = field(default_factory=list)      # what the converter did that is worth knowing


# --- Loading -------------------------------------------------------------------------------

def load_bundle(path: Path) -> tuple[dict, dict[str, dict]]:
    """Read building.json and every room file from a bundle folder or zip."""
    path = Path(path)
    if path.is_dir():
        root = path
        building = json.loads((root / "building.json").read_text())
        rooms = {}
        for r in building.get("rooms", []):
            f = root / r["file"]
            if f.exists():
                rooms[r["id"]] = json.loads(f.read_text())
        return building, rooms
    with zipfile.ZipFile(path) as z:
        names = z.namelist()
        bj = next(n for n in names if n.endswith("building.json") and n.count("/") <= 1)
        prefix = bj[: -len("building.json")]
        building = json.loads(z.read(bj))
        rooms = {}
        for r in building.get("rooms", []):
            name = prefix + r["file"]
            if name in names:
                rooms[r["id"]] = json.loads(z.read(name))
        return building, rooms


# --- Step 1-2: flatten and face north ------------------------------------------------------

def session_north_angle(session: dict) -> float | None:
    """Rotation (radians, counter-clockwise) that turns this AR session's plan so north is +y.

    Each compass sample pairs the phone's heading (degrees clockwise from north, for the
    direction the back camera faces) with the AR camera transform at the same moment.
    """
    angles, weights = [], []
    for s in session.get("compass", []):
        cam = s.get("camera")
        heading = s.get("heading")
        if cam is None or heading is None:
            continue
        fwd = g.axis(cam, 2)                       # camera looks along its local -z
        fx, fy = g.to_plan((-fwd[0], -fwd[1], -fwd[2]))
        horiz = math.hypot(fx, fy)
        if horiz < 0.5:                           # phone pointing at floor or ceiling
            continue
        h = math.radians(heading)
        want = math.atan2(math.cos(h), math.sin(h))   # north-up direction of that heading
        angles.append(want - math.atan2(fy, fx))
        # Poor magnetometer calibration counts for less.
        acc = s.get("accuracy", 2)
        weights.append(horiz * (0.3 if acc is not None and acc < 1 else 1.0))
    if not angles:
        return None
    return g.circular_mean(angles, weights)


def plan_of_room(room: dict) -> tuple[list[g.Point], list[dict], list[tuple[g.Point, g.Point]], float | None]:
    """Outline, doors and wall segments of one scanned room, in its session's plan coordinates."""
    walls = []
    heights = []
    for w in room.get("walls", []):
        c = g.translation(w["transform"])
        ax = g.axis(w["transform"], 0)
        half = w["dimensions"][0] / 2
        a = g.to_plan((c[0] - ax[0] * half, c[1], c[2] - ax[2] * half))
        b = g.to_plan((c[0] + ax[0] * half, c[1], c[2] + ax[2] * half))
        walls.append((a, b))
        heights.append(w["dimensions"][1])

    poly: list[g.Point] = []
    for f in room.get("floors", []):
        corners = f.get("polygon") or []
        if len(corners) >= 3:
            pts = [g.to_plan(g.apply(f["transform"], tuple(c))) for c in corners]
            if abs(g.area(pts)) > abs(g.area(poly)) if poly else True:
                poly = pts
    if not poly and walls:
        poly = g.convex_hull([p for w in walls for p in w])
    if poly and g.area(poly) < 0:
        poly = list(reversed(poly))

    doors = []
    for kind_key, kind in (("doors", "door"), ("openings", "opening")):
        for d in room.get(kind_key, []):
            c = g.translation(d["transform"])
            doors.append({"id": d["id"], "kind": kind, "center": g.to_plan(c),
                          "width": d["dimensions"][0], "isOpen": d.get("isOpen")})
    return poly, doors, walls, (statistics.median(heights) if heights else None)


# --- Step 3: square up ----------------------------------------------------------------------

def dominant_wall_angle(walls: list[tuple[g.Point, g.Point]]) -> float:
    angles, weights = [], []
    for a, b in walls:
        length = g.dist(a, b)
        if length < 0.5:
            continue
        angles.append(math.atan2(b[1] - a[1], b[0] - a[0]))
        weights.append(length)
    return g.circular_mean(angles, weights, period=math.pi / 2)


# --- Step 4: shared walls -------------------------------------------------------------------

def share_walls(spaces: list[Space]) -> int:
    """Move facing walls of neighbouring rooms onto one shared line (the wall's middle)."""
    edges = []
    for si, s in enumerate(spaces):
        if s.rect:
            for i, o, c, lo, hi in s.rect.edges():
                edges.append((o, c, lo, hi, si, i))
    parent = list(range(len(edges)))

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for orient in ("H", "V"):
        idx = sorted((k for k, e in enumerate(edges) if e[0] == orient), key=lambda k: edges[k][1])
        for n, k in enumerate(idx):
            o, c, lo, hi, si, _ = edges[k]
            for k2 in idx[n + 1:]:
                o2, c2, lo2, hi2, si2, _ = edges[k2]
                if c2 - c > SHARED_WALL_GAP:
                    break
                if si2 != si and min(hi, hi2) - max(lo, lo2) >= SHARED_WALL_OVERLAP:
                    parent[find(k2)] = find(k)
    groups: dict[int, list[int]] = {}
    for k in range(len(edges)):
        groups.setdefault(find(k), []).append(k)
    moved = 0
    for members in groups.values():
        if len(members) < 2:
            continue
        mean = sum(edges[k][1] for k in members) / len(members)
        for k in members:
            _, _, _, _, si, i = edges[k]
            spaces[si].rect.coord[i] = mean
        moved += 1
    for s in spaces:
        if s.rect:
            s.poly = s.rect.vertices()
    return moved


# --- Step 5: overlapping scans (hallway segments) -------------------------------------------

def trim(b: tuple, a: tuple, tol: float = 0.3) -> tuple | None:
    """Rectangle b with rectangle a cut off one end, or None if the cut is not a clean end cut."""
    ax0, ay0, ax1, ay1 = a
    bx0, by0, bx1, by1 = b
    if ay0 <= by0 + tol and ay1 >= by1 - tol:          # a spans b north-south: cut along x
        if ax0 <= bx0 + tol < ax1 < bx1:
            return (ax1, by0, bx1, by1)
        if bx0 < ax0 < bx1 - tol <= ax1:
            return (bx0, by0, ax0, by1)
    if ax0 <= bx0 + tol and ax1 >= bx1 - tol:          # a spans b east-west: cut along y
        if ay0 <= by0 + tol < ay1 < by1:
            return (bx0, ay1, bx1, by1)
        if by0 < ay0 < by1 - tol <= ay1:
            return (bx0, by0, bx1, ay0)
    return None


def resolve_overlaps(spaces: list[Space], res: Result) -> list[dict]:
    """Cut overlapping rectangular scans apart; join open spaces with an opening. Returns openings."""
    openings = []
    for i in range(len(spaces)):
        for j in range(i + 1, len(spaces)):
            a, b = spaces[i], spaces[j]
            if a.floor != b.floor:
                continue
            ra, rb = g.bbox(a.poly), g.bbox(b.poly)
            ox = min(ra[2], rb[2]) - max(ra[0], rb[0])
            oy = min(ra[3], rb[3]) - max(ra[1], rb[1])
            if ox <= 0 or oy <= 0 or ox * oy < MIN_OVERLAP_AREA:
                continue
            if not (g.is_rectangle(a.poly) and g.is_rectangle(b.poly)):
                res.problems.append(f"{a.label} and {b.label} overlap. Fix their outlines in the editor.")
                continue
            # Cut the open space (hallway) rather than the room; otherwise cut the later scan.
            if (a.type in OPEN_TYPES) and (b.type not in OPEN_TYPES):
                order = [(a, b), (b, a)]
            else:
                order = [(b, a), (a, b)]
            done = False
            for cut, keep in order:
                rc, rk = g.bbox(cut.poly), g.bbox(keep.poly)
                new = trim(rc, rk)
                if new and (new[2] - new[0]) > 0.3 and (new[3] - new[1]) > 0.3:
                    cut.poly = g.rect(*new)
                    cut.rect = g.Rectilinear.from_polygon(cut.poly)
                    done = True
                    if cut.type in OPEN_TYPES and keep.type in OPEN_TYPES:
                        openings.append(shared_opening(cut, keep))
                    break
            if not done:
                res.problems.append(f"{a.label} and {b.label} overlap. Fix their outlines in the editor.")
    return [o for o in openings if o]


def shared_opening(a: Space, b: Space) -> dict | None:
    """An open doorway along the edge two touching rectangles share."""
    ra, rb = g.bbox(a.poly), g.bbox(b.poly)
    for x in (ra[0], ra[2]):
        if any(abs(x - v) < 0.05 for v in (rb[0], rb[2])):
            lo, hi = max(ra[1], rb[1]), min(ra[3], rb[3])
            if hi - lo > 0.3:
                return {"between": (a, b), "position": (x, (lo + hi) / 2), "width": hi - lo}
    for y in (ra[1], ra[3]):
        if any(abs(y - v) < 0.05 for v in (rb[1], rb[3])):
            lo, hi = max(ra[0], rb[0]), min(ra[2], rb[2])
            if hi - lo > 0.3:
                return {"between": (a, b), "position": ((lo + hi) / 2, y), "width": hi - lo}
    return None


# --- Step 6: doors --------------------------------------------------------------------------

def place_doors(spaces: list[Space], openings: list[dict], res: Result) -> list[dict]:
    placed = []
    for s in spaces:
        for d in s.doors:
            tag = s.door_tags.get(d["id"], {})
            own_pt, own_d = g.project_to_boundary(d["center"], s.poly)
            if own_d > DOOR_REACH * 2:
                # Seen in the part of an overlapping scan that was cut away: the other scan has it.
                if any(t is not s and t.floor == s.floor and
                       g.project_to_boundary(d["center"], t.poly)[1] < DOOR_REACH for t in spaces):
                    continue
                res.problems.append(f"A door of {s.label} is far from its walls; it was left out.")
                continue
            kind = "opening" if d["kind"] == "opening" else ("pair" if d["width"] > PAIR_WIDTH else "single")
            exterior = bool(tag.get("exterior"))
            other = None
            if not exterior:
                best = DOOR_REACH
                for t in spaces:
                    if t is s or t.floor != s.floor:
                        continue
                    _, td = g.project_to_boundary(own_pt, t.poly)
                    if td < best:
                        best, other = td, t
            if not exterior and other is None:
                res.problems.append(f"{s.label} has a door whose other side has not been scanned yet "
                                    f"(or tag it as an exit).")
                continue
            pos = own_pt
            if other is not None:
                q, qd = g.project_to_boundary(own_pt, other.poly)
                if qd > 0.04:
                    pos = ((own_pt[0] + q[0]) / 2, (own_pt[1] + q[1]) / 2)
            placed.append({
                "spaces": (s, other), "position": pos, "width": d["width"], "kind": kind,
                "lockable": bool(tag.get("lockable")) and kind != "opening", "exterior": exterior,
                "floor": s.floor,
            })
    for o in openings:
        a, b = o["between"]
        placed.append({"spaces": (a, b), "position": o["position"], "width": o["width"],
                       "kind": "opening", "lockable": False, "exterior": False, "floor": a.floor})

    # The same door scanned from both rooms: keep one, combining what was tagged.
    merged: list[dict] = []
    for d in placed:
        key = {id(d["spaces"][0]), id(d["spaces"][1])}
        twin = next((m for m in merged if {id(m["spaces"][0]), id(m["spaces"][1])} == key
                     and g.dist(m["position"], d["position"]) < 0.8), None)
        if twin:
            twin["lockable"] = twin["lockable"] or d["lockable"]
            if d["width"] > twin["width"]:
                twin["width"], twin["kind"] = d["width"], d["kind"]
        else:
            merged.append(d)
    return merged


# --- Main conversion ------------------------------------------------------------------------

def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-") or "campus"


def convert(building: dict, rooms: dict[str, dict]) -> Result:
    res = Result(campus={})
    floors_in = sorted(building.get("floors", []), key=lambda f: f["level"])
    sessions = {s["id"]: s for s in building.get("sessions", [])}

    spaces: list[Space] = []
    walls_by_floor: dict[str, list] = {f["id"]: [] for f in floors_in}
    first_session_of_floor: dict[str, str] = {}
    for order, tag in enumerate(building.get("rooms", [])):
        room = rooms.get(tag["id"])
        if room is None:
            res.problems.append(f"Scan file for {tag.get('number') or tag['id']} is missing from the bundle.")
            continue
        poly, doors, walls, wall_h = plan_of_room(room)
        if len(poly) < 3:
            res.problems.append(f"Scan of {tag.get('number') or 'a room'} has no floor outline; rescan it.")
            continue
        sess = sessions.get(tag.get("session"), {})
        north = session_north_angle(sess) if sess else None
        if north is None:
            north = 0.0
            res.notes.append(f"No compass reading for {tag.get('number') or tag['id']}; north is a guess.")
        first = first_session_of_floor.setdefault(tag["floor"], tag.get("session"))
        if tag.get("session") != first:
            res.problems.append(
                f"{tag.get('number') or 'A room'} on {tag['floor']} was scanned in a separate visit to the scan "
                f"screen, so its position is not joined to the rest. Drag it into place in the editor.")
        rot = lambda p: g.rotate(p, north)  # noqa: E731
        poly = [rot(p) for p in poly]
        for d in doors:
            d["center"] = rot(d["center"])
        walls = [(rot(a), rot(b)) for a, b in walls]
        walls_by_floor.setdefault(tag["floor"], []).extend(walls)
        rtype = tag.get("type") if tag.get("type") in KAIROS_TYPES else "other"
        spaces.append(Space(scan_id=tag["id"], order=order, floor=tag["floor"], type=rtype,
                            number=(tag.get("number") or "").strip() or None,
                            name=(tag.get("name") or "").strip(), poly=poly,
                            door_tags=tag.get("doors", {}), doors=doors, wall_height=wall_h))

    # Square each floor to its main walls.
    for fid, walls in walls_by_floor.items():
        alpha = dominant_wall_angle(walls)
        for s in spaces:
            if s.floor == fid:
                s.poly = [g.rotate(p, -alpha) for p in s.poly]
                for d in s.doors:
                    d["center"] = g.rotate(d["center"], -alpha)
                s.rect = g.Rectilinear.from_polygon(s.poly)
                if s.rect:
                    s.poly = s.rect.vertices()

    for fid in walls_by_floor:
        share_walls([s for s in spaces if s.floor == fid])
    openings = resolve_overlaps(spaces, res)

    # Stack floors: line each floor up with the one below on linked stairwells.
    by_scan = {s.scan_id: s for s in spaces}
    links = building.get("stairLinks", [])
    for f in floors_in[1:]:
        offsets = []
        for link in links:
            lo, up = by_scan.get(link.get("lower")), by_scan.get(link.get("upper"))
            if lo and up and up.floor == f["id"]:
                a, b = g.centroid(lo.poly), g.centroid(up.poly)
                offsets.append((a[0] - b[0], a[1] - b[1]))
        if not offsets:
            res.problems.append(f"{f.get('name') or f['id']} has no stairwell linked to the floor below, "
                                f"so it is not lined up. Link a stairwell on the phone.")
            continue
        dx = statistics.mean(o[0] for o in offsets)
        dy = statistics.mean(o[1] for o in offsets)
        for s in spaces:
            if s.floor == f["id"]:
                s.poly = [(p[0] + dx, p[1] + dy) for p in s.poly]
                for d in s.doors:
                    d["center"] = (d["center"][0] + dx, d["center"][1] + dy)
        for o in openings:
            if o["between"][0].floor == f["id"]:
                o["position"] = (o["position"][0] + dx, o["position"][1] + dy)

    doors = place_doors(spaces, openings, res)

    # Shift so every coordinate is zero or more, then round to centimetres.
    all_pts = [p for s in spaces for p in s.poly]
    if not all_pts:
        res.problems.append("No rooms could be converted.")
        all_pts = [(0.0, 0.0)]
    mx, my = min(p[0] for p in all_pts), min(p[1] for p in all_pts)
    r2 = lambda v: round(v + 0.0, 2)  # noqa: E731
    shift = lambda p: [r2(p[0] - mx), r2(p[1] - my)]  # noqa: E731

    # Floors.
    floors_out = []
    elevation = 0.0
    floor_height = {}
    for f in floors_in:
        hs = [s.wall_height for s in spaces if s.floor == f["id"] and s.wall_height]
        height = round(min(6.0, max(2.4, (statistics.median(hs) if hs else 3.0) + 0.4)), 1)
        floor_height[f["id"]] = height
        floors_out.append({"id": f["id"], "level": f["level"],
                           "name": f.get("name") or f"Floor {f['level']}",
                           "elevation": round(elevation, 2), "height": height})
        elevation += height

    # Ids: F1-R101 for numbered rooms, F1-CORR-1 / F1-STAIR-A style otherwise.
    used: set[str] = set()
    counters: dict[tuple, int] = {}
    for s in spaces:
        if s.number:
            base = f"{s.floor}-R{slug(s.number).upper()}"
        else:
            code = ID_CODES.get(s.type, s.type.upper())
            counters[(s.floor, code)] = counters.get((s.floor, code), 0) + 1
            n = counters[(s.floor, code)]
            base = f"{s.floor}-{code}-{chr(64 + n) if s.type == 'stair' and n <= 26 else n}"
        sid, k = base, 2
        while sid in used:
            sid, k = f"{base}-{k}", k + 1
        used.add(sid)
        s.kairos_id = sid
        if not s.name:
            if s.type == "stair":
                s.name = f"Stair {sid.rsplit('-', 1)[-1]}"
            elif s.number:
                s.name = f"{TYPE_LABELS[s.type]} {s.number}"
            else:
                s.name = f"{TYPE_LABELS[s.type]} {sid.rsplit('-', 1)[-1]}"
        if not s.number and s.type not in ("corridor", "stair"):
            res.problems.append(f"{s.name} on {s.floor} has no room number.")

    spaces_out = [{"id": s.kairos_id, "number": s.number, "name": s.name, "type": s.type,
                   "floor": s.floor, "polygon": [shift(p) for p in s.poly], "capacity": None}
                  for s in spaces]
    doors_out = []
    for n, d in enumerate(doors, 1):
        a, b = d["spaces"]
        doors_out.append({"id": f"D{n:03d}", "floor": d["floor"],
                          "between": [a.kairos_id, b.kairos_id if b else "outside"],
                          "position": shift(d["position"]), "width": r2(d["width"]),
                          "kind": d["kind"], "lockable": d["lockable"], "exterior": d["exterior"]})

    stairs_out = []
    for n, link in enumerate(links, 1):
        lo, up = by_scan.get(link.get("lower")), by_scan.get(link.get("upper"))
        if not (lo and up):
            continue
        x0, y0, x1, y1 = g.bbox(lo.poly)
        width = round(max(0.9, min(x1 - x0, y1 - y0) / 2), 2)   # a flight is about half the stairwell
        rise = floor_height.get(lo.floor, 3.4)
        run = round(rise / STAIR_RISE * STAIR_GOING + 1.5, 1)    # treads plus a landing
        stairs_out.append({"id": f"STAIR-{n}", "from": lo.kairos_id, "to": up.kairos_id,
                           "width": width, "run_length": run})

    name = building.get("building") or building.get("school") or "Scanned building"
    if building.get("school") and building.get("building"):
        name = f"{building['school']}, {building['building']}"
    res.campus = {
        "schema_version": SCHEMA_VERSION,
        "id": slug(name),
        "name": name,
        "fictional": bool(building.get("fictional", False)),
        "notice": "Scanned with LiDAR Scanner. Capacities are blank until confirmed with the school.",
        "units": "m",
        "version": 1,
        "floors": floors_out,
        "spaces": spaces_out,
        "doors": doors_out,
        "stairs": stairs_out,
    }
    if building.get("fictional"):
        res.campus["notice"] = "Test site scanned with LiDAR Scanner. " + res.campus["notice"]
    return res
