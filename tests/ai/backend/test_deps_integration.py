"""deps.py + ml.serve.model_loader 통합 검증.

- env unset → mock predictor fallback (default 4-1 동작)
- env 잘못된 경로 → mock fallback (crash 없음)
- env 유효 + manifest active_version=None → mock fallback
- env 유효 + manifest+artifact 존재 + real_loader 미주입 → mock fallback (4-2 swap point 표시)
- _REAL_LOADER 주입 시 registry path 동작 (4-2 swap 시뮬레이션)
"""

from __future__ import annotations

from pathlib import Path

from backend import deps as deps_mod
from backend.deps import (
    MODEL_NAME_BREATH,
    MODEL_NAME_LOCATION,
    MODEL_NAME_OCCUPANCY,
    get_breath_predictor,
    get_location_predictor,
    get_occupancy_predictor,
)
from backend.services.predictors.base import (
    BreathPredictor,
    LocationPredictor,
    OccupancyPredictor,
)
from backend.services.predictors.mock_breath import MockBreathPredictor
from backend.services.predictors.mock_location import MockLocationPredictor
from backend.services.predictors.mock_occupancy import MockOccupancyPredictor
from ml.registry.manifest import Manifest, VersionEntry
from ml.serve.model_loader import (
    ENV_REGISTRY_ROOT,
    BundleSpec,
    load_bundle,
)


def _write_manifest(root: Path, model_name: str, active_version: str | None):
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
    Manifest(
        model_name=model_name, active_version=active_version, history=history
    ).save(root / model_name / "manifest.json")


def _write_artifact(root: Path, model_name: str, version: str):
    p = root / model_name / version / "bundle.pkl"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(b"\x00")


# ---------- default fallback (env unset) ----------


def test_get_occupancy_predictor_default_returns_mock(monkeypatch):
    monkeypatch.delenv(ENV_REGISTRY_ROOT, raising=False)
    pred = get_occupancy_predictor()
    assert isinstance(pred, MockOccupancyPredictor)
    assert isinstance(pred, OccupancyPredictor)


def test_get_breath_predictor_default_returns_mock(monkeypatch):
    monkeypatch.delenv(ENV_REGISTRY_ROOT, raising=False)
    pred = get_breath_predictor()
    assert isinstance(pred, MockBreathPredictor)
    assert isinstance(pred, BreathPredictor)


def test_get_location_predictor_default_returns_mock(monkeypatch):
    monkeypatch.delenv(ENV_REGISTRY_ROOT, raising=False)
    pred = get_location_predictor()
    assert isinstance(pred, MockLocationPredictor)
    assert isinstance(pred, LocationPredictor)


# ---------- env set but artifacts missing — fallback (no crash) ----------


def test_predictor_fallback_when_registry_root_empty(monkeypatch, tmp_path):
    """env 가 빈 디렉토리를 가리켜도 import/runtime crash 없음 + mock 반환."""
    monkeypatch.setenv(ENV_REGISTRY_ROOT, str(tmp_path))
    # cache 비워 새 env 적용 강제 (autouse fixture 가 처리하지만 명시)
    get_occupancy_predictor.cache_clear()
    pred = get_occupancy_predictor()
    assert isinstance(pred, MockOccupancyPredictor)


def test_predictor_fallback_when_active_version_none(monkeypatch, tmp_path):
    monkeypatch.setenv(ENV_REGISTRY_ROOT, str(tmp_path))
    _write_manifest(tmp_path, MODEL_NAME_OCCUPANCY, None)
    get_occupancy_predictor.cache_clear()
    pred = get_occupancy_predictor()
    assert isinstance(pred, MockOccupancyPredictor)


def test_predictor_fallback_when_artifact_present_but_no_real_loader(
    monkeypatch, tmp_path
):
    """4-1 단계 — registry 완전 셋업이라도 _REAL_LOADER=None 이라 mock fallback."""
    monkeypatch.setenv(ENV_REGISTRY_ROOT, str(tmp_path))
    _write_manifest(tmp_path, MODEL_NAME_OCCUPANCY, "v1")
    _write_artifact(tmp_path, MODEL_NAME_OCCUPANCY, "v1")
    get_occupancy_predictor.cache_clear()
    pred = get_occupancy_predictor()
    assert isinstance(pred, MockOccupancyPredictor)


# ---------- 4-2 swap simulation ----------


def test_real_loader_swap_simulation(monkeypatch, tmp_path):
    """_REAL_LOADER 를 주입하면 registry 경로로 진입함을 확인 (4-2 swap point 검증)."""

    class _FakeReal:
        def __init__(self, artifact_path: Path):
            self.artifact_path = artifact_path

        async def predict(self, req):  # signature 호환만 — 호출 안 함
            raise RuntimeError("not used in this test")

    def real_loader(artifact_path: Path, spec: BundleSpec):
        return _FakeReal(artifact_path), "v9.9.9"

    monkeypatch.setenv(ENV_REGISTRY_ROOT, str(tmp_path))
    _write_manifest(tmp_path, MODEL_NAME_OCCUPANCY, "v1")
    _write_artifact(tmp_path, MODEL_NAME_OCCUPANCY, "v1")

    # 모듈-level swap point 직접 patch
    monkeypatch.setattr(deps_mod, "_REAL_LOADER", real_loader)

    get_occupancy_predictor.cache_clear()
    pred = get_occupancy_predictor()
    assert isinstance(pred, _FakeReal)
    assert pred.artifact_path.is_file()


# ---------- contract sanity: load_bundle 결과의 bundle 이 Predictor Protocol 충족 ----------


def test_mock_predictor_satisfies_occupancy_protocol():
    spec = BundleSpec(model_name=MODEL_NAME_OCCUPANCY, registry_root=None)
    res = load_bundle(spec, fallback_factory=lambda s, n: (MockOccupancyPredictor(), "mock-0.1.0"))
    assert isinstance(res.bundle, OccupancyPredictor)


def test_mock_predictor_satisfies_breath_protocol():
    spec = BundleSpec(model_name=MODEL_NAME_BREATH, registry_root=None)
    res = load_bundle(spec, fallback_factory=lambda s, n: (MockBreathPredictor(), "mock-0.1.0"))
    assert isinstance(res.bundle, BreathPredictor)


def test_mock_predictor_satisfies_location_protocol():
    spec = BundleSpec(model_name=MODEL_NAME_LOCATION, registry_root=None)
    res = load_bundle(spec, fallback_factory=lambda s, n: (MockLocationPredictor(), "mock-0.1.0"))
    assert isinstance(res.bundle, LocationPredictor)
