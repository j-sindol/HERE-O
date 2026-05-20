"""로컬 mlruns → 원격 MLflow 서버 업로드."""
import time
import mlflow
import requests
from requests.auth import HTTPBasicAuth

BASE  = "https://k14a206.p.ssafy.io/mlflow/ajax-api/2.0/mlflow"
AUTH  = HTTPBasicAuth("root", "root")
LOCAL = mlflow.tracking.MlflowClient("mlruns")


def post(endpoint, body):
    r = requests.post(f"{BASE}{endpoint}", json=body, auth=AUTH, timeout=15)
    if r.status_code not in (200, 201):
        raise RuntimeError(f"{endpoint} → {r.status_code}: {r.text[:300]}")
    return r.json()


# ── 실험 생성 또는 기존 실험 ID 획득 ──────────────────────────────────
try:
    exp = post("/experiments/create", {"name": "m2_breathing"})
    remote_exp_id = exp["experiment_id"]
    print(f"[실험 생성] id={remote_exp_id}")
except RuntimeError as e:
    r = requests.get(
        f"{BASE}/experiments/get-by-name",
        params={"experiment_name": "m2_breathing"},
        auth=AUTH, timeout=10,
    )
    remote_exp_id = r.json()["experiment"]["experiment_id"]
    print(f"[기존 실험] id={remote_exp_id}")

# ── 로컬 runs 수집 ─────────────────────────────────────────────────────
local_exp = next(e for e in LOCAL.search_experiments() if e.name == "m2_breathing")
local_runs = LOCAL.search_runs([local_exp.experiment_id], order_by=["start_time ASC"])
print(f"업로드 대상: {len(local_runs)}개 runs\n")

for i, run in enumerate(local_runs, 1):
    run_name = run.info.run_name or run.data.tags.get("mlflow.runName", "")

    # run 생성
    new_run = post("/runs/create", {
        "experiment_id": remote_exp_id,
        "run_name":      run_name,
        "start_time":    run.info.start_time,
    })
    rid = new_run["run"]["info"]["run_id"]

    # params
    for k, v in run.data.params.items():
        post("/runs/log-parameter", {"run_id": rid, "key": k, "value": str(v)})

    # metrics (batch)
    ts = run.info.start_time or int(time.time() * 1000)
    metrics = [
        {"key": k, "value": v, "timestamp": ts, "step": 0}
        for k, v in run.data.metrics.items()
    ]
    if metrics:
        post("/runs/log-batch", {"run_id": rid, "metrics": metrics})

    # tags (run_name 등)
    for k, v in run.data.tags.items():
        post("/runs/set-tag", {"run_id": rid, "key": k, "value": v})

    # 완료
    post("/runs/update", {
        "run_id":   rid,
        "status":   "FINISHED",
        "end_time": run.info.end_time or int(time.time() * 1000),
    })

    val_f1 = run.data.metrics.get("val_f1", None)
    f1_str = f"val_f1={val_f1:.4f}" if val_f1 is not None else ""
    print(f"  [{i:2d}/{len(local_runs)}] {run_name:<32} {f1_str}")

print(f"\n완료! MLflow UI → https://k14a206.p.ssafy.io/mlflow/#/experiments/{remote_exp_id}")
