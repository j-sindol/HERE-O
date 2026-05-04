"""M1 재실 분류 baseline 후보 모듈.

Sprint 2 Training Kickoff (3-5) — smoke 범위, KPI 주장 X.
학습·KPI 주장은 Sprint 3 (3-6)에서 데이터 게이트 통과 후.

후보 6종:
  - Robust Gaussian / Isolation Forest / One-Class SVM (unsupervised)
  - LightGBM (supervised binary)
  - RuView presence-head (zero-shot / head fine-tune)

Protocol(`m1_baseline.protocol.M1Candidate`)은 자매 worktree epic3_m3 (M3 3-9)에서
동일 reuse 가능한 일반화 인터페이스.
"""

from __future__ import annotations

from .protocol import M1Candidate, M1Prediction
from .candidates.robust_gaussian import RobustGaussianCandidate
from .candidates.isolation_forest import IsolationForestCandidate
from .candidates.one_class_svm import OneClassSVMCandidate
from .candidates.lightgbm_clf import LightGBMCandidate
from .candidates.ruview_zero_shot import RuViewZeroShotCandidate
from .candidates.ruview_head_finetune import RuViewHeadFinetuneCandidate

__all__ = [
    "M1Candidate",
    "M1Prediction",
    "RobustGaussianCandidate",
    "IsolationForestCandidate",
    "OneClassSVMCandidate",
    "LightGBMCandidate",
    "RuViewZeroShotCandidate",
    "RuViewHeadFinetuneCandidate",
]
