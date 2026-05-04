"""run_naming.py — Run 명명 builder/validator (decisions/07 §6)."""
from __future__ import annotations

from datetime import date

import pytest

from ml.registry.run_naming import RunName, is_valid


class TestBuild:
    def test_build_basic(self):
        rn = RunName.build(
            model="M1",
            family="lightgbm",
            regime="from-scratch",
            data="mock",
            trial=1,
            run_date=date(2026, 5, 8),
        )
        assert str(rn) == "M1_2026-05-08_lightgbm_from-scratch_mock_v1"

    def test_build_uses_today_when_date_missing(self):
        rn = RunName.build(
            model="M2", family="lstm", regime="lora", data="public", trial=3
        )
        assert rn.trial == "v3"
        assert len(rn.date) == 10  # YYYY-MM-DD

    def test_build_invalid_model_rejected(self):
        with pytest.raises(ValueError, match="model"):
            RunName.build(
                model="M9", family="lightgbm", regime="from-scratch",
                data="mock", trial=1, run_date=date(2026, 5, 8),
            )

    def test_build_uppercase_family_rejected(self):
        with pytest.raises(ValueError, match="family"):
            RunName.build(
                model="M1", family="LightGBM", regime="from-scratch",
                data="mock", trial=1, run_date=date(2026, 5, 8),
            )


class TestParse:
    def test_parse_round_trip(self):
        original = "M3_2026-05-10_ruview-contrastive_lora_mock-public-self_v2"
        rn = RunName.parse(original)
        assert rn.model == "M3"
        assert rn.date == "2026-05-10"
        assert rn.family == "ruview-contrastive"
        assert rn.regime == "lora"
        assert rn.data == "mock-public-self"
        assert rn.trial == "v2"
        assert str(rn) == original

    @pytest.mark.parametrize(
        "bad",
        [
            "test_run_2",
            "final_v3",
            "M1_2026-13-01_x_y_z_v1",  # invalid month
            "M1_2026-05-08_lightgbm_from_scratch_mock_v1",  # underscore in regime forbidden by segment regex
            "m1_2026-05-08_x_y_z_v1",  # lowercase model
            "M1_2026-05-08_x_y_z_1",  # missing v prefix
        ],
    )
    def test_invalid_names_rejected(self, bad):
        assert is_valid(bad) is False
        with pytest.raises(ValueError):
            RunName.parse(bad)
