# Real CSI Sync2 Analysis 2026-05-18

## Data Scope

- Source: RPi raw CSI streams `csi_stream_0023.jsonl` through `csi_stream_0031.jsonl`
- Events: completed sessions only, based on `session_end`
- Windowing: 10 second windows, 5 second stride, 5 second warmup, minimum 20 frames
- Usable windows: 3,316
- Usable sessions with windows: 29

## Label Distribution

- M1 occupancy windows:
  - empty: 1,510
  - occupied: 1,806
- M3 occupied-location windows:
  - door_side: 928
  - wall_side: 878

Compared with the previous sync, the location data is now much more balanced.

## Holdout Result

| task | best model | balanced accuracy | f1 macro | note |
|---|---:|---:|---:|---|
| M1 occupancy | logreg_balanced | 0.6722 | 0.6743 | improved, but still not stable enough |
| M3 location | lightgbm_balanced | 0.7042 | 0.7009 | more realistic after balanced door/wall data |

M1 improved substantially after adding the new data. The previous best M1 result was about 0.55 balanced accuracy; this run reaches 0.67.

M3 decreased from the previous optimistic score near 0.77 to about 0.70. This is expected because door-side data increased and the test split became harder and more balanced.

## M1 Error Profile

Best M1 holdout model: `logreg_balanced`

- confusion matrix labels: `[empty, occupied]`
- confusion matrix: `[[211, 163], [113, 401]]`
- false vacant rate: 0.2198
- false occupied rate: 0.4358

This means:

- true occupied missed as empty: 113 / 514
- true empty falsely detected as occupied: 163 / 374

The model is usable as a baseline, but not yet reliable enough for final occupancy judgment.

## M1 Threshold Sweep

For `logreg_balanced`:

| threshold | balanced accuracy | f1 macro | false vacant | false occupied |
|---:|---:|---:|---:|---:|
| 0.3 | 0.5993 | 0.5786 | 0.0875 | 0.7139 |
| 0.4 | 0.6313 | 0.6283 | 0.1518 | 0.5856 |
| 0.5 | 0.6722 | 0.6743 | 0.2198 | 0.4358 |
| 0.6 | 0.6692 | 0.6609 | 0.3755 | 0.2861 |
| 0.7 | 0.6526 | 0.6199 | 0.5370 | 0.1578 |

The default threshold `0.5` is currently the best balanced point. If false vacant is treated as much more expensive than false occupied, threshold `0.4` is a reasonable conservative option.

## Leave-One-Session-Out Stability

M1:

- logreg mean accuracy: 0.6364, min: 0.2410, max: 0.8286
- lightgbm mean accuracy: 0.6516, min: 0.3078, max: 0.8485

M3:

- logreg mean accuracy: 0.7642, min: 0.5714, max: 0.8796
- lightgbm mean accuracy: 0.7844, min: 0.5116, max: 0.9307

The holdout score improved, but leave-one-session-out still shows that M1 can fail badly on some unseen sessions. More controlled repeated sessions are needed.

## MLflow

Uploaded to server experiment:

- experiment: `hereo-real-csi-baseline`
- experiment_id: `2`
- uploaded runs: 8

Important uploaded run IDs:

- M1 logreg: `f989fa14e86b44f89e8c043c96b54d98`
- M1 lightgbm: `f0ce3d01154a4281850a578794ed292d`
- M3 lightgbm: `d167d658ee6b4bd69a0b4bc13ea39021`

## Next Data Collection Recommendation

Collect short repeated blocks rather than only long single blocks.

Recommended next batch:

1. Empty: 3 sessions x 10 minutes
2. Door-side occupied: 3 sessions x 10 minutes
3. Wall-side occupied: 3 sessions x 10 minutes

For each label, vary only one condition at a time:

- same standing/sitting posture
- same breathing/motion instruction
- minimal movement during each 10 minute block
- then repeat after changing only position

This lets the model learn label differences instead of learning unrelated session drift.

