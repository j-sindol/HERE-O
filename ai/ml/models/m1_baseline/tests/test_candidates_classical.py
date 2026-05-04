"""4 classical 후보 (RG / IF / OC-SVM / LightGBM) smoke test.

KPI 측정 X — fit / predict / save / load 각 메서드 호출 가능 + Prediction schema 정합.
"""

from __future__ import annotations

import numpy as np
import pytest

from ml.models.m1_baseline import (
    IsolationForestCandidate,
    LightGBMCandidate,
    M1Prediction,
    OneClassSVMCandidate,
    RobustGaussianCandidate,
)


UNSUPERVISED_CANDIDATES = [
    RobustGaussianCandidate,
    IsolationForestCandidate,
    OneClassSVMCandidate,
]


# ---------- unsupervised 4 method smoke ----------

@pytest.mark.parametrize("cls", UNSUPERVISED_CANDIDATES)
def test_unsupervised_fit_predict_smoke(cls, vacant_only_dataset, single_vacant_fv):
    """y=None — vacant 만으로 학습 → predict 호출 정상 동작."""
    inst = cls()
    inst.fit(vacant_only_dataset)
    pred = inst.predict(single_vacant_fv)
    assert isinstance(pred, M1Prediction)
    assert pred.label in (0, 1)
    assert 0.0 <= pred.confidence <= 1.0
    assert pred.model_version == inst.model_version
    assert "decision_function" in pred.evidence


@pytest.mark.parametrize("cls", UNSUPERVISED_CANDIDATES)
def test_unsupervised_y_provided_filters_vacant(cls, synthetic_dataset, single_vacant_fv):
    """y 제공 시 — vacant 만 추려 학습 (one-class 가정)."""
    X, y = synthetic_dataset
    inst = cls()
    inst.fit(X, y)
    pred = inst.predict(single_vacant_fv)
    assert isinstance(pred, M1Prediction)


@pytest.mark.parametrize("cls", UNSUPERVISED_CANDIDATES)
def test_unsupervised_save_load_roundtrip(
    cls, vacant_only_dataset, single_vacant_fv, tmp_path
):
    """save → load → predict 결과 동일."""
    inst = cls()
    inst.fit(vacant_only_dataset)
    pred1 = inst.predict(single_vacant_fv)

    path = tmp_path / f"{cls.__name__}.pkl"
    inst.save(path)
    assert path.exists()

    loaded = cls.load(path)
    pred2 = loaded.predict(single_vacant_fv)

    assert pred2.label == pred1.label
    assert pred2.confidence == pred1.confidence
    assert pred2.model_version == pred1.model_version


@pytest.mark.parametrize("cls", UNSUPERVISED_CANDIDATES)
def test_unsupervised_y_all_occupied_raises(cls, synthetic_dataset):
    """one-class fit — vacant 샘플이 전혀 없으면 ValueError."""
    X, _ = synthetic_dataset
    y_bad = np.ones(len(X), dtype=np.int64)
    inst = cls()
    with pytest.raises(ValueError, match="vacant"):
        inst.fit(X, y_bad)


# ---------- LightGBM (supervised) ----------

def test_lightgbm_fit_requires_y(synthetic_dataset):
    X, _ = synthetic_dataset
    inst = LightGBMCandidate()
    with pytest.raises(ValueError, match="supervised"):
        inst.fit(X, None)


def test_lightgbm_fit_predict_smoke(synthetic_dataset, single_vacant_fv, single_occupied_fv):
    X, y = synthetic_dataset
    inst = LightGBMCandidate(n_estimators=20)
    inst.fit(X, y)
    p1 = inst.predict(single_vacant_fv)
    p2 = inst.predict(single_occupied_fv)
    for p in (p1, p2):
        assert isinstance(p, M1Prediction)
        assert p.label in (0, 1)
        assert 0.0 <= p.confidence <= 1.0
        assert "proba_0" in p.evidence and "proba_1" in p.evidence


def test_lightgbm_fit_rejects_invalid_y(synthetic_dataset):
    X, _ = synthetic_dataset
    y_bad = np.full(len(X), 2, dtype=np.int64)
    inst = LightGBMCandidate(n_estimators=10)
    with pytest.raises(ValueError, match="binary"):
        inst.fit(X, y_bad)


def test_lightgbm_save_load_roundtrip(
    synthetic_dataset, single_occupied_fv, tmp_path
):
    X, y = synthetic_dataset
    inst = LightGBMCandidate(n_estimators=10)
    inst.fit(X, y)
    pred1 = inst.predict(single_occupied_fv)

    path = tmp_path / "lgbm.pkl"
    inst.save(path)
    loaded = LightGBMCandidate.load(path)
    pred2 = loaded.predict(single_occupied_fv)

    assert pred2.label == pred1.label
    assert pred2.confidence == pred1.confidence


# ---------- 공통: 길이 mismatch 명시적 실패 ----------

def test_fit_empty_X_raises():
    inst = RobustGaussianCandidate()
    with pytest.raises(ValueError, match="Empty"):
        inst.fit([])


def test_load_wrong_class_raises(tmp_path, vacant_only_dataset):
    inst = IsolationForestCandidate()
    inst.fit(vacant_only_dataset)
    path = tmp_path / "wrong.pkl"
    inst.save(path)

    with pytest.raises(TypeError, match="expected"):
        OneClassSVMCandidate.load(path)
