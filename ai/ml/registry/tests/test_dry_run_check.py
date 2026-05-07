"""dry_run_check 단위 테스트 — promote 호출 없이 격리 정책 검증.

reassignment_2026-05-06 + S14P31A206-493 산출물의 핵심 가드 — Production
이 한 번이라도 active 로 잡히면 FAIL 을 반드시 내야 한다.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from ml.registry.dry_run_check import (
    QUARANTINED_MODELS,
    main,
    run_check,
)
from ml.registry.manifest import Manifest, VersionEntry


def _write_manifest(
    manifest_dir: Path, model_name: str, active: str | None,
    history: list[VersionEntry] | None = None,
) -> Path:
    manifest_dir.mkdir(parents=True, exist_ok=True)
    m = Manifest(
        model_name=model_name,
        active_version=active,
        history=history or [],
    )
    path = manifest_dir / f"{model_name}.manifest.json"
    m.save(path)
    return path


# ---------- happy path ----------

def test_run_check_no_manifests_returns_pass(tmp_path: Path) -> None:
    """manifest 파일이 모두 부재 → 격리 정책 충족."""
    report = run_check(tmp_path)
    assert report["overall"] == "PASS"
    assert all(r["policy_status"] == "OK" for r in report["results"])
    assert all(not r["manifest_exists"] for r in report["results"])
    assert {r["model"] for r in report["results"]} == set(QUARANTINED_MODELS)


def test_run_check_manifest_no_active_returns_pass(tmp_path: Path) -> None:
    """manifest 존재하지만 active_version=None / Production 0건 → PASS."""
    _write_manifest(tmp_path, "m1_baseline", active=None)
    _write_manifest(tmp_path, "m3_location", active=None)

    report = run_check(tmp_path)
    assert report["overall"] == "PASS"
    for r in report["results"]:
        assert r["manifest_exists"]
        assert r["active_version"] is None
        assert r["production_versions"] == []
        assert r["policy_status"] == "OK"


def test_run_check_archived_only_returns_pass(tmp_path: Path) -> None:
    """history 가 모두 Archived → active 없음 → PASS."""
    history = [
        VersionEntry(
            version="v1",
            status="Archived",
            promoted_at="2025-01-01T00:00:00Z",
            metrics={"f1": 0.8},
            archived_at="2025-02-01T00:00:00Z",
        )
    ]
    _write_manifest(tmp_path, "m1_baseline", active=None, history=history)

    report = run_check(tmp_path)
    m1_result = next(r for r in report["results"] if r["model"] == "m1_baseline")
    assert m1_result["policy_status"] == "OK"
    assert m1_result["history_count"] == 1
    assert m1_result["production_versions"] == []


# ---------- violation path ----------

def test_run_check_active_set_returns_fail(tmp_path: Path) -> None:
    """active_version 이 설정됨 → 격리 정책 위반 → FAIL."""
    history = [
        VersionEntry(
            version="v1",
            status="Production",
            promoted_at="2026-05-01T00:00:00Z",
            metrics={"f1": 0.9},
        )
    ]
    _write_manifest(tmp_path, "m1_baseline", active="v1", history=history)

    report = run_check(tmp_path)
    assert report["overall"] == "FAIL"
    m1_result = next(r for r in report["results"] if r["model"] == "m1_baseline")
    assert m1_result["policy_status"] == "VIOLATION"
    assert m1_result["active_version"] == "v1"
    assert m1_result["production_versions"] == ["v1"]


def test_run_check_m3_violation_only_still_fails(tmp_path: Path) -> None:
    """M1 OK 라도 M3 가 violation 이면 overall FAIL."""
    _write_manifest(tmp_path, "m1_baseline", active=None)
    history = [
        VersionEntry(
            version="v2",
            status="Production",
            promoted_at="2026-05-02T00:00:00Z",
            metrics={"block_top1": 0.55},
        )
    ]
    _write_manifest(tmp_path, "m3_location", active="v2", history=history)

    report = run_check(tmp_path)
    assert report["overall"] == "FAIL"
    m1_result = next(r for r in report["results"] if r["model"] == "m1_baseline")
    m3_result = next(r for r in report["results"] if r["model"] == "m3_location")
    assert m1_result["policy_status"] == "OK"
    assert m3_result["policy_status"] == "VIOLATION"


# ---------- CLI / main ----------

def test_main_pass_exits_zero(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    rc = main(["--manifest-dir", str(tmp_path)])
    captured = capsys.readouterr()
    assert rc == 0
    parsed = json.loads(captured.out)
    assert parsed["overall"] == "PASS"


def test_main_violation_exits_two(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    history = [
        VersionEntry(
            version="v9",
            status="Production",
            promoted_at="2026-05-03T00:00:00Z",
            metrics={"f1": 0.95},
        )
    ]
    _write_manifest(tmp_path, "m1_baseline", active="v9", history=history)

    rc = main(["--manifest-dir", str(tmp_path)])
    captured = capsys.readouterr()
    assert rc == 2
    parsed = json.loads(captured.out)
    assert parsed["overall"] == "FAIL"
    assert "FAIL" in captured.err


def test_main_allow_violation_exits_zero(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    history = [
        VersionEntry(
            version="v9",
            status="Production",
            promoted_at="2026-05-03T00:00:00Z",
            metrics={"f1": 0.95},
        )
    ]
    _write_manifest(tmp_path, "m1_baseline", active="v9", history=history)

    rc = main(["--manifest-dir", str(tmp_path), "--allow-violation"])
    assert rc == 0
    captured = capsys.readouterr()
    assert "WARN" in captured.err


def test_main_output_file_written(tmp_path: Path) -> None:
    out = tmp_path / "report.json"
    rc = main(["--manifest-dir", str(tmp_path), "--output", str(out)])
    assert rc == 0
    assert out.exists()
    data = json.loads(out.read_text(encoding="utf-8"))
    assert data["overall"] == "PASS"


def test_run_check_metadata_fields(tmp_path: Path) -> None:
    """report 에 정책 출처와 schema_version 이 포함되는지 검증."""
    report = run_check(tmp_path)
    assert report["schema_version"] == "1.0"
    assert report["tool"] == "ml.registry.dry_run_check"
    assert report["models_checked"] == list(QUARANTINED_MODELS)
    assert "docs/handoff/reassignment_2026-05-06.md" in report["policy_source"]
