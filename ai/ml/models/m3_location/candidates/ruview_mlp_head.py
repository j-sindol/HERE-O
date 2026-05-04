"""RuView contrastive 128-dim + MLP 9-class head.

decisions/01 §4-1 RuView 매핑:
    임베딩 freeze + 9 block classifier head 학습.
    activation = MLflow 후보 매트릭스에 `head_fine_tune` regime 으로 진입.

본 task 는 smoke — KPI 주장 X. 학습 epoch 은 인터페이스 정합 검증용 default.
"""

from __future__ import annotations

from typing import Self

import numpy as np
import torch
from torch import nn, optim

from ....features.store import FeatureVector, to_array

from ..m1_protocol import M3Prediction
from ..adapters import RUVIEW_EMBEDDING_DIM, RuViewAdapter
from ...m1_baseline.candidates._base import _SklearnBase
from ._helpers import N_BLOCKS, probs_to_prediction

MODEL_VERSION = "m3_ruview_mlp_head_v0.1.0"


class _MLPHead9(nn.Module):
    """128-dim embedding → 9 class. 2-layer MLP."""

    def __init__(
        self,
        embedding_dim: int = RUVIEW_EMBEDDING_DIM,
        *,
        hidden: int = 64,
        seed: int = 42,
    ):
        super().__init__()
        self.net = nn.Sequential(
            nn.Linear(embedding_dim, hidden),
            nn.ReLU(),
            nn.Linear(hidden, N_BLOCKS),
        )
        gen = torch.Generator().manual_seed(seed)
        with torch.no_grad():
            for module in self.net:
                if isinstance(module, nn.Linear):
                    nn.init.kaiming_uniform_(module.weight, generator=gen)
                    nn.init.zeros_(module.bias)

    def forward(self, emb: torch.Tensor) -> torch.Tensor:
        return self.net(emb)


class RuViewMLPHeadCandidate(_SklearnBase):
    """RuView adapter freeze + 9-class MLP head 학습."""

    _unsupervised = False

    def __init__(
        self,
        *,
        epochs: int = 50,
        learning_rate: float = 1e-3,
        batch_size: int = 16,
        hidden: int = 64,
        seed: int = 42,
    ):
        self.model_version = MODEL_VERSION
        self.epochs = epochs
        self.learning_rate = learning_rate
        self.batch_size = batch_size
        self.hidden = hidden
        self.seed = seed
        self._fitted = False
        self._input_dim: int | None = None
        self.adapter_: RuViewAdapter | None = None
        self.head_: _MLPHead9 | None = None

    def fit(
        self,
        X: list[FeatureVector],
        y: np.ndarray | None = None,
    ) -> Self:
        if y is None:
            raise ValueError("RuViewMLPHeadCandidate is supervised — y required")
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

        self.head_ = _MLPHead9(hidden=self.hidden, seed=self.seed)

        with torch.no_grad():
            emb = self.adapter_(torch.as_tensor(mat, dtype=torch.float32))
        y_t = torch.as_tensor(y_arr, dtype=torch.long)

        optimizer = optim.Adam(self.head_.parameters(), lr=self.learning_rate)
        loss_fn = nn.CrossEntropyLoss()

        n = emb.shape[0]
        bs = max(1, min(self.batch_size, n))
        self.head_.train()
        for _ in range(self.epochs):
            idx = torch.randperm(n)
            for s in range(0, n, bs):
                b = idx[s : s + bs]
                logits = self.head_(emb[b])
                loss = loss_fn(logits, y_t[b])
                optimizer.zero_grad()
                loss.backward()
                optimizer.step()
        self.head_.eval()
        self._fitted = True
        return self

    def predict(self, fv: FeatureVector) -> M3Prediction:
        if not self._fitted or self.adapter_ is None or self.head_ is None:
            raise RuntimeError("fit() 먼저 호출")
        arr = to_array(fv)
        if arr.size != self._input_dim:
            raise ValueError(
                f"FeatureVector flatten size {arr.size} != fit input_dim {self._input_dim}"
            )
        with torch.no_grad():
            x = torch.as_tensor(arr, dtype=torch.float32).unsqueeze(0)
            emb = self.adapter_(x)
            logits = self.head_(emb).squeeze(0)
            proba = torch.softmax(logits, dim=-1).cpu().numpy().astype(np.float64)
        return probs_to_prediction(
            proba,
            model_version=self.model_version,
            regime="head_fine_tune",
        )
