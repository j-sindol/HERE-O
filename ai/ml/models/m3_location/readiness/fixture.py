"""Deterministic mock fixture generator — smoke pipeline 검증 한정.

Mock 결과는 localization 성능 근거 X (handoff 금지). label / metadata
schema 정합 + split no-leak + metric 함수 동작 검증에만 사용한다.

본 모듈은 실 학습 / KPI 측정 / Best 선정 / MLflow run 을 만들지 않는다.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from ..labels import N_BLOCKS
from ..metadata import SegmentMetadata


@dataclass(frozen=True)
class MockSample:
    """Mock segment 1건 — feature vector + label + metadata.

    NOTE: dataclass frozen=True 이지만 label_id / feature 검증은 loader
    에서 수행 (MockSample 자체는 검증 우회 케이스를 테스트하기 위해 의도적
    으로 가벼움).
    """

    feature: np.ndarray
    label_id: int
    metadata: SegmentMetadata


def make_mock_fixture(
    *,
    n_sessions: int = 5,
    samples_per_block_per_session: int = 2,
    feature_dim: int = 8,
    seed: int = 42,
) -> list[MockSample]:
    """Smoke 파이프라인용 deterministic mock fixture.

    9 block × n_sessions session × samples_per_block_per_session sample.
    label_id ∈ [0, 8] 균등. session 별 nuisance 추가 — smoke 비교 의미
    부여이며 학습 / KPI 근거 아님.

    Args:
        n_sessions: session 수 (>= 2 — GroupKFold 가능 조건).
        samples_per_block_per_session: 9 × n_sessions × 이 값 = 총 sample.
        feature_dim: feature vector 차원 (>= 1).
        seed: 결정적 재현 seed.

    Returns:
        list[MockSample] — 길이 9 * n_sessions * samples_per_block_per_session.

    Raises:
        ValueError: n_sessions < 2, samples_per_block_per_session < 1,
                    feature_dim < 1.
    """
    if n_sessions < 2:
        raise ValueError(f"n_sessions must be >= 2, got {n_sessions}")
    if samples_per_block_per_session < 1:
        raise ValueError(
            f"samples_per_block_per_session must be >= 1, got "
            f"{samples_per_block_per_session}"
        )
    if feature_dim < 1:
        raise ValueError(f"feature_dim must be >= 1, got {feature_dim}")

    rng = np.random.default_rng(seed)
    samples: list[MockSample] = []

    for session_idx in range(n_sessions):
        session_id = f"S{session_idx:02d}"
        session_offset = rng.normal(0.0, 0.05, size=feature_dim)

        for block_id in range(N_BLOCKS):
            block_signature = np.zeros(feature_dim, dtype=np.float64)
            block_signature[block_id % feature_dim] += 1.0

            for sample_idx in range(samples_per_block_per_session):
                noise = rng.normal(0.0, 0.1, size=feature_dim)
                feat = (block_signature + session_offset + noise).astype(np.float64)

                segment_id = f"{session_id}-B{block_id:01d}-T{sample_idx:03d}"
                md = SegmentMetadata(
                    session_id=session_id,
                    segment_id=segment_id,
                    label_source="mock-fixture",
                    node_ids=tuple(f"N{i:02d}" for i in range(8)),
                    link_ids=tuple(f"L{i:02d}" for i in range(28)),
                    fs_hz=10.0,
                    environment_memo=(
                        f"mock fixture session={session_id}, smoke only "
                        "— not localization evidence"
                    ),
                )
                samples.append(
                    MockSample(
                        feature=feat,
                        label_id=int(block_id),
                        metadata=md,
                    )
                )

    return samples
