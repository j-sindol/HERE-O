# Collection UI MR Summary

## Purpose

This MR adds and refines a lightweight AI data-collection labeling UI to the
RPi edge gateway.

The gateway already receives CSI from ESP nodes and stores raw CSI locally. This
change adds an operator-facing local web UI that records timestamped label events
beside the raw CSI files during collection.

The UI does not modify ESP packets, CSI frames, inference flow, or raw CSI
records. It only appends sidecar label events for later AI dataset generation.

## Runtime Model

```text
ESP nodes
  -> send CSI to RPi
  -> edge-gateway receives CSI
  -> RawCsiRecorder writes csi_stream_*.jsonl
  -> operator opens Collection UI
  -> Collection UI writes events.jsonl in the same run directory
  -> AI joins CSI + events by timestamp later
```

Stored files:

```text
${RAW_CSI_COLLECTIONS_DIR}/service_raw/<room_id>/<YYYYMMDD>/
  run_meta.json
  csi_stream_0001.jsonl
  events.jsonl
```

## What Changed

### New Collection UI

File:

```text
embedded/edge-gateway/src/app/collection_ui.py
```

Adds a standard-library async HTTP server with:

- `GET /`: local operator UI
- `GET /api/status`: gateway, raw CSI, node, and session status
- `GET /api/scenarios`: available guided collection scenarios
- `GET /api/events`: recent sidecar events
- `POST /api/events`: quick/manual event recording
- `POST /api/session`: guided session start, next step, and end

Events are written to `events.jsonl` with fields such as:

- `timestamp`
- `run_id`
- `session_id`
- `scenario_id`
- `step_id`
- `event_type`
- `occupancy_label`
- `location_label`
- `breathing_label`
- `transition_guard_seconds`
- `active_rx_nodes`
- `registered_nodes`
- `latest_raw_csi_path`

### Guided Scenarios

Currently included:

- `m1_occupancy_basic`
  - vacant, person entered, occupied static, person exited, vacant after exit
- `m3_location_3x3`
  - one person standing on grid labels `0..8`
  - emits `location_schema="3x3"` and `grid_shape=[3, 3]`
- `m3_location_2x2`
  - small-room alternative with one person standing on grid labels `0..3`
  - emits `location_schema="2x2"` and `grid_shape=[2, 2]`
- `m2_breathing_basic`
  - normal breathing, deep breathing, breath hold, recovery
- `baseline_duration_sweep`
  - 10m, 30m, 1h, 3h, 6h, 12h, 24h, 72h checkpoints

### M3 Room-Map Labeling UI

The M3 location controls were changed from plain numeric buttons to a room-map
style selector:

- segmented grid mode selector:
  - `3x3 / 9 cells`
  - `2x2 / 4 cells`
- fixed visual door marker (`DOOR`) at the south/bottom side
- room alias selector:
  - `roomA_exit`
  - `roomB_empty`
  - `current`
- each cell shows a stable numeric label plus a spatial hint such as:
  - door-side / center / rear
  - left / center / right

The room alias is intentionally review metadata only. It should not be treated
as the raw storage path or as the authoritative room identifier.

New sidecar event fields:

```text
collection_room_alias
door_position
location_schema
grid_shape
```

M3 validation now accepts:

```text
location_schema=3x3 -> location_label 0..8
location_schema=2x2 -> location_label 0..3
```

### Gateway Integration

Files:

```text
embedded/edge-gateway/src/app/main.py
embedded/edge-gateway/src/core/config.py
embedded/edge-gateway/.env.example
```

`main.py` now starts the Collection UI as a background task when enabled.

The existing CSI flow is preserved:

```text
start_csi_receiver(...)
  -> raw_queue
  -> RawCsiRecorder.run(raw_queue)
```

The new UI uses the same `State`, `NodeRegistry`, and `NodeTracker` instances so
events can include current home/room/mode and active RX information.

Config added:

```env
COLLECTION_UI_ENABLED=true
COLLECTION_UI_HOST=0.0.0.0
COLLECTION_UI_PORT=8765
COLLECTION_EVENT_GUARD_SECONDS=15
```

### Local Preview Entrypoint

File:

```text
embedded/edge-gateway/src/app/collection_ui_preview.py
```

Adds a local preview runner for UI/API verification without ESP/RPi hardware:

```powershell
cd embedded\edge-gateway

$env:PYTHONPATH = "$PWD\src"
$env:COLLECTION_UI_HOST = "127.0.0.1"
$env:COLLECTION_UI_PORT = "8765"
$env:RAW_CSI_COLLECTIONS_DIR = "..\..\.tmp\collection-ui-preview"
$env:RAW_CSI_ROOM_ID = "LOCAL-ROOM"

python -m app.collection_ui_preview
```

Open:

```text
http://127.0.0.1:8765/
```

If `8765` is already occupied by an older preview process, run the latest
preview on another port:

```powershell
cd embedded\edge-gateway

$env:PYTHONPATH = "$PWD\src"
$env:COLLECTION_UI_HOST = "127.0.0.1"
$env:COLLECTION_UI_PORT = "8766"
$env:RAW_CSI_COLLECTIONS_DIR = "..\..\.tmp\collection-ui-preview-v2"
$env:RAW_CSI_ROOM_ID = "LOCAL-ROOM"

.\.venv\Scripts\python.exe -m app.collection_ui_preview
```

Open:

```text
http://127.0.0.1:8766/
```

