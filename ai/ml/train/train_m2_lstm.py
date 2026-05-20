"""M2 호흡 감지 — LSTM 실환경 데이터 학습 스크립트.

실행:
    cd ai
    uv run python -m ml.train.train_m2_lstm \
        --data data/frames_all.jsonl \
        --out  ml/models/m2_breathing/artifacts/lstm_final.pkl \
        --epochs 50

mlflow가 설치되어 있으면 자동으로 실험 결과를 기록한다.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np
from sklearn.metrics import accuracy_score, f1_score, precision_score, recall_score

sys.path.insert(0, str(Path(__file__).parents[2]))

from ml.datasets.schema_input import CSIFrame
from ml.models.m2_breathing.lstm_model import LSTMDetector

try:
    import mlflow
    import yaml as _yaml
    _MLFLOW = True
except ImportError:
    _MLFLOW = False


WINDOW = 300   # 프레임/세션
STRIDE = 150   # 슬라이딩 스텝

_THRESHOLDS = {"accuracy": 0.90, "precision": 0.88, "recall": 0.85}
_EXPECTED_SC = 64


# ─────────────────────────── 데이터 로드 ────────────────────────────

def load_rows(path: str | Path) -> list[dict]:
    """JSONL 로드 + 유효 프레임만 반환 (슬라이딩 윈도우 적용 전)."""
    rows = [json.loads(l) for l in Path(path).read_text(encoding="utf-8").splitlines() if l.strip()]
    valid, skipped = [], 0
    for r in rows:
        if (r.get("subcarrier_count") == _EXPECTED_SC
                and len(r.get("amplitude", [])) == _EXPECTED_SC
                and len(r.get("phase", [])) == _EXPECTED_SC):
            valid.append(r)
        else:
            skipped += 1
    if skipped:
        print(f"  [경고] subcarrier_count != {_EXPECTED_SC} 프레임 {skipped}개 제외")
    return valid


def make_sessions(rows: list[dict]) -> tuple[list, list[int]]:
    """프레임 목록 → 슬라이딩 윈도우 세션."""
    sessions: list = []
    labels:   list[int] = []
    for i in range(0, len(rows) - WINDOW + 1, STRIDE):
        chunk = rows[i : i + WINDOW]
        lset  = {r["label"] for r in chunk}
        if len(lset) > 1:
            continue
        sessions.append([CSIFrame(**{k: v for k, v in r.items() if k != "label"}) for r in chunk])
        labels.append(chunk[0]["label"])
    return sessions, labels


def split_rows_by_blocks(
    rows: list[dict],
    val_ratio: float = 0.2,
) -> tuple[list[dict], list[dict]]:
    """라벨 블록별로 train/val 분리.

    데이터가 [label=0 블록, label=1 블록, ...] 구조일 때
    단순 temporal split은 val이 한 클래스만 갖게 된다.
    각 블록의 뒷부분 val_ratio를 val로 분리해 클래스 균형을 맞춘다.
    """
    if not rows:
        return [], []

    # 연속 라벨 블록 식별
    blocks: list[list[dict]] = []
    start, cur_label = 0, rows[0]["label"]
    for i, r in enumerate(rows):
        if r["label"] != cur_label:
            blocks.append(rows[start:i])
            start, cur_label = i, r["label"]
    blocks.append(rows[start:])

    train_rows: list[dict] = []
    val_rows:   list[dict] = []
    for block in blocks:
        split_idx = int(len(block) * (1 - val_ratio))
        train_rows.extend(block[:split_idx])
        val_rows.extend(block[split_idx:])

    return train_rows, val_rows


# ─────────────────────────── 평가 ────────────────────────────────────

def _evaluate(detector: LSTMDetector, sessions: list, labels: list[int]) -> dict:
    preds = np.array([int(detector.predict(f).breathing_detected) for f in sessions])
    true  = np.array(labels)
    return {
        "accuracy":  float(accuracy_score(true, preds)),
        "f1":        float(f1_score(true, preds, zero_division=0)),
        "precision": float(precision_score(true, preds, zero_division=0)),
        "recall":    float(recall_score(true, preds, zero_division=0)),
    }


def _check_thresholds(val_m: dict) -> bool:
    passed = True
    for key, thr in _THRESHOLDS.items():
        ok   = val_m.get(key, 0.0) >= thr
        mark = "✓" if ok else "✗"
        print(f"  {mark} val {key:<10}: {val_m.get(key, 0.0):.4f}  (목표 ≥ {thr})")
        if not ok:
            passed = False
    return passed


# ─────────────────────────── MLflow 헬퍼 ─────────────────────────────

def _mlflow_cfg() -> tuple[str, str]:
    cfg_path = Path(__file__).parents[1] / "configs" / "m2_breathing.yaml"
    with open(cfg_path, encoding="utf-8") as f:
        cfg = _yaml.safe_load(f)
    return cfg["mlflow"]["tracking_uri"], cfg["mlflow"]["experiment_name"]


# ─────────────────────────── 메인 ────────────────────────────────────

def main() -> None:
    ap = argparse.ArgumentParser(description="M2 LSTM 실환경 데이터 학습")
    ap.add_argument("--data",      required=True,             help="라벨 포함 JSONL 경로")
    ap.add_argument("--out",       default="ml/models/m2_breathing/artifacts/lstm_final.pkl")
    ap.add_argument("--epochs",    type=int,   default=50)
    ap.add_argument("--lr",        type=float, default=1e-4)
    ap.add_argument("--hidden",    type=int,   default=128)
    ap.add_argument("--batch",     type=int,   default=32)
    ap.add_argument("--val-ratio", type=float, default=0.2)
    args = ap.parse_args()

    # 1. 데이터 로드
    print(f"[1/4] 데이터 로드: {args.data}")
    rows = load_rows(args.data)
    print(f"  총 프레임: {len(rows)}")

    if len(rows) < WINDOW:
        print(f"[오류] 프레임 수({len(rows)})가 WINDOW({WINDOW})보다 적습니다.")
        sys.exit(1)

    # 2. 라벨 블록별 분리 후 각각 슬라이딩 윈도우 (leakage + class imbalance 방지)
    # 단순 temporal split은 블록 구조 데이터에서 val이 한 클래스만 갖게 됨
    train_rows, val_rows = split_rows_by_blocks(rows, val_ratio=args.val_ratio)

    train_s, train_l = make_sessions(train_rows)
    val_s,   val_l   = make_sessions(val_rows)

    n0, n1 = train_l.count(0) + val_l.count(0), train_l.count(1) + val_l.count(1)
    print(f"  총 세션: {len(train_s) + len(val_s)}  (label=0: {n0}, label=1: {n1})")

    if len(train_s) == 0 or len(val_s) == 0:
        print(f"[오류] 세션이 부족합니다. 프레임 수를 확인하세요.")
        sys.exit(1)
    if train_l.count(0) == 0 or train_l.count(1) == 0:
        print("[오류] train에 label=0, label=1 두 클래스가 모두 필요합니다.")
        sys.exit(1)
    if val_l.count(0) == 0 or val_l.count(1) == 0:
        print("[오류] val에 label=0, label=1 두 클래스가 모두 필요합니다. --val-ratio를 조정하세요.")
        sys.exit(1)

    print(f"  train: {len(train_s)}세션 (label=0: {train_l.count(0)}, label=1: {train_l.count(1)})")
    print(f"  val  : {len(val_s)}세션 (label=0: {val_l.count(0)}, label=1: {val_l.count(1)})")

    # 3. 학습
    print(f"\n[2/4] LSTM 학습 (epochs={args.epochs}, lr={args.lr}, hidden={args.hidden})")
    detector = LSTMDetector(
        input_size=128,
        hidden_size=args.hidden,
        num_layers=2,
        dropout=0.3,
        lr=args.lr,
        epochs=args.epochs,
        batch_size=args.batch,
    )

    run_ctx = None
    if _MLFLOW:
        uri, exp = _mlflow_cfg()
        mlflow.set_tracking_uri(uri)
        mlflow.set_experiment(exp)
        run_ctx = mlflow.start_run(run_name="lstm_real_data")
        run_ctx.__enter__()
        mlflow.log_params({
            "model": "LSTM", "data_source": "real",
            "n_train": len(train_s), "n_val": len(val_s),
            "window_frames": WINDOW, "stride_frames": STRIDE,
            "epochs": args.epochs, "lr": args.lr,
            "hidden_size": args.hidden, "batch_size": args.batch,
            "val_ratio": args.val_ratio,
        })

    t0 = time.perf_counter()
    detector.fit(train_s, train_l, val_sessions=val_s, val_labels=val_l)
    train_sec = time.perf_counter() - t0
    if _MLFLOW:
        mlflow.log_metric("train_time_sec", round(train_sec, 2))

    # 4. 평가
    print("\n[3/4] 평가")
    train_m = _evaluate(detector, train_s, train_l)
    val_m   = _evaluate(detector, val_s,   val_l)

    if _MLFLOW:
        for k, v in train_m.items():
            mlflow.log_metric(f"train_{k}", v)
        for k, v in val_m.items():
            mlflow.log_metric(f"val_{k}", v)

    print(f"  train accuracy : {train_m['accuracy']:.4f}")
    print(f"  val   accuracy : {val_m['accuracy']:.4f}")
    print(f"  val   f1       : {val_m['f1']:.4f}")
    print(f"  val   precision: {val_m['precision']:.4f}")
    print(f"  val   recall   : {val_m['recall']:.4f}")

    print("\n[검증 기준]")
    passed = _check_thresholds(val_m)

    # 5. 저장
    print(f"\n[4/4] 모델 저장: {args.out}")
    out_path = Path(args.out)
    detector.save(out_path)

    if _MLFLOW:
        mlflow.log_metric("thresholds_passed", int(passed))
        mlflow.log_artifact(str(out_path))
        run_id = mlflow.active_run().info.run_id
        run_ctx.__exit__(None, None, None)
        print(f"  MLflow run_id: {run_id}")

    status = "완료" if passed else "완료 (검증 기준 미달 — 데이터 추가 수집 또는 --epochs 증가 권장)"
    print(f"\n{'✅' if passed else '⚠️ '} {status}")


if __name__ == "__main__":
    main()
