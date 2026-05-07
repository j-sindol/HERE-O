"""5-13c (S14P31A206-490) — FloorplanPreviewResult → BE/FE/M6 polygon_json 어댑터.

운영 출력 ``OcrResultMessage.polygon_json`` 은 두 표현을 함께 담는다.

  * **Front-/M6 view (top-level)**: ``width``, ``height``, ``zones[]``
    FE/M6 가 별도 AI schema 해석 없이 직접 소비할 수 있는 평탄화 표현.
  * **rawPreview (nested)**: 기존 ``FloorplanPreviewResult.model_dump()`` 결과를
    그대로 보존. AI 측 trace/evidence/재가공 입력으로 사용.

본 어댑터는 schema 변형이 아니라 **사후 view 추출**이다.

  - ``polygons.SPA[*].class_name`` / ``class_id`` 는 절대 덮어쓰지 않는다.
  - semantic 라벨은 ``zones[*].label`` (별도 필드) 로만 노출하고 SPA dict
    원본은 ``rawClassName`` / ``rawClassId`` 로 보존한다.
  - STR polygon (door/window/wall) 은 zone 으로 노출하지 않는다 — FE/M6 zone
    개념은 거주/사용 공간 단위(SPA polygon) 가 정합.

label 우선순위 (zones[*].label):
  1. ``polygons.SPA[i].semantic_label``        (5-13 OCR text-match 결과)
  2. ``region.semantic_label``                  (region summary)
  3. ``polygons.SPA[i].class_name_ko``          (한글 표기 가용 시)
  4. ``polygons.SPA[i].class_name``             (SPA 모델 원본)
  5. ``"unknown"``                              (최종 fallback)

zone id 규약: ``"{region_id}:spa:{i}"`` — region_id 와 SPA polygon 인덱스 결합.
deterministic 하므로 동일 입력 → 동일 id (회귀 비교 안전).
"""
from __future__ import annotations

from typing import Any

from .preview_schema import FloorplanPreviewResult


SCHEMA_VERSION = "floorplan_polygon_v2"


def _label_for_spa(spa: dict, region_semantic_label: str | None) -> str:
    """label 우선순위 — 5-13c 정책."""
    return (
        spa.get("semantic_label")
        or region_semantic_label
        or spa.get("class_name_ko")
        or spa.get("class_name")
        or "unknown"
    )


def _source_for_spa(spa: dict, region_label_source: str) -> str:
    """source 우선순위 — SPA polygon 자체 source 가 있으면 그것을, 아니면 region 의 source."""
    return spa.get("semantic_label_source") or region_label_source


def _confidence_for_spa(spa: dict, region_label_confidence: float) -> float:
    """confidence — SPA polygon semantic 결과가 있으면 그것을, 없으면 region 값.

    None / non-numeric 은 0.0 으로 안전 fallback.
    """
    val = spa.get("semantic_label_confidence")
    if val is None:
        val = region_label_confidence
    try:
        f = float(val)
    except (TypeError, ValueError):
        return 0.0
    if f < 0.0:
        return 0.0
    if f > 1.0:
        return 1.0
    return f


def _zone_for_spa_polygon(
    region_id: str,
    region_semantic_label: str | None,
    region_label_source: str,
    region_label_confidence: float,
    spa: dict,
    spa_index: int,
) -> dict[str, Any]:
    """단일 SPA polygon → zone dict.

    필드:
      id           : "{region_id}:spa:{i}"   deterministic
      label        : semantic label (위 우선순위)
      points       : geometry — SPA polygon 원본 points (mutate X)
      source       : label source (ocr_text_match | spa_model_fallback | mixed | unknown)
      confidence   : 0~1
      rawClassName : SPA 모델 원본 class_name (보존)
      rawClassId   : SPA 모델 원본 class_id (보존)
      regionId     : 소속 region_id
      matchedText  : OCR 매칭 원문 (있으면)
      matchedAlias : OCR 매칭 alias 사전 entry (있으면)
    """
    return {
        "id": f"{region_id}:spa:{spa_index}",
        "label": _label_for_spa(spa, region_semantic_label),
        "points": spa.get("points", []),
        "source": _source_for_spa(spa, region_label_source),
        "confidence": _confidence_for_spa(spa, region_label_confidence),
        "rawClassName": spa.get("class_name"),
        "rawClassId": spa.get("class_id"),
        "regionId": region_id,
        "matchedText": spa.get("semantic_label_matched_text"),
        "matchedAlias": spa.get("semantic_label_matched_alias"),
    }


def preview_to_polygon_json(result: FloorplanPreviewResult) -> dict[str, Any]:
    """FloorplanPreviewResult → BE/FE/M6 polygon_json view + rawPreview.

    ``original_shape`` 는 ``[H, W, C]`` 순서 (preview_schema validator 보장).

    반환 dict 는 BE 의 ``OcrResultMessage.polygon_json`` 으로 그대로 직렬화
    가능하고, FE/M6 는 ``width / height / zones[]`` 만으로 렌더링/추천이
    가능하도록 한다.
    """
    height = int(result.original_shape[0])
    width = int(result.original_shape[1])

    zones: list[dict[str, Any]] = []
    for region in result.regions:
        spa_polys = region.polygons.get("SPA", []) or []
        for i, spa in enumerate(spa_polys):
            zones.append(
                _zone_for_spa_polygon(
                    region_id=region.region_id,
                    region_semantic_label=region.semantic_label,
                    region_label_source=region.label_source,
                    region_label_confidence=region.label_confidence,
                    spa=spa,
                    spa_index=i,
                )
            )

    return {
        "schemaVersion": SCHEMA_VERSION,
        "width": width,
        "height": height,
        "zones": zones,
        "rawPreview": result.model_dump(mode="python"),
    }
