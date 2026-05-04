"""LightGBM binary classifier — supervised baseline.

vacant(0) / occupied(1) binary classification. y 필수.
"""

from __future__ import annotations

from typing import Self

import numpy as np
import lightgbm as lgb
from sklearn.preprocessing import StandardScaler
from sklearn.pipeline import Pipeline

from ....features.store import FeatureVector

from ._base import _SklearnBase
from ..protocol import M1Prediction


MODEL_VERSION = "m1_lightgbm_v0.1.0"


class LightGBMCandidate(_SklearnBase):
    """LightGBM gradient boosted binary classifier.

    Args:
        n_estimators: boosting round.
        learning_rate: shrinkage.
        num_leaves: tree complexity (≤ 2^max_depth).
        max_depth: -1 = unlimited.
        random_state: 재현성.
    """

    _unsupervised = False

    def __init__(
        self,
        *,
        n_estimators: int = 100,
        learning_rate: float = 0.1,
        num_leaves: int = 31,
        max_depth: int = -1,
        random_state: int = 42,
    ):
        self.model_version = MODEL_VERSION
        self.n_estimators = n_estimators
        self.learning_rate = learning_rate
        self.num_leaves = num_leaves
        self.max_depth = max_depth
        self.random_state = random_state
        self._fitted = False
        self.pipeline_: Pipeline = Pipeline(
            [
                ("scaler", StandardScaler()),
                (
                    "lgbm",
                    lgb.LGBMClassifier(
                        n_estimators=n_estimators,
                        learning_rate=learning_rate,
                        num_leaves=num_leaves,
                        max_depth=max_depth,
                        random_state=random_state,
                        n_jobs=-1,
                        verbosity=-1,
                    ),
                ),
            ]
        )

    def fit(
        self,
        X: list[FeatureVector],
        y: np.ndarray | None = None,
    ) -> Self:
        if y is None:
            raise ValueError("LightGBMCandidate is supervised — y required")
        y_arr = np.asarray(y).ravel()
        unique = np.unique(y_arr)
        if not set(unique.tolist()).issubset({0, 1}):
            raise ValueError(
                f"y must be binary {{0, 1}}, got unique values {unique.tolist()}"
            )
        mat = self._to_matrix(X)
        if mat.shape[0] != y_arr.size:
            raise ValueError(
                f"X rows {mat.shape[0]} != y length {y_arr.size}"
            )
        self.pipeline_.fit(mat, y_arr)
        self._fitted = True
        return self

    def predict(self, fv: FeatureVector) -> M1Prediction:
        if not self._fitted:
            raise RuntimeError("fit() 먼저 호출")
        x = self._to_row(fv)
        proba = self.pipeline_.predict_proba(x)[0]  # [p0, p1]
        label = int(np.argmax(proba))
        confidence = float(proba[label])
        return M1Prediction(
            label=label,
            confidence=round(confidence, 4),
            model_version=self.model_version,
            evidence={
                "proba_0": round(float(proba[0]), 4),
                "proba_1": round(float(proba[1]), 4),
            },
        )
