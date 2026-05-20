"""M2 호흡 감지 — 실환경 CSI 스트림 기반 모델 비교 실험.

학습: 세션 frames_all.jsonl (label=0/1 라벨 포함)
검증-추가: csi_stream_0001~0006 (공실 baseline) → False Positive Rate 측정

MLflow 4개 모델 비교 후 최적 모델 추천.

실행:
    cd ai
    uv run python -m ml.train.train_m2_csi_stream

MLflow UI:
    mlflow ui --host 0.0.0.0 --port 5000
"""

from __future__ import annotations

import argparse
import sys
import time
from collections import Counter
from pathlib import Path

import numpy as np
import yaml
import mlflow
from sklearn.metrics import accuracy_score, f1_score, precision_score, recall_score
from sklearn.model_selection import train_test_split

sys.path.insert(0, str(Path(__file__).parents[2]))

from ml.datasets.csi_stream_loader import load_csi_stream_rows
from ml.datasets.intel_dat_loader import load_labeled_real_data
from ml.datasets.schema_input import CSIFrame
from ml.models.m2_breathing.fft_rule import FFTRuleDetector
from ml.models.m2_breathing.sklearn_models import SVMDetector, RandomForestDetector
from ml.models.m2_breathing.lstm_model import LSTMDetector

CFG_PATH = Path(__file__).parents[1] / "configs" / "m2_breathing.yaml"
DATA_DIR  = Path(__file__).parents[2] / "data" / "raw" / "real"

WINDOW = 300
STRIDE = 150

# 기본 학습 세션 데이터 (label=0/1 포함)
DEFAULT_SESSIONS = [
    DATA_DIR / "20260506_103106" / "frames_all.jsonl",
    DATA_DIR / "20260504_142737" / "frames_all.jsonl",
    DATA_DIR / "20260506_093759" / "frames_all.jsonl",
]

# 공실 baseline csi_stream (FPR 검증용)
DEFAULT_BASELINE = [
    DATA_DIR / "csi_stream_0001.jsonl",
    DATA_DIR / "csi_stream_0002.jsonl",
    DATA_DIR / "csi_stream_0003.jsonl",
    DATA_DIR / "csi_stream_0004.jsonl",
    DATA_DIR / "csi_stream_0006.jsonl",
]


# ─────────────────── 설정 ───────────────────────────────────────────────

def load_config() -> dict:
    with open(CFG_PATH, encoding="utf-8") as f:
        return yaml.safe_load(f)


# ─────────────────── 평가 ────────────────────────────────────────────────

def evaluate(model, sessions: list, labels: list[int]) -> dict:
    preds, latencies = [], []
    for frames in sessions:
        result = model.predict(frames)
        preds.append(int(result.breathing_detected))
        latencies.append(result.inference_latency_ms)

    preds = np.array(preds)
    true  = np.array(labels)
    return {
        "accuracy":        float(accuracy_score(true, preds)),
        "f1":              float(f1_score(true, preds, zero_division=0)),
        "precision":       float(precision_score(true, preds, zero_division=0)),
        "recall":          float(recall_score(true, preds, zero_division=0)),
        "latency_mean_ms": float(np.mean(latencies)),
        "latency_p95_ms":  float(np.percentile(latencies, 95)),
    }


def fpr_on_baseline(model, baseline_sessions: list) -> float:
    """공실 baseline에 대한 False Positive Rate (오검출률)."""
    if not baseline_sessions:
        return float("nan")
    fps = sum(
        1 for frames in baseline_sessions
        if model.predict(frames).breathing_detected
    )
    return fps / len(baseline_sessions)


# ─────────────────── 세션 변환 ───────────────────────────────────────────

def rows_to_sessions(
    rows: list[dict],
    window: int = WINDOW,
    stride: int = STRIDE,
) -> tuple[list, list]:
    """row 리스트 → 슬라이딩 윈도우 세션 (라벨 혼재 구간 제외)."""
    rows_s = sorted(rows, key=lambda r: r["timestamp_ms"])
    sessions, labels = [], []

    for i in range(0, len(rows_s) - window + 1, stride):
        chunk = rows_s[i: i + window]
        label_set = {r["label"] for r in chunk}
        if len(label_set) > 1:
            continue
        frames = []
        for r in chunk:
            try:
                frames.append(CSIFrame(
                    building_id=r.get("building_id", "B001"),
                    household_id=r.get("household_id", "H001"),
                    node_id=int(r.get("node_id", 1)),
                    link_id=r.get("link_id", "link"),
                    timestamp_ms=int(r["timestamp_ms"]),
                    sequence_number=int(r.get("sequence_number", 0)),
                    subcarrier_count=64,
                    amplitude=r["amplitude"],
                    phase=r["phase"],
                    channel=int(r.get("channel", 1)),
                    rssi_dbm=int(r.get("rssi_dbm", -50)),
                ))
            except Exception:
                break
        else:
            sessions.append(frames)
            labels.append(chunk[0]["label"])
    return sessions, labels


