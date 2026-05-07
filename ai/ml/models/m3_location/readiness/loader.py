"""Mock fixture loader — readiness pipeline 의 진입점.

실 CSI loader 는 본 readiness scaffold 범위 외 (handoff blocker:
"dedicated M3 3x3 block-labelled CSI data missing"). 본 loader 는
fixture sample sequence 를 받아 모든 sample 의 label / metadata validator
통과를 보장하면서 (X, y, session_ids) 형태로 반환한다.

Mock 결과는 localization 성능 근거 X — 정합성 / split / metric 검증 한정.
"""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np

from ..labels import validate_label_id
from ..metadata import validate_metadata
from .fixture import MockSample, make_mock_fixture


def load_mock_segments(
    *,
    n_sessions: int = 5,
    samples_per_block_per_session: int = 2,
    feature_dim: int = 8,
    seed: int = 42,
    samples: Sequence[MockSample] | None = None,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Mock fixture 로드 + 모든 sample label / metadata validator 통과 보장.

    Args:
        samples: 외부 sample sequence. None 이면 make_mock_fixture 호출.
        n_sessions, samples_per_block_per_session, feature_dim, seed:
            samples=None 일 때 make_mock_fixture 인자.

    Returns:
        X: shape (N, D) float64 feature matrix.
        y: shape (N,) int64 label array.
        session_ids: shape (N,) object array of session_id str.

    Raises:
        ValueError: 빈 sequence, label / metadata 검증 실패, feature dim
                    불일치, feature 가 1D 가 아님.
    """
    if samples is None:
        samples = make_mock_fixture(
            n_sessions=n_sessions,
            samples_per_block_per_session=samples_per_block_per_session,
            feature_dim=feature_dim,
            seed=seed,
        )
    if len(samples) == 0:
        raise ValueError("loader received empty sample sequence")

    X_list: list[np.ndarray] = []
    y_list: list[int] = []
    sid_list: list[str] = []

    for s in samples:
        validate_label_id(s.label_id)
        validate_metadata(s.metadata)
        feat = np.asarray(s.feature, dtype=np.float64)
        if feat.ndim != 1:
            raise ValueError(
                f"sample feature must be 1D, got shape {feat.shape}"
            )
        X_list.append(feat)
        y_list.append(int(s.label_id))
        sid_list.append(s.metadata.session_id)

    dims = {x.shape[0] for x in X_list}
    if len(dims) > 1:
        raise ValueError(f"inconsistent feature dim across samples: {dims}")

    X = np.stack(X_list, axis=0)
    y = np.asarray(y_list, dtype=np.int64)
    session_ids = np.asarray(sid_list, dtype=object)
    return X, y, session_ids
