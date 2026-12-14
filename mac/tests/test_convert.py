import json
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from fake_bundle import school_wing, write_bundle  # noqa: E402
from kairos.convert import convert, load_bundle  # noqa: E402
from kairos.validate_campus import validate  # noqa: E402


class ConvertTest(unittest.TestCase):
    def check(self, seed):
        building, rooms = school_wing(seed)
        res = convert(building, rooms)
        c = res.campus
        self.assertEqual(validate(c), [], f"seed {seed}: {res.problems}")
        self.assertEqual(res.problems, [], f"seed {seed}")
        self.assertEqual(len(c["floors"]), 2)
        self.assertEqual(sorted(s["number"] for s in c["spaces"] if s["number"]),
                         ["101", "102", "103", "201", "202", "203"])
        exits = [d for d in c["doors"] if d["exterior"]]
        self.assertEqual(len(exits), 1)
        # North stays up: classrooms are north of the corridor on every floor.
        for f in ("F1", "F2"):
            corr = [s for s in c["spaces"] if s["floor"] == f and s["type"] == "corridor"]
            room = next(s for s in c["spaces"] if s["floor"] == f and s["type"] == "classroom")
            cy = max(p[1] for s in corr for p in s["polygon"])
            self.assertGreaterEqual(min(p[1] for p in room["polygon"]) + 0.05, cy)
        # Floors stacked on the stair.
        st = {s["floor"]: s for s in c["spaces"] if s["type"] == "stair"}
        self.assertAlmostEqual(st["F1"]["polygon"][0][0], st["F2"]["polygon"][0][0], delta=0.15)
        # Duplicate doors seen from both sides were merged; classroom doors lockable.
        self.assertTrue(all(d["lockable"] for d in c["doors"] if any(b.split("-")[1][1:].isdigit() for b in d["between"] if "-" in b)))
        return c

    def test_many_orientations(self):
        for seed in range(1, 25):
            self.check(seed)

    def test_zip_bundle(self):
        building, rooms = school_wing(3)
        with tempfile.TemporaryDirectory() as tmp:
            folder = write_bundle(Path(tmp) / "Test.lidarscan", building, rooms)
            z = Path(tmp) / "Test.lidarscan.zip"
            with zipfile.ZipFile(z, "w") as zf:
                for f in folder.rglob("*"):
                    zf.write(f, f.relative_to(Path(tmp)))
            b2, r2 = load_bundle(z)
            self.assertEqual(len(r2), len(rooms))
            self.assertEqual(validate(convert(b2, r2).campus), [])

    def test_unscanned_door_is_reported(self):
        building, rooms = school_wing(5)
        building["rooms"] = [r for r in building["rooms"] if not r["id"].endswith("r0")]
        res = convert(building, rooms)
        self.assertTrue(any("other side has not been scanned" in p for p in res.problems))


if __name__ == "__main__":
    unittest.main()