# ─────────────────── 단일 실험 ───────────────────────────────────────────

def run_experiment(
    model_name: str,
    model,
    train_s, train_l,
    val_s, val_l,
    baseline_sessions: list,
    extra_params: dict,
) -> dict:
    with mlflow.start_run(run_name=f"{model_name}_real"):
        mlflow.log_params({
            "model": model_name,
            "data_source": "real_frames_all",
            "n_train": len(train_s),
            "n_val": len(val_s),
            "n_baseline_csi": len(baseline_sessions),
            "window_frames": WINDOW,
            "stride_frames": STRIDE,
            **extra_params,
        })

        t0 = time.perf_counter()
        if model_name == "LSTM":
            model.fit(train_s, train_l, val_sessions=val_s, val_labels=val_l)
        else:
            model.fit(train_s, train_l)
        train_sec = time.perf_counter() - t0

        train_m = evaluate(model, train_s, train_l)
        val_m   = evaluate(model, val_s,   val_l)
        fpr     = fpr_on_baseline(model, baseline_sessions)

        for k, v in train_m.items():
            mlflow.log_metric(f"train_{k}", v)
        for k, v in val_m.items():
            mlflow.log_metric(f"val_{k}", v)
        mlflow.log_metric("train_time_sec", round(train_sec, 2))
        if not np.isnan(fpr):
            mlflow.log_metric("baseline_fpr", round(fpr, 4))

        save_path = Path(
            f"ml/models/m2_breathing/artifacts/{model_name.lower()}.pkl"
        )
        model.save(save_path)
        mlflow.log_artifact(str(save_path))

        run_id = mlflow.active_run().info.run_id
        fpr_str = f"  FPR={fpr:.3f}" if not np.isnan(fpr) else ""
        print(
            f"  [{model_name:<14}] "
            f"val_acc={val_m['accuracy']:.4f}  "
            f"f1={val_m['f1']:.4f}  "
            f"prec={val_m['precision']:.4f}  "
            f"rec={val_m['recall']:.4f}  "
            f"lat={val_m['latency_mean_ms']:.1f}ms  "
            f"time={train_sec:.1f}s"
            f"{fpr_str}  "
            f"run={run_id[:8]}"
        )
        return {"model": model_name, **val_m, "fpr": fpr, "train_time_sec": train_sec}


# ─────────────────── 메인 ────────────────────────────────────────────────

