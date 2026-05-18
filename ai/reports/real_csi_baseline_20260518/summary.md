# Real CSI Baseline Report - 2026-05-18

## Data

- Source: RPi `/var/lib/edge-gateway/hereo-csi-collections/service_raw/HOME-206-0104/20260518`
- Window features: `C:\tmp\hereo_real_csi\20260518\windows_20260518_full.csv`
- Windowing: 10s window, 5s stride, 5s warmup, min 20 frames
- Rows: 1,450
- Feature count: 286
- Visual report: `ai/reports/real_csi_baseline_20260518/visual/index.html`
- Notebook viewer: `ai/notebooks/real_csi_baseline_visual_report.ipynb`

## M1 Occupancy Baseline

- Task: empty vs occupied
- Sessions: 10
- Rows: 1,450
- Model: StandardScaler + LogisticRegression(class_weight=balanced)
- Split: session-disjoint GroupShuffleSplit
- Test sessions:
  - `20260517T232207Z-b323736b`
  - `20260518T025524Z-fe599eb7`
  - `20260518T034022Z-81b8f1ca`
- Balanced accuracy: 0.7364
- F1 macro: 0.7077
- Dummy balanced accuracy: 0.5000
- Dummy F1 macro: 0.2487
- Confusion matrix:
  - true empty: 78 correct, 21 predicted occupied
  - true occupied: 137 correct, 63 predicted empty

## M3 Location Baseline

- Task: occupied door side vs wall side
- Sessions: 5
- Rows: 484
- Model: StandardScaler + LogisticRegression(class_weight=balanced)
- Split: session-disjoint GroupShuffleSplit
- Test sessions:
  - `20260517T233325Z-2844a431`
  - `20260518T031044Z-16e1e2b8`
- Balanced accuracy: 0.6933
- F1 macro: 0.6869
- Dummy balanced accuracy: 0.5000
- Dummy F1 macro: 0.3311
- Confusion matrix:
  - true door side: 56 correct, 44 predicted wall side
  - true wall side: 81 correct, 17 predicted door side

## Interpretation

The first baseline is above dummy for both tasks, so the current data contains usable signal. The result is not yet strong enough to treat as a final model because session counts are still small, especially for M3. The next useful step is to add more balanced door-side and wall-side sessions, then compare feature sets and models.
