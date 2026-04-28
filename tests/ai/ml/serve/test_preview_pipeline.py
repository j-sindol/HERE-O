"""5-4.3 full pipeline E2E — 실 sample auto-skip 패턴.

single-unit (013947302) 회귀 + multi-unit 3 sample 영역 N개 분리 검증.
"""
from __future__ import annotations

from pathlib import Path

import pytest

from ml.serve.floorplan_converter import FloorplanConverter
from ml.serve.preview_pipeline import detect_split_bboxes, run_preview_pipeline
from ml.serve.preview_schema import FloorplanPreviewResult


# ---- detect_split_bboxes — A → C → single 흐름 ----


def test_detect_split_falls_back_to_single():
    """polygon 없으면 모두 실패 → single_region."""
    bboxes, algo = detect_split_bboxes((1000, 2000, 3), [], [])
    assert algo == "single_region"
    assert len(bboxes) == 1


# ---- pipeline E2E (실 모델·sample 필요 — auto-skip) ----


@pytest.fixture(scope="module")
def expected_region_counts() -> dict[str, int]:
    """4 sample 실측 기준값 (2026-04-29, internal whitespace + merge 알고리즘 통과).

    overlay 기준 의미 단위 검증 결과:
      - APT_007: 4 unit 평면도 분리
      - APT_013: single-unit 회귀 보호
      - APT_014: 2 unit 분리
      - DEH_189: 1층 / 2층 / 1층 변형 / 지붕·옥탑 4 영역 분리
        (이전 anchor만으로는 3 region에서 2층+옥탑 묶임 발생 → internal split 보충)
    """
    return {
        "APT_FP_STR_007564746": 4,
        "APT_FP_STR_013947302": 1,
        "APT_FP_STR_014442174": 2,
        "DEH_FP_STR_189546632": 4,
    }


def test_pipeline_single_unit_graceful_no_regression(
    converter: FloorplanConverter,
    sample_image_path: Path,
    expected_region_counts: dict[str, int],
):
    """single-unit sample (013947302) — region 1개 + is_multi_unit=False."""
    if sample_image_path.stem != "APT_FP_STR_013947302":
        pytest.skip(f"single-unit 회귀 검증은 013947302 한정. 현재: {sample_image_path.stem}")

    result = run_preview_pipeline(sample_image_path, converter, ocr_wrapper=None)

    assert isinstance(result, FloorplanPreviewResult)
    assert len(result.regions) == 1
    assert result.is_multi_unit is False
    assert result.regions[0].region_id == "region_0"


def test_pipeline_no_ocr_graceful(
    converter: FloorplanConverter,
    sample_image_path: Path,
):
    """OCR wrapper=None — 모든 region needs_review=True (file_stem fallback만)."""
    result = run_preview_pipeline(sample_image_path, converter, ocr_wrapper=None)
    assert all(r.needs_review for r in result.regions)


def test_pipeline_region_id_deterministic_order(
    converter: FloorplanConverter,
    sample_image_path: Path,
):
    """region_id가 region_0, region_1, ... 순서대로 부여."""
    result = run_preview_pipeline(sample_image_path, converter, ocr_wrapper=None)
    expected_ids = [f"region_{i}" for i in range(len(result.regions))]
    actual_ids = [r.region_id for r in result.regions]
    assert actual_ids == expected_ids


def test_pipeline_bbox_within_image_bounds(
    converter: FloorplanConverter,
    sample_image_path: Path,
):
    """모든 region bbox는 이미지 경계 안 (clamp 적용)."""
    result = run_preview_pipeline(sample_image_path, converter, ocr_wrapper=None)
    h = result.original_shape[0]
    w = result.original_shape[1]
    for r in result.regions:
        x_min, y_min, x_max, y_max = r.bbox
        assert 0 <= x_min < w
        assert 0 <= y_min < h
        assert x_min < x_max <= w
        assert y_min < y_max <= h


def test_pipeline_polygons_assigned_to_regions(
    converter: FloorplanConverter,
    sample_image_path: Path,
):
    """모든 region polygons dict에 STR/SPA 키 존재 (값은 0건 가능)."""
    result = run_preview_pipeline(sample_image_path, converter, ocr_wrapper=None)
    for r in result.regions:
        assert "STR" in r.polygons
        assert "SPA" in r.polygons


def test_pipeline_split_algorithm_label(
    converter: FloorplanConverter,
    sample_image_path: Path,
):
    """split_algorithm은 알려진 라벨 중 하나."""
    result = run_preview_pipeline(sample_image_path, converter, ocr_wrapper=None)
    valid = {
        "anchor_living_room", "anchor_kitchen", "anchor_entrance", "anchor_bathroom",
        "whitespace_horizontal", "whitespace_vertical",
        "single_region",
    }
    assert result.split_algorithm in valid


