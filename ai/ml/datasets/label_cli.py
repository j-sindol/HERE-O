"""세션 라벨링 CLI (typer 기반).

Source spec: docs/02-설계/AI-파이프라인.md §12-3 (SessionLabel)
용도: 라벨러가 데이터 수집 세션 시작·종료 시점에 메타 JSON을 기록.

명령:
  label start <scenario> --annotator <id> [--occupancy ...] [--posture ...]
                         [--env-motion fan -e curtain ...] [--participant a -p b]
  label end <session_id>
  label list

저장 위치: --labels-dir (기본 ./data/labels). 각 세션은 {session_id}.json.

스코프 (SP=1):
  - start / end / ended_at 시점 기록 / list만
  - Mock CSI 합성·라벨 taxonomy 확장은 2-3·2-5에서 처리
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

import typer
from pydantic import BaseModel, ConfigDict, Field

# ---------- 도메인 모델 (label_cli.py 내부 — 재사용 필요 시 schema로 분리) ----------

ScenarioLiteral = Literal[
    "S-E1",
    "S-E2a", "S-E2b", "S-E2c", "S-E2d", "S-E2e",
    "S-O1", "S-O2",
    "S-M1",
    "S-D1",
    "S-V1",
]

OccupancyLiteral = Literal["0", "1+", "unknown"]
PostureLiteral = Literal["static", "dynamic", "mixed", "none"]
EnvMotionLiteral = Literal["none", "fan", "curtain", "smoke", "ac", "heat"]


class SessionLabel(BaseModel):
    """세션 라벨 메타 (AI-파이프라인.md §12-3 정합).

    started_at만 채워진 ongoing 상태와 ended_at까지 채워진 ended 상태로 라이프사이클 분리.
    """

    model_config = ConfigDict(extra="forbid")

    session_id: str  # UUID4 hex
    scenario: ScenarioLiteral
    occupancy: OccupancyLiteral = "unknown"
    posture: PostureLiteral = "none"
    env_motion: list[EnvMotionLiteral] = Field(default_factory=list)
    participants: list[str] = Field(default_factory=list)  # 익명 ID
    annotator: str
    started_at: datetime
    ended_at: datetime | None = None


# ---------- 유틸 ----------

DEFAULT_LABELS_DIR = Path("data") / "labels"


def _session_path(labels_dir: Path, session_id: str) -> Path:
    return labels_dir / f"{session_id}.json"


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


# ---------- typer app ----------

app = typer.Typer(no_args_is_help=True, help="HERE:O 세션 라벨링 CLI (Task 2-4)")


@app.command()
def start(
    scenario: str = typer.Argument(..., help="시나리오 코드 (예: S-E1, S-O1, S-D1)"),
    annotator: str = typer.Option(..., "--annotator", "-a", help="라벨러 ID"),
    occupancy: str = typer.Option("unknown", "--occupancy", help="0 / 1+ / unknown"),
    posture: str = typer.Option("none", "--posture", help="static / dynamic / mixed / none"),
    env_motion: list[str] = typer.Option(
        None, "--env-motion", "-e", help="환경 motion (반복 가능)"
    ),
    participants: list[str] = typer.Option(
        None, "--participant", "-p", help="피험자 익명 ID (반복 가능)"
    ),
    labels_dir: Path = typer.Option(
        DEFAULT_LABELS_DIR, "--labels-dir", help="라벨 JSON 저장 디렉토리"
    ),
) -> None:
    """새 세션을 시작하고 메타 JSON을 저장한다."""
    label = SessionLabel(
        session_id=uuid.uuid4().hex,
        scenario=scenario,
        occupancy=occupancy,
        posture=posture,
        env_motion=env_motion or [],
        participants=participants or [],
        annotator=annotator,
        started_at=_utcnow(),
    )
    labels_dir.mkdir(parents=True, exist_ok=True)
    path = _session_path(labels_dir, label.session_id)
    path.write_text(label.model_dump_json(indent=2), encoding="utf-8")
    typer.echo(f"started: {label.session_id} -> {path}")


@app.command()
def end(
    session_id: str = typer.Argument(..., help="시작 시 발급된 session_id"),
    labels_dir: Path = typer.Option(
        DEFAULT_LABELS_DIR, "--labels-dir", help="라벨 JSON 저장 디렉토리"
    ),
) -> None:
    """세션 종료 — ended_at을 기록하고 저장한다."""
    path = _session_path(labels_dir, session_id)
    if not path.exists():
        typer.echo(f"error: session not found: {path}", err=True)
        raise typer.Exit(code=1)

    label = SessionLabel.model_validate_json(path.read_text(encoding="utf-8"))
    if label.ended_at is not None:
        typer.echo(
            f"error: session already ended at {label.ended_at.isoformat()}", err=True
        )
        raise typer.Exit(code=1)

    label.ended_at = _utcnow()
    path.write_text(label.model_dump_json(indent=2), encoding="utf-8")
    duration_sec = (label.ended_at - label.started_at).total_seconds()
    typer.echo(f"ended: {label.session_id} (duration {duration_sec:.0f}s)")


@app.command(name="list")
def list_sessions(
    labels_dir: Path = typer.Option(
        DEFAULT_LABELS_DIR, "--labels-dir", help="라벨 JSON 저장 디렉토리"
    ),
) -> None:
    """저장된 세션 목록을 출력한다."""
    if not labels_dir.exists():
        typer.echo(f"(no labels dir: {labels_dir})")
        return

    files = sorted(labels_dir.glob("*.json"))
    if not files:
        typer.echo(f"(no sessions in {labels_dir})")
        return

    for f in files:
        try:
            label = SessionLabel.model_validate_json(f.read_text(encoding="utf-8"))
        except Exception as e:  # noqa: BLE001
            typer.echo(f"  ! invalid: {f.name} ({e})", err=True)
            continue
        status = "ended" if label.ended_at is not None else "ongoing"
        typer.echo(
            f"{label.session_id[:8]}  {label.scenario:6}  "
            f"{label.annotator:10}  {status:7}  "
            f"{label.started_at.isoformat()[:19]}"
        )


if __name__ == "__main__":  # pragma: no cover
    app()
