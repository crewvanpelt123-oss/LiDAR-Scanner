#!/usr/bin/env python3
# Copied unchanged from project-kairos tools/validate_campus.py (commit c1c9038), except the SCHEMA path.
# Keep it in step with Kairos when the campus format changes.
"""Validate a campus model before it can be simulated.

Checks, beyond the JSON schema's shape:
  - ids are unique; room numbers are unique
  - every door, stair and space refers to things that exist
  - every door sits on the boundary of the spaces it joins
  - every space can be reached from outside through doors and stairs
  - every floor has at least one way out (an exterior door, or a stair to a floor that has one)

Usage:
    python3 tools/validate_campus.py data/sample-campus/campus.json
Exit code 0 when valid, 1 with a list of problems otherwise.
"""

from __future__ import annotations

import json
import sys
from collections import defaultdict, deque
from pathlib import Path

SCHEMA = Path(__file__).resolve().parent / "campus.schema.json"

TOL = 0.05  # metres


def on_segment(p, a, b) -> bool:
    (px, py), (ax, ay), (bx, by) = p, a, b
    cross = (bx - ax) * (py - ay) - (by - ay) * (px - ax)
    seg_len = ((bx - ax) ** 2 + (by - ay) ** 2) ** 0.5
    if seg_len == 0 or abs(cross) / seg_len > TOL:
        return False
    dot = (px - ax) * (bx - ax) + (py - ay) * (by - ay)
    return -TOL * seg_len <= dot <= seg_len * seg_len + TOL * seg_len


def on_boundary(p, polygon) -> bool:
    n = len(polygon)
    return any(on_segment(p, polygon[i], polygon[(i + 1) % n]) for i in range(n))


def schema_problems(campus: dict) -> list[str]:
    try:
        import jsonschema
    except ImportError:
        return []  # shape check skipped; install jsonschema to enable it
    validator = jsonschema.Draft202012Validator(json.loads(SCHEMA.read_text()))
    return [f"schema: {'/'.join(map(str, e.path)) or '(root)'}: {e.message}"
            for e in validator.iter_errors(campus)]


def validate(campus: dict) -> list[str]:
    problems = schema_problems(campus)
    if problems:
        return problems
    floors = {f["id"] for f in campus["floors"]}
    spaces = {}
    for s in campus["spaces"]:
        if s["id"] in spaces:
            problems.append(f"duplicate space id {s['id']}")
        spaces[s["id"]] = s
        if s["floor"] not in floors:
            problems.append(f"space {s['id']} is on unknown floor {s['floor']}")

    numbers = defaultdict(list)
    for s in campus["spaces"]:
        if s["number"]:
            numbers[s["number"]].append(s["id"])
    for num, ids in numbers.items():
        if len(ids) > 1:
            problems.append(f"room number {num} used by {', '.join(ids)}")

    graph: dict[str, set[str]] = defaultdict(set)
    door_ids = set()
    exits_by_floor: dict[str, int] = defaultdict(int)
    for d in campus["doors"]:
        if d["id"] in door_ids:
            problems.append(f"duplicate door id {d['id']}")
        door_ids.add(d["id"])
        a, b = d["between"]
        for end in (a, b):
            if end == "outside":
                continue
            if end not in spaces:
                problems.append(f"door {d['id']} refers to unknown space {end}")
                continue
            if spaces[end]["floor"] != d["floor"]:
                problems.append(f"door {d['id']} is on {d['floor']} but {end} is on {spaces[end]['floor']}")
            if not on_boundary(d["position"], spaces[end]["polygon"]):
                problems.append(f"door {d['id']} at {d['position']} is not on the wall of {end}")
        if ("outside" in (a, b)) != d["exterior"]:
            problems.append(f"door {d['id']} exterior flag does not match its ends")
        if d["exterior"]:
            exits_by_floor[d["floor"]] += 1
        graph[a].add(b)
        graph[b].add(a)

    floor_links: dict[str, set[str]] = defaultdict(set)
    for st in campus["stairs"]:
        for end in (st["from"], st["to"]):
            if end not in spaces:
                problems.append(f"stair {st['id']} refers to unknown space {end}")
        if st["from"] in spaces and st["to"] in spaces:
            fa, fb = spaces[st["from"]]["floor"], spaces[st["to"]]["floor"]
            if fa == fb:
                problems.append(f"stair {st['id']} joins two spaces on the same floor")
            floor_links[fa].add(fb)
            floor_links[fb].add(fa)
        graph[st["from"]].add(st["to"])
        graph[st["to"]].add(st["from"])

    # Reachability from outside.
    seen = {"outside"}
    queue = deque(["outside"])
    while queue:
        cur = queue.popleft()
        for nxt in graph[cur]:
            if nxt not in seen:
                seen.add(nxt)
                queue.append(nxt)
    for sid in spaces:
        if sid not in seen:
            problems.append(f"space {sid} cannot be reached from outside")

    # Every floor has a way out.
    for fid in floors:
        frontier, visited, ok = [fid], {fid}, False
        while frontier and not ok:
            cur = frontier.pop()
            if exits_by_floor[cur]:
                ok = True
            for nxt in floor_links[cur] - visited:
                visited.add(nxt)
                frontier.append(nxt)
        if not ok:
            problems.append(f"floor {fid} has no route to an exterior door")

    return problems


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    with open(sys.argv[1]) as f:
        campus = json.load(f)
    problems = validate(campus)
    if problems:
        print(f"{len(problems)} problem(s):")
        for p in problems:
            print(f"  - {p}")
        return 1
    rooms = sum(1 for s in campus["spaces"] if s["number"])
    print(f"ok: {campus['name']}, {len(campus['floors'])} floors, {rooms} numbered rooms, "
          f"{len(campus['doors'])} doors, {len(campus['stairs'])} stairs")
    return 0


if __name__ == "__main__":
    sys.exit(main())
