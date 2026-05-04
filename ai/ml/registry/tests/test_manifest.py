"""manifest.py — Registry manifest.json 직렬화."""
from __future__ import annotations

from pathlib import Path

from ml.registry.manifest import Manifest, VersionEntry, utc_now


def test_load_or_create_returns_empty_when_missing(tmp_path: Path):
    m = Manifest.load_or_create(tmp_path / "missing.json", "M1")
    assert m.model_name == "M1"
    assert m.active_version is None
    assert m.history == []


def test_round_trip(tmp_path: Path):
    path = tmp_path / "M1.manifest.json"
    m = Manifest(
        model_name="M1",
        active_version="v3",
        history=[
            VersionEntry(
                version="v2",
                status="Archived",
                promoted_at=utc_now(),
                metrics={"f1": 0.86},
                archived_at=utc_now(),
            ),
            VersionEntry(
                version="v3",
                status="Production",
                promoted_at=utc_now(),
                metrics={"f1": 0.91, "recall": 0.93},
                run_id="run-xyz",
            ),
        ],
    )
    m.save(path)
    loaded = Manifest.load(path)
    assert loaded.active_version == "v3"
    assert len(loaded.history) == 2
    assert loaded.get("v3").run_id == "run-xyz"
    assert loaded.get("v2").status == "Archived"


def test_get_returns_none_for_missing_version(tmp_path: Path):
    m = Manifest(model_name="M1", active_version=None)
    assert m.get("v999") is None
    assert m.get(None) is None
