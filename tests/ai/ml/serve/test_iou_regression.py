"""실 샘플 IoU 회귀 감지 — weight + sample 있을 때만 실행 (auto-skip).

5-2 wall 회귀 사례(refined 0.6471 vs raw 0.9610)가 합성 입력 pytest로 잡히지 않은
이력 → 회귀 게이트 자동화. baseline은 ai/ml/serve/iou_baseline.json (커밋된 골든값).

테스트:
- refined 모드 IoU baseline 회귀 없음
- raw 모드 IoU baseline 회귀 없음 (5-1 baseline 보존)
- 의도적 wall 망가뜨림(skip_classes 비활성) → wall 회귀 감지 — 게이트 효과 증명
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from ml.serve.floorplan_converter import FloorplanConverter
from ml.serve.verify_polygons import evaluate_sample


# 본 파일: <repo>/tests/ai/ml/serve/test_iou_regression.py
# parents[0]=tests/ai/ml/serve, [1]=tests/ai/ml, [2]=tests/ai, [3]=tests, [4]=<repo>
BASELINE_PATH = Path(__file__).resolve().parents[4] / "ai/ml/serve/iou_baseline.json"


@pytest.fixture(scope="module")
def baseline() -> dict:
    if not BASELINE_PATH.exists():
        pytest.skip(f"baseline not found: {BASELINE_PATH}")
    return json.loads(BASELINE_PATH.read_text(encoding="utf-8"))


def _tolerance_for(class_fq: str, baseline_data: dict) -> float:
    tol = baseline_data["tolerance"]
    if class_fq in tol["critical_classes"]:
        return float(tol["tolerance_abs_critical"])
    return float(tol["tolerance_abs_default"])


@pytest.fixture(scope="module")
def baseline_outputs(
    converter: FloorplanConverter,
    sample_image_path: Path,
    tmp_path_factory,
) -> Path:
    """sample_image_path를 한 번만 추론해 outputs 디렉토리 마련 — 본 모듈 테스트 공유."""
    out = tmp_path_factory.mktemp("regression_outputs")
    converter.convert_with_artifacts(sample_image_path, out)
    return out


def test_refined_iou_no_regression_against_baseline(
    baseline: dict,
    baseline_outputs: Path,
    sample_image_path: Path,
):
    """refined 모드 IoU가 baseline tolerance 내인지 검증."""
    stem = sample_image_path.stem
    if stem not in baseline["samples"]:
        pytest.skip(f"baseline에 {stem} sample 미정의")

    expected = baseline["samples"][stem]
    result = evaluate_sample(stem, baseline_outputs, refine=True)

    failures: list[str] = []
    for model_key in ("STR", "SPA"):
        for cname, expected_iou in expected.get(model_key, {}).items():
            actual_iou = result[model_key].get(cname)
            if actual_iou is None:
                failures.append(f"{model_key}.{cname}: 부재 (baseline {expected_iou:.4f})")
                continue
            tol = _tolerance_for(f"{model_key}.{cname}", baseline)
            if expected_iou - actual_iou > tol:
                failures.append(
                    f"{model_key}.{cname}: actual {actual_iou:.4f} < "
                    f"baseline {expected_iou:.4f} - tol {tol:.2f} "
                    f"(회귀 {expected_iou - actual_iou:.4f})"
                )

    assert not failures, "refined IoU 회귀 감지:\n  " + "\n  ".join(failures)


def test_raw_iou_no_regression_against_baseline(
    baseline: dict,
    baseline_outputs: Path,
    sample_image_path: Path,
):
    """raw 모드 IoU도 baseline 대비 회귀 없음 (5-1 baseline 보존)."""
    stem = sample_image_path.stem
    if stem not in baseline["samples"]:
        pytest.skip(f"baseline에 {stem} sample 미정의")

    expected = baseline["samples"][stem]
    result = evaluate_sample(stem, baseline_outputs, refine=False)

    failures: list[str] = []
    for model_key in ("STR", "SPA"):
        for cname, expected_iou in expected.get(model_key, {}).items():
            actual_iou = result[model_key].get(cname)
            if actual_iou is None:
                continue   # raw 부재 클래스는 baseline에서도 비교 X
            tol = _tolerance_for(f"{model_key}.{cname}", baseline)
            if expected_iou - actual_iou > tol:
                failures.append(
                    f"{model_key}.{cname}: raw {actual_iou:.4f} < "
                    f"baseline {expected_iou:.4f} - tol {tol:.2f}"
                )

    assert not failures, "raw IoU 회귀 감지:\n  " + "\n  ".join(failures)


def test_regression_detection_catches_wall_corruption(
    baseline: dict,
    baseline_outputs: Path,
    sample_image_path: Path,
):
    """게이트 효과 증명 — wall pass-through 비활성(=5-2 fix 이전 동작) 시 wall 회귀 감지.

    skip_classes=frozenset() 으로 wall에도 DP/grid 적용 → 5-2 fix 이전 동작 재현.
    이때 wall IoU가 0.65 부근으로 떨어져 baseline tolerance 초과해야 정상.
    초과하지 않으면 게이트가 작동 안 한다는 뜻 → 자동화 무의미.
    """
    stem = sample_image_path.stem
    if stem not in baseline["samples"]:
        pytest.skip(f"baseline에 {stem} sample 미정의")

    result = evaluate_sample(
        stem, baseline_outputs,
        refine=True,
        refine_kwargs={"skip_classes": frozenset()},
    )
    wall_iou = result["STR"].get("wall")
    expected_wall = baseline["samples"][stem]["STR"]["wall"]
    tol_wall = _tolerance_for("STR.wall", baseline)

    assert wall_iou is not None, "wall이 결과에서 부재 — baseline 비교 불가"
    assert expected_wall - wall_iou > tol_wall, (
        f"의도적 wall 회귀가 감지되지 않음 — 자동화 게이트 작동 X. "
        f"wall {wall_iou:.4f} vs baseline {expected_wall:.4f} (tol {tol_wall:.2f})"
    )
