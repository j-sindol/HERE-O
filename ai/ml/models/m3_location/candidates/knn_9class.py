"""kNN 9-class classifier — supervised baseline.

distance-weighted 9-class block 분류 (R14 M14-C).
"""

from __future__ import annotations

from typing import Self

import numpy as np
from sklearn.neighbors import KNeighborsClassifier
from sklearn.preprocessing import StandardScaler
from sklearn.pipeline import Pipeline

from ....features.store import FeatureVector

from ..m1_protocol import M3Prediction
from ...m1_baseline.candidates._base import _SklearnBase
from ._helpers import N_BLOCKS, probs_to_prediction

MODEL_VERSION = "m3_knn_9class_v0.1.0"


class KNN9ClassCandidate(_SklearnBase):
    """kNN 9-class block classifier.

    Args:
        n_neighbors: 이웃 수. 학습 샘플 수보다 큰 경우 자동 clamp.
        weights: 'uniform' or 'distance'.
    """

    _unsupervised = False

    def __init__(
        self,
        *,
        n_neighbors: int = 5,
        weights: str = "distance",
    ):
        self.model_version = MODEL_VERSION
        self.n_neighbors = n_neighbors
        self.weights = weights
        self._fitted = False
        self._classes_seen: np.ndarray | None = None
        self._effective_k: int | None = None
        self.pipeline_: Pipeline | None = None

    def fit(
        self,
        X: list[FeatureVector],
        y: np.ndarray | None = None,
    ) -> Self:
        if y is None:
            raise ValueError("KNN9ClassCandidate is supervised — y required")
        y_arr = np.asarray(y).ravel().astype(np.int64)
        unique = np.unique(y_arr)
        if unique.min() < 0 or unique.max() >= N_BLOCKS:
            raise ValueError(
                f"y must be in [0, {N_BLOCKS - 1}], got range [{unique.min()}, {unique.max()}]"
            )
        mat = self._to_matrix(X)
        if mat.shape[0] != y_arr.size:
            raise ValueError(f"X rows {mat.shape[0]} != y length {y_arr.size}")
        self._effective_k = max(1, min(self.n_neighbors, mat.shape[0]))
        self.pipeline_ = Pipeline(
            [
                ("scaler", StandardScaler()),
                (
                    "knn",
                    KNeighborsClassifier(
                        n_neighbors=self._effective_k,
                        weights=self.weights,
                    ),
                ),
            ]
        )
        self.pipeline_.fit(mat, y_arr)
        self._classes_seen = np.asarray(self.pipeline_.named_steps["knn"].classes_)
        self._fitted = True
        return self

    def predict(self, fv: FeatureVector) -> M3Prediction:
        if not self._fitted or self.pipeline_ is None:
            raise RuntimeError("fit() 먼저 호출")
        x = self._to_row(fv)
        proba_seen = self.pipeline_.predict_proba(x)[0]
        full = np.zeros(N_BLOCKS, dtype=np.float64)
        for cls_idx, cls in enumerate(self._classes_seen):  # type: ignore[arg-type]
            full[int(cls)] = float(proba_seen[cls_idx])
        # 모든 후보 class 가 학습에서 누락된 극단 케이스 → uniform fallback
        if full.sum() == 0:
            full = np.full(N_BLOCKS, 1.0 / N_BLOCKS, dtype=np.float64)
        return probs_to_prediction(
            full,
            model_version=self.model_version,
            regime="supervised_knn",
            extra_evidence={"effective_k": self._effective_k},
        )
