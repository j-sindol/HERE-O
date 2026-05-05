"""M3 후보의 Protocol 정합 + invariant 검증.

자매 worktree m1_baseline 의 통합 Protocol (M3Candidate alias) 을 reuse 하므로
모든 M3 후보는 M1Candidate 인스턴스이기도 해야 한다.
"""

from __future__ import annotations

import numpy as np
import pytest

from ml.models.m3_location import (
    KNN9ClassCandidate,
    LightGBM9ClassCandidate,
    M3Candidate,
    M3Prediction,
    N_BLOCKS,
    RuViewKNNHeadCandidate,
    RuViewMLPHeadCandidate,
    WidarLoRACandidate,
)
from ml.models.m1_baseline.protocol import M1Candidate, M1Prediction


CANDIDATES = (
    LightGBM9ClassCandidate,
    KNN9ClassCandidate,
    RuViewMLPHeadCandidate,
    RuViewKNNHeadCandidate,
    WidarLoRACandidate,
)


def test_n_blocks_is_9_r14():
    assert N_BLOCKS == 9


def test_m3_alias_identity():
    assert M3Candidate is M1Candidate
    assert M3Prediction is M1Prediction


def test_all_candidates_satisfy_m3_protocol():
    for cls in CANDIDATES:
        inst = cls()
        assert isinstance(inst, M3Candidate), f"{cls.__name__} not M3Candidate"


def test_all_candidates_have_unique_m3_model_version():
    versions = {cls().model_version for cls in CANDIDATES}
    assert len(versions) == len(CANDIDATES), f"version collision: {versions}"
    for v in versions:
        assert v.startswith("m3_"), f"version prefix expected 'm3_': {v}"


def test_predict_before_fit_raises_runtime_error():
    fv = {"amplitude_stats": {"mean": np.zeros(8)}}
    for cls in CANDIDATES:
        inst = cls()
        with pytest.raises(RuntimeError):
            inst.predict(fv)  # type: ignore[arg-type]


def test_supervised_y_required():
    """모든 M3 후보는 supervised — y=None 호출 시 ValueError."""
    fv = {"amplitude_stats": {"mean": np.zeros(8)}}
    for cls in CANDIDATES:
        inst = cls()
        with pytest.raises(ValueError, match="(?i)y"):
            inst.fit([fv], None)  # type: ignore[arg-type]


def test_y_out_of_range_raises():
    """y ∈ [0, 8] 범위 위반 시 ValueError (smoke — 실제 학습 X)."""
    fv = {"amplitude_stats": {"mean": np.zeros(8)}}
    for cls in CANDIDATES:
        inst = cls()
        with pytest.raises(ValueError):
            inst.fit([fv], np.asarray([N_BLOCKS]))  # type: ignore[arg-type]
