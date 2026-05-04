"""RuView zero-shot — presence-head 직접 적용 (fit no-op, 학습 X).

4-1 RuView 매핑:
    M1 재실 매핑 = `presence-head.json` + contrastive encoder.
    activation = MLflow 후보 매트릭스에 `zero_shot` regime 으로 진입.

본 task 는 smoke — 실 weight (HuggingFace `ruv/ruview`) 미접근 환경에서는
deterministic random init 으로 인터페이스 정합만 검증한다.
KPI 주장 X.
"""

from __future__ import annotations

from typing import Self

import numpy as np
import torch
from torch import nn

from ....features.store import FeatureVector, to_array

from ._base import _SklearnBase
from ..adapters.ruview_adapter import RUVIEW_EMBEDDING_DIM, RuViewAdapter
from ..protocol import M1Prediction


MODEL_VERSION = "m1_ruview_zero_shot_v0.1.0"


class _PresenceHead(nn.Module):
    """RuView presence-head — 128-dim embedding → binary logits.

    실 weight: `presence-head.json` (HuggingFace `ruv/ruview`).
    smoke: deterministic random init.
    """

    def __init__(
        self,
        embedding_dim: int = RUVIEW_EMBEDDING_DIM,
        *,
        seed: int = 42,
    ):
        super().__init__()
        self.fc = nn.Linear(embedding_dim, 2)
        gen = torch.Generator().manual_seed(seed)
        with torch.no_grad():
            nn.init.kaiming_uniform_(self.fc.weight, generator=gen)
            nn.init.zeros_(self.fc.bias)

    def forward(self, emb: torch.Tensor) -> torch.Tensor:
        return self.fc(emb)


class RuViewZeroShotCandidate(_SklearnBase):
    """RuView zero-shot 후보.

    fit 동작:
        학습 X. input_dim 결정 + adapter / presence-head 구성만 수행.
        데이터 분포 정합을 위해 fit 호출은 필수 (input_dim 동기화).
    """

    _unsupervised = True
    _unsupervised_only_vacant = False

    def __init__(self, *, seed: int = 42):
        self.model_version = MODEL_VERSION
        self.seed = seed
        self._fitted = False
        self._input_dim: int | None = None
        self.adapter_: RuViewAdapter | None = None
        self.head_: _PresenceHead | None = None

    def fit(
        self,
        X: list[FeatureVector],
        y: np.ndarray | None = None,
    ) -> Self:
        mat = self._to_matrix(X)
        self._input_dim = int(mat.shape[1])
        self.adapter_ = RuViewAdapter(input_dim=self._input_dim, seed=self.seed)
        self.adapter_.eval()
        self.head_ = _PresenceHead(seed=self.seed)
        self.head_.eval()
        self._fitted = True
        return self

    def predict(self, fv: FeatureVector) -> M1Prediction:
        if not self._fitted:
            raise RuntimeError(
                "fit() 먼저 호출 (zero-shot 도 input_dim 결정에 fit 필요)"
            )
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
                "regime": "zero_shot",
            },
        )
