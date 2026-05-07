"""M3 readiness smoke pipeline — loader → validator → split → metric.

mock fixture 결과는 localization 성능 근거 X (handoff 금지). 본 테스트는
pipeline 정합성 + invariant 만 검증한다.
"""

from __future__ import annotations

import numpy as np
import pytest

from ml.models.m3_location.metadata import SegmentMetadata
from ml.models.m3_location.metrics import (
    confusion_matrix_9class,
    top_k_accuracy,
)
from ml.models.m3_location.readiness import load_mock_segments
from ml.models.m3_location.readiness.fixture import MockSample
from ml.models.m3_location.split import group_kfold_split


def test_smoke_pipeline_end_to_end() -> None:
    """loader → validator → split → metric end-to-end smoke 통과 검증.

    mock 결과는 localization 성능 근거 X — pipeline 정합성만 확인.
    """
    X, y, session_ids = load_mock_segments(
        n_sessions=5,
        samples_per_block_per_session=2,
        feature_dim=8,
        seed=42,
    )

    # 데이터 형상 합리성 (smoke 한정 — 성능 근거 X)
    assert X.shape == (90, 8)  # 9 * 5 * 2
    assert y.shape == (90,)
    assert session_ids.shape == (90,)
    assert set(np.unique(y).tolist()) == set(range(9))
    assert len(set(session_ids.tolist())) == 5

    # split 5-fold + leakage 0 검증
    folds = list(group_kfold_split(y, session_ids=session_ids, n_splits=5))
    assert len(folds) == 5
    seen = np.zeros(y.shape[0], dtype=bool)
    for train_idx, val_idx in folds:
        train_sessions = set(session_ids[train_idx].tolist())
        val_sessions = set(session_ids[val_idx].tolist())
        assert train_sessions & val_sessions == set()
        seen[val_idx] = True
    assert seen.all()

    # metric skeleton 호출 가능 — uniform proba 로 (성능 주장 X)
    n_val = len(folds[0][1])
    val_y = y[folds[0][1]]
    uniform_proba = np.full((n_val, 9), 1.0 / 9.0)

    top1 = top_k_accuracy(val_y, uniform_proba, k=1)
    top2 = top_k_accuracy(val_y, uniform_proba, k=2)
    assert 0.0 <= top1 <= 1.0
    assert 0.0 <= top2 <= 1.0
    assert top2 >= top1  # k 증가 시 monotonic

    # confusion 9x9 invariant
    val_pred = np.argmax(uniform_proba, axis=1).astype(np.int64)
    cm = confusion_matrix_9class(val_y, val_pred)
    assert cm.shape == (9, 9)
    assert cm.sum() == n_val


def test_loader_invalid_label_propagates() -> None:
    """loader 가 invalid label_id sample 만나면 즉시 ValueError 전파."""
    bad_md = SegmentMetadata(
        session_id="S00",
        segment_id="S00-T0001",
        label_source="mock-fixture",
        node_ids=("N00",),
        link_ids=("L00",),
        fs_hz=10.0,
        environment_memo="bad-sample test",
    )
    bad_sample = MockSample(
        feature=np.zeros(8, dtype=np.float64),
        label_id=99,
        metadata=bad_md,
    )
    with pytest.raises(ValueError, match=r"label_id must be in"):
        load_mock_segments(samples=[bad_sample])


def test_loader_empty_sequence_rejected() -> None:
    with pytest.raises(ValueError, match=r"empty sample sequence"):
        load_mock_segments(samples=[])


def test_loader_inconsistent_feature_dim_rejected() -> None:
    md_kw = dict(
        label_source="mock-fixture",
        node_ids=("N00",),
        link_ids=("L00",),
        fs_hz=10.0,
        environment_memo="inconsistent dim test",
    )
    s1 = MockSample(
        feature=np.zeros(8, dtype=np.float64),
        label_id=0,
        metadata=SegmentMetadata(
            session_id="S00", segment_id="S00-T0001", **md_kw
        ),
    )
    s2 = MockSample(
        feature=np.zeros(16, dtype=np.float64),
        label_id=1,
        metadata=SegmentMetadata(
            session_id="S00", segment_id="S00-T0002", **md_kw
        ),
    )
    with pytest.raises(ValueError, match=r"inconsistent feature dim"):
        load_mock_segments(samples=[s1, s2])


def test_smoke_no_localization_evidence_marker() -> None:
    """fixture metadata 의 environment_memo 에 'not localization evidence' 명시.

    이 marker 가 fixture 산출의 의미적 한계를 docstring/문서가 아닌 데이터
    레벨에서 강제한다 — handoff 금지 ("mock 결과를 localization evidence
    로 표현 금지") 를 코드 레벨에서도 체크.
    """
    X, y, session_ids = load_mock_segments(
        n_sessions=2,
        samples_per_block_per_session=1,
        feature_dim=4,
        seed=0,
    )
    from ml.models.m3_location.readiness.fixture import make_mock_fixture

    samples = make_mock_fixture(
        n_sessions=2, samples_per_block_per_session=1, feature_dim=4, seed=0
    )
    for s in samples:
        assert "not localization evidence" in s.metadata.environment_memo
