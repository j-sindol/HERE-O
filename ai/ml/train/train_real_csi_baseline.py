from __future__ import annotations

import argparse
import csv
import json
import pickle
from pathlib import Path
from typing import Any

import numpy as np
from sklearn.dummy import DummyClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import balanced_accuracy_score, classification_report, confusion_matrix, f1_score
from sklearn.model_selection import GroupShuffleSplit
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from ml.datasets.real_csi.loader import extract_label_sessions, load_jsonl
from ml.datasets.real_csi.windowing import build_window_feature_rows


NON_FEATURE_COLUMNS = {
    "session_id",
    "window_index",
    "window_start_ms",
    "window_end_ms",
    "scenario_id",
    "occupancy_label",
    "location_label",
    "location_schema",
    "breathing_label",
    "person_count",
}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Train first real CSI tabular baseline")
    parser.add_argument("--raw-dir", type=Path)
    parser.add_argument("--events", type=Path)
    parser.add_argument("--windows-csv", type=Path, help="Use precomputed window features instead of scanning raw JSONL")
    parser.add_argument("--task", choices=["m1", "m3"], default="m1")
    parser.add_argument("--output-dir", type=Path, default=Path("reports/real_csi_baseline"))
    parser.add_argument("--window-seconds", type=float, default=10.0)
    parser.add_argument("--stride-seconds", type=float, default=5.0)
    parser.add_argument("--warmup-seconds", type=float, default=5.0)
    parser.add_argument("--min-frames", type=int, default=20)
    args = parser.parse_args(argv)

    if args.windows_csv is not None:
        result = train_baseline_from_rows(
            rows=_read_window_csv(args.windows_csv),
            task=args.task,
            output_dir=args.output_dir,
            metadata={
                "windows_csv": str(args.windows_csv),
                "window_seconds": args.window_seconds,
                "stride_seconds": args.stride_seconds,
                "warmup_seconds": args.warmup_seconds,
                "min_frames": args.min_frames,
            },
        )
    else:
        if args.raw_dir is None or args.events is None:
            parser.error("--raw-dir and --events are required unless --windows-csv is provided")
        result = train_baseline(
            raw_dir=args.raw_dir,
            events_path=args.events,
            task=args.task,
            output_dir=args.output_dir,
            window_seconds=args.window_seconds,
            stride_seconds=args.stride_seconds,
            warmup_seconds=args.warmup_seconds,
            min_frames=args.min_frames,
        )
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


def train_baseline(
    *,
    raw_dir: Path,
    events_path: Path,
    task: str,
    output_dir: Path,
    window_seconds: float,
    stride_seconds: float,
    warmup_seconds: float,
    min_frames: int,
) -> dict[str, Any]:
    sessions = extract_label_sessions(load_jsonl(events_path))
    rows = build_window_feature_rows(
        raw_dir,
        sessions,
        window_seconds=window_seconds,
        stride_seconds=stride_seconds,
        warmup_seconds=warmup_seconds,
        min_frames=min_frames,
    )
    return train_baseline_from_rows(
        rows=rows,
        task=task,
        output_dir=output_dir,
        metadata={
            "raw_dir": str(raw_dir),
            "events": str(events_path),
            "window_seconds": window_seconds,
            "stride_seconds": stride_seconds,
            "warmup_seconds": warmup_seconds,
            "min_frames": min_frames,
        },
    )


