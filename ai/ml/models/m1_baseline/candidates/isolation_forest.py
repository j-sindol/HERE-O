"""Isolation Forest — sklearn IsolationForest.

Tree 기반 unsupervised anomaly detection. Vacant 데이터로 학습한 후,
anomaly score 가 임계 이상이면 occupied 로 분류.
"""

from __future__ import annotations

from typing import Self

import numpy as np
from sklearn.ensemble import IsolationForest
from sklearn.preprocessing import StandardScaler
from sklearn.pipeline import Pipeline

from ....features.store import FeatureVector

from ._base import _SklearnBase
from ..protocol import M1Prediction


MODEL_VERSION = "m1_isolation_forest_v0.1.0"


class IsolationForestCandidate(_SklearnBase):
    """Isolation Forest one-class detector.

    Args:
        n_estimators: tree 개수.
        contamination: outlier 비율 가정.
        max_samples: 각 tree 의 sub-sample 크기. 'auto' = min(256, n).
        random_state: 재현성.
    """

    _unsupervised = True
    _unsupervised_only_vacant = True

    def __init__(
        self,
        *,
        n_estimators: int = 100,
        contamination: float | str = "auto",
        max_samples: int | float | str = "auto",
        random_state: int = 42,
    ):
        self.model_version = MODEL_VERSION
        self.n_estimators = n_estimators
        self.contamination = contamination
        self.max_samples = max_samples
        self.random_state = random_state
        self._fitted = False
        self.pipeline_: Pipeline = Pipeline(
            [
                ("scaler", StandardScaler()),
                (
                    "iforest",
                    IsolationForest(
                        n_estimators=n_estimators,
                        contamination=contamination,
                        max_samples=max_samples,
                        random_state=random_state,
                        n_jobs=-1,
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
        sk_label = int(self.pipeline_.predict(x)[0])  # 1 inlier, -1 outlier
        label = 0 if sk_label == 1 else 1
        score = float(self.pipeline_.decision_function(x)[0])  # 양수 inlier
        confidence = float(1.0 / (1.0 + np.exp(score))) if label == 1 else float(
            1.0 / (1.0 + np.exp(-score))
        )
        return M1Prediction(
            label=label,
            confidence=round(confidence, 4),
            model_version=self.model_version,
            evidence={"decision_function": round(score, 6)},
        )
