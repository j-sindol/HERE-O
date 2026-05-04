"""One-Class SVM — sklearn OneClassSVM.

Kernel-based unsupervised novelty detection. RBF 커널 default.
Vacant 분포의 boundary 를 학습하여 boundary 밖이면 occupied 로 분류.
"""

from __future__ import annotations

from typing import Self

import numpy as np
from sklearn.svm import OneClassSVM
from sklearn.preprocessing import StandardScaler
from sklearn.pipeline import Pipeline

from ....features.store import FeatureVector

from ._base import _SklearnBase
from ..protocol import M1Prediction


MODEL_VERSION = "m1_one_class_svm_v0.1.0"


class OneClassSVMCandidate(_SklearnBase):
    """One-Class SVM novelty detector.

    Args:
        kernel: kernel type ('rbf' / 'linear' / 'poly').
        nu: support vector 비율 상한. (0, 1].
        gamma: RBF kernel gamma. 'scale' / 'auto' / float.
    """

    _unsupervised = True
    _unsupervised_only_vacant = True

    def __init__(
        self,
        *,
        kernel: str = "rbf",
        nu: float = 0.1,
        gamma: str | float = "scale",
    ):
        self.model_version = MODEL_VERSION
        self.kernel = kernel
        self.nu = nu
        self.gamma = gamma
        self._fitted = False
        self.pipeline_: Pipeline = Pipeline(
            [
                ("scaler", StandardScaler()),
                (
                    "ocsvm",
                    OneClassSVM(kernel=kernel, nu=nu, gamma=gamma),
                ),
            ]
        )

    def fit(
        self,
        X: list[FeatureVector],
        y: np.ndarray | None = None,
    ) -> Self:
        mat = self._to_matrix(X)
        mat = self._select_for_unsupervised(mat, y)
        self.pipeline_.fit(mat)
        self._fitted = True
        return self

    def predict(self, fv: FeatureVector) -> M1Prediction:
        if not self._fitted:
            raise RuntimeError("fit() 먼저 호출")
        x = self._to_row(fv)
        sk_label = int(self.pipeline_.predict(x)[0])  # 1 inlier, -1 outlier
        label = 0 if sk_label == 1 else 1
        score = float(self.pipeline_.decision_function(x)[0])
        confidence = float(1.0 / (1.0 + np.exp(score))) if label == 1 else float(
            1.0 / (1.0 + np.exp(-score))
        )
        return M1Prediction(
            label=label,
            confidence=round(confidence, 4),
            model_version=self.model_version,
            evidence={"decision_function": round(score, 6)},
        )