def train_baseline_from_rows(
    *,
    rows: list[dict[str, Any]],
    task: str,
    output_dir: Path,
    metadata: dict[str, Any] | None = None,
) -> dict[str, Any]:
    rows = _filter_rows_for_task(rows, task)
    X, y, groups, feature_names = _rows_to_matrix(rows, task)

    output_dir.mkdir(parents=True, exist_ok=True)
    report: dict[str, Any] = {
        "task": task,
        "row_count": int(len(rows)),
        "session_count": int(len(set(groups.tolist()))) if groups.size else 0,
        "feature_count": int(len(feature_names)),
        "classes": sorted(int(v) for v in set(y.tolist())) if y.size else [],
    }
    if metadata:
        report.update(metadata)

    if _insufficient_for_train(y, groups):
        report["status"] = "insufficient_data"
        report["reason"] = "need at least 2 classes and at least 3 labelled sessions for a non-leaky group split"
        _write_report(output_dir, report)
        return report

    split = _find_non_leaky_split(y, groups, test_size=0.3)
    if split is None:
        report["status"] = "insufficient_data"
        report["reason"] = "could not create a session-disjoint train/test split with every class represented on both sides"
        _write_report(output_dir, report)
        return report
    train_idx, test_idx = split

    model = Pipeline(
        [
            ("scaler", StandardScaler()),
            ("clf", LogisticRegression(max_iter=1000, class_weight="balanced", random_state=42)),
        ]
    )
    dummy = DummyClassifier(strategy="most_frequent")

    model.fit(X[train_idx], y[train_idx])
    dummy.fit(X[train_idx], y[train_idx])

    pred = model.predict(X[test_idx])
    dummy_pred = dummy.predict(X[test_idx])
    report.update(
        {
            "status": "trained",
            "train_rows": int(len(train_idx)),
            "test_rows": int(len(test_idx)),
            "test_sessions": sorted(set(groups[test_idx].tolist())),
            "balanced_accuracy": float(balanced_accuracy_score(y[test_idx], pred)),
            "f1_macro": float(f1_score(y[test_idx], pred, average="macro", zero_division=0)),
            "dummy_balanced_accuracy": float(balanced_accuracy_score(y[test_idx], dummy_pred)),
            "dummy_f1_macro": float(f1_score(y[test_idx], dummy_pred, average="macro", zero_division=0)),
            "confusion_matrix": confusion_matrix(y[test_idx], pred).tolist(),
            "classification_report": classification_report(y[test_idx], pred, output_dict=True, zero_division=0),
        }
    )
    _write_report(output_dir, report)
    with (output_dir / f"{task}_baseline.pkl").open("wb") as f:
        pickle.dump({"model": model, "feature_names": feature_names, "report": report}, f)
    return report


def _filter_rows_for_task(rows: list[dict[str, Any]], task: str) -> list[dict[str, Any]]:
    if task == "m1":
        return [row for row in rows if _optional_int_like(row.get("occupancy_label")) is not None]
    if task == "m3":
        return [
            row
            for row in rows
            if _optional_int_like(row.get("occupancy_label")) == 1
            and row.get("location_schema") == "door_wall"
            and _optional_int_like(row.get("location_label")) is not None
        ]
    raise ValueError(task)


def _rows_to_matrix(rows: list[dict[str, Any]], task: str) -> tuple[np.ndarray, np.ndarray, np.ndarray, list[str]]:
    label_col = "occupancy_label" if task == "m1" else "location_label"
    feature_names = sorted(
        key
        for row in rows
        for key, value in row.items()
        if key not in NON_FEATURE_COLUMNS and isinstance(value, (int, float))
    )
    feature_names = sorted(set(feature_names))
    X = np.asarray([[float(row.get(name, 0.0) or 0.0) for name in feature_names] for row in rows], dtype=np.float64)
    y = np.asarray([int(_optional_int_like(row[label_col])) for row in rows], dtype=np.int64)
    groups = np.asarray([str(row["session_id"]) for row in rows], dtype=object)
    return X, y, groups, feature_names


def _read_window_csv(path: Path) -> list[dict[str, Any]]:
    with path.open("r", encoding="utf-8", newline="") as f:
        return [{key: _coerce_csv_value(value) for key, value in row.items()} for row in csv.DictReader(f)]


def _coerce_csv_value(value: str | None) -> Any:
    if value is None or value == "":
        return None
    try:
        as_int = int(value)
    except ValueError:
        pass
    else:
        return as_int
    try:
        return float(value)
    except ValueError:
        return value


def _optional_int_like(value: Any) -> int | None:
    if value is None or value == "":
        return None
    return int(value)


def _insufficient_for_train(y: np.ndarray, groups: np.ndarray) -> bool:
    return y.size == 0 or len(set(y.tolist())) < 2 or len(set(groups.tolist())) < 3


def _find_non_leaky_split(
    y: np.ndarray,
    groups: np.ndarray,
    *,
    test_size: float,
    attempts: int = 100,
) -> tuple[np.ndarray, np.ndarray] | None:
    classes = set(y.tolist())
    splitter = GroupShuffleSplit(n_splits=attempts, test_size=test_size, random_state=42)
    for train_idx, test_idx in splitter.split(np.zeros_like(y), y, groups=groups):
        train_classes = set(y[train_idx].tolist())
        test_classes = set(y[test_idx].tolist())
        if train_classes == classes and test_classes == classes:
            return train_idx, test_idx
    return None


def _write_report(output_dir: Path, report: dict[str, Any]) -> None:
    (output_dir / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    raise SystemExit(main())
