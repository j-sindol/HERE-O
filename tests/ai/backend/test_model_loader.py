"""Serving contract loader 단위 테스트 — manifest resolution + fallback.

본 테스트는 `tests/ai/ml/serve/conftest.py` (heavy floorplan converter import)
영향을 피하기 위해 `tests/ai/backend/` 하위에 둠. model_loader 자체는 ml/serve의
serving contract layer이며 backend layer에 의존하지 않는다.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from ml.registry.manifest import Manifest, VersionEntry
from ml.serve.model_loader import (
    BundleNotAvailable,
    BundleSource,
    BundleSpec,
    ENV_REGISTRY_ROOT,
    get_default_registry_root,
    load_bundle,
    resolve_artifact_path,
)


class _Sentinel:
    """fallback/real bundle stand-in — Protocol 검사 없이 식별만 가능하면 됨."""

    def __init__(self, kind: str) -> None:
        self.kind = kind


def _mock_factory_factory(label: str = "mock"):
    def factory(spec: BundleSpec, note: str):
        return _Sentinel(f"{label}::{spec.model_name}::{note[:40]}"), "mock-0.1.0"

    return factory


def _real_loader_factory(label: str = "real"):
    def loader(artifact_path: Path, spec: BundleSpec):
        return _Sentinel(f"{label}::{spec.model_name}::{artifact_path}"), "v1.2.3"

    return loader


def _write_manifest(root: Path, model_name: str, active_version: str | None):
    """registry/{model}/manifest.json 생성. active_version=None 케이스도 지원."""
    history = []
    if active_version is not None:
        history.append(
            VersionEntry(
                version=active_version,
                status="Production",
                promoted_at="2026-05-07T00:00:00Z",
                metrics={"f1": 0.5},
            )
        )
    m = Manifest(model_name=model_name, active_version=active_version, history=history)
    target = root / model_name / "manifest.json"
    m.save(target)


def _write_artifact(root: Path, model_name: str, version: str, filename: str = "bundle.pkl"):
    p = root / model_name / version / filename
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(b"\x00")


# ---------- get_default_registry_root ----------


def test_get_default_registry_root_unset(monkeypatch):
    monkeypatch.delenv(ENV_REGISTRY_ROOT, raising=False)
    assert get_default_registry_root() is None


def test_get_default_registry_root_set(monkeypatch, tmp_path):
    monkeypatch.setenv(ENV_REGISTRY_ROOT, str(tmp_path))
    assert get_default_registry_root() == tmp_path


# ---------- resolve_artifact_path ----------


def test_resolve_returns_none_when_registry_root_none():
    spec = BundleSpec(model_name="m1_occupancy", registry_root=None)
    assert resolve_artifact_path(spec) is None


def test_resolve_returns_none_when_manifest_missing(tmp_path):
    spec = BundleSpec(model_name="m1_occupancy", registry_root=tmp_path)
    assert resolve_artifact_path(spec) is None


def test_resolve_returns_none_when_manifest_corrupt(tmp_path):
    bad = tmp_path / "m1_occupancy" / "manifest.json"
    bad.parent.mkdir(parents=True)
    bad.write_text("not json {", encoding="utf-8")
    spec = BundleSpec(model_name="m1_occupancy", registry_root=tmp_path)
    assert resolve_artifact_path(spec) is None


def test_resolve_returns_none_when_active_version_none(tmp_path):
    _write_manifest(tmp_path, "m1_occupancy", None)
    spec = BundleSpec(model_name="m1_occupancy", registry_root=tmp_path)
    assert resolve_artifact_path(spec) is None


def test_resolve_returns_none_when_artifact_file_missing(tmp_path):
    _write_manifest(tmp_path, "m1_occupancy", "v1")
    # artifact 파일 미생성
    spec = BundleSpec(model_name="m1_occupancy", registry_root=tmp_path)
    assert resolve_artifact_path(spec) is None


def test_resolve_returns_path_when_all_present(tmp_path):
    _write_manifest(tmp_path, "m1_occupancy", "v1")
    _write_artifact(tmp_path, "m1_occupancy", "v1")
    spec = BundleSpec(model_name="m1_occupancy", registry_root=tmp_path)
    artifact = resolve_artifact_path(spec)
    assert artifact is not None
    assert artifact.name == "bundle.pkl"
    assert artifact.is_file()


def test_resolve_respects_artifact_filename(tmp_path):
    _write_manifest(tmp_path, "m3_location", "v2")
    _write_artifact(tmp_path, "m3_location", "v2", filename="model.joblib")
    spec = BundleSpec(
        model_name="m3_location",
        registry_root=tmp_path,
        artifact_filename="model.joblib",
    )
    artifact = resolve_artifact_path(spec)
    assert artifact is not None
    assert artifact.name == "model.joblib"


# ---------- load_bundle: fallback paths ----------


def test_load_bundle_fallback_when_no_registry_root():
    spec = BundleSpec(model_name="m1_occupancy", registry_root=None)
    result = load_bundle(spec, fallback_factory=_mock_factory_factory())
    assert result.source == BundleSource.MOCK_FALLBACK
    assert result.artifact_path is None
    assert result.model_version == "mock-0.1.0"
    assert "registry_root unset" in result.note
    assert isinstance(result.bundle, _Sentinel)


def test_load_bundle_fallback_when_manifest_missing(tmp_path):
    spec = BundleSpec(model_name="m1_occupancy", registry_root=tmp_path)
    result = load_bundle(spec, fallback_factory=_mock_factory_factory())
    assert result.source == BundleSource.MOCK_FALLBACK
    assert "no resolvable artifact" in result.note


def test_load_bundle_fallback_when_active_version_none(tmp_path):
    _write_manifest(tmp_path, "m2_breath", None)
    spec = BundleSpec(model_name="m2_breath", registry_root=tmp_path)
    result = load_bundle(spec, fallback_factory=_mock_factory_factory())
    assert result.source == BundleSource.MOCK_FALLBACK


def test_load_bundle_fallback_when_artifact_missing(tmp_path):
    _write_manifest(tmp_path, "m3_location", "v1")
    spec = BundleSpec(model_name="m3_location", registry_root=tmp_path)
    result = load_bundle(spec, fallback_factory=_mock_factory_factory())
    assert result.source == BundleSource.MOCK_FALLBACK


def test_load_bundle_fallback_when_artifact_present_but_real_loader_missing(tmp_path):
    """4-1 단계 — artifact 있어도 real_loader 미주입이면 fallback (note에 4-2 명시)."""
    _write_manifest(tmp_path, "m1_occupancy", "v1")
    _write_artifact(tmp_path, "m1_occupancy", "v1")
    spec = BundleSpec(model_name="m1_occupancy", registry_root=tmp_path)
    result = load_bundle(spec, fallback_factory=_mock_factory_factory(), real_loader=None)
    assert result.source == BundleSource.MOCK_FALLBACK
    assert "real_loader not injected" in result.note
    assert "4-2 scope" in result.note
    # artifact_path 는 정보 보고용으로 채워져야 함
    assert result.artifact_path is not None


# ---------- load_bundle: registry path (real loader injected) ----------


def test_load_bundle_registry_path_when_real_loader_injected(tmp_path):
    _write_manifest(tmp_path, "m1_occupancy", "v1")
    _write_artifact(tmp_path, "m1_occupancy", "v1")
    spec = BundleSpec(model_name="m1_occupancy", registry_root=tmp_path)
    result = load_bundle(
        spec,
        fallback_factory=_mock_factory_factory(),
        real_loader=_real_loader_factory(),
    )
    assert result.source == BundleSource.REGISTRY
    assert result.model_version == "v1.2.3"
    assert result.artifact_path is not None
    assert result.artifact_path.is_file()
    assert "loaded from registry" in result.note
    assert isinstance(result.bundle, _Sentinel)
    assert result.bundle.kind.startswith("real::")


# ---------- load_bundle: require_real path ----------


def test_load_bundle_raises_when_require_real_and_artifact_missing(tmp_path):
    spec = BundleSpec(model_name="m1_occupancy", registry_root=tmp_path, require_real=True)
    with pytest.raises(BundleNotAvailable):
        load_bundle(spec, fallback_factory=_mock_factory_factory())


def test_load_bundle_raises_when_require_real_and_real_loader_missing(tmp_path):
    _write_manifest(tmp_path, "m1_occupancy", "v1")
    _write_artifact(tmp_path, "m1_occupancy", "v1")
    spec = BundleSpec(model_name="m1_occupancy", registry_root=tmp_path, require_real=True)
    with pytest.raises(BundleNotAvailable):
        load_bundle(spec, fallback_factory=_mock_factory_factory(), real_loader=None)


def test_load_bundle_raises_when_no_fallback_factory_and_no_real_loader():
    spec = BundleSpec(model_name="m1_occupancy", registry_root=None)
    with pytest.raises(BundleNotAvailable):
        load_bundle(spec)  # 둘 다 미주입


# ---------- 회귀 검증 ----------


def test_manifest_load_roundtrip(tmp_path):
    """resolve가 사용하는 Manifest.load 가 등록된 spec과 호환됨을 회귀 catch용."""
    _write_manifest(tmp_path, "m1_occupancy", "v3")
    raw = json.loads((tmp_path / "m1_occupancy" / "manifest.json").read_text("utf-8"))
    assert raw["active_version"] == "v3"
    assert raw["history"][0]["version"] == "v3"
