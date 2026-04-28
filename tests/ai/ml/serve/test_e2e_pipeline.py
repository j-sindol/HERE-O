"""5-4 Floorplan 처리 파이프라인 E2E 테스트.

목적: 5-1(segmentation) + 5-2(refinement) + 5-2.1(IoU baseline) + 5-3(GPU 환경)
이 다중 도면에서 안정적으로 동작하는지 검증. 단일 sample smoke가 아니라
"여러 도면에서 깨지지 않는다"의 신뢰도 증거.

scope:
- pipeline-level E2E (HTTP/BE 콜백 X — 4-1 또는 5-4.1 후속)
- 4 sample 이상 보유 환경에서만 실행 (auto-skip)

환경변수:
    HEREO_FP_SAMPLE_DIR        sample 도면 디렉토리
    HEREO_FP_MAX_E2E_SAMPLES   다중 sample 최대 개수 (기본 10)
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from ml.serve.floorplan_converter import (
    SPA_CLASS_NAMES,
    STR_CLASS_NAMES,
    FloorplanConverter,
    imread_unicode,
)
from ml.serve.refinement import refine_polygons
from ml.serve.verify_polygons import (
    DEFAULT_CRITICAL_CLASSES,
    evaluate_set,
    report_to_markdown,
)


# ---------------------------------------------------------------------
# 1. 다중 sample 파이프라인 — 반복 추론 + schema 안정성
# ---------------------------------------------------------------------


def test_e2e_multi_sample_pipeline(
    converter: FloorplanConverter,
    available_samples: list[Path],
    tmp_path: Path,
):
    """모든 sample에 대해 convert_with_artifacts → schema 안정성 검증."""
    assert len(available_samples) >= 4, "다중 sample 4개 이상 필요"

    for sample_path in available_samples:
        out_dir = tmp_path / sample_path.stem
        out_dir.mkdir()
        result = converter.convert_with_artifacts(sample_path, out_dir)

        # 최상위 schema
        for key in ("input", "original_shape", "STR", "SPA"):
            assert key in result, f"{sample_path.stem}: 최상위 key '{key}' 누락"
        assert len(result["original_shape"]) == 3, "shape: H/W/C 3차원"

        # STR + SPA 각 모델별 polygon 비어있지 않음 (정상 도면 가정)
        for model_key in ("STR", "SPA"):
            section = result[model_key]
            assert section["polygon_count"] > 0, (
                f"{sample_path.stem}: {model_key} polygon 0 — 모델/입력 확인 필요"
            )
            assert isinstance(section["polygons"], list)
            assert section["inference_time_sec"] > 0


# ---------------------------------------------------------------------
# 2. polygons.json BE-ready contract 검증
# ---------------------------------------------------------------------


def _validate_polygon_entry(polygon: dict, valid_class_ids: set[int], valid_class_names: set[str]) -> None:
    """단일 polygon entry — BE 연동 contract 검증."""
    # 필수 key
    for key in ("class_id", "class_name", "area", "points"):
        assert key in polygon, f"polygon에 필수 key '{key}' 누락"

    # type + 도메인 검증
    assert isinstance(polygon["class_id"], int)
    assert polygon["class_id"] in valid_class_ids, (
        f"unknown class_id: {polygon['class_id']}"
    )
    assert polygon["class_name"] in valid_class_names, (
        f"unknown class_name: {polygon['class_name']}"
    )
    assert isinstance(polygon["area"], (int, float)) and polygon["area"] > 0, (
        f"area must be > 0: {polygon['area']}"
    )

    # points 형식
    assert isinstance(polygon["points"], list)
    assert len(polygon["points"]) >= 3, f"points 최소 3개: {len(polygon['points'])}"
    for pt in polygon["points"]:
        assert isinstance(pt, list) and len(pt) == 2, f"point는 [x,y]: {pt}"
        assert isinstance(pt[0], int) and isinstance(pt[1], int)
        assert pt[0] >= 0 and pt[1] >= 0

    # holes는 optional — 있으면 list[list[Point]] 형식
    if "holes" in polygon:
        assert isinstance(polygon["holes"], list)
        for hole in polygon["holes"]:
            assert isinstance(hole, list) and len(hole) >= 3
            for pt in hole:
                assert isinstance(pt, list) and len(pt) == 2


def test_e2e_polygon_json_be_ready_contract(
    converter: FloorplanConverter,
    available_samples: list[Path],
    tmp_path: Path,
):
    """polygons.json 로드 → BE 연동 contract 충족 여부."""
    str_class_ids = set(STR_CLASS_NAMES.keys())
    str_class_names = set(STR_CLASS_NAMES.values())
    spa_class_ids = set(SPA_CLASS_NAMES.keys())
    spa_class_names = set(SPA_CLASS_NAMES.values())

    for sample_path in available_samples:
        out_dir = tmp_path / sample_path.stem
        out_dir.mkdir()
        converter.convert_with_artifacts(sample_path, out_dir)

        json_path = out_dir / f"{sample_path.stem}_polygons.json"
        assert json_path.exists(), f"polygons.json 미생성: {sample_path.stem}"

        with json_path.open("r", encoding="utf-8") as fp:
            data = json.load(fp)

        for polygon in data["STR"]["polygons"]:
            _validate_polygon_entry(polygon, str_class_ids, str_class_names)
        for polygon in data["SPA"]["polygons"]:
            _validate_polygon_entry(polygon, spa_class_ids, spa_class_names)


# ---------------------------------------------------------------------
# 3. refine_polygons 다중 sample 안정성 + 추가 key 보존
# ---------------------------------------------------------------------


def test_e2e_refinement_stability_across_samples(
    converter: FloorplanConverter,
    available_samples: list[Path],
    tmp_path: Path,
):
    """모든 sample에 대해 refine_polygons → schema 보존 + 추가 key(class_name_ko) 비파괴."""
    for sample_path in available_samples:
        out_dir = tmp_path / sample_path.stem
        out_dir.mkdir()
        result = converter.convert_with_artifacts(sample_path, out_dir)
        h, w = result["original_shape"][:2]

        for model_key in ("STR", "SPA"):
            polygons = result[model_key]["polygons"]
            # 추가 key 주입 → refine 후 보존되는지
            with_extra = [{**p, "class_name_ko": "테스트"} for p in polygons]
            refined = refine_polygons(with_extra, h, w)

            for r in refined:
                # 핵심 필드 유지
                for key in ("class_id", "class_name", "area", "points"):
                    assert key in r
                # 추가 key 비파괴
                assert r.get("class_name_ko") == "테스트", (
                    f"{sample_path.stem}: refine 후 class_name_ko 손실"
                )
                # area 양수 + points >= 3
                assert r["area"] > 0
                assert len(r["points"]) >= 3


# ---------------------------------------------------------------------
# 4. 다중 sample IoU 리포트 — Markdown 생성 + critical regression 검증
# ---------------------------------------------------------------------


def test_e2e_multi_sample_iou_report_no_critical_regression(
    converter: FloorplanConverter,
    available_samples: list[Path],
    tmp_path: Path,
):
    """다중 sample evaluate_set + report_to_markdown — overall PASS + critical regression 없음.

    각 sample 추론 → outputs 저장 → evaluate_set(refine=True) 다중 sample 집계.
    리포트 markdown 출력 + 임시 파일 저장 schema 검증.
    """
    out_dir = tmp_path / "e2e_outputs"
    out_dir.mkdir()
    stems: list[str] = []
    for sample_path in available_samples:
        converter.convert_with_artifacts(sample_path, out_dir)
        stems.append(sample_path.stem)

    result = evaluate_set(stems, out_dir, refine=True, threshold=0.8)

    # overall mean이 임계 이상
    assert result["overall_mean_iou"] >= 0.8, (
        f"overall IoU {result['overall_mean_iou']:.4f} < 0.8 — refinement 회귀 의심"
    )

    # critical class 회귀 없음
    assert not result["critical_failures"], (
        f"critical 회귀 감지: {result['critical_failures']}"
    )

    # threshold_pass=True (overall + critical 둘 다 통과)
    assert result["threshold_pass"] is True

    # n_samples + summary 구조
    assert result["n_samples"] == len(stems)
    assert "summary" in result and "STR" in result["summary"]

    # critical class default 정합 (5-2.1 정책)
    assert "STR.wall" in DEFAULT_CRITICAL_CLASSES
    assert "STR.door" in DEFAULT_CRITICAL_CLASSES
    assert "STR.window" in DEFAULT_CRITICAL_CLASSES

    # markdown 리포트 생성 + 파일 저장 schema 검증
    md = report_to_markdown(result)
    assert "Validation IoU Report" in md
    assert "[PASS]" in md
    assert f"n={len(stems)}" in md

    report_path = tmp_path / "e2e_iou_report.md"
    report_path.write_text(md, encoding="utf-8")
    assert report_path.exists() and report_path.stat().st_size > 0


# ---------------------------------------------------------------------
# 5. 실패 케이스 — 예외 타입 + 메시지 검증
# ---------------------------------------------------------------------


def test_e2e_failure_invalid_image_path(converter: FloorplanConverter, tmp_path: Path):
    """존재하지 않는 image path → FileNotFoundError + 메시지에 파일명 포함.

    Windows에서 errno-style 메시지(`[Errno 2] No such file or directory: '...'`)와
    repr 차이로 절대경로 직접 비교는 escape 패턴 mismatch 발생. 파일명 substring 매칭
    + 'No such file' / 'Cannot read image' 케이스 모두 커버.
    """
    bogus = tmp_path / "nonexistent_floorplan.png"
    with pytest.raises(FileNotFoundError) as exc_info:
        converter.convert(bogus)
    msg = str(exc_info.value)
    assert "nonexistent_floorplan.png" in msg, (
        f"예외 메시지에 파일명 포함되어야 함: {msg!r}"
    )


def test_e2e_failure_corrupted_image(converter: FloorplanConverter, tmp_path: Path):
    """0바이트 / 손상된 PNG → FileNotFoundError ('Cannot read image')."""
    corrupted = tmp_path / "corrupted.png"
    corrupted.write_bytes(b"")  # 0 바이트
    assert imread_unicode(corrupted) is None, "imread_unicode가 0바이트에 None 반환해야 함"

    with pytest.raises(FileNotFoundError, match="Cannot read image"):
        converter.convert(corrupted)


def test_e2e_failure_missing_model_weight(tmp_path: Path):
    """모델 weight 누락 시 FileNotFoundError + 메시지에 path 포함."""
    bogus_str = tmp_path / "no_str.pth"
    bogus_spa = tmp_path / "no_spa.pth"

    converter = FloorplanConverter(str_model_path=bogus_str, spa_model_path=bogus_spa)

    # property 접근 시점에 lazy load → 예외
    with pytest.raises(FileNotFoundError, match="Model weight not found"):
        _ = converter.str_model
