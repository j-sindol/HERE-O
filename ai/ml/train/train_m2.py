"""M2 호흡 감지 학습 스크립트 (MLflow 연동).

실행:
    cd ai
    uv run python -m ml.train.train_m2

MLflow UI:
    mlflow ui --host 0.0.0.0 --port 5000
"""

from __future__ import annotations

import sys
import json
from pathlib import Path

import numpy as np
import yaml
import mlflow
import mlflow.sklearn
from sklearn.metrics import (
    accuracy_score,
    f1_score,
    precision_score,
    recall_score,
    classification_report,
)
from sklearn.model_selection import train_test_split

# 경로 설정
sys.path.insert(0, str(Path(__file__).parents[2]))

from ml.datasets.mock_breathing import generate_dataset, frames_to_numpy
from ml.features.breathing import preprocess, extract_features
from ml.models.m2_breathing.fft_rule import FFTRuleDetector


# ---------- 설정 로드 ----------

def load_config(path: str | Path | None = None) -> dict:
    if path is None:
        path = Path(__file__).parents[1] / "configs" / "m2_breathing.yaml"
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)


# ---------- 특징 행렬 변환 ----------

def sessions_to_feature_matrix(
    sessions: list,
) -> np.ndarray:
    """세션 리스트 → 특징 행렬 (n_sessions, n_features)."""
    features = []
    for frames in sessions:
        preprocessed = preprocess(frames)
        feat = extract_features(preprocessed)
        features.append(feat)
    return np.array(features)


# ---------- 평가 ----------

def evaluate(
    detector: FFTRuleDetector,
    sessions: list,
    labels: list[int],
) -> dict:
    preds = []
    for frames in sessions:
        result = detector.predict(frames)
        preds.append(result["label"])

    preds = np.array(preds)
    labels = np.array(labels)

    return {
        "accuracy": float(accuracy_score(labels, preds)),
        "f1": float(f1_score(labels, preds, zero_division=0)),
        "precision": float(precision_score(labels, preds, zero_division=0)),
        "recall": float(recall_score(labels, preds, zero_division=0)),
    }


# ---------- 메인 ----------

def train(config: dict | None = None) -> None:
    if config is None:
        config = load_config()

    cfg_data = config["data"]
    cfg_mlflow = config["mlflow"]
    cfg_model = config["model"]

    mlflow.set_tracking_uri(cfg_mlflow["tracking_uri"])
    mlflow.set_experiment(cfg_mlflow["experiment_name"])

    with mlflow.start_run(run_name="fft_rule_baseline"):

        # 1. 데이터 생성
        print("[1/4] 목업 데이터 생성 중...")
        sessions, labels = generate_dataset(
            n_sessions_per_class=cfg_data["n_sessions_per_class"],
            n_frames=cfg_data["window_frames"],
            seed=cfg_data["seed"],
        )

        # 2. train/val 분리
        train_idx, val_idx = train_test_split(
            range(len(sessions)),
            test_size=1 - cfg_data["train_ratio"],
            stratify=labels,
            random_state=cfg_data["seed"],
        )
        train_sessions = [sessions[i] for i in train_idx]
        train_labels = [labels[i] for i in train_idx]
        val_sessions = [sessions[i] for i in val_idx]
        val_labels = [labels[i] for i in val_idx]

        print(f"  train: {len(train_sessions)}세션, val: {len(val_sessions)}세션")

        # 3. 파라미터 로깅
        mlflow.log_params({
            "model": cfg_model["name"],
            "fs": cfg_model["fs"],
            "top_k_subcarriers": cfg_model["top_k_subcarriers"],
            "n_sessions_per_class": cfg_data["n_sessions_per_class"],
            "window_sec": cfg_data["window_sec"],
            "bandpass_low": config["preprocessing"]["bandpass_low"],
            "bandpass_high": config["preprocessing"]["bandpass_high"],
            "train_ratio": cfg_data["train_ratio"],
        })

        # 4. 학습 (threshold 결정)
        print("[2/4] 모델 학습 중...")
        detector = FFTRuleDetector(
            fs=cfg_model["fs"],
            top_k_subcarriers=cfg_model["top_k_subcarriers"],
        )
        detector.fit(train_sessions, train_labels)
        mlflow.log_param("threshold", detector.threshold_)

        # 5. 평가
        print("[3/4] 평가 중...")
        train_metrics = evaluate(detector, train_sessions, train_labels)
        val_metrics = evaluate(detector, val_sessions, val_labels)

        for k, v in train_metrics.items():
            mlflow.log_metric(f"train_{k}", v)
        for k, v in val_metrics.items():
            mlflow.log_metric(f"val_{k}", v)

        print("\n=== 평가 결과 ===")
        print(f"  train accuracy: {train_metrics['accuracy']:.4f}")
        print(f"  val   accuracy: {val_metrics['accuracy']:.4f}")
        print(f"  val   f1      : {val_metrics['f1']:.4f}")
        print(f"  val   precision: {val_metrics['precision']:.4f}")
        print(f"  val   recall  : {val_metrics['recall']:.4f}")

        # 6. 모델 저장
        print("[4/4] 모델 저장 중...")
        model_path = Path("ml/models/m2_breathing/artifacts/fft_rule.pkl")
        detector.save(model_path)
        mlflow.log_artifact(str(model_path))

        print(f"\n✅ 완료. MLflow run_id: {mlflow.active_run().info.run_id}")


if __name__ == "__main__":
    train()
