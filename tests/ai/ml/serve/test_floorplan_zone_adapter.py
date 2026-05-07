"""5-13c (S14P31A206-490) — preview_to_polygon_json 어댑터 단위 테스트.

본 단계는 adapter 자체 + fixture 계약 검증만 수행한다.
preview_pipeline.py 직접 연결은 후속 step.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from ml.serve.floorplan_zone_adapter import (
    SCHEMA_VERSION,
    preview_to_polygon_json,
)
from ml.serve.metadata_schema import FloorplanMetadata
from ml.serve.preview_schema import FloorplanPreviewResult, FloorplanRegionResult


REPO_ROOT = Path(__file__).resolve().parents[4]
ZONE_SAMPLE_PATH = (
    REPO_ROOT / "tests" / "ai" / "ml" / "serve" / "fixtures" /
    "polygon_json_zone_sample.json"
)


# ─── helpers ──────────────────────────────────────────────────────────────


def _meta(**overrides) -> FloorplanMetadata:
    base = {
        "complex_name": "SSAFY",
        "drawing_title": "8F 평면도",
        "building_type": "EDU",
        "unit_type": "8F",
    }
    base.update(overrides)
    return FloorplanMetadata(**base)


def _spa(class_name: str, class_id: int, points: list[list[float]],
         *, area: float = 100.0, **extra) -> dict:
    base = {
        "class_id": class_id,
        "class_name": class_name,
        "area": area,
        "points": points,
    }
    base.update(extra)
    return base


def _region(region_id: str, *, spa: list[dict] | None = None,
            str_polys: list[dict] | None = None, **overrides) -> FloorplanRegionResult:
    base = {
        "region_id": region_id,
        "bbox": [0.0, 0.0, 1000.0, 800.0],
        "metadata": _meta(),
        "polygons": {"STR": str_polys or [], "SPA": spa or []},
        "needs_review": False,
    }
    base.update(overrides)
    return FloorplanRegionResult(**base)


def _preview(regions: list[FloorplanRegionResult],
             *, height: int = 709, width: int = 1289,
             algo: str = "anchor_living_room") -> FloorplanPreviewResult:
    return FloorplanPreviewResult(
        source_image="/tmp/8F.png",
        original_shape=[height, width, 3],
        is_multi_unit=len(regions) >= 2,
        regions=regions,
        split_algorithm=algo,
    )


# ─── shape ────────────────────────────────────────────────────────────────


def test_top_level_shape_has_width_height_zones_rawpreview():
    spa = _spa("bedroom", 5, [[10, 10], [110, 10], [110, 90], [10, 90]],
               semantic_label="lecture_room",
               semantic_label_source="ocr_text_match",
               semantic_label_confidence=0.86,
               semantic_label_matched_text="강의장 #1",
               semantic_label_matched_alias="강의장")
    pr = _preview([_region("region_0",
                           spa=[spa],
                           semantic_label="lecture_room",
                           label_source="ocr_text_match",
                           label_matched_text="강의장 #1",
                           label_confidence=0.86)])
    out = preview_to_polygon_json(pr)

    # 최상위 키
    assert set(out.keys()) >= {"schemaVersion", "width", "height", "zones", "rawPreview"}
    assert out["schemaVersion"] == SCHEMA_VERSION == "floorplan_polygon_v2"
    # original_shape = [H, W, C] → height/width 매핑
    assert out["height"] == 709
    assert out["width"] == 1289
    assert isinstance(out["zones"], list) and len(out["zones"]) == 1
    # rawPreview 보존
    assert out["rawPreview"]["source_image"] == "/tmp/8F.png"
    assert out["rawPreview"]["regions"][0]["region_id"] == "region_0"


# ─── zone 필드 ────────────────────────────────────────────────────────────


def test_zone_contains_required_fields():
    spa = _spa("bedroom", 5, [[10, 10], [110, 10], [110, 90], [10, 90]],
               semantic_label="lecture_room",
               semantic_label_source="ocr_text_match",
               semantic_label_confidence=0.86,
               semantic_label_matched_text="강의장",
               semantic_label_matched_alias="강의장")
    out = preview_to_polygon_json(_preview([_region("region_0", spa=[spa])]))
    z = out["zones"][0]
    assert {"id", "label", "points", "source", "confidence",
            "rawClassName", "rawClassId", "regionId",
            "matchedText", "matchedAlias"} <= set(z.keys())


def test_zone_id_deterministic_format():
    spa1 = _spa("bedroom", 5, [[0, 0], [10, 0], [10, 10], [0, 10]])
    spa2 = _spa("living_room", 4, [[20, 0], [30, 0], [30, 10], [20, 10]])
    out = preview_to_polygon_json(_preview([_region("region_0", spa=[spa1, spa2])]))
    ids = [z["id"] for z in out["zones"]]
    assert ids == ["region_0:spa:0", "region_0:spa:1"]


def test_zone_id_unique_across_regions():
    spa_a = _spa("bedroom", 5, [[0, 0], [10, 0], [10, 10], [0, 10]])
    spa_b = _spa("living_room", 4, [[100, 0], [110, 0], [110, 10], [100, 10]])
    out = preview_to_polygon_json(_preview([
        _region("region_0", spa=[spa_a]),
        _region("region_1", spa=[spa_b]),
    ]))
    ids = [z["id"] for z in out["zones"]]
    assert ids == ["region_0:spa:0", "region_1:spa:0"]
    assert len(set(ids)) == len(ids)


# ─── class_name / class_id 보존 (★ examine §P0 #6 — 절대 변형 X) ─────────


def test_zone_preserves_raw_class_name_and_id():
    spa = _spa("bedroom", 5, [[0, 0], [10, 0], [10, 10], [0, 10]],
               semantic_label="lecture_room")   # OCR 후처리 결과
    out = preview_to_polygon_json(_preview([_region("region_0", spa=[spa])]))
    z = out["zones"][0]
    # zones 의 라벨은 semantic 결과로 표시되지만 raw 는 보존
    assert z["label"] == "lecture_room"
    assert z["rawClassName"] == "bedroom"
    assert z["rawClassId"] == 5


def test_adapter_does_not_mutate_input_polygon():
    """adapter 호출이 입력 SPA polygon dict 를 mutate 하지 않아야 함."""
    spa = _spa("bedroom", 5, [[0, 0], [10, 0], [10, 10], [0, 10]],
               semantic_label="lecture_room")
    snapshot = dict(spa)
    snapshot_points = list(spa["points"])

    pr = _preview([_region("region_0", spa=[spa])])
    _ = preview_to_polygon_json(pr)

    assert spa == snapshot
    assert spa["points"] == snapshot_points
    assert spa["class_name"] == "bedroom"
    assert spa["class_id"] == 5


# ─── label 우선순위 ───────────────────────────────────────────────────────


def test_label_priority_polygon_semantic_first():
    spa = _spa("bedroom", 5, [[0, 0], [10, 0], [10, 10], [0, 10]],
               semantic_label="lecture_room", class_name_ko="침실")
    out = preview_to_polygon_json(_preview([
        _region("region_0", spa=[spa], semantic_label="office")
    ]))
    # polygon-level semantic 가 가장 우선
    assert out["zones"][0]["label"] == "lecture_room"


def test_label_priority_falls_back_to_region_semantic_label():
    spa = _spa("bedroom", 5, [[0, 0], [10, 0], [10, 10], [0, 10]])
    out = preview_to_polygon_json(_preview([
        _region("region_0", spa=[spa], semantic_label="office")
    ]))
    # polygon 에 semantic_label 없음 → region.semantic_label 사용
    assert out["zones"][0]["label"] == "office"


def test_label_priority_falls_back_to_class_name_ko():
    spa = _spa("bedroom", 5, [[0, 0], [10, 0], [10, 10], [0, 10]],
               class_name_ko="침실")
    out = preview_to_polygon_json(_preview([_region("region_0", spa=[spa])]))
    # region.semantic_label 도 없음 → class_name_ko
    assert out["zones"][0]["label"] == "침실"


def test_label_priority_falls_back_to_class_name():
    spa = _spa("bedroom", 5, [[0, 0], [10, 0], [10, 10], [0, 10]])
    out = preview_to_polygon_json(_preview([_region("region_0", spa=[spa])]))
    # class_name_ko 도 없음 → class_name 모델 원본
    assert out["zones"][0]["label"] == "bedroom"


def test_label_priority_unknown_when_no_class():
    """class_name 도 없는 corner case — "unknown" fallback."""
    spa = {
        "class_id": 0,
        "area": 10.0,
        "points": [[0, 0], [10, 0], [10, 10], [0, 10]],
    }
    out = preview_to_polygon_json(_preview([_region("region_0", spa=[spa])]))
    assert out["zones"][0]["label"] == "unknown"


# ─── source / confidence ──────────────────────────────────────────────────


def test_source_uses_polygon_semantic_label_source_when_present():
    spa = _spa("bedroom", 5, [[0, 0], [10, 0], [10, 10], [0, 10]],
               semantic_label="lecture_room",
               semantic_label_source="ocr_text_match")
    out = preview_to_polygon_json(_preview([
        _region("region_0", spa=[spa], label_source="spa_model_fallback")
    ]))
    assert out["zones"][0]["source"] == "ocr_text_match"


def test_source_falls_back_to_region_label_source():
    spa = _spa("bedroom", 5, [[0, 0], [10, 0], [10, 10], [0, 10]])
    out = preview_to_polygon_json(_preview([
        _region("region_0", spa=[spa], label_source="spa_model_fallback")
    ]))
    assert out["zones"][0]["source"] == "spa_model_fallback"


def test_confidence_clamped_and_safe():
    # SPA polygon semantic conf 가 None / out-of-range / non-numeric 인 경우
    spa = _spa("bedroom", 5, [[0, 0], [10, 0], [10, 10], [0, 10]],
               semantic_label="lecture_room",
               semantic_label_confidence=None)   # None → region fallback
    out = preview_to_polygon_json(_preview([
        _region("region_0", spa=[spa], label_confidence=0.7)
    ]))
    assert out["zones"][0]["confidence"] == pytest.approx(0.7)


def test_confidence_uses_polygon_value_when_present():
    spa = _spa("bedroom", 5, [[0, 0], [10, 0], [10, 10], [0, 10]],
               semantic_label="lecture_room",
               semantic_label_confidence=0.42)
    out = preview_to_polygon_json(_preview([
        _region("region_0", spa=[spa], label_confidence=0.9)
    ]))
    assert out["zones"][0]["confidence"] == pytest.approx(0.42)


# ─── geometry ─────────────────────────────────────────────────────────────


def test_zone_points_are_polygon_points():
    points = [[10, 20], [110, 20], [110, 90], [10, 90]]
    spa = _spa("bedroom", 5, points)
    out = preview_to_polygon_json(_preview([_region("region_0", spa=[spa])]))
    assert out["zones"][0]["points"] == points


# ─── STR polygon 제외 ─────────────────────────────────────────────────────


def test_str_polygons_are_not_emitted_as_zones():
    """door/wall/window 같은 STR polygon 은 zone 으로 노출되지 않는다."""
    str_polys = [{"class_id": 3, "class_name": "wall", "area": 1.0,
                  "points": [[0, 0], [10, 0], [10, 5], [0, 5]]}]
    spa = _spa("bedroom", 5, [[0, 0], [10, 0], [10, 10], [0, 10]])
    out = preview_to_polygon_json(_preview([
        _region("region_0", spa=[spa], str_polys=str_polys)
    ]))
    # STR 1 + SPA 1 인데 zones 에는 SPA 만 1개 존재
    assert len(out["zones"]) == 1
    assert out["zones"][0]["rawClassName"] == "bedroom"


def test_no_spa_polygons_yields_empty_zones():
    out = preview_to_polygon_json(_preview([_region("region_0", spa=[])]))
    assert out["zones"] == []


# ─── multi-region / 복합 케이스 ──────────────────────────────────────────


def test_multi_region_zones_aggregated():
    out = preview_to_polygon_json(_preview([
        _region("region_0", spa=[
            _spa("bedroom", 5, [[0, 0], [10, 0], [10, 10], [0, 10]],
                 semantic_label="lecture_room",
                 semantic_label_source="ocr_text_match"),
            _spa("living_room", 4, [[20, 0], [30, 0], [30, 10], [20, 10]],
                 semantic_label="lounge",
                 semantic_label_source="ocr_text_match"),
        ], semantic_label="lecture_room", label_source="mixed"),
        _region("region_1", spa=[
            _spa("bedroom", 5, [[100, 100], [110, 100], [110, 110], [100, 110]]),
        ], semantic_label="bedroom", label_source="spa_model_fallback"),
    ]))
    assert [z["id"] for z in out["zones"]] == [
        "region_0:spa:0",
        "region_0:spa:1",
        "region_1:spa:0",
    ]
    assert [z["label"] for z in out["zones"]] == [
        "lecture_room", "lounge", "bedroom",
    ]
    assert [z["rawClassName"] for z in out["zones"]] == [
        "bedroom", "living_room", "bedroom",
    ]


def test_raw_preview_contains_full_dump():
    """rawPreview 는 result.model_dump() 와 정확히 동일한 구조."""
    spa = _spa("bedroom", 5, [[0, 0], [10, 0], [10, 10], [0, 10]])
    pr = _preview([_region("region_0", spa=[spa])])
    out = preview_to_polygon_json(pr)
    expected = pr.model_dump(mode="python")
    assert out["rawPreview"] == expected


# ─── BE-ready sample fixture contract ─────────────────────────────────────


def test_polygon_json_zone_sample_fixture_contract():
    """BE/FE/M6 와 합의된 sample fixture 가 adapter 출력과 일치하는지 확인.

    fixture 는 ``tests/ai/ml/serve/fixtures/polygon_json_zone_sample.json`` 이며
    canonical 한 단일 region + 1 SPA polygon 케이스를 담는다. 본 어댑터의
    출력 schema 가 변경되면 이 contract test 가 먼저 깨져 BE/FE 측 협의
    누락을 방지한다.
    """
    if not ZONE_SAMPLE_PATH.exists():
        pytest.skip(f"sample fixture not found: {ZONE_SAMPLE_PATH}")

    expected = json.loads(ZONE_SAMPLE_PATH.read_text(encoding="utf-8"))

    spa = _spa(
        "bedroom", 5,
        [[10, 10], [110, 10], [110, 90], [10, 90]],
        area=8000.0,
        semantic_label="lecture_room",
        semantic_label_source="ocr_text_match",
        semantic_label_confidence=0.86,
        semantic_label_matched_text="강의장 #1 75석",
        semantic_label_matched_alias="강의장",
    )
    pr = _preview(
        [_region(
            "region_0",
            spa=[spa],
            semantic_label="lecture_room",
            label_source="ocr_text_match",
            label_matched_text="강의장 #1 75석",
            label_confidence=0.86,
        )],
        height=709, width=1289, algo="anchor_living_room",
    )
    out = preview_to_polygon_json(pr)

    # 최상위 view contract — width/height/zones/schemaVersion 우선
    assert out["schemaVersion"] == expected["schemaVersion"]
    assert out["width"]  == expected["width"]
    assert out["height"] == expected["height"]
    assert out["zones"]  == expected["zones"]
    # rawPreview 는 형식만 검증 (model_dump 는 정렬/직렬화 detail 변동 가능)
    assert out["rawPreview"]["source_image"] == expected["rawPreview"]["source_image"]
    assert out["rawPreview"]["original_shape"] == expected["rawPreview"]["original_shape"]
    assert (
        out["rawPreview"]["regions"][0]["region_id"]
        == expected["rawPreview"]["regions"][0]["region_id"]
    )
