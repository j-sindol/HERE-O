from __future__ import annotations

import argparse
import csv
import json
import pickle
from pathlib import Path
from typing import Any

import lightgbm as lgb
import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import mlflow
import numpy as np
from sklearn.base import BaseEstimator, ClassifierMixin
from sklearn.dummy import DummyClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import balanced_accuracy_score, classification_report, confusion_matrix, f1_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from ml.train.train_real_csi_baseline import (
    _filter_rows_for_task,
    _find_non_leaky_split,
    _read_window_csv,
    _rows_to_matrix,
)


TASK_LABEL_NAMES = {
    "m1": {0: "empty", 1: "occupied"},
    "m3": {0: "door_side", 1: "wall_side"},
}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Compare real CSI baseline candidates with MLflow logging")
    parser.add_argument("--windows-csv", required=True, type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--tracking-uri", type=str)
    parser.add_argument("--experiment-name", default="hereo-real-csi-baseline")
    parser.add_argument("--tasks", nargs="+", choices=["m1", "m3"], default=["m1", "m3"])
    parser.add_argument("--jira-key", default="S14P31A206-580")
    args = parser.parse_args(argv)

    result = run_comparison(
        windows_csv=args.windows_csv,
        output_dir=args.output_dir,
        tracking_uri=args.tracking_uri,
        experiment_name=args.experiment_name,
        tasks=args.tasks,
        jira_key=args.jira_key,
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


def run_comparison(
    *,
    windows_csv: Path,
    output_dir: Path,
    tracking_uri: str | None,
    experiment_name: str,
    tasks: list[str],
    jira_key: str,
) -> dict[str, Any]:
    output_dir.mkdir(parents=True, exist_ok=True)
    tracking_uri = tracking_uri or (output_dir / "mlruns").resolve().as_uri()
    mlflow.set_tracking_uri(tracking_uri)
    mlflow.set_experiment(experiment_name)

    rows = _read_window_csv(windows_csv)
    all_results: list[dict[str, Any]] = []
    for task in tasks:
        all_results.extend(
            _compare_task(
                rows=rows,
                task=task,
                output_dir=output_dir / task,
                windows_csv=windows_csv,
                experiment_name=experiment_name,
                jira_key=jira_key,
            )
        )

    comparison_csv = output_dir / "comparison.csv"
    _write_comparison_csv(comparison_csv, all_results)
    comparison_png = output_dir / "model_comparison.png"
    _plot_model_comparison(all_results, comparison_png)
    summary_md = output_dir / "summary.md"
    _write_summary(summary_md, all_results, tracking_uri=tracking_uri, experiment_name=experiment_name)
    return {
        "tracking_uri": tracking_uri,
        "experiment_name": experiment_name,
        "comparison_csv": str(comparison_csv),
        "comparison_png": str(comparison_png),
        "summary_md": str(summary_md),
        "run_count": len(all_results),
    }


def _compare_task(
    *,
    rows: list[dict[str, Any]],
    task: str,
    output_dir: Path,
    windows_csv: Path,
    experiment_name: str,
    jira_key: str,
) -> list[dict[str, Any]]:
    output_dir.mkdir(parents=True, exist_ok=True)
    task_rows = _filter_rows_for_task(rows, task)
    X, y, groups, feature_names = _rows_to_matrix(task_rows, task)
    split = _find_non_leaky_split(y, groups, test_size=0.3)
    if split is None:
        return [
            {
                "task": task,
                "model_name": "none",
                "status": "insufficient_data",
                "reason": "could not create session-disjoint split with all classes on both sides",
                "row_count": len(task_rows),
                "session_count": len(set(groups.tolist())),
            }
        ]
    train_idx, test_idx = split
    candidates = _candidate_models()
    results: list[dict[str, Any]] = []
    for model_name, model in candidates.items():
        model_dir = output_dir / model_name
        model_dir.mkdir(parents=True, exist_ok=True)
        result = _fit_eval_log(
            model_name=model_name,
            model=model,
            task=task,
            X=X,
            y=y,
            groups=groups,
            train_idx=train_idx,
            test_idx=test_idx,
            feature_names=feature_names,
            output_dir=model_dir,
            windows_csv=windows_csv,
            experiment_name=experiment_name,
            jira_key=jira_key,
        )
        results.append(result)
    return results


def _candidate_models() -> dict[str, Any]:
    return {
        "dummy_most_frequent": DummyClassifier(strategy="most_frequent"),
        "rule_threshold": SingleFeatureThresholdClassifier(),
        "logreg_balanced": Pipeline(
            [
                ("scaler", StandardScaler()),
                ("clf", LogisticRegression(max_iter=1000, class_weight="balanced", random_state=42)),
            ]
        ),
        "lightgbm_balanced": lgb.LGBMClassifier(
            objective="binary",
            n_estimators=80,
            learning_rate=0.05,
            num_leaves=15,
            class_weight="balanced",
            random_state=42,
            verbose=-1,
        ),
    }


def _fit_eval_log(
    *,
    model_name: str,
    model: Any,
    task: str,
    X: np.ndarray,
    y: np.ndarray,
    groups: np.ndarray,
    train_idx: np.ndarray,
    test_idx: np.ndarray,
    feature_names: list[str],
    output_dir: Path,
    windows_csv: Path,
    experiment_name: str,
    jira_key: str,
) -> dict[str, Any]:
    model.fit(X[train_idx], y[train_idx])
    pred = model.predict(X[test_idx])
    cm = confusion_matrix(y[test_idx], pred, labels=sorted(TASK_LABEL_NAMES[task]))
    metrics = {
        "balanced_accuracy": float(balanced_accuracy_score(y[test_idx], pred)),
        "f1_macro": float(f1_score(y[test_idx], pred, average="macro", zero_division=0)),
    }
    if task == "m1":
        metrics.update(_m1_conservative_metrics(cm))

    report = {
        "task": task,
        "model_name": model_name,
        "status": "trained",
        "row_count": int(len(y)),
        "train_rows": int(len(train_idx)),
        "test_rows": int(len(test_idx)),
        "session_count": int(len(set(groups.tolist()))),
        "test_sessions": sorted(set(groups[test_idx].tolist())),
        "feature_count": int(len(feature_names)),
        "classes": sorted(int(value) for value in set(y.tolist())),
        "confusion_matrix": cm.tolist(),
        "classification_report": classification_report(y[test_idx], pred, output_dict=True, zero_division=0),
        **metrics,
    }
    report_path = output_dir / "report.json"
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    model_path = output_dir / "model.pkl"
    with model_path.open("wb") as f:
        pickle.dump({"model": model, "feature_names": feature_names, "report": report}, f)

    with mlflow.start_run(run_name=f"{task}_{model_name}") as run:
        mlflow.set_tags(
            {
                "jira_key": jira_key,
                "task": task,
                "model_family": model_name,
                "training_regime": "session_disjoint_holdout",
                "data_regime": "real_csi_20260518",
                "experiment_name": experiment_name,
            }
        )
        mlflow.log_params(
            {
                "windows_csv": str(windows_csv),
                "feature_count": len(feature_names),
                "train_rows": len(train_idx),
                "test_rows": len(test_idx),
                "session_count": len(set(groups.tolist())),
                "split": "GroupShuffleSplit_session_disjoint",
            }
        )
        mlflow.log_metrics(metrics)
        mlflow.log_artifact(str(report_path))
        mlflow.log_artifact(str(model_path))
        report["mlflow_run_id"] = run.info.run_id
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return report


def _m1_conservative_metrics(cm: np.ndarray) -> dict[str, float]:
    # Labels are [0 empty, 1 occupied]. False vacant is the expensive error:
    # true occupied but predicted empty.
    true_occupied = float(cm[1].sum()) if cm.shape == (2, 2) else 0.0
    true_empty = float(cm[0].sum()) if cm.shape == (2, 2) else 0.0
    false_vacant = float(cm[1, 0]) if cm.shape == (2, 2) else 0.0
    false_occupied = float(cm[0, 1]) if cm.shape == (2, 2) else 0.0
    return {
        "false_vacant_rate": false_vacant / true_occupied if true_occupied else 0.0,
        "false_occupied_rate": false_occupied / true_empty if true_empty else 0.0,
    }


class SingleFeatureThresholdClassifier(BaseEstimator, ClassifierMixin):
    """Interpretable rule-only binary classifier selected on train split only."""

    def __init__(self, max_thresholds: int = 25) -> None:
        self.max_thresholds = max_thresholds

    def fit(self, X: np.ndarray, y: np.ndarray) -> SingleFeatureThresholdClassifier:
        classes = sorted(set(y.tolist()))
        if classes != [0, 1]:
            raise ValueError("SingleFeatureThresholdClassifier supports binary labels [0, 1]")
        best: tuple[float, int, float, int] | None = None
        for feature_idx in range(X.shape[1]):
            values = X[:, feature_idx]
            thresholds = np.unique(np.quantile(values, np.linspace(0.05, 0.95, self.max_thresholds)))
            for threshold in thresholds:
                for direction in (1, -1):
                    pred = (values >= threshold).astype(int) if direction == 1 else (values < threshold).astype(int)
                    score = balanced_accuracy_score(y, pred)
                    candidate = (float(score), feature_idx, float(threshold), direction)
                    if best is None or candidate > best:
                        best = candidate
        if best is None:
            raise ValueError("no threshold candidate found")
        self.classes_ = np.asarray([0, 1])
        self.score_ = best[0]
        self.feature_idx_ = best[1]
        self.threshold_ = best[2]
        self.direction_ = best[3]
        return self

    def predict(self, X: np.ndarray) -> np.ndarray:
        self._check_fitted()
        values = X[:, self.feature_idx_]
        if self.direction_ == 1:
            return (values >= self.threshold_).astype(int)
        return (values < self.threshold_).astype(int)

    def predict_proba(self, X: np.ndarray) -> np.ndarray:
        pred = self.predict(X)
        probs = np.full((len(pred), 2), 0.25, dtype=np.float64)
        probs[np.arange(len(pred)), pred] = 0.75
        return probs

    def _check_fitted(self) -> None:
        if not hasattr(self, "feature_idx_"):
            raise ValueError("classifier is not fitted")


def _write_comparison_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    fieldnames = [
        "task",
        "model_name",
        "status",
        "balanced_accuracy",
        "f1_macro",
        "false_vacant_rate",
        "false_occupied_rate",
        "row_count",
        "train_rows",
        "test_rows",
        "session_count",
        "mlflow_run_id",
    ]
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def _plot_model_comparison(rows: list[dict[str, Any]], output: Path) -> None:
    trained = [row for row in rows if row.get("status") == "trained"]
    fig, axes = plt.subplots(1, 2, figsize=(13, 5), sharey=True)
    for ax, metric in zip(axes, ("balanced_accuracy", "f1_macro"), strict=True):
        labels = [f"{row['task']}:{row['model_name']}" for row in trained]
        values = [float(row.get(metric, 0.0)) for row in trained]
        ax.barh(labels, values, color="#2563eb")
        ax.set_xlim(0, 1)
        ax.set_title(metric)
        ax.grid(axis="x", alpha=0.25)
        for idx, value in enumerate(values):
            ax.text(value + 0.01, idx, f"{value:.3f}", va="center", fontsize=9)
    fig.tight_layout()
    fig.savefig(output, dpi=150)
    plt.close(fig)


def _write_summary(path: Path, rows: list[dict[str, Any]], *, tracking_uri: str, experiment_name: str) -> None:
    lines = [
        "# Real CSI MLflow Model Comparison",
        "",
        f"- MLflow tracking URI: `{tracking_uri}`",
        f"- MLflow experiment: `{experiment_name}`",
        f"- Runs: {len(rows)}",
        "",
        "| task | model | balanced_accuracy | f1_macro | false_vacant_rate | false_occupied_rate |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for row in rows:
        if row.get("status") != "trained":
            lines.append(f"| {row.get('task')} | {row.get('model_name')} | {row.get('status')} | | | |")
            continue
        lines.append(
            "| {task} | {model_name} | {balanced_accuracy:.4f} | {f1_macro:.4f} | {false_vacant_rate} | {false_occupied_rate} |".format(
                task=row["task"],
                model_name=row["model_name"],
                balanced_accuracy=float(row["balanced_accuracy"]),
                f1_macro=float(row["f1_macro"]),
                false_vacant_rate=_fmt_optional(row.get("false_vacant_rate")),
                false_occupied_rate=_fmt_optional(row.get("false_occupied_rate")),
            )
        )
    lines.append("")
    lines.append("M1 `false_vacant_rate` is the conservative safety metric: true occupied but predicted empty.")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _fmt_optional(value: Any) -> str:
    if value is None or value == "":
        return ""
    return f"{float(value):.4f}"


if __name__ == "__main__":
    raise SystemExit(main())