def main() -> None:
    ap = argparse.ArgumentParser(description="M2 호흡 감지 — 실환경 데이터 모델 비교")
    ap.add_argument("--session-data", nargs="+", metavar="JSONL",
                    help="라벨 포함 세션 JSONL (기본: 내장 경로)")
    ap.add_argument("--baseline-data", nargs="+", metavar="JSONL",
                    help="공실 baseline csi_stream JSONL (FPR 검증용)")
    ap.add_argument("--val-ratio", type=float, default=0.2)
    ap.add_argument("--seed",      type=int,   default=42)
    args = ap.parse_args()

    cfg      = load_config()
    cfg_lstm = cfg["lstm"]
    cfg_data = cfg["data"]

    session_paths  = [Path(p) for p in args.session_data]  if args.session_data  else DEFAULT_SESSIONS
    baseline_paths = [Path(p) for p in args.baseline_data] if args.baseline_data else DEFAULT_BASELINE

    # ── 1. 학습 데이터 로드 ─────────────────────────────────────────────
    print("=" * 60)
    print("[1/4] 학습 데이터 로드")
    print("=" * 60)

    all_sessions: list = []
    all_labels:   list[int] = []

    for sp in session_paths:
        if not sp.exists():
            print(f"  [건너뜀] {sp.name}")
            continue
        print(f"  로드: {sp.parent.name}/{sp.name}")
        sess, lbl = load_labeled_real_data(
            str(sp), window_frames=WINDOW, step_frames=STRIDE
        )
        cnt = Counter(lbl)
        print(f"    → {len(sess)}세션 (L0={cnt[0]} L1={cnt[1]})")
        all_sessions.extend(sess)
        all_labels.extend(lbl)

    if not all_sessions:
        print("[오류] 세션 없음")
        sys.exit(1)

    cnt = Counter(all_labels)
    print(f"\n  합계: {len(all_sessions)}세션 (L0={cnt[0]} L1={cnt[1]})")

    if cnt[0] == 0 or cnt[1] == 0:
        print(f"[오류] 단일 클래스만 존재: {cnt}")
        sys.exit(1)

    train_idx, val_idx = train_test_split(
        range(len(all_sessions)),
        test_size=args.val_ratio,
        stratify=all_labels,
        random_state=args.seed,
    )
    train_s = [all_sessions[i] for i in train_idx]
    train_l = [all_labels[i]   for i in train_idx]
    val_s   = [all_sessions[i] for i in val_idx]
    val_l   = [all_labels[i]   for i in val_idx]

    print(f"  train={len(train_s)} (L0={train_l.count(0)} L1={train_l.count(1)})")
    print(f"  val  ={len(val_s)}   (L0={val_l.count(0)}   L1={val_l.count(1)})")

    # ── 2. csi_stream baseline 로드 (FPR 검증용) ────────────────────────
    print("\n[2/4] csi_stream 공실 baseline 로드 (FPR 검증용)")
    baseline_rows = load_csi_stream_rows(
        [p for p in baseline_paths if p.exists()],
        label=0,
        max_frames=None,
    )
    baseline_sessions, _ = rows_to_sessions(baseline_rows, WINDOW, STRIDE)
    print(f"  baseline 세션: {len(baseline_sessions)}개 (공실 전용)")

    # ── 3. MLflow 모델 비교 ──────────────────────────────────────────────
    mlflow.set_tracking_uri(cfg["mlflow"]["tracking_uri"])
    mlflow.set_experiment(cfg["mlflow"]["experiment_name"])

    fs = WINDOW / cfg_data["window_sec"]  # 10 Hz

    models = [
        ("FFT_Rule", FFTRuleDetector(fs=fs, top_k=5), {
            "fs": fs, "top_k": 5,
        }),
        ("SVM", SVMDetector(C=1.0, gamma="scale"), {
            "C": 1.0, "gamma": "scale",
        }),
        ("RandomForest", RandomForestDetector(n_estimators=200), {
            "n_estimators": 200,
        }),
        ("LSTM", LSTMDetector(
            input_size=cfg_lstm["input_size"],
            hidden_size=cfg_lstm["hidden_size"],
            num_layers=cfg_lstm["num_layers"],
            dropout=cfg_lstm["dropout"],
            lr=cfg_lstm["lr"],
            epochs=cfg_lstm["epochs"],
            batch_size=cfg_lstm["batch_size"],
            torch_seed=cfg_lstm.get("torch_seed", 42),
            scheduler_patience=cfg_lstm.get("scheduler", {}).get("patience", 5),
            scheduler_factor=cfg_lstm.get("scheduler", {}).get("factor", 0.5),
            early_stopping_patience=cfg_lstm.get("early_stopping", {}).get("patience", 10),
        ), {
            "hidden_size":  cfg_lstm["hidden_size"],
            "num_layers":   cfg_lstm["num_layers"],
            "dropout":      cfg_lstm["dropout"],
            "lr":           cfg_lstm["lr"],
            "epochs":       cfg_lstm["epochs"],
        }),
    ]

    print("\n" + "=" * 60)
    print("[3/4] 모델 비교 실험 (MLflow)")
    print("=" * 60)
    results = []
    for model_name, model, params in models:
        print(f"\n--- {model_name} ---")
        result = run_experiment(
            model_name, model,
            train_s, train_l,
            val_s, val_l,
            baseline_sessions,
            params,
        )
        results.append(result)

    # ── 4. 최종 비교표 ───────────────────────────────────────────────────
    print("\n" + "=" * 60)
    print("[4/4] 모델 비교 결과 (val 기준)")
    print("=" * 60)
    print(f"{'모델':<16} {'acc':>6} {'f1':>6} {'prec':>6}"
          f" {'rec':>6} {'FPR':>6} {'lat(ms)':>8} {'t(s)':>6}")
    print("-" * 66)
    for r in results:
        fpr_s = f"{r['fpr']:.3f}" if not np.isnan(r["fpr"]) else "  N/A"
        print(
            f"{r['model']:<16} "
            f"{r['accuracy']:>6.4f} "
            f"{r['f1']:>6.4f} "
            f"{r['precision']:>6.4f} "
            f"{r['recall']:>6.4f} "
            f"{fpr_s:>6} "
            f"{r['latency_mean_ms']:>8.1f} "
            f"{r['train_time_sec']:>6.1f}"
        )
    print("=" * 60)

    best = max(results, key=lambda x: x["f1"])
    print(f"\n[Best] 추천 모델: {best['model']}")
    print(f"  F1        = {best['f1']:.4f}")
    print(f"  Accuracy  = {best['accuracy']:.4f}")
    print(f"  Precision = {best['precision']:.4f}")
    print(f"  Recall    = {best['recall']:.4f}")
    fpr_s = f"{best['fpr']:.3f}" if not np.isnan(best["fpr"]) else "N/A"
    print(f"  FPR (공실)= {fpr_s}")
    print(f"  Latency   = {best['latency_mean_ms']:.1f} ms")
    print(f"\nMLflow UI: mlflow ui --host 0.0.0.0 --port 5000")


if __name__ == "__main__":
    main()
