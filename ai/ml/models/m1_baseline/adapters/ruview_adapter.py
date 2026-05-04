"""RuView 입력 어댑터 — feature 1D array → 128-dim contrastive embedding.

D11-b 정합:
    공통 전처리 (`build_features`) 의 결과는 변경 없이 그대로 통과시키고,
    어댑터 레이어에서만 사전학습 모델별 input dim 으로 변환한다.

본 어댑터는 smoke 범위에서 mock weight (deterministic random init) 로 동작한다.
실 RuView contrastive encoder weight (HuggingFace `ruv/ruview` model.safetensors)
가용 환경에서는 `RuViewAdapter.from_pretrained(path, input_dim)` 로 교체 가능 —
weight 파일 검증 + state_dict 로드 인터페이스만 제공 (실 weight 사용은 본 task 범위 밖).
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import torch
from torch import nn

RUVIEW_EMBEDDING_DIM = 128


class RuViewAdapter(nn.Module):
    """input_dim → 128 embedding 어댑터.

    Args:
        input_dim: `to_array(fv)` 출력 길이. fit 시점에 결정.
        seed: deterministic init 재현성.
    """

    def __init__(self, input_dim: int, *, seed: int = 42):
        super().__init__()
        if input_dim <= 0:
            raise ValueError(f"input_dim must be positive, got {input_dim}")
        self.input_dim = input_dim
        self.embedding_dim = RUVIEW_EMBEDDING_DIM

        self.proj = nn.Sequential(
            nn.Linear(input_dim, 64),
            nn.ReLU(),
            nn.Linear(64, RUVIEW_EMBEDDING_DIM),
        )

        gen = torch.Generator().manual_seed(seed)
        with torch.no_grad():
            for module in self.proj:
                if isinstance(module, nn.Linear):
                    nn.init.kaiming_uniform_(module.weight, generator=gen)
                    nn.init.zeros_(module.bias)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.proj(x)

    def encode(self, arr: np.ndarray) -> np.ndarray:
        """numpy in → numpy embedding out. (n, input_dim) 또는 (input_dim,) 모두 지원."""
        x = torch.as_tensor(arr, dtype=torch.float32)
        if x.dim() == 1:
            x = x.unsqueeze(0)
        if x.shape[-1] != self.input_dim:
            raise ValueError(
                f"input dim mismatch: expected {self.input_dim}, got {x.shape[-1]}"
            )
        with torch.no_grad():
            return self.forward(x).cpu().numpy()

    @classmethod
    def from_pretrained(
        cls,
        path: str | Path,
        input_dim: int,
        *,
        seed: int = 42,
    ) -> "RuViewAdapter":
        """사전학습 weight (state_dict) 로드.

        실 weight 가용 환경에서만 사용 — 본 task 범위에서는 인터페이스만 제공.
        파일 미존재 시 FileNotFoundError 로 명시적 실패.
        """
        path = Path(path)
        if not path.exists():
            raise FileNotFoundError(f"Pretrained weight not found: {path}")
        adapter = cls(input_dim=input_dim, seed=seed)
        state = torch.load(path, map_location="cpu", weights_only=True)
        adapter.load_state_dict(state)
        adapter.eval()
        return adapter
