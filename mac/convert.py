#!/usr/bin/env python3
"""Convert a LiDAR Scanner export into a Kairos campus.json and check it.

Usage:
    python3 convert.py ~/Downloads/Lincoln-High-Main.lidarscan.zip
    python3 convert.py ~/Downloads/Lincoln-High-Main.lidarscan            (an unzipped folder)
    python3 convert.py BUNDLE --out ~/Desktop/lincoln.campus.json

Writes <name>.campus.json next to the export (or to --out), prints what still needs fixing,
and runs the same checks as Kairos's validate_campus.py. Import the campus.json in the
Kairos viewer: Edit plan, then Import campus JSON.

Needs only Python 3 (the same one Kairos uses). No other installs.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from kairos.convert import convert, load_bundle  # noqa: E402
from kairos.validate_campus import validate  # noqa: E402


def default_out(bundle: Path) -> Path:
    name = bundle.name
    for suffix in (".zip", ".lidarscan"):
        if name.endswith(suffix):
            name = name[: -len(suffix)]
    return bundle.with_name(f"{name}.campus.json")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("bundle", type=Path, help="the .lidarscan.zip (or folder) exported from the phone")
    ap.add_argument("--out", type=Path, help="where to write the campus.json")
    a = ap.parse_args()

    bundle = a.bundle.expanduser()
    if not bundle.exists():
        print(f"Can't find {bundle}")
        return 2
    building, rooms = load_bundle(bundle)
    result = convert(building, rooms)
    out = (a.out or default_out(bundle)).expanduser()
    out.write_text(json.dumps(result.campus, indent=2))

    c = result.campus
    numbered = sum(1 for s in c["spaces"] if s["number"])
    print(f"Wrote {out}")
    print(f"  {len(c['floors'])} floor(s), {len(c['spaces'])} spaces ({numbered} numbered), "
          f"{len(c['doors'])} doors, {len(c['stairs'])} stairs")

    checks = validate(c)
    todo = result.problems + [f"Kairos check: {p}" for p in checks]
    if result.notes:
        print("\nNotes:")
        for n in result.notes:
            print(f"  - {n}")
    if todo:
        print(f"\nStill to fix ({len(todo)}):")
        for p in todo:
            print(f"  - {p}")
        print("\nFix these by scanning or tagging on site, or in the Kairos editor afterwards.")
    else:
        print("\nAll Kairos checks pass. Import it in Kairos: Edit plan, then Import campus JSON.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
