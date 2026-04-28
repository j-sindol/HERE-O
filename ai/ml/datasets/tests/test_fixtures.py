"""Mock 시나리오 fixture 재현성 테스트 (Task 2-5).

DoD:
  - 4 시나리오 fixture 1건씩 (empty / breathing / motion / env_noise) 존재 + 유효
  - 동일 seed → 동일 출력 (regenerate vs fixture 비교)
"""

from __future__ import annotations

import json

import pytest

from ml.datasets.fixtures import (
    FIXTURE_N_FRAMES,
    FIXTURE_SAMPLE_RATE_HZ,
    FIXTURE_SEED,
    FIXTURE_START_TIMESTAMP_MS,
    FIXTURE_SUBCARRIER_COUNT,
    FIXTURES_DIR,
    fixture_path,
    load,
    load_frames,
)
from ml.datasets.mock_generator import VALID_SCENARIOS, MockCSIGenerator
from ml.datasets.schema_input import CSIFrame


# ---------- 1. fixture 파일 존재·구조 ----------

class TestFixtureFiles:
    @pytest.mark.parametrize("scenario", VALID_SCENARIOS)
    def test_each_scenario_fixture_exists(self, scenario):
        path = fixture_path(scenario)
        assert path.exists(), f"missing fixture: {path}"
        assert path.suffix == ".json"

    @pytest.mark.parametrize("scenario", VALID_SCENARIOS)
    def test_fixture_has_required_top_level_keys(self, scenario):
        data = load(scenario)
        for key in (
            "scenario",
            "seed",
            "n_frames",
            "sample_rate_hz",
            "subcarrier_count",
            "start_timestamp_ms",
            "frames",
        ):
            assert key in data, f"missing key '{key}' in {scenario}.json"

    @pytest.mark.parametrize("scenario", VALID_SCENARIOS)
    def test_fixture_metadata_matches_constants(self, scenario):
        data = load(scenario)
        assert data["scenario"] == scenario
        assert data["seed"] == FIXTURE_SEED
        assert data["n_frames"] == FIXTURE_N_FRAMES
        assert data["sample_rate_hz"] == FIXTURE_SAMPLE_RATE_HZ
        assert data["subcarrier_count"] == FIXTURE_SUBCARRIER_COUNT
        assert data["start_timestamp_ms"] == FIXTURE_START_TIMESTAMP_MS
        assert len(data["frames"]) == FIXTURE_N_FRAMES

    def test_only_four_fixture_files_exist(self):
        """디렉토리에 4개 시나리오 JSON만 존재 (실수로 생긴 stale fixture 차단)."""
        json_files = sorted(p.name for p in FIXTURES_DIR.glob("*.json"))
        expected = sorted(f"{s}.json" for s in VALID_SCENARIOS)
        assert json_files == expected


# ---------- 2. CSIFrame 검증 통과 ----------

class TestFixtureValidity:
    @pytest.mark.parametrize("scenario", VALID_SCENARIOS)
    def test_load_frames_pydantic_validation(self, scenario):
        frames = load_frames(scenario)
        assert len(frames) == FIXTURE_N_FRAMES
        for f in frames:
            assert isinstance(f, CSIFrame)
            assert len(f.amplitude) == f.subcarrier_count == FIXTURE_SUBCARRIER_COUNT
            assert len(f.phase) == f.subcarrier_count

    @pytest.mark.parametrize("scenario", VALID_SCENARIOS)
    def test_timestamps_strictly_increasing(self, scenario):
        frames = load_frames(scenario)
        ts = [f.timestamp_ms for f in frames]
        assert ts == sorted(ts)
        assert len(set(ts)) == len(ts)


# ---------- 3. 재현성 (핵심 DoD) ----------

class TestReproducibility:
    """동일 seed로 재생성 시 fixture와 정확히 동일해야 한다.
    회귀 (mock_generator 변경, RNG state 변경, default 파라미터 변경 등) 즉시 감지.
    """

    @pytest.mark.parametrize("scenario", VALID_SCENARIOS)
    def test_regenerate_matches_fixture(self, scenario):
        data = load(scenario)
        gen = MockCSIGenerator(
            subcarrier_count=data["subcarrier_count"],
            sample_rate_hz=data["sample_rate_hz"],
            seed=data["seed"],
        )
        regenerated = gen.generate(
            scenario,
            n_frames=data["n_frames"],
            start_timestamp_ms=data["start_timestamp_ms"],
        )
        # CSIFrame 인스턴스 → JSON dump → fixture frames 와 동치
        regen_dump = [f.model_dump(mode="json") for f in regenerated]
        assert regen_dump == data["frames"], (
            f"fixture {scenario}.json out of sync with mock_generator. "
            f"Re-run `uv run python -m ml.datasets.fixtures.generate` "
            f"if MockCSIGenerator changed intentionally."
        )

    @pytest.mark.parametrize("scenario", VALID_SCENARIOS)
    def test_loaded_frames_equal_regenerated(self, scenario):
        """Pydantic 인스턴스 단위로 비교 (model_dump 동치)."""
        loaded = load_frames(scenario)
        gen = MockCSIGenerator(
            subcarrier_count=FIXTURE_SUBCARRIER_COUNT,
            sample_rate_hz=FIXTURE_SAMPLE_RATE_HZ,
            seed=FIXTURE_SEED,
        )
        regenerated = gen.generate(
            scenario,
            n_frames=FIXTURE_N_FRAMES,
            start_timestamp_ms=FIXTURE_START_TIMESTAMP_MS,
        )
        assert len(loaded) == len(regenerated)
        for a, b in zip(loaded, regenerated):
            assert a.model_dump() == b.model_dump()


# ---------- 4. load() 인터페이스 ----------

class TestLoadHelper:
    def test_load_invalid_scenario_rejected(self):
        with pytest.raises(ValueError, match="scenario"):
            load("invalid")  # type: ignore[arg-type]

    def test_load_missing_file_raises(self, tmp_path, monkeypatch):
        # FIXTURES_DIR 가짜 경로로 바꿔서 누락 케이스 검증
        from ml.datasets import fixtures as fix_module

        fake_dir = tmp_path / "absent"
        fake_dir.mkdir()
        monkeypatch.setattr(fix_module, "FIXTURES_DIR", fake_dir)
        with pytest.raises(FileNotFoundError, match="fixture not found"):
            fix_module.load("empty")

    def test_load_returns_dict(self):
        data = load("empty")
        assert isinstance(data, dict)
        assert isinstance(data["frames"], list)

    def test_load_frames_returns_list_of_csi_frames(self):
        frames = load_frames("empty")
        assert all(isinstance(f, CSIFrame) for f in frames)


# ---------- 5. JSON 직렬화 안정성 (회귀 보호) ----------

class TestJsonStability:
    @pytest.mark.parametrize("scenario", VALID_SCENARIOS)
    def test_json_can_be_parsed(self, scenario):
        path = fixture_path(scenario)
        # 빈 파일 / 손상 검사
        text = path.read_text(encoding="utf-8")
        assert text.strip().startswith("{")
        # JSON 파싱 정상
        json.loads(text)
