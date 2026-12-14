# Bundle format

What the iPhone app writes for each building, and what `mac/convert.py` reads. The phone
saves it in `Documents/Buildings/<id>.lidarscan/` and exports it as `<name>.lidarscan.zip`.

```
<id>.lidarscan/
  building.json
  rooms/<room id>.json     geometry, read by the converter
  raw/<room id>.json       RoomPlan's own CapturedRoom JSON (backup)
  raw/<room id>.usdz       RoomPlan's 3D model (backup)
```

Lengths are metres. Transforms are 4x4 matrices as 16 floats in column-major order, in
RoomPlan's world space (y up, right handed). The converter flattens a point (x, y, z) to the
plan point (x, -z).

## building.json

| Field | Meaning |
| --- | --- |
| `format` | `"lidar-scanner/1"` |
| `id` | Random id of the building on the phone |
| `school`, `building` | Names typed on the phone. The campus name is "school, building" |
| `fictional` | The "Test site" switch. Becomes the Kairos `fictional` flag |
| `floors[]` | `id` (F1, F2, ...), `level`, `name` |
| `sessions[]` | One per AR session: `id`, `floor`, `startedAt`, `compass[]` |
| `sessions[].compass[]` | `t` (seconds), `heading` (degrees clockwise from magnetic north for the back camera), `accuracy` (-1 to 2), `camera` (AR camera transform at that moment) |
| `rooms[]` | `id`, `floor`, `session`, `file`, `number`, `name`, `type` (a Kairos space type), `doors` (door id to `{lockable, exterior}`), `scannedAt` |
| `stairLinks[]` | `lower` and `upper`: the same stairwell's room id on two floors |

Rooms in the same session share one coordinate frame. A new session starts each time the scan
screen opens, so rooms from different sessions on one floor are not lined up yet (step 4 of
the plan adds that).

## rooms/<id>.json

| Field | Meaning |
| --- | --- |
| `walls[]` | `id`, `transform`, `dimensions` (width, height, depth). Local x runs along the wall |
| `doors[]` | Same, plus `isOpen` and `parent` (the wall it sits in) |
| `openings[]`, `windows[]` | Same as doors, without `isOpen` |
| `floors[]` | Same, plus `polygon`: outline corners in the floor's own space |
| `objects[]` | Furniture and stairs: `category` (e.g. `stairs`), `transform`, `dimensions` |
