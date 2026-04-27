"""SPA/STR 한글 라벨 매핑 단위 테스트."""
from __future__ import annotations

from ml.serve.floorplan_converter import SPA_CLASS_NAMES, STR_CLASS_NAMES
from ml.serve.labels import (
    SPA_LABEL_KO,
    STR_LABEL_KO,
    annotate_polygons_ko,
    to_ko,
)


def test_to_ko_covers_all_spa_and_str_classes():
    """SPA 13개 + STR 3개 영문 class 모두 한글 매핑 존재."""
    for class_name_en in SPA_CLASS_NAMES.values():
        assert class_name_en in SPA_LABEL_KO, f"SPA {class_name_en} 한글 매핑 누락"
        assert to_ko(class_name_en) == SPA_LABEL_KO[class_name_en]

    for class_name_en in STR_CLASS_NAMES.values():
        assert class_name_en in STR_LABEL_KO, f"STR {class_name_en} 한글 매핑 누락"
        assert to_ko(class_name_en) == STR_LABEL_KO[class_name_en]

    # 의도적 분리 — multipurpose vs utility
    assert SPA_LABEL_KO["multipurpose"] == "다목적실"
    assert SPA_LABEL_KO["utility"] == "다용도실"
    assert SPA_LABEL_KO["multipurpose"] != SPA_LABEL_KO["utility"]


def test_to_ko_unknown_class_uses_default_fallback():
    assert to_ko("unknown_class") == "기타"
    assert to_ko("") == "기타"


def test_to_ko_custom_fallback():
    assert to_ko("unknown_class", fallback="???") == "???"
    assert to_ko("not_a_class", fallback="N/A") == "N/A"


def test_annotate_polygons_ko_non_destructive():
    """원본 dict 비파괴 + 신규 key 'class_name_ko' 부여."""
    original = [
        {"class_id": 4, "class_name": "living_room", "area": 1000, "points": [[0, 0]]},
        {"class_id": 1, "class_name": "door", "area": 50, "points": [[1, 1]]},
        {"class_id": 99, "class_name": "unknown_xyz", "area": 10, "points": [[2, 2]]},
    ]
    original_snapshot = [dict(p) for p in original]

    annotated = annotate_polygons_ko(original)

    # 결과 검증
    assert annotated[0]["class_name_ko"] == "거실"
    assert annotated[1]["class_name_ko"] == "문"
    assert annotated[2]["class_name_ko"] == "기타"  # fallback

    # 영문 class_name 보존
    assert annotated[0]["class_name"] == "living_room"
    assert annotated[1]["class_name"] == "door"

    # 원본 비파괴
    for orig, snap in zip(original, original_snapshot):
        assert orig == snap, "annotate_polygons_ko가 원본을 mutate"
        assert "class_name_ko" not in orig, "원본 dict에 신규 key 추가됨"
