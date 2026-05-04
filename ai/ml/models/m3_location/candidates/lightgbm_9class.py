"""LightGBM 9-class multiclass classifier — supervised baseline.

방 안 9 block (R14 M14-C) 분류. y ∈ {0..8} 필수.
"""

from __future__ import annotations

from typing import Self

import numpy as np
import lightgbm as lgb
from sklearn.preprocessing import StandardScaler
from sklearn.pipeline import Pipeline

from ....features.store import FeatureVector

from ..m1_protocol import M3Prediction
from ...m1_baseline.candidates._base import _SklearnBase
from ._helpers import N_BLOCKS, probs_to_prediction

MODEL_VERSION = "m3_lightgbm_9class_v0.1.0"


class LightGBM9ClassCandidate(_SklearnBase):
    """LightGBM 9-class block classifier.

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
        self._classes_seen: np.ndarray | None = None
        self.pipeline_: Pipeline = Pipeline(
            [
                ("scaler", StandardScaler()),
                (
                    "lgbm",
                    lgb.LGBMClassifier(
                        objective="multiclass",
                        num_class=N_BLOCKS,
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
            raise ValueError("LightGBM9ClassCandidate is supervised — y required")
        y_arr = np.asarray(y).ravel().astype(np.int64)
        unique = np.unique(y_arr)
        if unique.min() < 0 or unique.max() >= N_BLOCKS:
            raise ValueError(
                f"y must be in [0, {N_BLOCKS - 1}], got range [{unique.min()}, {unique.max()}]"
            )
        mat = self._to_matrix(X)
        if mat.shape[0] != y_arr.size:
            raise ValueError(f"X rows {mat.shape[0]} != y length {y_arr.size}")
        self.pipeline_.fit(mat, y_arr)
        self._classes_seen = np.asarray(self.pipeline_.named_steps["lgbm"].classes_)
        self._fitted = True
        return self

    def predict(self, fv: FeatureVector) -> M3Prediction:
        if not self._fitted:
            raise RuntimeError("fit() 먼저 호출")
        x = self._to_row(fv)
        proba_seen = self.pipeline_.predict_proba(x)[0]
        # 학습 시 일부 class 누락 가능성 대비 — 9-class 분포로 재배열
        full = np.zeros(N_BLOCKS, dtype=np.float64)
        for cls_idx, cls in enumerate(self._classes_seen):
            full[int(cls)] = float(proba_seen[cls_idx])
        return probs_to_prediction(
            full,
            model_version=self.model_version,
            regime="supervised_multiclass",
        )
