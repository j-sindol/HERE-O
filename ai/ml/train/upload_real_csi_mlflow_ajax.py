from __future__ import annotations

import argparse
import csv
import json
import os
import subprocess
import time
from pathlib import Path
from typing import Any

import requests


METRIC_KEYS = (
    "balanced_accuracy",
    "f1_macro",
    "false_vacant_rate",
    "false_occupied_rate",
)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Upload real CSI comparison reports through MLflow ajax-api")
    parser.add_argument("--base-url", required=True, help="Example: https://host/mlflow")
    parser.add_argument("--report-dir", required=True, type=Path)
    parser.add_argument("--windows-csv", required=True, type=Path)
    parser.add_argument("--experiment-name", default="hereo-real-csi-baseline")
    parser.add_argument("--jira-key", default="S14P31A206-580")
    args = parser.parse_args(argv)

    username = os.getenv("MLFLOW_TRACKING_USERNAME")
    password = os.getenv("MLFLOW_TRACKING_PASSWORD")
    if not username or not password:
        raise RuntimeError("MLFLOW_TRACKING_USERNAME and MLFLOW_TRACKING_PASSWORD are required")

    result = upload_reports(
        base_url=args.base_url,
        report_dir=args.report_dir,
        windows_csv=args.windows_csv,
        experiment_name=args.experiment_name,
        jira_key=args.jira_key,
        auth=(username, password),
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


def upload_reports(
    *,
    base_url: str,
    report_dir: Path,
    windows_csv: Path,
    experiment_name: str,
    jira_key: str,
    auth: tuple[str, str],
) -> dict[str, Any]:
    client = AjaxMlflowClient(base_url=base_url, auth=auth)
    experiment_id = client.get_or_create_experiment(experiment_name)
    commit = _git_commit()
    uploaded: list[dict[str, Any]] = []
    for report_path in _iter_model_reports(report_dir):
        report = json.loads(report_path.read_text(encoding="utf-8"))
        model_path = report_path.with_name("model.pkl")
        run_name = f"{report['task']}_{report['model_name']}"
        run_id = client.create_run(
            experiment_id=experiment_id,
            run_name=run_name,
            tags={
                "jira_key": jira_key,
                "task": str(report["task"]),
                "model_family": str(report["model_name"]),
                "training_regime": "session_disjoint_holdout",
                "data_regime": "real_csi_20260518",
                "upload_method": "mlflow_ajax_api",
                "git_commit": commit,
                "report_git_path": _git_relative(report_path),
                "model_git_path": _git_relative(model_path),
            },
        )
        client.log_params(
            run_id,
            {
                "windows_csv": str(windows_csv),
                "feature_count": report.get("feature_count"),
                "train_rows": report.get("train_rows"),
                "test_rows": report.get("test_rows"),
                "row_count": report.get("row_count"),
                "session_count": report.get("session_count"),
                "split": "GroupShuffleSplit_session_disjoint",
                "report_git_path": _git_relative(report_path),
                "model_git_path": _git_relative(model_path),
            },
        )
        client.log_metrics(run_id, {key: report[key] for key in METRIC_KEYS if key in report})
        client.finish_run(run_id)
        report["server_mlflow_run_id"] = run_id
        report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        uploaded.append(
            {
                "task": report["task"],
                "model_name": report["model_name"],
                "run_id": run_id,
                "balanced_accuracy": report.get("balanced_accuracy"),
                "f1_macro": report.get("f1_macro"),
            }
        )

    comparison_csv = report_dir / "comparison.csv"
    if comparison_csv.exists():
        _rewrite_comparison_csv(comparison_csv, uploaded)
    _write_server_summary(report_dir / "server_upload_summary.json", base_url, experiment_id, uploaded)
    _rewrite_summary(report_dir / "summary.md", base_url, experiment_name, uploaded)
    return {
        "base_url": base_url,
        "experiment_name": experiment_name,
        "experiment_id": experiment_id,
        "run_count": len(uploaded),
        "runs": uploaded,
    }


def _iter_model_reports(report_dir: Path) -> list[Path]:
    reports: list[Path] = []
    for task_dir_name in ("m1", "m3"):
        task_dir = report_dir / task_dir_name
        if task_dir.exists():
            reports.extend(sorted(task_dir.glob("*/report.json")))
    return reports


class AjaxMlflowClient:
    def __init__(self, *, base_url: str, auth: tuple[str, str]) -> None:
        self.base_url = base_url.rstrip("/")
        self.api_url = f"{self.base_url}/ajax-api/2.0/mlflow"
        self.session = requests.Session()
        self.session.auth = auth

    def get_or_create_experiment(self, name: str) -> str:
        found = self._get("/experiments/get-by-name", {"experiment_name": name})
        if "experiment" in found:
            return str(found["experiment"]["experiment_id"])
        error_code = str(found.get("error_code", ""))
        if error_code and error_code != "RESOURCE_DOES_NOT_EXIST":
            raise RuntimeError(f"failed to get experiment: {found}")
        created = self._post("/experiments/create", {"name": name})
        return str(created["experiment_id"])

    def create_run(self, *, experiment_id: str, run_name: str, tags: dict[str, str]) -> str:
        tag_list = [{"key": "mlflow.runName", "value": run_name}]
        tag_list.extend({"key": key, "value": value} for key, value in tags.items())
        payload = {
            "experiment_id": experiment_id,
            "start_time": _now_ms(),
            "tags": tag_list,
        }
        result = self._post("/runs/create", payload)
        return str(result["run"]["info"]["run_id"])

    def log_params(self, run_id: str, params: dict[str, Any]) -> None:
        for key, value in params.items():
            if value is None:
                continue
            self._post("/runs/log-parameter", {"run_id": run_id, "key": key, "value": str(value)})

    def log_metrics(self, run_id: str, metrics: dict[str, Any]) -> None:
        timestamp = _now_ms()
        for key, value in metrics.items():
            if value is None or value == "":
                continue
            self._post(
                "/runs/log-metric",
                {
                    "run_id": run_id,
                    "key": key,
                    "value": float(value),
                    "timestamp": timestamp,
                    "step": 0,
                },
            )

    def finish_run(self, run_id: str) -> None:
        self._post("/runs/update", {"run_id": run_id, "status": "FINISHED", "end_time": _now_ms()})

    def _get(self, endpoint: str, params: dict[str, Any]) -> dict[str, Any]:
        response = self.session.get(f"{self.api_url}{endpoint}", params=params, timeout=30)
        return _parse_response(response)

    def _post(self, endpoint: str, payload: dict[str, Any]) -> dict[str, Any]:
        response = self.session.post(f"{self.api_url}{endpoint}", json=payload, timeout=30)
        return _parse_response(response)


def _parse_response(response: requests.Response) -> dict[str, Any]:
    try:
        payload = response.json()
    except ValueError as exc:
        raise RuntimeError(f"non-json response {response.status_code}: {response.text[:200]}") from exc
    if response.status_code >= 400 and payload.get("error_code") != "RESOURCE_DOES_NOT_EXIST":
        raise RuntimeError(f"request failed {response.status_code}: {payload}")
    return payload


def _rewrite_comparison_csv(path: Path, uploaded: list[dict[str, Any]]) -> None:
    run_ids = {(row["task"], row["model_name"]): row["run_id"] for row in uploaded}
    with path.open("r", encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
        fieldnames = list(rows[0].keys()) if rows else []
    if "server_mlflow_run_id" not in fieldnames:
        fieldnames.append("server_mlflow_run_id")
    for row in rows:
        row["server_mlflow_run_id"] = run_ids.get((row["task"], row["model_name"]), "")
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def _write_server_summary(path: Path, base_url: str, experiment_id: str, uploaded: list[dict[str, Any]]) -> None:
    payload = {
        "base_url": base_url,
        "experiment_id": experiment_id,
        "run_count": len(uploaded),
        "runs": uploaded,
    }
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _rewrite_summary(path: Path, base_url: str, experiment_name: str, uploaded: list[dict[str, Any]]) -> None:
    lines = [
        "# Real CSI MLflow Model Comparison",
        "",
        f"- Server MLflow tracking UI: `{base_url}`",
        f"- MLflow experiment: `{experiment_name}`",
        f"- Runs uploaded to server: {len(uploaded)}",
        "",
        "| task | model | server_run_id | balanced_accuracy | f1_macro |",
        "|---|---|---|---:|---:|",
    ]
    for row in uploaded:
        lines.append(
            "| {task} | {model_name} | {run_id} | {balanced_accuracy:.4f} | {f1_macro:.4f} |".format(
                task=row["task"],
                model_name=row["model_name"],
                run_id=row["run_id"],
                balanced_accuracy=float(row["balanced_accuracy"]),
                f1_macro=float(row["f1_macro"]),
            )
        )
    lines.append("")
    lines.append("M1 `false_vacant_rate` is the conservative safety metric: true occupied but predicted empty.")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _git_commit() -> str:
    try:
        return subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    except Exception:
        return "unknown"


def _git_relative(path: Path) -> str:
    try:
        return str(path.resolve().relative_to(Path.cwd().parent.resolve())).replace("\\", "/")
    except ValueError:
        return str(path)


def _now_ms() -> int:
    return int(time.time() * 1000)


if __name__ == "__main__":
    raise SystemExit(main())
