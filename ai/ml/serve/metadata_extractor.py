"""5-4.1 OCR raw → FloorplanMetadata 변환.

핵심 정책:
- 필수 필드(complex_name/drawing_title/building_type/unit_type) 추출 실패 시
  `UNKNOWN_PLACEHOLDER` + needs_review=True. raise X.
- field_confidence 키 = schema 필드명 정확 일치.
- overall_confidence = REQUIRED_FIELDS의 동일 가중 평균. 누락 필드는 0.0.
- needs_review 트리거:
    a) overall_confidence < threshold (기본 0.7)
    b) REQUIRED_FIELDS 중 하나라도 UNKNOWN
    c) REQUIRED_FIELDS 중 하나라도 confidence < 0.5
- 파일명 fallback: APT_FP_STR_..., DEH_FP_STR_... → building_type 추출.
"""
from __future__ import annotations

import re
from typing import Optional

from .metadata_schema import (
    REQUIRED_FIELDS,
    UNKNOWN_PLACEHOLDER,
    FloorplanMetadata,
    MetadataSource,
    OCRRawEntry,
)


# ---------------------------------------------------------------------
# 패턴 (도면 텍스트 정형 추출)
# ---------------------------------------------------------------------

PYEONG_PATTERN = re.compile(r"(\d{1,3}(?:\.\d)?)\s*(?:평|PYEONG|py)", re.IGNORECASE)
AREA_PATTERN = re.compile(r"(\d{1,3}(?:\.\d{1,2})?)\s*(?:m\s*²|㎡|m\s*2|sqm|SQM)", re.IGNORECASE)
UNIT_TYPE_PATTERN = re.compile(r"(\d{2,3}\s*[A-Za-z]{0,2})\s*형")

# 파일명 fallback (file_stem hint)
FILENAME_BUILDING_TYPE_MAP: dict[str, str] = {
    "APT": "APT",
    "DEH": "DEH",
    "OFC": "OFC",
    "VIL": "VIL",
}

# Confidence thresholds
DEFAULT_NEEDS_REVIEW_OVERALL = 0.7
DEFAULT_NEEDS_REVIEW_FIELD = 0.5


# ---------------------------------------------------------------------
# 헬퍼
# ---------------------------------------------------------------------

def _select_best(entries: list[OCRRawEntry], pattern: re.Pattern) -> Optional[tuple[str, float]]:
    """패턴 일치 entries 중 confidence 최고 1건 → (text 일치 그룹, conf)."""
    best: tuple[str, float] | None = None
    for entry in entries:
        match = pattern.search(entry.text)
        if not match:
            continue
        if best is None or entry.confidence > best[1]:
            best = (match.group(1).strip(), entry.confidence)
    return best


def _building_type_from_stem(file_stem: str) -> tuple[str, float] | None:
    """파일명 prefix에서 building_type fallback 추출. 예: APT_FP_STR_xxx → ('APT', 0.95)."""
    if not file_stem:
        return None
    upper = file_stem.upper()
    for prefix, btype in FILENAME_BUILDING_TYPE_MAP.items():
        if upper.startswith(prefix):
            return (btype, 0.95)   # 파일명 기반 fallback — 비교적 신뢰 높음
    return None


def _coerce_float(text: str) -> Optional[float]:
    text = text.strip().replace(" ", "")
    try:
        return float(text)
    except ValueError:
        return None


def compute_overall_confidence(field_confidence: dict[str, float]) -> float:
    """REQUIRED_FIELDS 평균. 누락 필드는 0.0. 식: mean(get(k, 0.0) for k in REQUIRED)."""
    confs = [field_confidence.get(k, 0.0) for k in REQUIRED_FIELDS]
    return sum(confs) / len(confs)


def compute_needs_review(
    metadata_dict: dict[str, str | float | None],
    field_confidence: dict[str, float],
    overall_confidence: float,
    *,
    overall_threshold: float = DEFAULT_NEEDS_REVIEW_OVERALL,
    field_threshold: float = DEFAULT_NEEDS_REVIEW_FIELD,
) -> bool:
    """needs_review 트리거 — 셋 중 하나라도 충족."""
    if overall_confidence < overall_threshold:
        return True
    for key in REQUIRED_FIELDS:
        if metadata_dict.get(key) == UNKNOWN_PLACEHOLDER:
            return True
        if field_confidence.get(key, 0.0) < field_threshold:
            return True
    return False


