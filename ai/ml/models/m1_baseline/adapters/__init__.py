"""사전학습 모델 입력 어댑터.

D11-b 정합 — 공통 전처리 (`ai/ml/features/store.py:build_features`) 단일 entry,
사전학습 모델은 입력 어댑터 레이어만 별도.
"""

from .ruview_adapter import RUVIEW_EMBEDDING_DIM, RuViewAdapter

__all__ = ["RuViewAdapter", "RUVIEW_EMBEDDING_DIM"]
