"""SPA/STR 영문 class → 한글 라벨 매핑.

5-2 deliverable의 일부 — segmentation 결과의 사용자 표시·통계용 한글 라벨 부여.
floorplan_converter의 SPA_CLASS_NAMES / STR_CLASS_NAMES (영문 class_name) 와 1:1 대응.
"""
from __future__ import annotations


# SPA 13 클래스 — 영문 → 한글
# multipurpose vs utility는 의도적 분리(다목적실 vs 다용도실) — 통계·UI 클래스 구분 보존
SPA_LABEL_KO: dict[str, str] = {
    "multipurpose":  "다목적실",
    "elevator_hall": "엘리베이터홀",
    "stairs":        "계단",
    "living_room":   "거실",
    "bedroom":       "침실",
    "kitchen":       "주방",
    "entrance":      "현관",
    "balcony":       "발코니",
    "bathroom":      "욕실",
    "utility":       "다용도실",
    "dressroom":     "드레스룸",
    "other":         "기타",
    "elevator":      "엘리베이터",
}

# STR 3 클래스 — 영문 → 한글
STR_LABEL_KO: dict[str, str] = {
    "door":   "문",
    "window": "창문",
    "wall":   "벽",
}


def to_ko(class_name_en: str, *, fallback: str = "기타") -> str:
    """영문 class_name → 한글. SPA·STR 둘 다 조회 후 미매칭 시 fallback 반환."""
    return SPA_LABEL_KO.get(class_name_en) or STR_LABEL_KO.get(class_name_en, fallback)


def annotate_polygons_ko(polygons: list[dict], *, key: str = "class_name_ko") -> list[dict]:
    """polygon 리스트 각 entry에 한글 라벨 필드 추가 (얕은 복사 — 원본 비파괴).

    각 polygon dict는 'class_name' (영문) 필드를 가져야 함.
    반환 dict에는 영문 class_name 그대로 보존 + 신규 key(기본 'class_name_ko') 추가.
    """
    return [{**p, key: to_ko(p["class_name"])} for p in polygons]
