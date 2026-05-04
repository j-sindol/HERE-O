"""archive_policy.py — Active→Archive 자동 + ModelCard 갱신 + 회귀 거부 (decisions/07 §8)."""
from __future__ import annotations

from pathlib import Path

import pytest

from ml.registry.archive_policy import (
    RegressionDetected,
    detect_regression,
    promote_to_active,
    render_model_card,
    write_model_card,
)
from ml.registry.manifest import Manifest, VersionEntry, utc_now


def _seed_manifest(active="v1", metrics=None) -> Manifest:
    metrics = metrics or {"f1": 0.86, "recall": 0.91}
    return Manifest(
        model_name="M1",
        active_version=active,
        history=[
            VersionEntry(
                version=active,
                status="Production",
                promoted_at=utc_now(),
                metrics=metrics,
            )
        ],
    )


class TestPromote:
    def test_promote_first_version(self):
        m = Manifest(model_name="M1", active_version=None)
        result = promote_to_active(m, "v1", {"f1": 0.86})
        assert m.active_version == "v1"
        assert result.archived is None
        assert m.get("v1").status == "Production"

    def test_promote_archives_previous(self):
        m = _seed_manifest("v1", {"f1": 0.86})
        result = promote_to_active(m, "v2", {"f1": 0.91})
        assert m.active_version == "v2"
        assert result.archived == "v1"
        assert m.get("v1").status == "Archived"
        assert m.get("v1").archived_at is not None
        assert m.get("v2").status == "Production"

    def test_promote_records_comparison(self):
        m = _seed_manifest("v1", {"f1": 0.86, "recall": 0.91})
        result = promote_to_active(m, "v2", {"f1": 0.91, "recall": 0.94})
        assert pytest.approx(result.comparison["f1"]["delta"], rel=1e-6) == 0.05
        assert pytest.approx(
            result.comparison["recall"]["delta"], rel=1e-6
        ) == 0.03

    def test_promote_with_run_id_and_note(self):
        m = Manifest(model_name="M1", active_version=None)
        promote_to_active(
            m, "v1", {"f1": 0.86}, run_id="run-abc", note="initial baseline"
        )
        entry = m.get("v1")
        assert entry.run_id == "run-abc"
        assert entry.note == "initial baseline"


class TestRegression:
    def test_regression_detected_blocks_promotion(self):
        m = _seed_manifest("v1", {"f1": 0.86})
        with pytest.raises(RegressionDetected):
            promote_to_active(m, "v2", {"f1": 0.80})
        # state 변경 없음 — promote 거부 시 active 그대로
        assert m.active_version == "v1"
        assert m.get("v1").status == "Production"
        assert len(m.history) == 1

    def test_regression_check_can_be_disabled(self):
        m = _seed_manifest("v1", {"f1": 0.86})
        promote_to_active(
            m, "v2", {"f1": 0.80}, enforce_regression_check=False
        )
        assert m.active_version == "v2"

    def test_detect_regression_multiple_metrics(self):
        regressed = detect_regression(
            {"f1": 0.86, "recall": 0.91, "precision": 0.85},
            {"f1": 0.91, "recall": 0.88, "precision": 0.92},
        )
        # recall 만 회귀 (0.91 → 0.88)
        assert regressed == ["recall"]

    def test_loss_metric_lower_is_better(self):
        # loss 는 작을수록 좋음 — 증가하면 회귀
        regressed = detect_regression(
            {"loss": 0.20}, {"loss": 0.30}
        )
        assert "loss" in regressed

    def test_repromote_same_version_idempotent(self):
        m = _seed_manifest("v1", {"f1": 0.86})
        # 같은 버전 재 promote → 회귀 검사 skip
        promote_to_active(m, "v1", {"f1": 0.86})
        assert m.active_version == "v1"


class TestModelCard:
    def test_render_includes_active_version(self):
        m = _seed_manifest("v3", {"f1": 0.91})
        card = render_model_card(m)
        assert "M1" in card
        assert "v3" in card
        assert "f1" in card

    def test_render_includes_history_table(self):
        m = _seed_manifest("v1", {"f1": 0.86})
        promote_to_active(m, "v2", {"f1": 0.91})
        card = render_model_card(m)
        assert "Archived" in card
        assert "Production" in card

    def test_render_includes_promotion_diff(self):
        m = _seed_manifest("v1", {"f1": 0.86})
        result = promote_to_active(m, "v2", {"f1": 0.91})
        card = render_model_card(m, latest=result)
        assert "Last promotion" in card
        assert "0.05" in card  # delta

    def test_write_creates_modelcard_file(self, tmp_path: Path):
        m = _seed_manifest("v1", {"f1": 0.86})
        path = write_model_card(m, tmp_path)
        assert path.name == "M1.modelcard.md"
        assert path.exists()
        assert "Active version" in path.read_text(encoding="utf-8")
