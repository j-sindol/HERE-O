"""RuView contrastive 128-dim 임베딩 + kNN 9-class head.

decisions/01 §4-1 — embedding freeze, kNN classifier head.
사전학습 임베딩 위에서 비-parametric 학습 — 적은 라벨로 빠른 수렴 기대.
"""

from __future__ import annotations

from typing import Self

import numpy as np
import torch
from sklearn.neighbors import KNeighborsClassifier

from ....features.store import FeatureVector, to_array

from ..m1_protocol import M3Prediction
from ..adapters import RuViewAdapter
from ...m1_baseline.candidates._base import _SklearnBase
from ._helpers import N_BLOCKS, probs_to_prediction

MODEL_VERSION = "m3_ruview_knn_head_v0.1.0"


class RuViewKNNHeadCandidate(_SklearnBase):
    """RuView adapter (freeze) → 128-dim 임베딩 → kNN 분류."""

    _unsupervised = False

    def __init__(
        self,
        *,
        n_neighbors: int = 5,
        weights: str = "distance",
        seed: int = 42,
    ):
        self.model_version = MODEL_VERSION
        self.n_neighbors = n_neighbors
        self.weights = weights
        self.seed = seed
        self._fitted = False
        self._input_dim: int | None = None
        self._effective_k: int | None = None
        self.adapter_: RuViewAdapter | None = None
        self.knn_: KNeighborsClassifier | None = None
        self._classes_seen: np.ndarray | None = None

    def fit(
        self,
        X: list[FeatureVector],
        y: np.ndarray | None = None,
    ) -> Self:
        if y is None:
            raise ValueError("RuViewKNNHeadCandidate is supervised — y required")
        y_arr = np.asarray(y).ravel().astype(np.int64)
        unique = np.unique(y_arr)
        if unique.min() < 0 or unique.max() >= N_BLOCKS:
            raise ValueError(
                f"y must be in [0, {N_BLOCKS - 1}], got range [{unique.min()}, {unique.max()}]"
            )
        mat = self._to_matrix(X)
        if mat.shape[0] != y_arr.size:
            raise ValueError(f"X rows {mat.shape[0]} != y length {y_arr.size}")
        self._input_dim = int(mat.shape[1])

        torch.manual_seed(self.seed)
        self.adapter_ = RuViewAdapter(input_dim=self._input_dim, seed=self.seed)
        for p in self.adapter_.parameters():
            p.requires_grad = False
        self.adapter_.eval()

        emb = self.adapter_.encode(mat)
        self._effective_k = max(1, min(self.n_neighbors, emb.shape[0]))
        self.knn_ = KNeighborsClassifier(
            n_neighbors=self._effective_k,
            weights=self.weights,
        )
        self.knn_.fit(emb, y_arr)
        self._classes_seen = np.asarray(self.knn_.classes_)
        self._fitted = True
        return self

    def predict(self, fv: FeatureVector) -> M3Prediction:
        if not self._fitted or self.adapter_ is None or self.knn_ is None:
            raise RuntimeError("fit() 먼저 호출")
        arr = to_array(fv)
        if arr.size != self._input_dim:
            raise ValueError(
                f"FeatureVector flatten size {arr.size} != fit input_dim {self._input_dim}"
            )
        emb = self.adapter_.encode(arr)
        proba_seen = self.knn_.predict_proba(emb)[0]
        full = np.zeros(N_BLOCKS, dtype=np.float64)
        for cls_idx, cls in enumerate(self._classes_seen):  # type: ignore[arg-type]
            full[int(cls)] = float(proba_seen[cls_idx])
        if full.sum() == 0:
            full = np.full(N_BLOCKS, 1.0 / N_BLOCKS, dtype=np.float64)
        return probs_to_prediction(
            full,
            model_version=self.model_version,
            regime="ruview_knn_head",
            extra_evidence={"effective_k": self._effective_k},
        )
