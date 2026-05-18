from __future__ import annotations

import argparse
import csv
from dataclasses import dataclass
import html
import json
import pickle
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.metrics import confusion_matrix

from ml.train.train_real_csi_baseline import (
    NON_FEATURE_COLUMNS,
    _filter_rows_for_task,
    _find_non_leaky_split,
    _read_window_csv,
    _rows_to_matrix,
)


TASK_LABELS = {
    "m1": {0: "empty", 1: "occupied"},
    "m3": {0: "door_side", 1: "wall_side"},
}

CORE_FEATURES = ["frame_count", "link_count", "rssi_mean", "zero_ratio_mean", "amp_mean", "amp_std_mean"]


@dataclass(frozen=True)
class PredictionArtifacts:
    task: str
    predictions_csv: Path
    confusion_png: Path
    timeline_png: Path
    probability_png: Path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build visual report for real CSI baseline")
    parser.add_argument("--windows-csv", required=True, type=Path)
    parser.add_argument("--raw-dir", required=True, type=Path)
    parser.add_argument("--baseline-dir", required=True, type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    args = parser.parse_args(argv)

    build_visual_report(
        windows_csv=args.windows_csv,
        raw_dir=args.raw_dir,
        baseline_dir=args.baseline_dir,
        output_dir=args.output_dir,
    )
    return 0


def build_visual_report(
    *,
    windows_csv: Path,
    raw_dir: Path,
    baseline_dir: Path,
    output_dir: Path,
) -> Path:
    output_dir.mkdir(parents=True, exist_ok=True)
    figures_dir = output_dir / "figures"
    figures_dir.mkdir(parents=True, exist_ok=True)

    df = pd.read_csv(windows_csv)
    sample = _first_frame_sample(raw_dir)
    frame_schema_path = output_dir / "frame_schema.json"
    frame_schema_path.write_text(json.dumps(sample, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    label_distribution_png = figures_dir / "label_distribution.png"
    feature_boxplot_png = figures_dir / "occupancy_core_features.png"
    top_diff_png = figures_dir / "occupancy_top_feature_differences.png"
    _plot_label_distribution(df, label_distribution_png)
    _plot_core_features(df, feature_boxplot_png)
    top_diffs = _plot_top_feature_differences(df, top_diff_png)

    prediction_artifacts: list[PredictionArtifacts] = []
    for task in ("m1", "m3"):
        task_dir = baseline_dir / task
        model_path = task_dir / f"{task}_baseline.pkl"
        report_path = task_dir / "report.json"
        if model_path.exists() and report_path.exists():
            prediction_artifacts.append(
                _build_prediction_artifacts(
                    task=task,
                    windows_csv=windows_csv,
                    model_path=model_path,
                    output_dir=output_dir,
                    figures_dir=figures_dir,
                )
            )

    index = output_dir / "index.html"
    index.write_text(
        _render_html(
            windows_csv=windows_csv,
            raw_dir=raw_dir,
            baseline_dir=baseline_dir,
            output_dir=output_dir,
            frame_sample=sample,
            label_distribution_png=label_distribution_png,
            feature_boxplot_png=feature_boxplot_png,
            top_diff_png=top_diff_png,
            top_diffs=top_diffs,
            prediction_artifacts=prediction_artifacts,
        ),
        encoding="utf-8",
    )
    return index


def _first_frame_sample(raw_dir: Path) -> dict[str, Any]:
    paths = sorted(raw_dir.glob("csi_stream_*.jsonl"))
    if not paths:
        return {"status": "missing", "raw_dir": str(raw_dir)}
    path = paths[0]
    with path.open("r", encoding="utf-8") as f:
        for line_no, line in enumerate(f, start=1):
            line = line.strip()
            if not line:
                continue
            row = json.loads(line)
            csi = row.get("csi", {})
            values = csi.get("values") if isinstance(csi, dict) else None
            return {
                "source_file": str(path),
                "line": line_no,
                "top_level_keys": sorted(row.keys()),
                "sample_values": {key: _summarize_value(value) for key, value in row.items() if key != "csi"},
                "csi": {
                    "format": csi.get("format") if isinstance(csi, dict) else None,
                    "subcarrier_rows": len(values) if isinstance(values, list) else None,
                    "row_width": len(values[0]) if isinstance(values, list) and values else None,
                    "first_values": values[:8] if isinstance(values, list) else None,
                },
            }
    return {"status": "empty", "source_file": str(path)}


def _summarize_value(value: Any) -> Any:
    if isinstance(value, list):
        return {"type": "list", "length": len(value), "first_values": value[:5]}
    if isinstance(value, dict):
        return {"type": "object", "keys": sorted(value.keys())}
    return value


def _plot_label_distribution(df: pd.DataFrame, output: Path) -> None:
    fig, axes = plt.subplots(1, 2, figsize=(11, 4))
    _bar_counts(
        df["occupancy_label"].map(TASK_LABELS["m1"]).fillna("unlabelled"),
        axes[0],
        "M1 windows by occupancy label",
    )
    m3 = df[(df["occupancy_label"] == 1) & (df["location_schema"] == "door_wall")].copy()
    _bar_counts(m3["location_label"].map(TASK_LABELS["m3"]).fillna("unlabelled"), axes[1], "M3 occupied windows by zone")
    fig.tight_layout()
    fig.savefig(output, dpi=150)
    plt.close(fig)


def _bar_counts(values: pd.Series, ax: plt.Axes, title: str) -> None:
    counts = values.value_counts().sort_index()
    ax.bar(counts.index.astype(str), counts.values, color=["#3b82f6", "#f97316", "#94a3b8"][: len(counts)])
    ax.set_title(title)
    ax.set_ylabel("window count")
    ax.tick_params(axis="x", rotation=20)
    for idx, value in enumerate(counts.values):
        ax.text(idx, value, str(int(value)), ha="center", va="bottom", fontsize=9)


def _plot_core_features(df: pd.DataFrame, output: Path) -> None:
    plot_df = df[df["occupancy_label"].isin([0, 1])].copy()
    labels = plot_df["occupancy_label"].map(TASK_LABELS["m1"])
    features = [feature for feature in CORE_FEATURES if feature in plot_df.columns]
    fig, axes = plt.subplots(2, 3, figsize=(13, 7))
    for ax, feature in zip(axes.ravel(), features, strict=False):
        data = [plot_df.loc[labels == label, feature].dropna().to_numpy() for label in ("empty", "occupied")]
        ax.boxplot(data, tick_labels=["empty", "occupied"], showfliers=False)
        ax.set_title(feature)
        ax.grid(axis="y", alpha=0.25)
    for ax in axes.ravel()[len(features) :]:
        ax.axis("off")
    fig.suptitle("Core window feature distribution: empty vs occupied", y=1.02)
    fig.tight_layout()
    fig.savefig(output, dpi=150, bbox_inches="tight")
    plt.close(fig)


def _plot_top_feature_differences(df: pd.DataFrame, output: Path) -> pd.DataFrame:
    diffs = _top_normalized_differences(df, label_col="occupancy_label", labels=(0, 1), top_n=20)
    if diffs.empty:
        output.write_text("no features", encoding="utf-8")
        return diffs
    fig, ax = plt.subplots(figsize=(11, 7))
    colors = np.where(diffs["normalized_diff"] >= 0, "#f97316", "#3b82f6")
    ax.barh(diffs["feature"], diffs["normalized_diff"], color=colors)
    ax.axvline(0, color="#334155", linewidth=0.8)
    ax.set_title("Top normalized feature differences: occupied minus empty")
    ax.set_xlabel("(occupied mean - empty mean) / pooled std")
    ax.invert_yaxis()
    fig.tight_layout()
    fig.savefig(output, dpi=150)
    plt.close(fig)
    return diffs


def _top_normalized_differences(
    df: pd.DataFrame,
    *,
    label_col: str,
    labels: tuple[int, int],
    top_n: int,
) -> pd.DataFrame:
    feature_cols = _numeric_feature_columns(df)
    left = df[df[label_col] == labels[0]]
    right = df[df[label_col] == labels[1]]
    rows: list[dict[str, Any]] = []
    for col in feature_cols:
        left_values = pd.to_numeric(left[col], errors="coerce").dropna()
        right_values = pd.to_numeric(right[col], errors="coerce").dropna()
        if left_values.empty or right_values.empty:
            continue
        pooled = float(pd.concat([left_values, right_values]).std())
        if not np.isfinite(pooled) or pooled <= 1e-12:
            continue
        left_mean = float(left_values.mean())
        right_mean = float(right_values.mean())
        rows.append(
            {
                "feature": col,
                "label_0_mean": left_mean,
                "label_1_mean": right_mean,
                "normalized_diff": (right_mean - left_mean) / pooled,
            }
        )
    result = pd.DataFrame(rows)
    if result.empty:
        return result
    return result.assign(abs_diff=result["normalized_diff"].abs()).sort_values("abs_diff", ascending=False).head(top_n)


def _numeric_feature_columns(df: pd.DataFrame) -> list[str]:
    excluded = set(NON_FEATURE_COLUMNS) | {"link_count"}
    return [col for col in df.columns if col not in excluded and pd.api.types.is_numeric_dtype(df[col])]


def _build_prediction_artifacts(
    *,
    task: str,
    windows_csv: Path,
    model_path: Path,
    output_dir: Path,
    figures_dir: Path,
) -> PredictionArtifacts:
    rows = _filter_rows_for_task(_read_window_csv(windows_csv), task)
    X, y, groups, feature_names = _rows_to_matrix(rows, task)
    with model_path.open("rb") as f:
        payload = pickle.load(f)
    saved_feature_names = payload["feature_names"]
    if feature_names != saved_feature_names:
        X = _matrix_for_features(rows, saved_feature_names)
    split = _find_non_leaky_split(y, groups, test_size=0.3)
    if split is None:
        raise ValueError(f"could not reproduce split for {task}")
    _, test_idx = split
    model = payload["model"]
    pred = model.predict(X[test_idx])
    probabilities = _positive_probabilities(model, X[test_idx])
    pred_rows = []
    for local_idx, row_idx in enumerate(test_idx):
        row = rows[int(row_idx)]
        pred_rows.append(
            {
                "session_id": row["session_id"],
                "window_index": row["window_index"],
                "window_start_ms": row["window_start_ms"],
                "window_end_ms": row["window_end_ms"],
                "true_label": int(y[row_idx]),
                "pred_label": int(pred[local_idx]),
                "positive_probability": probabilities[local_idx] if probabilities is not None else "",
            }
        )
    predictions_csv = output_dir / f"{task}_predictions.csv"
    _write_predictions(predictions_csv, pred_rows)

    labels = sorted(TASK_LABELS[task])
    cm = confusion_matrix(y[test_idx], pred, labels=labels)
    confusion_png = figures_dir / f"{task}_confusion_matrix.png"
    timeline_png = figures_dir / f"{task}_prediction_timeline.png"
    probability_png = figures_dir / f"{task}_probability_histogram.png"
    _plot_confusion_matrix(cm, labels=[TASK_LABELS[task][label] for label in labels], output=confusion_png, title=task.upper())
    _plot_prediction_timeline(pd.DataFrame(pred_rows), task=task, output=timeline_png)
    _plot_probability_histogram(pd.DataFrame(pred_rows), task=task, output=probability_png)

    return PredictionArtifacts(
        task=task,
        predictions_csv=predictions_csv,
        confusion_png=confusion_png,
        timeline_png=timeline_png,
        probability_png=probability_png,
    )


def _matrix_for_features(rows: list[dict[str, Any]], feature_names: list[str]) -> np.ndarray:
    return np.asarray([[float(row.get(name, 0.0) or 0.0) for name in feature_names] for row in rows], dtype=np.float64)


def _positive_probabilities(model: Any, X: np.ndarray) -> list[float] | None:
    if not hasattr(model, "predict_proba"):
        return None
    probs = model.predict_proba(X)
    if probs.ndim != 2 or probs.shape[1] < 2:
        return None
    return [float(value) for value in probs[:, 1]]


def _write_predictions(path: Path, rows: list[dict[str, Any]]) -> None:
    fieldnames = [
        "session_id",
        "window_index",
        "window_start_ms",
        "window_end_ms",
        "true_label",
        "pred_label",
        "positive_probability",
    ]
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def _plot_confusion_matrix(cm: np.ndarray, *, labels: list[str], output: Path, title: str) -> None:
    fig, ax = plt.subplots(figsize=(5, 4))
    im = ax.imshow(cm, cmap="Blues")
    ax.set_title(f"{title} confusion matrix")
    ax.set_xlabel("predicted")
    ax.set_ylabel("true")
    ax.set_xticks(range(len(labels)), labels=labels, rotation=20, ha="right")
    ax.set_yticks(range(len(labels)), labels=labels)
    for row in range(cm.shape[0]):
        for col in range(cm.shape[1]):
            ax.text(col, row, str(int(cm[row, col])), ha="center", va="center", color="#0f172a")
    fig.colorbar(im, ax=ax, fraction=0.046, pad=0.04)
    fig.tight_layout()
    fig.savefig(output, dpi=150)
    plt.close(fig)


def _plot_prediction_timeline(df: pd.DataFrame, *, task: str, output: Path) -> None:
    labels = TASK_LABELS[task]
    fig, ax = plt.subplots(figsize=(12, 5))
    if df.empty:
        ax.text(0.5, 0.5, "no predictions", ha="center", va="center")
    else:
        df = df.sort_values(["session_id", "window_index"]).reset_index(drop=True)
        x = np.arange(len(df))
        ax.scatter(x, df["true_label"], marker="o", s=28, label="true", color="#0f766e")
        ax.scatter(x, df["pred_label"] + 0.08, marker="x", s=32, label="pred", color="#dc2626")
        boundaries = df.groupby("session_id").head(1).index.tolist()
        for idx in boundaries:
            ax.axvline(idx, color="#cbd5e1", linewidth=0.8, alpha=0.8)
        ax.set_yticks(sorted(labels), [labels[label] for label in sorted(labels)])
        ax.set_xlabel("test windows ordered by session")
        ax.set_ylabel("class")
        ax.legend(loc="upper right")
    ax.set_title(f"{task.upper()} true vs predicted windows")
    ax.grid(axis="y", alpha=0.25)
    fig.tight_layout()
    fig.savefig(output, dpi=150)
    plt.close(fig)


def _plot_probability_histogram(df: pd.DataFrame, *, task: str, output: Path) -> None:
    fig, ax = plt.subplots(figsize=(8, 4))
    if df.empty or "positive_probability" not in df or df["positive_probability"].eq("").all():
        ax.text(0.5, 0.5, "no probability output", ha="center", va="center")
    else:
        for label, name in TASK_LABELS[task].items():
            values = pd.to_numeric(df.loc[df["true_label"] == label, "positive_probability"], errors="coerce").dropna()
            ax.hist(values, bins=15, alpha=0.6, label=f"true {name}")
        ax.axvline(0.5, color="#334155", linestyle="--", linewidth=1)
        ax.set_xlabel(f"P({TASK_LABELS[task][1]})")
        ax.set_ylabel("window count")
        ax.legend()
    ax.set_title(f"{task.upper()} prediction probability distribution")
    fig.tight_layout()
    fig.savefig(output, dpi=150)
    plt.close(fig)


def _render_html(
    *,
    windows_csv: Path,
    raw_dir: Path,
    baseline_dir: Path,
    output_dir: Path,
    frame_sample: dict[str, Any],
    label_distribution_png: Path,
    feature_boxplot_png: Path,
    top_diff_png: Path,
    top_diffs: pd.DataFrame,
    prediction_artifacts: list[PredictionArtifacts],
) -> str:
    def rel(path: Path) -> str:
        return html.escape(path.relative_to(output_dir).as_posix())

    frame_rows = _frame_rows_html(frame_sample)
    diff_rows = _top_diffs_html(top_diffs)
    prediction_sections = "\n".join(_prediction_section_html(artifact, output_dir) for artifact in prediction_artifacts)
    return f"""<!doctype html>
<html lang="ko">
<head>
  <meta charset="utf-8">
  <title>HERE:O Real CSI Baseline Visual Report</title>
  <style>
    body {{ font-family: Arial, sans-serif; color: #0f172a; margin: 32px; line-height: 1.45; }}
    h1, h2 {{ margin-top: 28px; }}
    code, pre {{ background: #f1f5f9; padding: 2px 4px; border-radius: 4px; }}
    table {{ border-collapse: collapse; width: 100%; margin: 12px 0 20px; }}
    th, td {{ border: 1px solid #cbd5e1; padding: 8px; vertical-align: top; }}
    th {{ background: #e2e8f0; text-align: left; }}
    img {{ max-width: 100%; border: 1px solid #cbd5e1; margin: 8px 0 24px; }}
    .meta {{ color: #475569; }}
  </style>
</head>
<body>
  <h1>HERE:O Real CSI Baseline Visual Report</h1>
  <p class="meta">Windows CSV: <code>{html.escape(str(windows_csv))}</code></p>
  <p class="meta">Raw dir: <code>{html.escape(str(raw_dir))}</code></p>
  <p class="meta">Baseline dir: <code>{html.escape(str(baseline_dir))}</code></p>

  <h2>1. Frame Data Format</h2>
  <p>Raw CSI frame is a JSONL record. The CSI payload uses <code>complex_iq</code>, where each subcarrier is stored as <code>[I, Q]</code>.</p>
  {frame_rows}
  <p>Full sample JSON summary: <a href="{rel(output_dir / 'frame_schema.json')}">frame_schema.json</a></p>

  <h2>2. Empty vs Occupied Data Difference</h2>
  <p>These plots compare labelled 10s windows. They are feature-level views, not final model proof.</p>
  <img src="{rel(label_distribution_png)}" alt="Label distribution">
  <img src="{rel(feature_boxplot_png)}" alt="Core feature boxplots">
  <img src="{rel(top_diff_png)}" alt="Top feature differences">
  <h3>Top normalized differences</h3>
  {diff_rows}

  <h2>3. Model Prediction Result Graphs</h2>
  <p>Predictions use the existing session-disjoint split from the baseline trainer. Each graph is based on held-out sessions only.</p>
  {prediction_sections}
</body>
</html>
"""


def _frame_rows_html(sample: dict[str, Any]) -> str:
    csi = sample.get("csi", {})
    rows = [
        ("source_file", sample.get("source_file")),
        ("top_level_keys", ", ".join(sample.get("top_level_keys", []))),
        ("csi.format", csi.get("format")),
        ("csi.subcarrier_rows", csi.get("subcarrier_rows")),
        ("csi.row_width", csi.get("row_width")),
        ("csi.first_values", json.dumps(csi.get("first_values"), ensure_ascii=False)),
    ]
    body = "\n".join(
        f"<tr><td><code>{html.escape(str(key))}</code></td><td>{html.escape(str(value))}</td></tr>" for key, value in rows
    )
    return f"<table><thead><tr><th>field</th><th>sample</th></tr></thead><tbody>{body}</tbody></table>"


def _top_diffs_html(diffs: pd.DataFrame) -> str:
    if diffs.empty:
        return "<p>No numeric feature difference could be computed.</p>"
    rows = []
    for _, row in diffs.head(20).iterrows():
        rows.append(
            "<tr>"
            f"<td><code>{html.escape(str(row['feature']))}</code></td>"
            f"<td>{row['label_0_mean']:.4f}</td>"
            f"<td>{row['label_1_mean']:.4f}</td>"
            f"<td>{row['normalized_diff']:.4f}</td>"
            "</tr>"
        )
    return (
        "<table><thead><tr><th>feature</th><th>empty mean</th><th>occupied mean</th>"
        "<th>normalized diff</th></tr></thead><tbody>"
        + "\n".join(rows)
        + "</tbody></table>"
    )


def _prediction_section_html(artifact: PredictionArtifacts, output_dir: Path) -> str:
    def rel(path: Path) -> str:
        return html.escape(path.relative_to(output_dir).as_posix())

    return f"""
  <h3>{artifact.task.upper()}</h3>
  <p>Prediction CSV: <a href="{rel(artifact.predictions_csv)}">{html.escape(artifact.predictions_csv.name)}</a></p>
  <img src="{rel(artifact.confusion_png)}" alt="{artifact.task} confusion matrix">
  <img src="{rel(artifact.timeline_png)}" alt="{artifact.task} prediction timeline">
  <img src="{rel(artifact.probability_png)}" alt="{artifact.task} probability histogram">
"""


if __name__ == "__main__":
    raise SystemExit(main())
