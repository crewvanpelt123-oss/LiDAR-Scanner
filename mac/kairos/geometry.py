"""Small 2D geometry helpers for turning scans into Kairos plans.

Plan coordinates are metres, x east and y north, as in the Kairos campus format.
"""

from __future__ import annotations

import math

Point = tuple[float, float]

# An edge counts as horizontal or vertical when it is within this angle of the axis.
AXIS_TOLERANCE_DEG = 12.0


# --- RoomPlan transforms -------------------------------------------------------------

def apply(transform: list[float], p: tuple[float, float, float]) -> tuple[float, float, float]:
    """Apply a column-major 4x4 transform (16 floats, as the phone writes it) to a 3D point."""
    m = transform
    x, y, z = p
    return (
        m[0] * x + m[4] * y + m[8] * z + m[12],
        m[1] * x + m[5] * y + m[9] * z + m[13],
        m[2] * x + m[6] * y + m[10] * z + m[14],
    )


def to_plan(p: tuple[float, float, float]) -> Point:
    """RoomPlan world space is y up and right handed: plan x is world x, plan y is world -z."""
    return (p[0], -p[2])


def translation(transform: list[float]) -> tuple[float, float, float]:
    return (transform[12], transform[13], transform[14])


def axis(transform: list[float], i: int) -> tuple[float, float, float]:
    """Column i of the rotation part: the local x (0), y (1) or z (2) axis in world space."""
    return (transform[4 * i], transform[4 * i + 1], transform[4 * i + 2])


# --- 2D basics ---------------------------------------------------------------------------

def rotate(p: Point, angle: float, about: Point = (0.0, 0.0)) -> Point:
    c, s = math.cos(angle), math.sin(angle)
    x, y = p[0] - about[0], p[1] - about[1]
    return (about[0] + c * x - s * y, about[1] + s * x + c * y)


def dist(a: Point, b: Point) -> float:
    return math.hypot(a[0] - b[0], a[1] - b[1])


def project_to_segment(p: Point, a: Point, b: Point) -> tuple[Point, float]:
    dx, dy = b[0] - a[0], b[1] - a[1]
    len2 = dx * dx + dy * dy
    t = 0.0 if len2 == 0 else max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / len2))
    q = (a[0] + t * dx, a[1] + t * dy)
    return q, dist(p, q)


def project_to_boundary(p: Point, poly: list[Point]) -> tuple[Point, float]:
    best: tuple[Point, float] = (p, math.inf)
    for i in range(len(poly)):
        q, d = project_to_segment(p, poly[i], poly[(i + 1) % len(poly)])
        if d < best[1]:
            best = (q, d)
    return best


def area(poly: list[Point]) -> float:
    a = 0.0
    for i in range(len(poly)):
        x1, y1 = poly[i]
        x2, y2 = poly[(i + 1) % len(poly)]
        a += x1 * y2 - x2 * y1
    return a / 2


def centroid(poly: list[Point]) -> Point:
    """Bounding-box centre, the same definition the Kairos viewer uses for labels."""
    xs = [p[0] for p in poly]
    ys = [p[1] for p in poly]
    return ((min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2)


def point_in_polygon(p: Point, poly: list[Point]) -> bool:
    inside = False
    j = len(poly) - 1
    for i in range(len(poly)):
        xi, yi = poly[i]
        xj, yj = poly[j]
        if (yi > p[1]) != (yj > p[1]) and p[0] < (xj - xi) * (p[1] - yi) / (yj - yi) + xi:
            inside = not inside
        j = i
    return inside


def convex_hull(points: list[Point]) -> list[Point]:
    pts = sorted(set(points))
    if len(pts) < 3:
        return pts

    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])

    lower: list[Point] = []
    for p in pts:
        while len(lower) >= 2 and cross(lower[-2], lower[-1], p) <= 0:
            lower.pop()
        lower.append(p)
    upper: list[Point] = []
    for p in reversed(pts):
        while len(upper) >= 2 and cross(upper[-2], upper[-1], p) <= 0:
            upper.pop()
        upper.append(p)
    return lower[:-1] + upper[:-1]


def circular_mean(angles: list[float], weights: list[float] | None = None, period: float = 2 * math.pi) -> float:
    """Mean of angles that wrap at `period` (2*pi for headings, pi/2 for wall directions)."""
    if not angles:
        return 0.0
    weights = weights or [1.0] * len(angles)
    k = 2 * math.pi / period
    s = sum(w * math.sin(k * a) for a, w in zip(angles, weights))
    c = sum(w * math.cos(k * a) for a, w in zip(angles, weights))
    return math.atan2(s, c) / k


# --- Squaring room outlines --------------------------------------------------------------

