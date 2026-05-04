"""RuView head fine-tune — adapter freeze + classifier head 학습.

4-1 RuView 매핑:
    activation = MLflow 후보 매트릭스에 `head_fine_tune` regime 으로 진입.
    encoder/adapter freeze, MLP classifier head 만 학습.

본 task 는 smoke — KPI 주장 X. 학습 epoch 은 인터페이스 정합 검증용 default.
실제 학습은 Sprint 3 3-6 에서 데이터 게이트 통과 후.
"""

from __future__ import annotations

from typing import Self

import numpy as np
import torch
from torch import nn, optim

from ....features.store import FeatureVector, to_array

from ._base import _SklearnBase
from ..adapters.ruview_adapter import RUVIEW_EMBEDDING_DIM, RuViewAdapter
from ..protocol import M1Prediction


MODEL_VERSION = "m1_ruview_head_finetune_v0.1.0"


class _ClassifierHead(nn.Module):
    """128-dim embedding → 2 class. 2-layer MLP."""

    def __init__(
        self,
        embedding_dim: int = RUVIEW_EMBEDDING_DIM,
        *,
        hidden: int = 32,
        seed: int = 42,
    ):
        super().__init__()
        self.net = nn.Sequential(
            nn.Linear(embedding_dim, hidden),
            nn.ReLU(),
            nn.Linear(hidden, 2),
        )
        gen = torch.Generator().manual_seed(seed)
        with torch.no_grad():
            for module in self.net:
                if isinstance(module, nn.Linear):
                    nn.init.kaiming_uniform_(module.weight, generator=gen)
                    nn.init.zeros_(module.bias)

    def forward(self, emb: torch.Tensor) -> torch.Tensor:
        return self.net(emb)


class RuViewHeadFinetuneCandidate(_SklearnBase):
    """Adapter/encoder freeze + classifier head fine-tune 후보."""

    _unsupervised = False

    def __init__(
        self,
        *,
        epochs: int = 50,
        learning_rate: float = 1e-3,
        batch_size: int = 16,
        hidden: int = 32,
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
        self.head_: _ClassifierHead | None = None

    def fit(
        self,
        X: list[FeatureVector],
        y: np.ndarray | None = None,
    ) -> Self:
        if y is None:
            raise ValueError("RuView head fine-tune is supervised — y required")
        y_arr = np.asarray(y).ravel().astype(np.int64)
        if not set(np.unique(y_arr).tolist()).issubset({0, 1}):
            raise ValueError(
                f"y must be binary {{0, 1}}, got unique {np.unique(y_arr).tolist()}"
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

        self.head_ = _ClassifierHead(hidden=self.hidden, seed=self.seed)

        # adapter freeze → embedding 사전 계산 후 head 만 학습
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

    def predict(self, fv: FeatureVector) -> M1Prediction:
        if not self._fitted:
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
            proba = torch.softmax(logits, dim=-1).cpu().numpy()
        label = int(np.argmax(proba))
        confidence = float(proba[label])
        return M1Prediction(
            label=label,
            confidence=round(confidence, 4),
            model_version=self.model_version,
            evidence={
                "proba_0": round(float(proba[0]), 4),
                "proba_1": round(float(proba[1]), 4),
                "regime": "head_fine_tune",
            },
        )
