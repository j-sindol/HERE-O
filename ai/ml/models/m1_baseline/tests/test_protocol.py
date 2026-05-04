"""Protocol 정합 + M1Prediction dataclass 검증.

각 후보 인스턴스가 `M1Candidate` Protocol 을 충족하는지 runtime check.
M3 alias 가 동일 Protocol 인지 검증.
"""

from __future__ import annotations

import numpy as np

from ml.models.m1_baseline import (
    IsolationForestCandidate,
    LightGBMCandidate,
    M1Candidate,
    M1Prediction,
    OneClassSVMCandidate,
    RobustGaussianCandidate,
    RuViewHeadFinetuneCandidate,
    RuViewZeroShotCandidate,
)
from ml.models.m1_baseline.protocol import M3Candidate, M3Prediction


CANDIDATES = (
    RobustGaussianCandidate,
    IsolationForestCandidate,
    OneClassSVMCandidate,
    LightGBMCandidate,
    RuViewZeroShotCandidate,
    RuViewHeadFinetuneCandidate,
)


def test_all_candidates_satisfy_m1_protocol():
    for cls in CANDIDATES:
        inst = cls()
        assert isinstance(inst, M1Candidate), f"{cls.__name__} not M1Candidate"


def test_all_candidates_have_unique_model_version():
    versions = {cls().model_version for cls in CANDIDATES}
    assert len(versions) == len(CANDIDATES), f"version collision: {versions}"
    for v in versions:
        assert v.startswith("m1_"), f"version prefix: {v}"


def test_m3_alias_is_same_protocol():
    """자매 worktree (M3 3-9) 에서 reuse 하는 alias 가 동일 Protocol 인지."""
    assert M3Candidate is M1Candidate
    assert M3Prediction is M1Prediction


def test_m1_prediction_dataclass_shape():
    p = M1Prediction(label=1, confidence=0.8, model_version="test_v0", evidence={"x": 1})
    assert p.label == 1
    assert p.confidence == 0.8
    assert p.model_version == "test_v0"
    assert p.evidence == {"x": 1}


def test_m1_prediction_default_evidence_empty():
    p = M1Prediction(label=0, confidence=0.5, model_version="test_v0")
    assert p.evidence == {}


def test_m1_prediction_is_frozen():
    """frozen dataclass — 변경 시도 시 FrozenInstanceError."""
    p = M1Prediction(label=0, confidence=0.5, model_version="test_v0")
    try:
        p.label = 1  # type: ignore[misc]
        raise AssertionError("frozen dataclass mutation should fail")
    except Exception as e:
        assert "frozen" in repr(e).lower() or "cannot assign" in repr(e).lower()


def test_predict_before_fit_raises():
    """모든 후보 — fit 미호출 상태에서 predict 시 RuntimeError."""
    fv = {"amplitude_stats": {"mean": np.zeros(8)}}
    for cls in CANDIDATES:
        inst = cls()
        try:
            inst.predict(fv)  # type: ignore[arg-type]
            raise AssertionError(f"{cls.__name__} predict before fit should raise")
        except RuntimeError:
            pass
        except Exception as e:
            raise AssertionError(
                f"{cls.__name__} raised unexpected {type(e).__name__}: {e}"
            )