def dedupe(poly: list[Point], tol: float = 0.05) -> list[Point]:
    out: list[Point] = []
    for p in poly:
        if not out or dist(out[-1], p) > tol:
            out.append(p)
    while len(out) > 1 and dist(out[0], out[-1]) <= tol:
        out.pop()
    return out


def edge_orientation(a: Point, b: Point) -> str | None:
    """'H' for a horizontal edge, 'V' for vertical, None for a diagonal one."""
    ang = math.degrees(math.atan2(b[1] - a[1], b[0] - a[0])) % 180
    if ang <= AXIS_TOLERANCE_DEG or ang >= 180 - AXIS_TOLERANCE_DEG:
        return "H"
    if abs(ang - 90) <= AXIS_TOLERANCE_DEG:
        return "V"
    return None


class Rectilinear:
    """A room outline whose edges all run east-west or north-south.

    Stored as alternating edges, each with its orientation and fixed coordinate (y for
    H edges, x for V edges), so moving an edge stretches its two neighbours with it.
    """

    def __init__(self, orient: list[str], coord: list[float]):
        self.orient = orient
        self.coord = coord

    @staticmethod
    def from_polygon(poly: list[Point]) -> "Rectilinear | None":
        poly = dedupe(poly)
        n = len(poly)
        if n < 4:
            return None
        edges = []
        for i in range(n):
            a, b = poly[i], poly[(i + 1) % n]
            o = edge_orientation(a, b)
            if o is None:
                return None
            length = dist(a, b)
            c = (a[1] + b[1]) / 2 if o == "H" else (a[0] + b[0]) / 2
            edges.append([o, c, length])
        # Merge runs of same-orientation edges (a wall scanned in two pieces), length weighted.
        merged: list[list] = []
        for e in edges:
            if merged and merged[-1][0] == e[0]:
                m = merged[-1]
                total = m[2] + e[2]
                m[1] = (m[1] * m[2] + e[1] * e[2]) / total if total else m[1]
                m[2] = total
            else:
                merged.append(list(e))
        if len(merged) > 1 and merged[0][0] == merged[-1][0]:
            last = merged.pop()
            first = merged[0]
            total = first[2] + last[2]
            first[1] = (first[1] * first[2] + last[1] * last[2]) / total if total else first[1]
            first[2] = total
        if len(merged) < 4 or len(merged) % 2:
            return None
        return Rectilinear([m[0] for m in merged], [m[1] for m in merged])

    def vertices(self) -> list[Point]:
        n = len(self.orient)
        pts: list[Point] = []
        for i in range(n):
            prev, cur = (i - 1) % n, i
            if self.orient[prev] == "V":
                pts.append((self.coord[prev], self.coord[cur]))
            else:
                pts.append((self.coord[cur], self.coord[prev]))
        return pts

    def edges(self):
        """Yield (index, orientation, fixed coordinate, low end, high end) for each edge."""
        pts = self.vertices()
        n = len(pts)
        for i in range(n):
            a, b = pts[i], pts[(i + 1) % n]
            if self.orient[i] == "H":
                yield i, "H", self.coord[i], min(a[0], b[0]), max(a[0], b[0])
            else:
                yield i, "V", self.coord[i], min(a[1], b[1]), max(a[1], b[1])


def is_rectangle(poly: list[Point]) -> bool:
    if len(poly) != 4:
        return False
    xs = sorted({round(p[0], 3) for p in poly})
    ys = sorted({round(p[1], 3) for p in poly})
    return len(xs) == 2 and len(ys) == 2


def bbox(poly: list[Point]) -> tuple[float, float, float, float]:
    xs = [p[0] for p in poly]
    ys = [p[1] for p in poly]
    return min(xs), min(ys), max(xs), max(ys)


def rect(x0: float, y0: float, x1: float, y1: float) -> list[Point]:
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


def overlap_area(a: list[Point], b: list[Point], step: float = 0.1) -> float:
    """Area two outlines share, estimated on a grid (good to about step*perimeter).

    Works for any shape, so an L-shaped room next to a closet is not mistaken for an
    overlap just because their bounding boxes cross.
    """
    ax0, ay0, ax1, ay1 = bbox(a)
    bx0, by0, bx1, by1 = bbox(b)
    x0, y0, x1, y1 = max(ax0, bx0), max(ay0, by0), min(ax1, bx1), min(ay1, by1)
    if x1 <= x0 or y1 <= y0:
        return 0.0
    count = 0
    y = y0 + step / 2
    while y < y1:
        x = x0 + step / 2
        while x < x1:
            if point_in_polygon((x, y), a) and point_in_polygon((x, y), b):
                count += 1
            x += step
        y += step
    return count * step * step