## Local Verification Done

Static compile:

```text
python -m py_compile embedded\edge-gateway\src\app\collection_ui.py embedded\edge-gateway\src\app\collection_ui_preview.py embedded\edge-gateway\src\app\main.py embedded\edge-gateway\src\core\config.py
```

Verified locally:

- UI root page returns `200 OK`
- `/api/status` returns `200 OK`
- `/api/scenarios` returns `200 OK`
- `/api/scenarios` includes `m3_location_2x2`
- `/api/scenarios` includes `location_schema` and `grid_shape`
- HTML includes `2x2 / 4`, `3x3 / 9`, `DOOR`, `roomA_exit`, and `roomB_empty`
- `POST /api/events` returns `200 OK`
- `events.jsonl` append works
- guided session `start -> next_step -> end` works
- fake CSI frame through `RawCsiRecorder` creates `csi_stream_0001.jsonl`
- sidecar event and fake CSI record share the same `run_id`

Local preview issue found and resolved:

```text
Symptom:
  http://127.0.0.1:8766 did not stay up.

Cause:
  The preview process was started with system Python, but the worktree did not
  have a local .venv. The process exited with:
  ModuleNotFoundError: No module named 'dotenv'

Fix:
  Create embedded/edge-gateway/.venv, install requirements.txt, and run the
  preview using .venv\Scripts\python.exe.
```

Local fake CSI integration result:

```text
csi_file_count=1
event_raw_csi_file_count=1
same_run_id=true
csi_link_id=tx00-rx01
```

## Hardware Verification Still Needed

This cannot be fully verified on a local PC because real CSI is produced by ESP
nodes and received by the RPi over the actual network path.

Before/after merge, embedded-side hardware verification should check:

```text
1. Run edge-gateway on RPi.
2. Open http://<rpi-ip>:8765 from a PC/tablet.
3. Confirm Active RX nodes appear in the UI.
4. Confirm csi_stream_*.jsonl is growing.
5. Click a quick event or guided scenario step.
6. Confirm events.jsonl is created in the same directory.
7. Confirm event run_id matches raw CSI run_id.
```

Useful RPi checks:

```bash
find /var/lib/edge-gateway/hereo-csi-collections/service_raw -name "csi_stream_*.jsonl" -ls
find /var/lib/edge-gateway/hereo-csi-collections/service_raw -name "events.jsonl" -ls
tail -n 3 /var/lib/edge-gateway/hereo-csi-collections/service_raw/<room>/<date>/events.jsonl
```

## Embedded Review Points

Please review:

- whether port `8765` is acceptable on the RPi
- whether the small-room `2x2` M3 collection mode should be enabled for this
  project lane together with the existing `3x3` mode
- whether the default door position should remain `south`
- whether the room aliases `roomA_exit` and `roomB_empty` match the team's
  actual collection-room naming
- whether running this small HTTP server inside edge-gateway is operationally OK
- whether `RAW_CSI_COLLECTIONS_DIR` has correct write permissions under systemd
- whether `COLLECTION_UI_HOST=0.0.0.0` is acceptable for the target network
- whether UI file writes can run beside raw CSI recording without operational risk
- whether additional systemd/env wiring is needed for `COLLECTION_UI_*`

## AI Interpretation

For AI dataset generation, `events.jsonl` is a timestamped sidecar label stream.

Example interpretation:

```text
vacant_start -> occupancy_label=0 until the next occupancy transition
person_entered -> occupancy_label=1 after transition guard
person_exited -> occupancy_label=0 after transition guard
location_grid_3 -> location_label=3 until the next location label
breathing_normal -> breathing_label=normal until the next breathing label
bad_segment -> exclude affected interval
```

Dataset builders should join `csi_stream_*.jsonl` and `events.jsonl` by UTC
timestamp and exclude transition windows using `transition_guard_seconds`.

## MR Description Draft

```text
## Summary
- Add local Collection UI to edge-gateway for AI CSI dataset labeling.
- Record sidecar label events to events.jsonl beside raw csi_stream_*.jsonl.
- Add guided scenarios for M1 occupancy, M3 location, M2 breathing, and baseline duration sweep.
- Add M3 2x2 small-room location collection mode alongside the existing 3x3 mode.
- Replace plain M3 numeric buttons with room-map style controls using a door reference and room alias selector.
- Add local preview entrypoint for UI/API verification without ESP/RPi hardware.

## Verification
- py_compile passed for modified Python files.
- Local UI/API smoke checks passed.
- Local 8766 preview confirmed with m3_location_2x2, location_schema, grid_shape, and room-map UI labels.
- POST /api/events appends events.jsonl.
- Guided session start/next/end works.
- Fake CSI + sidecar event integration verified with matching run_id.

## Pending Hardware Check
- Verify on RPi with real ESP CSI stream:
  - csi_stream_*.jsonl grows
  - http://<rpi-ip>:8765 opens
  - events.jsonl is written in same run directory
  - event run_id matches raw CSI run_id
```

## Commit Scope Recommendation

Include:

```text
embedded/edge-gateway/src/app/collection_ui.py
embedded/edge-gateway/README.md
embedded/edge-gateway/COLLECTION_UI_MR_SUMMARY.md
```

Do not include local runtime artifacts:

```text
embedded/edge-gateway/.venv/
.tmp/
docs/session-system/
goals/
embedded/edge-gateway/COLLECTION_UI_WORKLOG_20260511.md
```
