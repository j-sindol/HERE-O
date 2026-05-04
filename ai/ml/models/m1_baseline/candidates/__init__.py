"""M1 재실 분류 후보 6종.

- 4 classical: Robust Gaussian / Isolation Forest / One-Class SVM / LightGBM
- 2 사전학습 RuView: zero-shot / head fine-tune
"""

from .robust_gaussian import RobustGaussianCandidate
from .isolation_forest import IsolationForestCandidate
from .one_class_svm import OneClassSVMCandidate
from .lightgbm_clf import LightGBMCandidate
from .ruview_zero_shot import RuViewZeroShotCandidate
from .ruview_head_finetune import RuViewHeadFinetuneCandidate

__all__ = [
    "RobustGaussianCandidate",
    "IsolationForestCandidate",
    "OneClassSVMCandidate",
    "LightGBMCandidate",
    "RuViewZeroShotCandidate",
    "RuViewHeadFinetuneCandidate",
]
