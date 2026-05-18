# Real CSI Dataset Pipeline

This module is the first real-data bridge for HERE:O CSI model development.

It reads edge-gateway files:

- `events.jsonl`
- `csi_stream_*.jsonl`
- `csi_stream_*.jsonl.gz`

and produces:

- labelled collection sessions
- per-session quality reports
- tabular window feature rows for first M1/M3 baselines

## Recommended Flow

1. Keep collecting data from the edge-gateway UI.
2. Copy a completed day/session directory from the RPi to local or GPU storage.
3. Run quality first.
4. Generate window rows.
5. Train baseline only if session-disjoint split is valid.

## Local First, GPU Later

Use local Windows for:

- schema parsing
- quality reports
- window feature generation
- sklearn baseline models

Use the GPU/Jupyter server later for:

- large feature matrices
- sequence models
- PyTorch experiments
- long hyperparameter search

The current first baseline is CPU-bound and should stay local until we have enough labelled sessions.

## Commands

```powershell
cd C:\tmp\S14P31A206_ai_pipeline\ai

uv run python -m ml.datasets.real_csi.cli quality `
  --raw-dir C:\tmp\hereo_real_csi\20260518 `
  --events C:\tmp\hereo_real_csi\20260518\events.jsonl `
  --output C:\tmp\hereo_real_csi\quality_20260518.json

uv run python -m ml.datasets.real_csi.cli windows `
  --raw-dir C:\tmp\hereo_real_csi\20260518 `
  --events C:\tmp\hereo_real_csi\20260518\events.jsonl `
  --output C:\tmp\hereo_real_csi\windows_20260518.csv `
  --window-seconds 10 `
  --stride-seconds 5 `
  --warmup-seconds 5 `
  --min-frames 20

uv run python -m ml.train.train_real_csi_baseline `
  --raw-dir C:\tmp\hereo_real_csi\20260518 `
  --events C:\tmp\hereo_real_csi\20260518\events.jsonl `
  --task m1 `
  --output-dir C:\tmp\hereo_real_csi\baseline_m1

uv run python -m ml.reports.real_csi_visual_report `
  --windows-csv C:\tmp\hereo_real_csi\20260518\windows_20260518_full.csv `
  --raw-dir C:\tmp\hereo_real_csi\20260518 `
  --baseline-dir reports\real_csi_baseline_20260518 `
  --output-dir reports\real_csi_baseline_20260518\visual

uv run python -m ml.train.train_real_csi_mlflow_compare `
  --windows-csv C:\tmp\hereo_real_csi\20260518\windows_20260518_full.csv `
  --output-dir reports\real_csi_mlflow_20260518 `
  --experiment-name hereo-real-csi-baseline `
  --jira-key S14P31A206-580

$env:MLFLOW_TRACKING_USERNAME="<server-user>"
$env:MLFLOW_TRACKING_PASSWORD="<server-password>"
python -m ml.train.upload_real_csi_mlflow_ajax `
  --base-url https://k14a206.p.ssafy.io/mlflow `
  --report-dir reports\real_csi_mlflow_20260518 `
  --windows-csv C:\tmp\hereo_real_csi\20260518\windows_20260518_full.csv `
  --experiment-name hereo-real-csi-baseline `
  --jira-key S14P31A206-580
```

## Evaluation Rule

The trainer refuses to report a score unless train/test are split by `session_id`
and every class exists on both sides. This prevents inflated frame-random scores
and one-class test splits.

Minimum practical collection target:

- M1 occupancy: at least 2 completed empty sessions and 2 completed occupied sessions.
- M3 two-zone location: at least 2 completed door-side sessions and 2 completed wall-side sessions.
- M2 breathing: collect normal/no-breath or other explicit breathing labels before supervised scoring.
