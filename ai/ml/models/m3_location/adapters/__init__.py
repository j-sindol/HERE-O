"""M3 입력 어댑터.

RuView 어댑터는 자매 worktree m1_baseline 의 RuViewAdapter 를 그대로 reuse
(D11-b 정합 — 사전학습 모델은 어댑터 레이어만 별도). M3 sub-lane 에서는
Widar 90 sub → embedding 어댑터를 신규로 정의한다.
"""

from __future__ import annotations

from ...m1_baseline.adapters.ruview_adapter import (
    RUVIEW_EMBEDDING_DIM,
    RuViewAdapter,
)
from .widar_adapter import (
    WIDAR_LATENT_DIM,
    WIDAR_NATIVE_SUBCARRIERS,
    WidarAdapter,
)

__all__ = [
    "RUVIEW_EMBEDDING_DIM",
    "RuViewAdapter",
    "WIDAR_LATENT_DIM",
    "WIDAR_NATIVE_SUBCARRIERS",
    "WidarAdapter",
]
