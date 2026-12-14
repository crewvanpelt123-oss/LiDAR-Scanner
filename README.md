# LiDAR Scanner

An iPhone app that scans a building room by room with LiDAR, plus a Mac tool that turns the
scans into a Kairos `campus.json`. The result imports straight into the Kairos plan editor
(Edit plan, then Import campus JSON) and shows in the Kairos 3D view like any other campus.

**New to Xcode? Start with [INSTALL.md](INSTALL.md).**

## How it works

1. **On the iPhone:** create a building, pick a floor, and scan one room at a time. After each
   room, type its number, pick its type, and mark which doors lock and which are exits. Every
   room is saved the moment you tap Save. The phone also records its compass heading while
   you scan, so the Mac knows which way is north.
2. **Send to Mac:** the building's "Send to Mac" button makes one `.lidarscan.zip`. AirDrop it.
3. **On the Mac:** run the converter. It lines the rooms up, joins shared walls, places doors,
   stacks the floors on their linked stairwells, and runs the Kairos checks.

```sh
cd ~/Desktop/LiDAR-Scanner/mac
python3 convert.py ~/Downloads/Test-House.lidarscan.zip
```

It writes `Test-House.campus.json` next to the zip and lists anything still to fix (a door
whose other side wasn't scanned, a room with no number, a floor with no exit).

## What's in the repo

| Path | What it is |
| --- | --- |
| `ios/LiDARScanner.xcodeproj` | The iPhone app. Open this in Xcode |
| `ios/LiDARScanner/` | The app's Swift code |
| `mac/convert.py` | Turns a phone export into a Kairos `campus.json` |
| `mac/kairos/` | Conversion code, plus a copy of Kairos's checker and schema |
| `mac/tests/` | Tests with made-up scans: `python3 -m unittest discover -s mac/tests` |
| `docs/bundle-format.md` | Every field the phone writes |

## Requirements

- iPhone with LiDAR (iPhone 12 Pro or later Pro models), iOS 17 or later
- A Mac with Xcode 16 or later, and Python 3 (the same one Kairos uses). No other installs

## Data handling

Real school scans never go in this repository. `.gitignore` blocks `*.lidarscan*` and
`*.campus.json` as a backstop, as project-kairos does for `clients/`.
