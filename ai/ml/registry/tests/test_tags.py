"""tags.py — MLflow 표준 태그 4종 (decisions/07 §6-2)."""
from __future__ import annotations

import pytest

from ml.registry.tags import REQUIRED_TAGS, apply_to_run, standardize_run_tags


def _valid_tags() -> dict[str, str]:
    return {
        "model_family": "lightgbm",
        "training_regime": "from_scratch",
        "data_regime": "mock_only",
        "pretrained_source": "none",
    }


class TestStandardize:
    def test_required_keys_present(self):
        # REQUIRED_TAGS 표준 4종 확인
        assert set(REQUIRED_TAGS) == {
            "model_family",
            "training_regime",
            "data_regime",
            "pretrained_source",
        }

    def test_all_required_present(self):
        out = standardize_run_tags(_valid_tags())
        assert out == _valid_tags()

    def test_extra_tags_preserved(self):
        tags = {**_valid_tags(), "user": "jylee", "git_sha": "abc123"}
        out = standardize_run_tags(tags)
        assert out["user"] == "jylee"
        assert out["git_sha"] == "abc123"

    def test_missing_tag_rejected(self):
        tags = _valid_tags()
        del tags["pretrained_source"]
        with pytest.raises(ValueError, match="missing required tags"):
            standardize_run_tags(tags)

    def test_invalid_enum_value_rejected(self):
        tags = {**_valid_tags(), "model_family": "xgboost"}
        with pytest.raises(ValueError, match="model_family"):
            standardize_run_tags(tags)

    def test_smoke_regime_allowed(self):
        # mock 시뮬레이션 run 정책 (메모리: Mock CSI 사용 범위)
        tags = {**_valid_tags(), "training_regime": "smoke"}
        out = standardize_run_tags(tags)
        assert out["training_regime"] == "smoke"


class _FakeMlflowClient:
    def __init__(self):
        self.calls: list[tuple[str, str, str]] = []

    def set_tag(self, run_id: str, key: str, value: str) -> None:
        self.calls.append((run_id, key, value))


def test_apply_to_run_calls_set_tag_for_each():
    client = _FakeMlflowClient()
    standardized = apply_to_run(client, "run-001", _valid_tags())
    assert standardized == _valid_tags()
    assert len(client.calls) == 4
    keys = {c[1] for c in client.calls}
    assert keys == set(REQUIRED_TAGS)
