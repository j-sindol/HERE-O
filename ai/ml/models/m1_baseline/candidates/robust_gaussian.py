"""Robust Gaussian — sklearn EllipticEnvelope.

Vacant 분포의 robust mean / covariance 를 추정하고, Mahalanobis 거리가
임계 이상이면 occupied(=1) 로 분류. one-class 가정.
"""

from __future__ import annotations

from typing import Self

import numpy as np
from sklearn.covariance import EllipticEnvelope
from sklearn.preprocessing import StandardScaler
from sklearn.pipeline import Pipeline

from ....features.store import FeatureVector

from ._base import _SklearnBase
from ..protocol import M1Prediction


MODEL_VERSION = "m1_robust_gaussian_v0.1.0"


class RobustGaussianCandidate(_SklearnBase):
    """Robust Gaussian one-class detector.

    Args:
        contamination: 학습 데이터 중 outlier 비율 가정. EllipticEnvelope 기본 0.1.
        support_fraction: MCD support fraction. None 이면 sklearn 자동.
        random_state: 재현성.
    """

    _unsupervised = True
    _unsupervised_only_vacant = True

    def __init__(
        self,
        *,
        contamination: float = 0.1,
        support_fraction: float | None = None,
        random_state: int = 42,
    ):
        self.model_version = MODEL_VERSION
        self.contamination = contamination
        self.support_fraction = support_fraction
        self.random_state = random_state
        self._fitted = False
        self.pipeline_: Pipeline = Pipeline(
            [
                ("scaler", StandardScaler()),
                (
                    "envelope",
                    EllipticEnvelope(
                        contamination=contamination,
                        support_fraction=support_fraction,
                        random_state=random_state,
                    ),
                ),
            ]
        )

    def fit(
        self,
        X: list[FeatureVector],
        y: np.ndarray | None = None,
    ) -> Self:
        mat = self._to_matrix(X)
        mat = self._select_for_unsupervised(mat, y)
        self.pipeline_.fit(mat)
        self._fitted = True
        return self

    def predict(self, fv: FeatureVector) -> M1Prediction:
        if not self._fitted:
            raise RuntimeError("fit() 먼저 호출")
        x = self._to_row(fv)
        # EllipticEnvelope.predict: 1=inlier(vacant=0), -1=outlier(occupied=1)
        sk_label = int(self.pipeline_.predict(x)[0])
        label = 0 if sk_label == 1 else 1
        # decision_function: 양수 inlier, 음수 outlier. sigmoid 정규화 → confidence
        score = float(self.pipeline_.decision_function(x)[0])
        # outlier 일수록 score 음수 → occupied confidence 증가
        confidence = float(1.0 / (1.0 + np.exp(score))) if label == 1 else float(
            1.0 / (1.0 + np.exp(-score))
        )
        return M1Prediction(
            label=label,
            confidence=round(confidence, 4),
            model_version=self.model_version,
            evidence={"decision_function": round(score, 6)},
        )
