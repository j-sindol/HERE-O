"""M3 위치 추정 후보 모듈 (방 안 9 block, R14 M14-C).

Sprint 2 Training Kickoff (3-9) — smoke 범위, KPI 주장 X.
학습·KPI 주장은 Sprint 3 (3-10)에서 데이터 게이트 통과 후.

후보 5+1종:
  - LightGBM 9-class (supervised multiclass)
  - kNN 9-class
  - RuView contrastive 128-dim + MLP head
  - RuView contrastive 128-dim + kNN head
  - (Stretch) Widar 90→52 어댑터 + LoRA 학습 head

Protocol(`m1_baseline.protocol.M3Candidate`)은 자매 worktree epic3 (3-5) 에서
정의된 통합 인터페이스를 그대로 reuse — checklist §3 (b) 시나리오 1.
"""

from __future__ import annotations

from ..m1_baseline.protocol import M3Candidate, M3Prediction

from .candidates.lightgbm_9class import LightGBM9ClassCandidate
from .candidates.knn_9class import KNN9ClassCandidate
from .candidates.ruview_mlp_head import RuViewMLPHeadCandidate
from .candidates.ruview_knn_head import RuViewKNNHeadCandidate
from .candidates.widar_lora import WidarLoRACandidate

N_BLOCKS = 9

__all__ = [
    "N_BLOCKS",
    "M3Candidate",
    "M3Prediction",
    "LightGBM9ClassCandidate",
    "KNN9ClassCandidate",
    "RuViewMLPHeadCandidate",
    "RuViewKNNHeadCandidate",
    "WidarLoRACandidate",
]
