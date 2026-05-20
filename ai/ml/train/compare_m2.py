"""M2 호흡 감지 모델 비교 실험.

FFT Rule / SVM / Random Forest / LSTM 4개 모델을
목업 데이터로 학습 후 MLflow에 결과 기록.

실행:
    cd ai
    python -m ml.train.compare_m2

MLflow UI:
    mlflow ui --host 0.0.0.0 --port 5000
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

import numpy as np
import mlflow
import yaml
from sklearn.metrics import (
    accuracy_score, f1_score, precision_score,
    recall_score, classification_report,
)
from sklearn.model_selection import train_test_split

sys.path.insert(0, str(Path(__file__).parents[2]))

from ml.datasets.mock_breathing import generate_dataset
from ml.datasets.intel_dat_loader import load_real_data, load_labeled_real_data
from ml.datasets.hereo_loader import load_labeled_hereo_data, load_labeled_from_tmp
from ml.models.m2_breathing.fft_rule import FFTRuleDetector
from ml.models.m2_breathing.sklearn_models import SVMDetector, RandomForestDetector
from ml.models.m2_breathing.lstm_model import LSTMDetector


# ---------- 설정 ----------

CFG_PATH = Path(__file__).parents[1] / "configs" / "m2_breathing.yaml"


def load_config() -> dict:
    with open(CFG_PATH, encoding="utf-8") as f:
        return yaml.safe_load(f)


# ---------- 평가 ----------

def evaluate(model, sessions: list, labels: list[int]) -> dict:
    """모델 성능 평가. BreathingResult → label 추출."""
    preds, latencies = [], []

    for frames in sessions:
        result = model.predict(frames)
        preds.append(int(result.breathing_detected))
        latencies.append(result.inference_latency_ms)

    preds = np.array(preds)
    true = np.array(labels)

    return {
        "accuracy":  float(accuracy_score(true, preds)),
        "f1":        float(f1_score(true, preds, zero_division=0)),
        "precision": float(precision_score(true, preds, zero_division=0)),
        "recall":    float(recall_score(true, preds, zero_division=0)),
        "latency_mean_ms": float(np.mean(latencies)),
        "latency_p95_ms":  float(np.percentile(latencies, 95)),
    }


# ---------- 단일 모델 실험 ----------

def run_experiment(
    model_name: str,
    model,
    train_sessions, train_labels,
    val_sessions, val_labels,
    extra_params: dict,
    run_name: str | None = None,
) -> dict:
    with mlflow.start_run(run_name=run_name or model_name):
        # 파라미터 로깅
        mlflow.log_params({
            "model": model_name,
            "n_train": len(train_sessions),
            "n_val": len(val_sessions),
            **extra_params,
        })

        # 학습
        t0 = time.perf_counter()
        if model_name == "LSTM":
            model.fit(
                train_sessions, train_labels,
                val_sessions=val_sessions,
                val_labels=val_labels,
            )
        else:
            model.fit(train_sessions, train_labels)
        train_sec = time.perf_counter() - t0

        # 평가
        train_m = evaluate(model, train_sessions, train_labels)
        val_m   = evaluate(model, val_sessions, val_labels)

        # 메트릭 로깅
        for k, v in train_m.items():
            mlflow.log_metric(f"train_{k}", v)
        for k, v in val_m.items():
            mlflow.log_metric(f"val_{k}", v)
        mlflow.log_metric("train_time_sec", round(train_sec, 2))

        # 모델 저장
        save_path = Path(f"ml/models/m2_breathing/artifacts/{model_name.lower()}.pkl")
        model.save(save_path)
        mlflow.log_artifact(str(save_path))

        run_id = mlflow.active_run().info.run_id
        print(f"\n[{model_name}] val_acc={val_m['accuracy']:.4f} "
              f"f1={val_m['f1']:.4f} "
              f"latency={val_m['latency_mean_ms']:.2f}ms "
              f"train={train_sec:.1f}s "
              f"run_id={run_id[:8]}")

        return {"model": model_name, **val_m, "train_time_sec": train_sec}


# ---------- 실제 데이터 예측 ----------

def run_real_data_eval(fft_model: FFTRuleDetector, config: dict) -> None:
    """목업 데이터로 학습된 FFT Rule 모델로 실제 데이터 예측."""
    real_data_dir = Path(__file__).parents[2] / "data" / "raw" / "real"

    print("\n" + "=" * 50)
    print("[RealData] 실제 데이터 FFT Rule 예측")
    print("=" * 50)

    try:
        link_frames = load_real_data(
            jsonl_path=real_data_dir / "frames_all.jsonl",
            baseline_path=real_data_dir / "baseline.json",
        )
    except FileNotFoundError as exc:
        print(f"[RealData] 데이터 파일 없음: {exc}")
        return

    if not link_frames:
        print("[RealData] 로드된 프레임 없음")
        return

    window_frames = config["data"]["window_frames"]

    for link_id, frames in sorted(link_frames.items()):
        n = len(frames)
        if n < 2:
            print(f"  {link_id}: {n}프레임 — 예측 불가 (최소 2개 필요)")
            continue

        # window_frames보다 적으면 전체를 단일 윈도우로 처리
        if n < window_frames:
            windows = [frames]
        else:
            step = max(1, window_frames // 2)
            windows = [
                frames[i : i + window_frames]
                for i in range(0, n - window_frames + 1, step)
            ]

        results = [fft_model.predict(w) for w in windows]
        detected = sum(r.breathing_detected for r in results)
        avg_bpm   = np.mean([r.estimated_bpm for r in results if r.estimated_bpm])
        bpm_str   = f"  avg_bpm={avg_bpm:.1f}" if detected else ""
        print(
            f"  {link_id}: {n}프레임 / {len(windows)}윈도우 → "
            f"호흡감지 {detected}/{len(windows)} "
            f"({detected / len(windows):.0%}){bpm_str}"
        )

    print("=" * 50)


# ---------- 메인 ----------

def compare(
    config: dict | None = None,
    real_data_path: str | None = None,
    hereo_data_dir: str | None = None,
    tmp_occupied_gz: str | None = None,
    tmp_empty_files: list[str] | None = None,
    step_frames: int | None = None,
) -> None:
    if config is None:
        config = load_config()

    cfg_data  = config["data"]
    cfg_mlf   = config["mlflow"]
    cfg_lstm  = config["lstm"]

    fs = config["model"]["fs"]  # 20.0

    mlflow.set_tracking_uri(cfg_mlf["tracking_uri"])
    mlflow.set_experiment(cfg_mlf["experiment_name"])

    # 데이터 준비
    print("=" * 50)
    if tmp_occupied_gz and tmp_empty_files:
        print(f"[1/2] tmp 전처리 파일 로드 중...")
        window_sec = cfg_data["window_sec"]
        step_sec = (step_frames / fs) if step_frames else cfg_data.get("step_frames", cfg_data["window_frames"] // 2) / fs
        sessions, labels = load_labeled_from_tmp(
            tmp_occupied_gz,
            tmp_empty_files,
            window_sec=window_sec,
            step_sec=step_sec,
            target_fs=fs,
            max_per_class=400,
        )
        data_source = "tmp_real"
    elif hereo_data_dir:
        print(f"[1/2] Hereo 실제 데이터 로드 중... ({hereo_data_dir})")
        window_sec = cfg_data["window_sec"]
        step_sec = (step_frames / fs) if step_frames else cfg_data.get("step_frames", cfg_data["window_frames"] // 2) / fs
        sessions, labels = load_labeled_hereo_data(
            hereo_data_dir,
            window_sec=window_sec,
            step_sec=step_sec,
            target_fs=fs,
            max_per_class=100,
        )
        data_source = "hereo_real"
    elif real_data_path:
        print(f"[1/2] 실제 데이터 로드 중... ({real_data_path})")
        _step = step_frames if step_frames is not None else cfg_data["window_frames"] // 2
        sessions, labels = load_labeled_real_data(
            real_data_path,
            window_frames=cfg_data["window_frames"],
            step_frames=_step,
        )
        data_source = "real"
    else:
        print("[1/2] 목업 데이터 생성 중...")
        sessions, labels = generate_dataset(
            n_sessions_per_class=cfg_data["n_sessions_per_class"],
            n_frames=cfg_data["window_frames"],
            seed=cfg_data["seed"],
        )
        data_source = "mock"

    if not sessions:
        print("[오류] 세션 생성 실패 — 프레임 수가 window_frames보다 적습니다.")
        return

    train_idx, val_idx = train_test_split(
        range(len(sessions)),
        test_size=1 - cfg_data["train_ratio"],
        stratify=labels,
        random_state=cfg_data["seed"],
    )
    train_s = [sessions[i] for i in train_idx]
    train_l = [labels[i]   for i in train_idx]
    val_s   = [sessions[i] for i in val_idx]
    val_l   = [labels[i]   for i in val_idx]

    print(f"  데이터: {data_source}  |  train={len(train_s)} val={len(val_s)}")

    # 모델 정의
    models = [
        ("FFT_Rule", FFTRuleDetector(fs=fs), {
            "top_k": 5,
            "fs": fs,
        }),
        ("SVM", SVMDetector(C=1.0, gamma="scale", fs=fs), {
            "C": 1.0, "gamma": "scale", "fs": fs,
        }),
        ("RandomForest", RandomForestDetector(n_estimators=100, fs=fs), {
            "n_estimators": 100, "fs": fs,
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
            "hidden_size":             cfg_lstm["hidden_size"],
            "num_layers":              cfg_lstm["num_layers"],
            "dropout":                 cfg_lstm["dropout"],
            "lr":                      cfg_lstm["lr"],
            "epochs":                  cfg_lstm["epochs"],
            "torch_seed":              cfg_lstm.get("torch_seed", 42),
            "scheduler_patience":      cfg_lstm.get("scheduler", {}).get("patience", 5),
            "scheduler_factor":        cfg_lstm.get("scheduler", {}).get("factor", 0.5),
            "early_stopping_patience": cfg_lstm.get("early_stopping", {}).get("patience", 10),
        }),
    ]

    # 실험 실행
    print("\n[2/2] 모델 비교 실험 시작...")
    print("=" * 50)
    results = []
    run_suffix = f"_{data_source}" if data_source != "mock" else ""
    for model_name, model, params in models:
        result = run_experiment(
            model_name, model,
            train_s, train_l,
            val_s, val_l,
            params,
            run_name=f"{model_name}{run_suffix}",
        )
        results.append(result)

    # 최종 비교표 출력
    print("\n" + "=" * 50)
    print("[Result] 모델 비교 결과 (val 기준)")
    print("=" * 50)
    print(f"{'모델':<16} {'accuracy':>8} {'f1':>6} {'precision':>10} {'recall':>8} {'latency(ms)':>12}")
    print("-" * 65)
    for r in results:
        print(
            f"{r['model']:<16} "
            f"{r['accuracy']:>8.4f} "
            f"{r['f1']:>6.4f} "
            f"{r['precision']:>10.4f} "
            f"{r['recall']:>8.4f} "
            f"{r['latency_mean_ms']:>12.2f}"
        )
    print("=" * 50)

    # 최고 모델 추천
    best = max(results, key=lambda x: x["f1"])
    print(f"\n[Best] 추천 모델: {best['model']} (F1={best['f1']:.4f})")
    if data_source == "mock":
        print("   (실제 데이터로 재실험 필요: --hereo-data <날짜 디렉터리>)")
        fft_model = next(m for name, m, _ in models if name == "FFT_Rule")
        run_real_data_eval(fft_model, config)


if __name__ == "__main__":
    import argparse

    ap = argparse.ArgumentParser(description="M2 호흡 감지 모델 비교")
    ap.add_argument(
        "--real-data", metavar="JSONL_PATH", default=None,
        help="Intel .dat JSONL 경로 (레거시)",
    )
    ap.add_argument(
        "--hereo-data", metavar="DIR", default=None,
        help="Hereo 날짜 디렉터리 (csi_stream_*.jsonl + events.jsonl)",
    )
    ap.add_argument(
        "--tmp-occupied", metavar="GZ", default=None,
        help="전처리된 재실 JSONL.GZ (hereo_m3_*_latest.jsonl.gz)",
    )
    ap.add_argument(
        "--tmp-empty", metavar="GZ", nargs="+", default=None,
        help="전처리된 공실 JSONL.GZ 리스트",
    )
    ap.add_argument(
        "--step", metavar="FRAMES", type=int, default=None,
        help="슬라이딩 윈도우 step (기본: window_frames // 2)",
    )
    args = ap.parse_args()
    compare(
        real_data_path=args.real_data,
        hereo_data_dir=args.hereo_data,
        tmp_occupied_gz=args.tmp_occupied,
        tmp_empty_files=args.tmp_empty,
        step_frames=args.step,
    )