def test_pipeline_sample_region_count_matches_expected(
    converter: FloorplanConverter,
    available_samples: list[Path],
    expected_region_counts: dict[str, int],
):
    """expected_region_counts 등록 sample 4건 모두 region 수 strict assert.

    sample 디렉토리에 expected stem 모두 있어야 통과. 부족하면 skip.
    내부 whitespace split 거동 회귀 시 이 테스트가 실패 — diagnose_preview_split로 진단.
    """
    matched = {p.stem: p for p in available_samples if p.stem in expected_region_counts}
    if len(matched) < len(expected_region_counts):
        missing = set(expected_region_counts) - set(matched)
        pytest.skip(
            f"expected sample 부족 {len(matched)}/{len(expected_region_counts)} — missing: {missing}"
        )
    failures: list[str] = []
    for stem, expected in expected_region_counts.items():
        result = run_preview_pipeline(matched[stem], converter, ocr_wrapper=None)
        if len(result.regions) != expected:
            failures.append(f"{stem}: expected {expected}, got {len(result.regions)}")
    assert not failures, "region count 불일치: " + "; ".join(failures)


def test_pipeline_always_reassigns_after_refine_merge(monkeypatch):
    """P2 regression — pipeline이 refine+merge 후 polygon/OCR을 항상 재배정.

    이전 코드는 `len(merged) != len(initial)`일 때만 재배정해서, split + merge가
    동시에 일어나 region 개수는 같지만 bbox 좌표만 바뀐 케이스에서 polygon이
    이전 bbox 기준으로 남는 위험이 있었다. 본 테스트는 assign_polygons_to_regions가
    1차(initial) + 2차(final 항상 재배정) 두 번 이상 호출되는지 monkeypatch로 검증.
    """
    from ml.serve import preview_pipeline as pp

    bbox_call_log: list[list[list[float]]] = []
    original = pp.assign_polygons_to_regions

    def tracking_assign(polys, bboxes):
        bbox_call_log.append([list(b) for b in bboxes])
        return original(polys, bboxes)

    monkeypatch.setattr(pp, "assign_polygons_to_regions", tracking_assign)

    class _MockConverter:
        def convert(self, image_path):  # noqa: ARG002
            return {
                "original_shape": (1000, 2000, 3),
                "STR": {"polygons": []},
                "SPA": {
                    "polygons": [
                        {"class_id": 1, "class_name": "living_room", "area": 1,
                         "points": [[200, 400], [300, 400], [300, 600], [200, 600]]},
                        {"class_id": 1, "class_name": "living_room", "area": 1,
                         "points": [[1700, 400], [1800, 400], [1800, 600], [1700, 600]]},
                    ],
                },
            }

    pp.run_preview_pipeline(Path("dummy.png"), _MockConverter(), ocr_wrapper=None)

    assert len(bbox_call_log) >= 2, (
        "assign_polygons_to_regions는 1차 + 재배정 두 번 이상 호출되어야 함 "
        "(split+merge 후 bbox 좌표 변경 보호)"
    )


def test_pipeline_sample_regions_no_significant_overlap(
    converter: FloorplanConverter,
    available_samples: list[Path],
):
    """expected sample 4건 모두 region 쌍 IoU < 0.30 — merge guard 사후 검증."""
    target_stems = {
        "APT_FP_STR_007564746", "APT_FP_STR_013947302",
        "APT_FP_STR_014442174", "DEH_FP_STR_189546632",
    }
    matched = [p for p in available_samples if p.stem in target_stems]
    if not matched:
        pytest.skip("target sample 없음")
    failures: list[str] = []
    for path in matched:
        result = run_preview_pipeline(path, converter, ocr_wrapper=None)
        bboxes = [r.bbox for r in result.regions]
        for i, a in enumerate(bboxes):
            for j in range(i + 1, len(bboxes)):
                b = bboxes[j]
                iw = max(0.0, min(a[2], b[2]) - max(a[0], b[0]))
                ih = max(0.0, min(a[3], b[3]) - max(a[1], b[1]))
                inter = iw * ih
                area_a = (a[2] - a[0]) * (a[3] - a[1])
                area_b = (b[2] - b[0]) * (b[3] - b[1])
                union = area_a + area_b - inter
                iou = (inter / union) if union > 0 else 0.0
                if iou >= 0.30:
                    failures.append(f"{path.stem} region {i} vs {j} IoU={iou:.3f}")
    assert not failures, "region overlap 임계 위반: " + "; ".join(failures)
