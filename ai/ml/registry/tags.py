"""MLflow 표준 태그 4종.

decisions/07 §6-2 + decisions/01 D11.
필수 4종: model_family / training_regime / data_regime / pretrained_source.
"""
from __future__ import annotations

from enum import Enum

REQUIRED_TAGS: tuple[str, ...] = (
    "model_family",
    "training_regime",
    "data_regime",
    "pretrained_source",
)


class ModelFamily(str, Enum):
    GAUSSIAN = "gaussian"
    IFOREST = "iforest"
    OCSVM = "ocsvm"
    LIGHTGBM = "lightgbm"
    LSTM = "lstm"
    TCN = "tcn"
    FFT_RULE_WELCH = "fft_rule_welch"
    RUVIEW_BIQUAD = "ruview_biquad"
    RUVIEW_CONTRASTIVE = "ruview_contrastive"
    RUVIEW_PRESENCE = "ruview_presence"
    SENSEFI = "sensefi"
    WIDAR = "widar"


class TrainingRegime(str, Enum):
    FROM_SCRATCH = "from_scratch"
    ZERO_SHOT = "zero_shot"
    HEAD_FINETUNE = "head_finetune"
    FULL_FINETUNE = "full_finetune"
    LORA = "lora"
    # mock/시뮬레이션 run 전용 — 메모리 정책 "Mock CSI 사용 범위" 정합
    SMOKE = "smoke"


class DataRegime(str, Enum):
    MOCK_ONLY = "mock_only"
    PUBLIC_ONLY = "public_only"
    MOCK_PUBLIC = "mock_public"
    MOCK_PUBLIC_SELF = "mock_public_self"
    SELF_FINETUNE = "self_finetune"


class PretrainedSource(str, Enum):
    NONE = "none"
    RUVIEW_V1 = "ruview-v1"
    SENSEFI_V1 = "sensefi-v1"
    WIDAR3 = "widar3"
    MMFI = "mmfi"


_ENUM_MAP: dict[str, type[Enum]] = {
    "model_family": ModelFamily,
    "training_regime": TrainingRegime,
    "data_regime": DataRegime,
    "pretrained_source": PretrainedSource,
}


def standardize_run_tags(tags: dict[str, str]) -> dict[str, str]:
    """필수 4종 태그 + enum 값 검증 후 표준 dict 반환.

    Raises:
        ValueError: 필수 태그 누락 또는 enum 미허용 값.
    """
    missing = [k for k in REQUIRED_TAGS if k not in tags]
    if missing:
        raise ValueError(f"missing required tags: {missing}")

    out = dict(tags)
    for k, enum_cls in _ENUM_MAP.items():
        v = tags[k]
        try:
            out[k] = enum_cls(v).value
        except ValueError as exc:
            allowed = [m.value for m in enum_cls]
            raise ValueError(
                f"tag {k!r} must be one of {allowed}, got {v!r}"
            ) from exc
    return out


def apply_to_run(client, run_id: str, tags: dict[str, str]) -> dict[str, str]:
    """MLflow MlflowClient (또는 set_tag(run_id, key, value) 인터페이스 호환 객체) 에 표준 태그 set.

    Returns 표준화된 tags dict.
    """
    standardized = standardize_run_tags(tags)
    for k, v in standardized.items():
        client.set_tag(run_id, k, v)
    return standardized
