"""Predictor model bundle loader contract — 4-1 serving contract layer.

본 모듈은 backend layer가 사용하는 **순수 contract**다.
- ai/ml/registry/manifest.json → active_version → artifact 경로 resolution
- artifact 부재 시 explicit fallback (mock) 또는 explicit error
- 실 artifact 로딩(`real_loader`)은 4-2 책임 — 호출자가 주입

호출 흐름:
    deps.py 가 BundleSpec(model_name, registry_root)을 만들고
    load_bundle(spec, fallback_factory=..., real_loader=None) 을 호출하면
    LoadResult(bundle, source, model_version, artifact_path, note)을 반환.

backend layer 의존 없음 — `ai/backend/**` import 금지.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Any, Callable, Optional, Tuple

from ml.registry.manifest import Manifest

ENV_REGISTRY_ROOT = "HEREO_MODEL_REGISTRY_ROOT"
DEFAULT_MOCK_VERSION = "mock-0.1.0"


class BundleSource(str, Enum):
    """Bundle 출처 — 응답·로그·메트릭에서 구분 목적."""

    REGISTRY = "registry"
    MOCK_FALLBACK = "mock_fallback"


class BundleNotAvailable(Exception):
    """`require_real=True` 인데 artifact 없거나 real_loader 미주입 시 발생."""


@dataclass(frozen=True)
class BundleSpec:
    """Bundle 식별·검색 spec.

    Attributes:
        model_name:        registry 디렉토리명 (예: "m1_occupancy", "m2_breath", "m3_location")
        registry_root:     registry 루트 경로. None이면 곧바로 fallback 단계.
        require_real:      True 시 fallback 금지 — artifact 부재 → BundleNotAvailable raise.
        artifact_filename: 활성 버전 디렉토리 안에서 찾을 파일명.
    """

    model_name: str
    registry_root: Optional[Path] = None
    require_real: bool = False
    artifact_filename: str = "bundle.pkl"


@dataclass
class LoadResult:
    """`load_bundle` 결과 — bundle 객체 + 출처·메타·경로·사유."""

    bundle: Any
    source: BundleSource
    model_version: str
    artifact_path: Optional[Path]
    note: str


# 호출자가 주입하는 콜러블 타입 alias
FallbackFactory = Callable[[BundleSpec, str], Tuple[Any, str]]
"""(spec, note) → (bundle_instance, model_version) 반환."""

RealLoader = Callable[[Path, BundleSpec], Tuple[Any, str]]
"""(artifact_path, spec) → (bundle_instance, model_version) 반환. 4-2에서 주입."""


def get_default_registry_root() -> Optional[Path]:
    """env `HEREO_MODEL_REGISTRY_ROOT` → Path. 미설정 시 None."""
    val = os.environ.get(ENV_REGISTRY_ROOT)
    return Path(val) if val else None


def resolve_artifact_path(spec: BundleSpec) -> Optional[Path]:
    """manifest 기반 artifact 절대 경로 결정. 부재·손상 시 None.

    실패 케이스(모두 None 반환):
      - registry_root 미설정
      - {root}/{model}/manifest.json 부재
      - manifest.json JSON 손상
      - active_version is None
      - artifact 파일 부재
    """
    root = spec.registry_root
    if root is None:
        return None

    manifest_path = root / spec.model_name / "manifest.json"
    if not manifest_path.exists():
        return None

    try:
        manifest = Manifest.load(manifest_path)
    except (OSError, json.JSONDecodeError, ValueError, KeyError):
        return None

    if manifest.active_version is None:
        return None

    artifact = (
        root / spec.model_name / manifest.active_version / spec.artifact_filename
    )
    return artifact if artifact.exists() else None


def load_bundle(
    spec: BundleSpec,
    *,
    fallback_factory: Optional[FallbackFactory] = None,
    real_loader: Optional[RealLoader] = None,
) -> LoadResult:
    """Bundle 로딩 — manifest resolution + missing fallback.

    동작:
      1) resolve_artifact_path(spec) → artifact 경로 결정 (부재 시 None).
      2) artifact 존재 + real_loader 주입됨 → real_loader 호출 → REGISTRY 결과.
      3) 그 외(artifact 부재 or real_loader 미주입):
         - require_real=True       → BundleNotAvailable raise
         - fallback_factory 미주입 → BundleNotAvailable raise
         - 그 외                   → MOCK_FALLBACK 결과

    4-2 swap point: `real_loader` 주입 → real bundle 로드. 본 함수 본문 변경 없음.

    Args:
        spec:             대상 bundle 식별 정보.
        fallback_factory: artifact 부재 시 mock bundle 생성 콜러블. 미주입+ require_real=False 시 raise.
        real_loader:      artifact 존재 시 실 로딩 콜러블. 4-1에서는 None (4-2 swap point).

    Returns:
        LoadResult — bundle 객체 + 출처·메타.

    Raises:
        BundleNotAvailable: artifact 부재 + (require_real=True or fallback_factory=None).
    """
    artifact = resolve_artifact_path(spec)

    # 정상 경로 — artifact 존재 + real_loader 주입.
    if artifact is not None and real_loader is not None:
        bundle, version = real_loader(artifact, spec)
        return LoadResult(
            bundle=bundle,
            source=BundleSource.REGISTRY,
            model_version=version,
            artifact_path=artifact,
            note=f"loaded from registry ({artifact})",
        )

    # Fallback 결정.
    note = _fallback_reason(spec, artifact, real_loader_provided=real_loader is not None)

    if spec.require_real:
        raise BundleNotAvailable(note)

    if fallback_factory is None:
        raise BundleNotAvailable(
            f"no fallback_factory provided and artifact unavailable: {note}"
        )

    bundle, version = fallback_factory(spec, note)
    return LoadResult(
        bundle=bundle,
        source=BundleSource.MOCK_FALLBACK,
        model_version=version,
        artifact_path=artifact,  # None or path (info — fallback이라도 artifact 위치는 보고)
        note=note,
    )


def _fallback_reason(
    spec: BundleSpec,
    artifact: Optional[Path],
    *,
    real_loader_provided: bool,
) -> str:
    """fallback 이 발생한 이유 한 줄 설명 — log·LoadResult.note·예외 메시지에 공용."""
    if artifact is not None and not real_loader_provided:
        return (
            f"artifact present at {artifact} but real_loader not injected "
            "(4-2 scope)"
        )
    if spec.registry_root is None:
        return f"registry_root unset (env {ENV_REGISTRY_ROOT})"
    return (
        f"no resolvable artifact under "
        f"{spec.registry_root / spec.model_name} "
        f"(manifest.json or active_version or artifact_filename absent)"
    )
