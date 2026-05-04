"""M1 재실 분류 / M3 위치 추정 후보 통합 Protocol.

본 Protocol 은 sub-lane M1 (본 worktree) 에서 우선 정의되며,
자매 worktree `epic3_m3` (M3 3-9) 에서 동일 import 하여 reuse 한다.

D11-b 정합 — 공통 전처리 (`ai/ml/features/store.py:build_features`) 단일 entry,
사전학습 모델은 입력 어댑터 레이어만 별도.

본 Protocol 은 후보 클래스 인터페이스 정의에 한정한다.
학습·평가·KPI 측정은 본 task 범위 밖 (Sprint 3 3-6 / 3-10).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol, runtime_checkable

import numpy as np

from ...features.store import FeatureVector


@dataclass(frozen=True)
class M1Prediction:
    """후보 공통 예측 출력.

    M1 (binary) — `label ∈ {0=vacant, 1=occupied}`
    M3 (9-class block) — `label ∈ {0..8}` (3×3 block, R14)

    Attributes:
        label: 예측 클래스 정수 라벨.
        confidence: [0, 1] 구간 신뢰도. unsupervised 후보는
            decision_function/score_samples 를 sigmoid/min-max 로 정규화.
        model_version: 후보 식별자 (registry tag).
        evidence: 후보별 부가 정보 (raw score / threshold 등). 학습/디버깅용.
    """

    label: int
    confidence: float
    model_version: str
    evidence: dict[str, Any] = field(default_factory=dict)


@runtime_checkable
class M1Candidate(Protocol):
    """M1 / M3 후보 통합 인터페이스.

    구현 분류:
        - unsupervised (Robust Gaussian / Isolation Forest / One-Class SVM):
          `y` 가 주어지면 `y == 0` (vacant) 샘플만으로 학습 (one-class 가정).
          `y` 가 None 이면 입력 전체로 학습.
        - supervised (LightGBM): `y` 필수.
        - 사전학습 (RuView):
          zero-shot — `fit` no-op (presence-head freeze).
          head fine-tune — encoder freeze + classifier head 만 학습.

    save/load 는 후보별 직렬화 책임. pickle 또는 후보 고유 포맷
    (RuView 가중치 + adapter state_dict 등) 모두 허용.
    """

    model_version: str

    def fit(
        self,
        X: list[FeatureVector],
        y: np.ndarray | None = None,
    ) -> "M1Candidate":
        """후보 학습. self 반환 (체이닝)."""
        ...

    def predict(self, fv: FeatureVector) -> M1Prediction:
        """단일 FeatureVector 입력 → M1Prediction. fit 미호출 시 RuntimeError."""
        ...

    def save(self, path: str | Path) -> None:
        """후보 상태 직렬화. 부모 디렉토리 자동 생성."""
        ...

    @classmethod
    def load(cls, path: str | Path) -> "M1Candidate":
        """직렬화된 후보 복원."""
        ...


# M3 (3-9) 에서도 동일 인터페이스 reuse — `from ai.ml.models.m1_baseline.protocol import M3Candidate`
M3Candidate = M1Candidate
M3Prediction = M1Prediction
