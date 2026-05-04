"""Widar 3.0 + LoRA 어댑터 — 9-class block head (Stretch).

decisions/01 §6-1, R14 M14-H:
    Widar 3.0 pretrained backbone (90 sub Intel 5300) → LoRA r=8 fine-tune → 9-class head.

본 task 는 smoke — Widar pretrained weight 미보유 환경에서는 mock random init
으로 동작 (`WidarAdapter` deterministic seed). 실 weight 가용 환경에서는
`WidarAdapter.from_pretrained()` 로 교체. KPI 주장 X.

LoRA 패턴 (decisions/01 D9):
    base linear weight freeze + 저랭크 (r=8) 어댑터 학습.
    out = (W + B @ A) @ x  where rank(BA) << min(in, out).
"""

from __future__ import annotations

from typing import Self

import numpy as np
import torch
from torch import nn, optim

from ....features.store import FeatureVector, to_array

from ..m1_protocol import M3Prediction
from ..adapters import WIDAR_LATENT_DIM, WidarAdapter
from ...m1_baseline.candidates._base import _SklearnBase
from ._helpers import N_BLOCKS, probs_to_prediction

MODEL_VERSION = "m3_widar_lora_v0.1.0"


class _LoRALinear(nn.Module):
    """base Linear (freeze) + LoRA low-rank delta (trainable).

    Args:
        in_features / out_features: base Linear dims.
        rank: LoRA rank r (≤ min(in, out)).
        alpha: scaling factor (output += (alpha / r) * delta).
        seed: deterministic init.
    """

    def __init__(
        self,
        in_features: int,
        out_features: int,
        *,
        rank: int = 8,
        alpha: float = 16.0,
        seed: int = 42,
    ):
        super().__init__()
        if rank <= 0 or rank > min(in_features, out_features):
            raise ValueError(
                f"rank must be in (0, min({in_features}, {out_features})], got {rank}"
            )
        self.in_features = in_features
        self.out_features = out_features
        self.rank = rank
        self.scaling = alpha / rank

        gen = torch.Generator().manual_seed(seed)
        # base Linear — frozen
        self.base = nn.Linear(in_features, out_features, bias=True)
        with torch.no_grad():
            nn.init.kaiming_uniform_(self.base.weight, generator=gen)
            nn.init.zeros_(self.base.bias)
        for p in self.base.parameters():
            p.requires_grad = False

        # LoRA low-rank: A (rank, in), B (out, rank). init: A kaiming, B zero
        self.lora_A = nn.Parameter(torch.empty(rank, in_features))
        self.lora_B = nn.Parameter(torch.zeros(out_features, rank))
        with torch.no_grad():
            nn.init.kaiming_uniform_(self.lora_A, generator=gen)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        base_out = self.base(x)
        delta = (x @ self.lora_A.T) @ self.lora_B.T
        return base_out + self.scaling * delta


class WidarLoRACandidate(_SklearnBase):
    """Widar adapter (freeze) → LoRA encoder → 9-class head.

    smoke 범위: mock weight + LoRA delta 학습 + 9-class softmax.
    """

    _unsupervised = False

    def __init__(
        self,
        *,
        epochs: int = 50,
        learning_rate: float = 1e-3,
        batch_size: int = 16,
        rank: int = 8,
        alpha: float = 16.0,
        seed: int = 42,
    ):
        self.model_version = MODEL_VERSION
        self.epochs = epochs
        self.learning_rate = learning_rate
        self.batch_size = batch_size
        self.rank = rank
        self.alpha = alpha
        self.seed = seed
        self._fitted = False
        self._input_dim: int | None = None
        self.adapter_: WidarAdapter | None = None
        self.lora_encoder_: _LoRALinear | None = None
        self.head_: nn.Linear | None = None

    def fit(
        self,
        X: list[FeatureVector],
        y: np.ndarray | None = None,
    ) -> Self:
        if y is None:
            raise ValueError("WidarLoRACandidate is supervised — y required")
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
        self.adapter_ = WidarAdapter(input_dim=self._input_dim, seed=self.seed)
        for p in self.adapter_.parameters():
            p.requires_grad = False
        self.adapter_.eval()

        self.lora_encoder_ = _LoRALinear(
            in_features=WIDAR_LATENT_DIM,
            out_features=WIDAR_LATENT_DIM,
            rank=self.rank,
            alpha=self.alpha,
            seed=self.seed,
        )
        self.head_ = nn.Linear(WIDAR_LATENT_DIM, N_BLOCKS)
        gen = torch.Generator().manual_seed(self.seed)
        with torch.no_grad():
            nn.init.kaiming_uniform_(self.head_.weight, generator=gen)
            nn.init.zeros_(self.head_.bias)

        with torch.no_grad():
            base_emb = self.adapter_(torch.as_tensor(mat, dtype=torch.float32))
        y_t = torch.as_tensor(y_arr, dtype=torch.long)

        trainable = [p for p in self.lora_encoder_.parameters() if p.requires_grad]
        trainable += list(self.head_.parameters())
        optimizer = optim.Adam(trainable, lr=self.learning_rate)
        loss_fn = nn.CrossEntropyLoss()

        n = base_emb.shape[0]
        bs = max(1, min(self.batch_size, n))
        self.lora_encoder_.train()
        self.head_.train()
        for _ in range(self.epochs):
            idx = torch.randperm(n)
            for s in range(0, n, bs):
                b = idx[s : s + bs]
                z = self.lora_encoder_(base_emb[b])
                logits = self.head_(z)
                loss = loss_fn(logits, y_t[b])
                optimizer.zero_grad()
                loss.backward()
                optimizer.step()
        self.lora_encoder_.eval()
        self.head_.eval()
        self._fitted = True
        return self

    def predict(self, fv: FeatureVector) -> M3Prediction:
        if (
            not self._fitted
            or self.adapter_ is None
            or self.lora_encoder_ is None
            or self.head_ is None
        ):
            raise RuntimeError("fit() 먼저 호출")
        arr = to_array(fv)
        if arr.size != self._input_dim:
            raise ValueError(
                f"FeatureVector flatten size {arr.size} != fit input_dim {self._input_dim}"
            )
        with torch.no_grad():
            x = torch.as_tensor(arr, dtype=torch.float32).unsqueeze(0)
            base_emb = self.adapter_(x)
            z = self.lora_encoder_(base_emb)
            logits = self.head_(z).squeeze(0)
            proba = torch.softmax(logits, dim=-1).cpu().numpy().astype(np.float64)
        return probs_to_prediction(
            proba,
            model_version=self.model_version,
            regime="widar_lora_finetune",
            extra_evidence={"rank": self.rank, "alpha": self.alpha},
        )
