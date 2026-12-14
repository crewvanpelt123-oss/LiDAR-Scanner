"""Build a made-up LiDAR Scanner bundle, shaped like what the phone writes, for testing.

Each room is "scanned" in its own AR session frame: the frame is turned and moved away
from true north, the room outlines stop at the inside face of each wall (so neighbours
are a wall's thickness apart), hallways are scanned in overlapping pieces, and each door
is seen from both sides. The converter has to undo all of that.
"""

from __future__ import annotations

import json
import math
import random
from pathlib import Path

WALL = 0.2  # wall thickness, m


def transform(center, direction=(1.0, 0.0, 0.0)):
    """Column-major 4x4 with local x along `direction` (horizontal), y up."""
    ux, _, uz = direction
    n = math.hypot(ux, uz)
    ux, uz = ux / n, uz / n
    zx, zz = -uz, ux
    cx, cy, cz = center
    return [ux, 0, uz, 0, 0, 1, 0, 0, zx, 0, zz, 0, cx, cy, cz, 1]


class Frame:
    """An AR session's world frame, turned `theta` from north and shifted by (tx, ty)."""

    def __init__(self, theta, tx, ty, floor_y=-1.4):
        self.theta, self.tx, self.ty, self.floor_y = theta, tx, ty, floor_y

    def plan(self, p):
        """North-up plan point -> this frame's plan point."""
        c, s = math.cos(-self.theta), math.sin(-self.theta)
        return (c * p[0] - s * p[1] + self.tx, s * p[0] + c * p[1] + self.ty)

    def world(self, p, y=None):
        q = self.plan(p)
        return (q[0], self.floor_y if y is None else y, -q[1])

    def world_dir(self, d):
        c, s = math.cos(-self.theta), math.sin(-self.theta)
        x, y = c * d[0] - s * d[1], s * d[0] + c * d[1]
        return (x, 0.0, -y)

    def compass(self, n=6, noise_deg=8.0, rng=random):
        samples = []
        for _ in range(n):
            h = rng.uniform(0, 360)
            fwd = self.world_dir((math.sin(math.radians(h)), math.cos(math.radians(h))))
            cam = transform((0, 0, 0))
            cam[8], cam[9], cam[10] = -fwd[0], -fwd[1], -fwd[2]
            samples.append({"t": 0, "heading": (h + rng.gauss(0, noise_deg)) % 360, "accuracy": 2, "camera": cam})
        return samples


def room_scan(frame, interior, doors, height=2.7):
    """interior = (x0, y0, x1, y1) north-up; doors = [(id, (x, y), width, kind)]."""
    x0, y0, x1, y1 = interior
    corners = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    walls = []
    for i in range(4):
        a, b = corners[i], corners[(i + 1) % 4]
        mid = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
        d = (b[0] - a[0], b[1] - a[1])
        walls.append({"id": f"w{i}", "transform": transform(frame.world(mid, frame.floor_y + height / 2),
                                                             frame.world_dir(d)),
                      "dimensions": [math.hypot(*d), height, 0]})
    floor_t = transform((0, frame.floor_y, 0))
    floor_poly = [[w[0], 0.0, w[2]] for w in (frame.world(c) for c in corners)]
    out = {"format": "lidar-scanner-room/1", "walls": walls,
           "floors": [{"id": "f0", "transform": floor_t, "dimensions": [0, 0, 0], "polygon": floor_poly}],
           "doors": [], "openings": [], "windows": [], "objects": []}
    for did, pos, width, kind in doors:
        entry = {"id": did, "transform": transform(frame.world(pos, frame.floor_y + 1.0)),
                 "dimensions": [width, 2.1, 0], "isOpen": False}
        out["openings" if kind == "opening" else "doors"].append(entry)
    return out


def school_wing(seed=1):
    """Two floors: a 30 m corridor (scanned in two overlapping pieces), 3 classrooms north
    of it, a stairwell at the east end, and an exit at the west end."""
    rng = random.Random(seed)
    h = WALL / 2
    building = {"format": "lidar-scanner/1", "id": "test-wing", "school": "Test School", "building": "Wing A",
                "fictional": True, "floors": [], "sessions": [], "rooms": [], "stairLinks": []}
    rooms = {}
    stair_ids = []
    for level in (1, 2):
        fid = f"F{level}"
        building["floors"].append({"id": fid, "level": level, "name": f"Floor {level}"})
        frame = Frame(rng.uniform(-math.pi, math.pi), rng.uniform(-20, 20), rng.uniform(-20, 20))
        sid = f"S{level}"
        building["sessions"].append({"id": sid, "floor": fid, "compass": frame.compass(rng=rng)})
        cy0, cy1 = 0.0, 3.0 - h            # corridor interior, north wall centred on y = 3.0
        ry0, ry1 = 3.0 + h, 10.0           # classrooms
        n = 100 * level
        spec = []
        # Corridor pieces overlap between x = 13 and 17.
        spec.append(("corr1", "corridor", None, (0.0, cy0, 17.0, cy1),
                     [("x-exit", (0.0, 1.5), 1.8, "door"), ("c1d1", (5.0, cy1), 0.9, "door"),
                      ("c1d2", (15.0, cy1), 0.9, "door")]))
        spec.append(("corr2", "corridor", None, (13.0, cy0, 30.0 - h, cy1),
                     [("c2d2", (15.0, cy1), 0.9, "door"), ("c2d3", (25.0, cy1), 0.9, "door"),
                      ("c2st", (30.0 - h, 1.5), 1.8, "door")]))
        for k, (xa, xb) in enumerate(((0.0, 10.0 - h), (10.0 + h, 20.0 - h), (20.0 + h, 30.0 - h))):
            mid = (xa + xb) / 2
            spec.append((f"r{k}", "classroom", str(n + k + 1), (xa, ry0, xb, ry1),
                         [(f"r{k}d", (mid, ry0), 0.9, "door")]))
        spec.append(("stair", "stair", None, (30.0 + h, 0.0, 35.0, 6.0), [("stc", (30.0 + h, 1.5), 1.8, "door")]))
        for key, rtype, number, interior, doors in spec:
            rid = f"{fid}-{key}"
            rooms[rid] = room_scan(frame, interior, doors)
            door_tags = {}
            for did, *_ in doors:
                if did == "x-exit" and level == 1:
                    door_tags[did] = {"lockable": True, "exterior": True}
                elif rtype == "classroom":
                    door_tags[did] = {"lockable": True, "exterior": False}
            building["rooms"].append({"id": rid, "floor": fid, "session": sid, "file": f"rooms/{rid}.json",
                                      "number": number, "name": "", "type": rtype, "doors": door_tags})
            if key == "stair":
                stair_ids.append(rid)
        # Floor 2 has no exit door at the west end: drop it from the scan.
        if level == 2:
            rooms[f"{fid}-corr1"]["doors"] = [d for d in rooms[f"{fid}-corr1"]["doors"] if d["id"] != "x-exit"]
    building["stairLinks"].append({"lower": stair_ids[0], "upper": stair_ids[1]})
    return building, rooms


def write_bundle(path: Path, building, rooms):
    (path / "rooms").mkdir(parents=True, exist_ok=True)
    (path / "building.json").write_text(json.dumps(building, indent=2))
    for rid, r in rooms.items():
        (path / "rooms" / f"{rid}.json").write_text(json.dumps(r))
    return path
