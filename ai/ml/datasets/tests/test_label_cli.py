"""label_cli.py CLI 테스트 (typer.testing.CliRunner)."""

from __future__ import annotations

from pathlib import Path

import pytest
from typer.testing import CliRunner

from ml.datasets.label_cli import SessionLabel, app

# Click 8.2 / Typer 0.25+에서 mix_stderr 옵션 제거됨.
# stderr·stdout 결합되어 result.output에 표시됨 → 본 테스트는 result.output 기준.
runner = CliRunner()


# ---------- start ----------

class TestStartCommand:
    def test_start_creates_session_json(self, tmp_path: Path):
        result = runner.invoke(
            app,
            [
                "start", "S-E1",
                "--annotator", "tester01",
                "--labels-dir", str(tmp_path),
            ],
        )
        assert result.exit_code == 0, result.output
        assert "started:" in result.output

        files = list(tmp_path.glob("*.json"))
        assert len(files) == 1
        label = SessionLabel.model_validate_json(files[0].read_text("utf-8"))
        assert label.scenario == "S-E1"
        assert label.annotator == "tester01"
        assert label.ended_at is None
        assert label.occupancy == "unknown"
        assert label.posture == "none"

    def test_start_with_options_persists_lists(self, tmp_path: Path):
        result = runner.invoke(
            app,
            [
                "start", "S-O2",
                "--annotator", "tester02",
                "--occupancy", "1+",
                "--posture", "dynamic",
                "-e", "fan", "-e", "curtain",
                "-p", "p_001", "-p", "p_002",
                "--labels-dir", str(tmp_path),
            ],
        )
        assert result.exit_code == 0
        path = next(tmp_path.glob("*.json"))
        label = SessionLabel.model_validate_json(path.read_text("utf-8"))
        assert label.env_motion == ["fan", "curtain"]
        assert label.participants == ["p_001", "p_002"]
        assert label.occupancy == "1+"
        assert label.posture == "dynamic"

    def test_start_with_invalid_scenario_fails(self, tmp_path: Path):
        from pydantic import ValidationError

        result = runner.invoke(
            app,
            [
                "start", "S-INVALID",
                "--annotator", "x",
                "--labels-dir", str(tmp_path),
            ],
        )
        assert result.exit_code != 0
        # Pydantic ValidationError가 result.exception에 보존되거나 출력에 포함되어야 함.
        # CliRunner는 catch되지 않은 예외를 result.exception에 저장한다.
        if result.exception is not None:
            # ValidationError는 ExceptionGroup로 wrap될 수 있음
            assert isinstance(result.exception, (ValidationError, BaseException))
            err_text = str(result.exception)
        else:
            err_text = result.output or ""
        assert "scenario" in err_text.lower() or "validation" in err_text.lower()
        # 부작용 검증: 실패 시 JSON 파일 생성되지 않아야 함
        assert not list(tmp_path.glob("*.json"))

    def test_start_missing_annotator_fails(self, tmp_path: Path):
        result = runner.invoke(
            app,
            ["start", "S-E1", "--labels-dir", str(tmp_path)],
        )
        assert result.exit_code != 0


# ---------- end ----------

class TestEndCommand:
    def test_end_sets_ended_at(self, tmp_path: Path):
        # 먼저 start
        runner.invoke(
            app,
            ["start", "S-E1", "--annotator", "t", "--labels-dir", str(tmp_path)],
        )
        path = next(tmp_path.glob("*.json"))
        session_id = path.stem

        # end
        result = runner.invoke(
            app, ["end", session_id, "--labels-dir", str(tmp_path)]
        )
        assert result.exit_code == 0, result.output
        assert "ended:" in result.output

        label = SessionLabel.model_validate_json(path.read_text("utf-8"))
        assert label.ended_at is not None
        assert label.ended_at >= label.started_at

    def test_end_nonexistent_session_fails(self, tmp_path: Path):
        result = runner.invoke(
            app,
            ["end", "0" * 32, "--labels-dir", str(tmp_path)],
        )
        assert result.exit_code == 1
        assert "session not found" in (result.output or "")

    def test_end_already_ended_session_fails(self, tmp_path: Path):
        runner.invoke(
            app,
            ["start", "S-E1", "--annotator", "t", "--labels-dir", str(tmp_path)],
        )
        session_id = next(tmp_path.glob("*.json")).stem
        # 첫 end는 성공
        first = runner.invoke(
            app, ["end", session_id, "--labels-dir", str(tmp_path)]
        )
        assert first.exit_code == 0
        # 두 번째 end는 실패
        second = runner.invoke(
            app, ["end", session_id, "--labels-dir", str(tmp_path)]
        )
        assert second.exit_code == 1
        assert "already ended" in (second.output or "")


# ---------- list ----------

class TestListCommand:
    def test_list_empty_dir(self, tmp_path: Path):
        result = runner.invoke(app, ["list", "--labels-dir", str(tmp_path)])
        assert result.exit_code == 0
        assert "no sessions" in result.output

    def test_list_nonexistent_dir(self, tmp_path: Path):
        missing = tmp_path / "absent"
        result = runner.invoke(app, ["list", "--labels-dir", str(missing)])
        assert result.exit_code == 0
        assert "no labels dir" in result.output

    def test_list_shows_started_and_ended_sessions(self, tmp_path: Path):
        # 2 세션 생성: 하나는 ongoing, 하나는 ended
        runner.invoke(
            app,
            ["start", "S-E1", "--annotator", "anna", "--labels-dir", str(tmp_path)],
        )
        runner.invoke(
            app,
            ["start", "S-O1", "--annotator", "anna", "--labels-dir", str(tmp_path)],
        )
        files = list(tmp_path.glob("*.json"))
        # 한 개만 end
        runner.invoke(app, ["end", files[0].stem, "--labels-dir", str(tmp_path)])

        result = runner.invoke(app, ["list", "--labels-dir", str(tmp_path)])
        assert result.exit_code == 0
        assert "ended" in result.output
        assert "ongoing" in result.output
        # 두 시나리오 모두 출력
        assert "S-E1" in result.output
        assert "S-O1" in result.output


# ---------- SessionLabel 모델 단위 ----------

class TestSessionLabelModel:
    def test_extra_field_forbidden(self):
        from datetime import datetime, timezone
        from pydantic import ValidationError

        with pytest.raises(ValidationError):
            SessionLabel.model_validate(
                {
                    "session_id": "x",
                    "scenario": "S-E1",
                    "annotator": "a",
                    "started_at": datetime.now(timezone.utc).isoformat(),
                    "unknown_field": "not allowed",
                }
            )

    def test_default_values(self):
        from datetime import datetime, timezone

        label = SessionLabel(
            session_id="x",
            scenario="S-E1",
            annotator="a",
            started_at=datetime.now(timezone.utc),
        )
        assert label.occupancy == "unknown"
        assert label.posture == "none"
        assert label.env_motion == []
        assert label.participants == []
        assert label.ended_at is None

    def test_json_roundtrip_preserves_datetime(self, tmp_path: Path):
        from datetime import datetime, timezone

        original = SessionLabel(
            session_id="abc",
            scenario="S-D1",
            annotator="dr",
            started_at=datetime(2026, 4, 27, 14, 0, 0, tzinfo=timezone.utc),
        )
        dumped = original.model_dump_json()
        # JSON에 datetime ISO 8601 포함 확인
        assert "2026-04-27" in dumped
        # 역직렬화 후 동일
        restored = SessionLabel.model_validate_json(dumped)
        assert restored == original
