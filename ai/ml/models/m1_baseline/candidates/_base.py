"""후보 공통 베이스 — pickle save/load + FeatureVector 행렬 변환.

각 후보는 본 베이스를 상속하고 `_make_estimator()` / `predict()` 구현.
"""

from __future__ import annotations

import pickle
from pathlib import Path
from typing import Self

import numpy as np

from ....features.store import FeatureVector, to_array


class _SklearnBase:
    """sklearn estimator wrapper 공통 베이스.

    하위 클래스에서 `__init__` 으로 `self._estimator` 를 sklearn 객체로 세팅하고,
    필요 시 `_unsupervised_only_vacant=True` (default) 로 둬서 `y` 제공 시
    `y == 0` 샘플만으로 학습한다.
    """

    model_version: str = "base_v0"
    _unsupervised: bool = True
    _unsupervised_only_vacant: bool = True

    # ---------- 직렬화 ----------

    def save(self, path: str | Path) -> None:
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "wb") as f:
            pickle.dump(self, f)

    @classmethod
    def load(cls, path: str | Path) -> Self:
        with open(path, "rb") as f:
            obj = pickle.load(f)
        if not isinstance(obj, cls):
            raise TypeError(
                f"Loaded object is {type(obj).__name__}, expected {cls.__name__}"
            )
        return obj

    # ---------- 입력 변환 ----------

    @staticmethod
    def _to_matrix(X: list[FeatureVector]) -> np.ndarray:
        """list[FeatureVector] → (n_samples, n_features) float64 행렬.

        `to_array` 의 결정성 가정 (동일 입력 shape/옵션 → 동일 길이) 에 의존한다.
        길이가 어긋나면 명시적으로 ValueError.
        """
        if len(X) == 0:
            raise ValueError("Empty FeatureVector list")
        rows = [to_array(fv) for fv in X]
        first_len = rows[0].size
        if first_len == 0:
            raise ValueError("FeatureVector flattens to empty array")
        for i, r in enumerate(rows):
            if r.size != first_len:
                raise ValueError(
                    f"FeatureVector length mismatch at index {i}: "
                    f"{r.size} vs expected {first_len}. "
                    "동일 입력 shape/옵션으로 build_features 호출 필요."
                )
        return np.stack(rows, axis=0)

    @staticmethod
    def _to_row(fv: FeatureVector) -> np.ndarray:
        arr = to_array(fv)
        if arr.size == 0:
            raise ValueError("FeatureVector flattens to empty array")
        return arr.reshape(1, -1)

    # ---------- 학습 ----------

    def _select_for_unsupervised(
        self,
        X: np.ndarray,
        y: np.ndarray | None,
    ) -> np.ndarray:
        """unsupervised 후보용 — y 제공 시 vacant(label=0) 만 추려 반환."""
        if not self._unsupervised_only_vacant or y is None:
            return X
        y_arr = np.asarray(y).ravel()
        if y_arr.size != X.shape[0]:
            raise ValueError(
                f"y length {y_arr.size} != X rows {X.shape[0]}"
            )
        mask = y_arr == 0
        if mask.sum() == 0:
            raise ValueError(
                "Unsupervised one-class fit needs at least one vacant (y == 0) sample"
            )
        return X[mask]
