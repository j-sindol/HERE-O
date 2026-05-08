"""5-13d (S14P31A206-490) — M4Pipeline.process() polygon_json 통합 테스트.

본 테스트는 M4Pipeline.process() 가 무거운 모델 (FloorplanConverter / PaddleOCR)
없이도 단위 테스트되도록 monkeypatch 로 ``run_preview_pipeline`` 을 mock 한다.

검증 포인트:
  1. FloorplanPreviewResult 가 들어오면 polygon_json view 로 반환된다.
  2. 반환 dict 는 schemaVersion/width/height/zones[]/rawPreview 를 모두 포함한다.
  3. dict fallback (run_preview_pipeline 가 dict 를 반환하는 예외적 경로) 보존.
  4. SPA ``class_name`` / ``class_id`` 는 ``rawClassName`` / ``rawClassId`` 로 그대로 전달.
  5. run_preview_pipeline 예외는 PipelineProcessError 로 전파.
  6. Pydantic-like (``model_dump`` 보유) 객체도 dict 로 캐스팅된다.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from ml.serve.metadata_schema import FloorplanMetadata
from ml.serve.ocr_worker.pipeline import (
    M4Pipeline,
    PipelineProcessError,
)
from ml.serve.preview_schema import FloorplanPreviewResult, FloorplanRegionResult


# ─── helpers ──────────────────────────────────────────────────────────────


def _meta() -> FloorplanMetadata:
    return FloorplanMetadata(
        complex_name="SSAFY", drawing_title="8F",
        building_type="EDU", unit_type="8F",
    )


def _spa(class_name: str, class_id: int, points: list[list[float]],
         **extra) -> dict:
    base = {
        "class_id": class_id,
        "class_name": class_name,
        "area": 100.0,
        "points": points,
    }
    base.update(extra)
    return base


def _preview_result(spa_polygons: list[dict], *,
                    height: int = 709, width: int = 1289) -> FloorplanPreviewResult:
    return FloorplanPreviewResult(
        source_image="/tmp/8F.png",
        original_shape=[height, width, 3],
        is_multi_unit=False,
        regions=[FloorplanRegionResult(
            region_id="region_0", bbox=[0.0, 0.0, 100.0, 100.0],
            metadata=_meta(),
            polygons={"STR": [], "SPA": spa_polygons},
            needs_review=False,
            semantic_label="lecture_room",
            label_source="ocr_text_match",
            label_matched_text="강의장",
            label_confidence=0.86,
        )],
        split_algorithm="anchor_living_room",
    )


def _make_pipeline_with_stubs(monkeypatch: pytest.MonkeyPatch,
                              fake_run_result: Any) -> M4Pipeline:
    """무거운 모델 로드 회피 — converter / ocr / run_preview_pipeline 모두 stub."""
    p = M4Pipeline(enable_ocr=False)
    # converter / ocr 강제 주입 (lazy 로드 우회)
    p._converter = object()      # type: ignore[assignment]
    p._ocr_wrapper = None
    p.enable_ocr = False

    def _stub_run_preview_pipeline(image_path, converter, ocr_wrapper):  # noqa: ARG001
        if isinstance(fake_run_result, Exception):
            raise fake_run_result
        return fake_run_result

    # M4Pipeline.process 가 lazy import 하므로 모듈 namespace 에 직접 patch
    import ml.serve.preview_pipeline as pp_mod
    monkeypatch.setattr(pp_mod, "run_preview_pipeline", _stub_run_preview_pipeline)
    return p


# ─── (1) FloorplanPreviewResult → polygon_json view ──────────────────────


def test_process_returns_polygon_json_view(monkeypatch):
    spa = _spa("bedroom", 5, [[10, 10], [110, 10], [110, 90], [10, 90]],
               semantic_label="lecture_room",
               semantic_label_source="ocr_text_match",
               semantic_label_confidence=0.86,
               semantic_label_matched_text="강의장",
               semantic_label_matched_alias="강의장")
    pr = _preview_result([spa], height=709, width=1289)

    p = _make_pipeline_with_stubs(monkeypatch, pr)
    out = p.process(Path("dummy.png"))

    # top-level shape
    assert isinstance(out, dict)
    assert out["schemaVersion"] == "floorplan_polygon_v2"
    assert out["width"] == 1289
    assert out["height"] == 709
    assert isinstance(out["zones"], list) and len(out["zones"]) == 1
    assert "rawPreview" in out


def test_process_zone_fields_complete(monkeypatch):
    spa = _spa("bedroom", 5, [[10, 10], [110, 10], [110, 90], [10, 90]],
               semantic_label="lecture_room",
               semantic_label_source="ocr_text_match",
               semantic_label_confidence=0.86,
               semantic_label_matched_text="강의장",
               semantic_label_matched_alias="강의장")
    pr = _preview_result([spa])
    p = _make_pipeline_with_stubs(monkeypatch, pr)
    out = p.process(Path("dummy.png"))

    z = out["zones"][0]
    assert {"id", "label", "points", "source", "confidence",
            "rawClassName", "rawClassId", "regionId",
            "matchedText", "matchedAlias"} <= set(z.keys())
    assert z["id"] == "region_0:spa:0"
    assert z["regionId"] == "region_0"


# ─── (2) class_name / class_id 보존 ──────────────────────────────────────


def test_process_preserves_raw_class_name_and_id(monkeypatch):
    """SPA 모델 원본 class_name=bedroom / class_id=5 는 zone 에서 rawClassName/
    rawClassId 로 그대로 전달되어야 한다 (semantic 라벨로 덮어쓰기 X)."""
    spa = _spa("bedroom", 5, [[10, 10], [110, 10], [110, 90], [10, 90]],
               semantic_label="lecture_room",
               semantic_label_source="ocr_text_match")
    pr = _preview_result([spa])
    p = _make_pipeline_with_stubs(monkeypatch, pr)
    out = p.process(Path("dummy.png"))

    z = out["zones"][0]
    # 라벨은 semantic 결과
    assert z["label"] == "lecture_room"
    # raw 는 SPA 모델 원본
    assert z["rawClassName"] == "bedroom"
    assert z["rawClassId"] == 5

    # rawPreview 안의 polygon dict 도 class_name/class_id 보존
    rp_spa = out["rawPreview"]["regions"][0]["polygons"]["SPA"][0]
    assert rp_spa["class_name"] == "bedroom"
    assert rp_spa["class_id"] == 5


# ─── (3) dict fallback 보존 ───────────────────────────────────────────────


def test_process_dict_fallback_preserved(monkeypatch):
    """run_preview_pipeline 이 예외적으로 dict 반환 시 그대로 통과 (기존 동작)."""
    fake_dict = {
        "schemaVersion": "legacy",
        "regions": [{"region_id": "region_0"}],
        "_note": "raw dict path",
    }
    p = _make_pipeline_with_stubs(monkeypatch, fake_dict)
    out = p.process(Path("dummy.png"))

    # adapter 적용되지 않고 원본 dict 그대로
    assert out is fake_dict
    assert out["_note"] == "raw dict path"
    assert "zones" not in out          # adapter 안 거침 → zones 없음


# ─── (4) Pydantic-like 객체 fallback (model_dump 가능) ────────────────────


def test_process_other_pydantic_falls_back_to_model_dump(monkeypatch):
    class FakePydantic:
        def model_dump(self, mode="python"):  # noqa: ARG002
            return {"_kind": "fake", "value": 42}

    p = _make_pipeline_with_stubs(monkeypatch, FakePydantic())
    out = p.process(Path("dummy.png"))

    assert out == {"_kind": "fake", "value": 42}


def test_process_unsupported_result_raises(monkeypatch):
    p = _make_pipeline_with_stubs(monkeypatch, object())
    with pytest.raises(AttributeError):
        p.process(Path("dummy.png"))


# ─── (5) 예외 전파 ────────────────────────────────────────────────────────


def test_process_propagates_pipeline_errors(monkeypatch):
    p = _make_pipeline_with_stubs(monkeypatch, RuntimeError("boom inside pipeline"))
    with pytest.raises(PipelineProcessError) as exc_info:
        p.process(Path("dummy.png"))
    assert "boom inside pipeline" in str(exc_info.value)
    assert "RuntimeError" in str(exc_info.value)


# ─── (6) raw preview 안에 SPA semantic 필드도 함께 보존 ─────────────────


def test_process_raw_preview_keeps_semantic_fields(monkeypatch):
    spa = _spa("bedroom", 5, [[10, 10], [110, 10], [110, 90], [10, 90]],
               semantic_label="lecture_room",
               semantic_label_source="ocr_text_match",
               semantic_label_confidence=0.86,
               semantic_label_matched_text="강의장",
               semantic_label_matched_alias="강의장")
    pr = _preview_result([spa])
    p = _make_pipeline_with_stubs(monkeypatch, pr)
    out = p.process(Path("dummy.png"))

    rp = out["rawPreview"]
    assert rp["regions"][0]["semantic_label"] == "lecture_room"
    assert rp["regions"][0]["label_source"] == "ocr_text_match"
    rp_spa = rp["regions"][0]["polygons"]["SPA"][0]
    assert rp_spa["semantic_label"] == "lecture_room"
    assert rp_spa["semantic_label_matched_alias"] == "강의장"


# ─── (7) STR polygon 은 zone 에 포함되지 않는다 ──────────────────────────


def test_process_str_polygons_not_in_zones(monkeypatch):
    spa = _spa("bedroom", 5, [[10, 10], [110, 10], [110, 90], [10, 90]],
               semantic_label="lecture_room")
    pr = FloorplanPreviewResult(
        source_image="/tmp/8F.png",
        original_shape=[709, 1289, 3],
        is_multi_unit=False,
        regions=[FloorplanRegionResult(
            region_id="region_0", bbox=[0.0, 0.0, 100.0, 100.0],
            metadata=_meta(),
            polygons={
                "STR": [{"class_id": 3, "class_name": "wall", "area": 1.0,
                         "points": [[0, 0], [10, 0], [10, 5], [0, 5]]}],
                "SPA": [spa],
            },
            needs_review=False,
            semantic_label="lecture_room",
            label_source="ocr_text_match",
        )],
        split_algorithm="anchor_living_room",
    )
    p = _make_pipeline_with_stubs(monkeypatch, pr)
    out = p.process(Path("dummy.png"))

    # STR(wall) 은 zone 으로 노출되지 않음 — SPA 만 1개
    assert len(out["zones"]) == 1
    assert out["zones"][0]["rawClassName"] == "bedroom"
    # rawPreview 의 STR polygon 은 그대로 보존
    assert out["rawPreview"]["regions"][0]["polygons"]["STR"][0]["class_name"] == "wall"


# ─── (8) 5-18 polygon rectifier 통합 (S14P31A206-516) ──────────────────────


def _noisy_rectangle_points() -> list[list[float]]:
    """1~3 px wiggling 사각형 (16 vertex). 5-18 후처리로 4 vertex 정사각형 예상."""
    return [
        [10, 10], [55, 11], [100, 9], [150, 10], [199, 10.5],
        [200, 60], [199.5, 110], [200, 160],
        [199, 199], [150, 198.5], [100, 200], [50, 199.2], [11, 200],
        [10, 150], [10.5, 100], [9.5, 50],
    ]


def test_process_applies_rectifier_to_noisy_polygon(monkeypatch):
    """5-18 — process() 출력의 zones[].points 가 후처리 직선화 결과여야 함."""
    spa = _spa("bedroom", 5, _noisy_rectangle_points(),
               semantic_label="lecture_room",
               semantic_label_source="ocr_text_match",
               semantic_label_confidence=0.86)
    pr = _preview_result([spa], height=200, width=200)

    p = _make_pipeline_with_stubs(monkeypatch, pr)
    out = p.process(Path("dummy.png"))

    pts = out["zones"][0]["points"]
    # 입력 vertex 16 → 후처리 후 < 16 (직선화로 collinear / dedup 진행)
    assert len(pts) < 16
    # 4-vertex 정사각형 근처로 수렴
    assert len(pts) <= 6
    # rawClassName / rawClassId 보존
    assert out["zones"][0]["rawClassName"] == "bedroom"
    assert out["zones"][0]["rawClassId"] == 5


def test_process_fallback_zone_returns_original_points(monkeypatch):
    """후처리 fallback 발생 zone 도 valid polygon_json 으로 반환되어야 함.
    hourglass (self-intersection) 입력 → fallback → 원본 그대로."""
    hourglass = [[10, 10], [90, 90], [90, 10], [10, 90]]
    spa = _spa("other", 12, hourglass)
    pr = _preview_result([spa], height=100, width=100)

    p = _make_pipeline_with_stubs(monkeypatch, pr)
    out = p.process(Path("dummy.png"))

    # fallback — 원본 그대로
    assert out["zones"][0]["points"] == hourglass
    # 전체 payload 는 valid (다른 필드 보존)
    assert out["schemaVersion"] == "floorplan_polygon_v2"
    assert out["zones"][0]["rawClassName"] == "other"


def test_process_no_production_trace_keys_added(monkeypatch):
    """5-18 production 정책 — pointsOriginal / refineSource 등 추가 키 0."""
    spa = _spa("bedroom", 5, _noisy_rectangle_points(),
               semantic_label="lecture_room")
    pr = _preview_result([spa], height=200, width=200)

    p = _make_pipeline_with_stubs(monkeypatch, pr)
    out = p.process(Path("dummy.png"))

    z = out["zones"][0]
    assert "pointsOriginal" not in z
    assert "refineSource" not in z
    assert "rulesApplied" not in z
    # 기존 5-13c 필드만 존재
    assert set(z.keys()) == {
        "id", "label", "points", "source", "confidence",
        "rawClassName", "rawClassId", "regionId",
        "matchedText", "matchedAlias",
    }


def test_process_rawpreview_unchanged_after_rectifier(monkeypatch):
    """rawPreview 는 후처리에 의해 수정되지 않음 (5-13 trace 그대로 보존)."""
    spa = _spa("bedroom", 5, _noisy_rectangle_points())
    pr = _preview_result([spa], height=200, width=200)

    p = _make_pipeline_with_stubs(monkeypatch, pr)
    out = p.process(Path("dummy.png"))

    # rawPreview 의 SPA polygon 은 noisy 원본 그대로 (rectifier 가 zones 만 건드림)
    rp_spa = out["rawPreview"]["regions"][0]["polygons"]["SPA"][0]
    assert rp_spa["points"] == _noisy_rectangle_points()
    assert rp_spa["class_name"] == "bedroom"