# ---------------------------------------------------------------------
# 메인 추출 함수
# ---------------------------------------------------------------------

def extract_metadata(
    boxes: list[OCRRawEntry],
    *,
    file_stem: str | None = None,
    overall_threshold: float = DEFAULT_NEEDS_REVIEW_OVERALL,
    field_threshold: float = DEFAULT_NEEDS_REVIEW_FIELD,
) -> FloorplanMetadata:
    """OCR boxes → FloorplanMetadata.

    file_stem hint:
      - 파일명 fallback (building_type 추출)
      - drawing_title fallback (OCR로 못 잡으면 stem 자체)
    추출 실패 필드는 UNKNOWN_PLACEHOLDER + confidence=0.0. raise X.
    """
    field_confidence: dict[str, float] = {}
    extracted: dict[str, object] = {}

    # 1. building_type — 파일명 fallback 우선 (도면 내 텍스트로 잘 안 나타남)
    bt_fallback = _building_type_from_stem(file_stem) if file_stem else None
    if bt_fallback:
        extracted["building_type"], field_confidence["building_type"] = bt_fallback
    else:
        extracted["building_type"] = UNKNOWN_PLACEHOLDER

    # 2. unit_type (84A 형, 99 형 등) — OCR 패턴 매칭
    ut = _select_best(boxes, UNIT_TYPE_PATTERN)
    if ut:
        extracted["unit_type"] = ut[0].replace(" ", "")
        field_confidence["unit_type"] = ut[1]
    else:
        extracted["unit_type"] = UNKNOWN_PLACEHOLDER

    # 3. area_sqm (선택)
    area = _select_best(boxes, AREA_PATTERN)
    if area:
        val = _coerce_float(area[0])
        if val is not None:
            extracted["area_sqm"] = val
            field_confidence["area_sqm"] = area[1]

    # 4. pyeong (선택)
    pyeong = _select_best(boxes, PYEONG_PATTERN)
    if pyeong:
        val = _coerce_float(pyeong[0])
        if val is not None:
            extracted["pyeong"] = val
            field_confidence["pyeong"] = pyeong[1]

    # 5. complex_name + drawing_title — 가장 신뢰 높은 긴 텍스트 2건 (heuristic 1차)
    #    OCR로 정확 분리하기 어려운 영역 → 1차에선 단순 휴리스틱 + needs_review로 다음 단계 보조
    candidates = sorted(
        [b for b in boxes if len(b.text.strip()) >= 3 and b.confidence > 0.5],
        key=lambda b: (b.confidence, len(b.text)),
        reverse=True,
    )
    if len(candidates) >= 1:
        extracted["complex_name"] = candidates[0].text.strip()
        field_confidence["complex_name"] = candidates[0].confidence
    else:
        extracted["complex_name"] = UNKNOWN_PLACEHOLDER

    if len(candidates) >= 2:
        extracted["drawing_title"] = candidates[1].text.strip()
        field_confidence["drawing_title"] = candidates[1].confidence
    elif file_stem:
        # drawing_title fallback = file_stem
        extracted["drawing_title"] = file_stem
        field_confidence["drawing_title"] = 0.5   # fallback 신뢰도
    else:
        extracted["drawing_title"] = UNKNOWN_PLACEHOLDER

    # 6. household_or_unit_id (선택, 1차 미구현 — 후속에서 패턴 추가)

    # 7. confidence 집계
    overall = compute_overall_confidence(field_confidence)

    # 8. needs_review
    needs_review = compute_needs_review(
        {k: extracted.get(k) for k in REQUIRED_FIELDS},
        field_confidence,
        overall,
        overall_threshold=overall_threshold,
        field_threshold=field_threshold,
    )

    return FloorplanMetadata(
        complex_name=str(extracted["complex_name"]),
        drawing_title=str(extracted["drawing_title"]),
        building_type=str(extracted["building_type"]),
        unit_type=str(extracted["unit_type"]),
        area_sqm=extracted.get("area_sqm"),  # type: ignore[arg-type]
        pyeong=extracted.get("pyeong"),  # type: ignore[arg-type]
        household_or_unit_id=extracted.get("household_or_unit_id"),  # type: ignore[arg-type]
        field_confidence=field_confidence,
        overall_confidence=overall,
        needs_review=needs_review,
        source=MetadataSource.OCR,
        raw_ocr_text=boxes,
    )
