"""RuView 2 regime 후보 (zero-shot / head fine-tune) smoke test.

KPI 측정 X — fit / predict / save / load + adapter 입력 dim 정합 검증.
실 RuView weight 미접근 환경에서도 동작 (deterministic random init).
"""

from __future__ import annotations

import numpy as np
import pytest

from ml.models.m1_baseline import (
    M1Prediction,
    RuViewHeadFinetuneCandidate,
    RuViewZeroShotCandidate,
)


# ---------- zero-shot ----------

def test_ruview_zero_shot_fit_predict_smoke(vacant_only_dataset, single_vacant_fv):
    inst = RuViewZeroShotCandidate(seed=42)
    inst.fit(vacant_only_dataset)
    pred = inst.predict(single_vacant_fv)
    assert isinstance(pred, M1Prediction)
    assert pred.label in (0, 1)
    assert 0.0 <= pred.confidence <= 1.0
    assert pred.evidence["regime"] == "zero_shot"
    assert "proba_0" in pred.evidence and "proba_1" in pred.evidence


def test_ruview_zero_shot_y_ignored_for_no_op_fit(synthetic_dataset, single_vacant_fv):
    """zero-shot fit 은 학습 X — y 유무에 영향 받지 않음 (input_dim 결정만)."""
    X, y = synthetic_dataset
    inst = RuViewZeroShotCandidate(seed=42)
    inst.fit(X, y)
    pred = inst.predict(single_vacant_fv)
    assert isinstance(pred, M1Prediction)


def test_ruview_zero_shot_predict_dim_mismatch(
    vacant_only_dataset, single_vacant_fv
):
    """fit 후 다른 input_dim 의 FV predict → ValueError."""
    inst = RuViewZeroShotCandidate(seed=42)
    inst.fit(vacant_only_dataset)
    # 의도적으로 input_dim 변조
    inst._input_dim = inst._input_dim + 5  # type: ignore[operator]
    with pytest.raises(ValueError, match="input_dim"):
        inst.predict(single_vacant_fv)


def test_ruview_zero_shot_save_load_roundtrip(
    vacant_only_dataset, single_vacant_fv, tmp_path
):
    inst = RuViewZeroShotCandidate(seed=42)
    inst.fit(vacant_only_dataset)
    pred1 = inst.predict(single_vacant_fv)

    path = tmp_path / "ruview_zs.pkl"
    inst.save(path)
    loaded = RuViewZeroShotCandidate.load(path)
    pred2 = loaded.predict(single_vacant_fv)
    assert pred2.label == pred1.label
    assert pred2.confidence == pred1.confidence


# ---------- head fine-tune ----------

def test_ruview_head_finetune_requires_y(synthetic_dataset):
    X, _ = synthetic_dataset
    inst = RuViewHeadFinetuneCandidate(epochs=2)
    with pytest.raises(ValueError, match="supervised"):
        inst.fit(X, None)


def test_ruview_head_finetune_fit_predict_smoke(
    synthetic_dataset, single_vacant_fv, single_occupied_fv
):
    X, y = synthetic_dataset
    inst = RuViewHeadFinetuneCandidate(epochs=10, seed=42)
    inst.fit(X, y)
    p1 = inst.predict(single_vacant_fv)
    p2 = inst.predict(single_occupied_fv)
    for p in (p1, p2):
        assert isinstance(p, M1Prediction)
        assert p.label in (0, 1)
        assert 0.0 <= p.confidence <= 1.0
        assert p.evidence["regime"] == "head_fine_tune"


def test_ruview_head_finetune_rejects_invalid_y(synthetic_dataset):
    X, _ = synthetic_dataset
    y_bad = np.full(len(X), 2, dtype=np.int64)
    inst = RuViewHeadFinetuneCandidate(epochs=2)
    with pytest.raises(ValueError, match="binary"):
        inst.fit(X, y_bad)


def test_ruview_head_finetune_save_load_roundtrip(
    synthetic_dataset, single_occupied_fv, tmp_path
):
    X, y = synthetic_dataset
    inst = RuViewHeadFinetuneCandidate(epochs=5, seed=42)
    inst.fit(X, y)
    pred1 = inst.predict(single_occupied_fv)

    path = tmp_path / "ruview_ft.pkl"
    inst.save(path)
    loaded = RuViewHeadFinetuneCandidate.load(path)
    pred2 = loaded.predict(single_occupied_fv)
    assert pred2.label == pred1.label
    assert pred2.confidence == pred1.confidence


def test_ruview_head_finetune_adapter_frozen_during_fit(synthetic_dataset):
    """adapter 파라미터는 freeze (requires_grad=False) 상태여야 한다."""
    X, y = synthetic_dataset
    inst = RuViewHeadFinetuneCandidate(epochs=2)
    inst.fit(X, y)
    for p in inst.adapter_.parameters():  # type: ignore[union-attr]
        assert not p.requires_grad
