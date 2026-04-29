"""Feature Store boundary — 모델 후보 공통 feature entry.

본 모듈은 학습/평가 결과를 포함하지 않는다. Refactor/boundary 한정.
3-2 `extract_features` 출력을 모델 후보 공통 schema(`FeatureVector`)로 정규화한다.

NOTE — to_array() 동작 한계:
    `to_array(fv)`는 *현재 존재(present)*하는 feature만 평탄화한다.
    phase 유무 또는 입력 shape 조건에 따라 일부 카테고리가 부재하면 길이가 달라진다.
    동일 feature set(동일 입력 shape/옵션 조합)에 대해서만 결정적·일관된 길이가 보장된다.

    모델 입력 고정 길이/placeholder fill/normalization은 본 task 범위 밖이며,
    후속 FeatureSpec/normalization task에서 별도로 다룬다.
"""

from __future__ import annotations

from typing import TypedDict

import numpy as np

from .extract import extract_features


class FeatureVector(TypedDict, total=False):
    """모델 후보가 동일 entry로 받는 feature schema.

    내부 카테고리는 `extract_features` 출력과 1:1 매핑.
    `total=False` — 일부 카테고리는 입력 조건에 따라 부재 가능.
    """

    amplitude_stats: dict[str, np.ndarray]
    phase_diff: dict[str, np.ndarray]
    bandpower: dict[str, np.ndarray]
    breathing: dict[str, np.ndarray]
    cross_link_corr: np.ndarray
    stability: dict[str, np.ndarray]


_CATEGORY_ORDER: tuple[str, ...] = (
    "amplitude_stats",
    "phase_diff",
    "bandpower",
    "breathing",
    "cross_link_corr",
    "stability",
)

_SUBKEY_ORDER: dict[str, tuple[str, ...]] = {
    "amplitude_stats": ("mean", "var", "skew", "kurt"),
    "phase_diff": (
        "subcarrier_diff_mean",
        "subcarrier_diff_std",
        "frame_diff_rms",
        "frame_diff_std",
    ),
    "breathing": ("peak_freq", "peak_power", "band_power_ratio"),
    "stability": ("rolling_var_mean", "avg_run_length_below_p25"),
}


def build_features(
    amplitude: np.ndarray,
    phase: np.ndarray | None = None,
    *,
    fs: float,
    breathing_band: tuple[float, float] = (0.1, 0.5),
    psd_bands: list[tuple[float, float]] | None = None,
    rolling_window: int = 16,
) -> FeatureVector:
    """모든 모델 후보의 단일 feature entry.

    내부 구현: `extract_features()` 호출 결과를 FeatureVector로 정규화.
    현 단계에서는 thin wrapper. 향후 normalization/scaling/selection은 본 boundary에서 추가.

    입력 mutate 금지(`extract_features`가 이미 보장).

    Args:
        amplitude: shape (T,) or (T, S)
        phase:     amplitude와 동일 shape 또는 None
        fs:        샘플링 주파수 (Hz)
        breathing_band: 호흡 후보 대역
        psd_bands: 추가 PSD bandpower 적분 구간 리스트
        rolling_window: stability rolling window

    Returns:
        FeatureVector — 입력 조건에 따라 일부 카테고리가 부재할 수 있음.
    """
    raw = extract_features(
        amplitude,
        phase=phase,
        fs=fs,
        breathing_band=breathing_band,
        psd_bands=psd_bands,
        rolling_window=rolling_window,
    )
    fv: FeatureVector = {}
    for cat in _CATEGORY_ORDER:
        if cat in raw:
            fv[cat] = raw[cat]  # type: ignore[literal-required]
    return fv


def to_array(fv: FeatureVector) -> np.ndarray:
    """현재 FeatureVector에 *존재(present)*하는 feature만 평탄화한 1D float64 array.

    **본 함수는 모델 입력 고정 길이를 보장하지 않는다.**
    - phase 미제공 시 `phase_diff` 카테고리 부재 → 길이 감소
    - 입력 shape 조건에 따라 `cross_link_corr` 부재 가능 → 길이 변동
    - 카테고리 단위 누락이 발생하면 그만큼 길이가 줄어든다.

    동일 feature set(동일 입력 shape/옵션으로 만든 FeatureVector)에 대해서만
    결정적·일관된 길이와 key 순서가 보장된다.

    고정 길이 모델 입력(placeholder fill / FeatureSpec / normalization)은
    후속 task에서 별도로 다룬다.

    key 순서:
        - 카테고리: `_CATEGORY_ORDER` 고정
        - 서브키: `_SUBKEY_ORDER` 등록 카테고리는 등록 순서, 미등록 카테고리는 lex order
        - bandpower와 같은 dynamic-key 카테고리는 lex sorted band 순서
    """
    parts: list[np.ndarray] = []
    for cat in _CATEGORY_ORDER:
        if cat not in fv:
            continue
        value = fv[cat]  # type: ignore[literal-required]
        if isinstance(value, np.ndarray):
            parts.append(np.atleast_1d(value).astype(np.float64, copy=False).ravel())
            continue
        if not isinstance(value, dict):
            continue
        sub_order = _SUBKEY_ORDER.get(cat) or tuple(sorted(value.keys()))
        for sub in sub_order:
            if sub not in value:
                continue
            parts.append(
                np.atleast_1d(np.asarray(value[sub], dtype=np.float64)).ravel()
            )
    if not parts:
        return np.empty(0, dtype=np.float64)
    return np.concatenate(parts)
