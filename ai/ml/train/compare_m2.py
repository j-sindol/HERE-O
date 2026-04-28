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
) -> dict:
    with mlflow.start_run(run_name=model_name):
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


# ---------- 메인 ----------

def compare(config: dict | None = None) -> None:
    if config is None:
        config = load_config()

    cfg_data  = config["data"]
    cfg_mlf   = config["mlflow"]
    cfg_lstm  = config["lstm"]

    mlflow.set_tracking_uri(cfg_mlf["tracking_uri"])
    mlflow.set_experiment(cfg_mlf["experiment_name"])

    # 데이터 생성
    print("=" * 50)
    print("[1/2] 목업 데이터 생성 중...")
    sessions, labels = generate_dataset(
        n_sessions_per_class=cfg_data["n_sessions_per_class"],
        n_frames=cfg_data["window_frames"],
        seed=cfg_data["seed"],
    )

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

    print(f"  train={len(train_s)} val={len(val_s)}")

    # 모델 정의
    models = [
        ("FFT_Rule", FFTRuleDetector(
            fs=cfg_data["window_frames"] / config["data"]["window_sec"],
        ), {
            "top_k": 5,
        }),
        ("SVM", SVMDetector(C=1.0, gamma="scale"), {
            "C": 1.0, "gamma": "scale",
        }),
        ("RandomForest", RandomForestDetector(n_estimators=100), {
            "n_estimators": 100,
        }),
        ("LSTM", LSTMDetector(
            input_size=cfg_lstm["input_size"],
            hidden_size=cfg_lstm["hidden_size"],
            num_layers=cfg_lstm["num_layers"],
            dropout=cfg_lstm["dropout"],
            lr=cfg_lstm["lr"],
            epochs=cfg_lstm["epochs"],
            batch_size=cfg_lstm["batch_size"],
        ), {
            "hidden_size": cfg_lstm["hidden_size"],
            "num_layers":  cfg_lstm["num_layers"],
            "dropout":     cfg_lstm["dropout"],
            "lr":          cfg_lstm["lr"],
            "epochs":      cfg_lstm["epochs"],
        }),
    ]

    # 실험 실행
    print("\n[2/2] 모델 비교 실험 시작...")
    print("=" * 50)
    results = []
    for model_name, model, params in models:
        result = run_experiment(
            model_name, model,
            train_s, train_l,
            val_s, val_l,
            params,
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
    print("   (실제 데이터로 재실험 후 최종 선정 필요)")


if __name__ == "__main__":
    compare()
