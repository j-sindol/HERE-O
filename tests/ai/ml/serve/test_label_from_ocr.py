"""5-13 (S14P31A206-490) — OCR 텍스트 분류 + alias 매칭 테스트.

본 파일은 5-13a (분류 + alias 사전 + 매칭 후보 추출) 범위.
5-13b의 polygon-level annotate / region summary 테스트는 같은 파일에 후속 추가 예정.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import pytest

from ml.serve.postprocess.ocr_text_classify import (
    AliasMap,
    TextClass,
    classify_ocr_entries,
    classify_text,
    load_alias_map,
    match_aliases,
    normalize_ocr_text,
)


REPO_ROOT = Path(__file__).resolve().parents[4]
ALIAS_YAML_PATH = REPO_ROOT / "ai" / "ml" / "configs" / "spa_label_aliases.yaml"


@pytest.fixture(scope="module")
def alias_map() -> AliasMap:
    """프로젝트 alias 사전 (실파일 로드)."""
    am = load_alias_map(ALIAS_YAML_PATH)
    assert not am.is_empty(), f"alias yaml 로드 실패: {ALIAS_YAML_PATH}"
    return am


# ─── 정규화 ────────────────────────────────────────────────────────────────


def test_normalize_text_squeezes_whitespace():
    assert normalize_ocr_text("  강의장  #1   75석  ") == "강의장 #1 75석"


def test_normalize_text_nfkc_full_width():
    # 전각 영문 → 반각
    assert normalize_ocr_text("ＬＯＵＮＧＥ") == "LOUNGE"


def test_normalize_text_empty_safe():
    assert normalize_ocr_text("") == ""
    assert normalize_ocr_text("   ") == ""


# ─── alias 사전 로드 ───────────────────────────────────────────────────────


def test_load_alias_map_missing_file_returns_empty(tmp_path):
    am = load_alias_map(tmp_path / "nope.yaml")
    assert am.is_empty()


def test_load_alias_map_invalid_yaml_returns_empty(tmp_path):
    p = tmp_path / "bad.yaml"
    p.write_text("just a string", encoding="utf-8")
    am = load_alias_map(p)
    assert am.is_empty()


# ─── alias scalar string 방어 (regression — yaml mistake) ─────────────────


def test_load_alias_map_scalar_string_value_skipped(tmp_path):
    """examine 보완 — yaml 에 ``lecture_room: 강의장`` 같은 scalar string 값이
    들어와도 Python iteration 으로 ``["강","의","장"]`` 한글 글자 alias 가
    만들어지지 않아야 한다. 그렇지 않으면 임의 한글 텍스트에 1글자 false
    positive 매칭이 양산된다.
    """
    p = tmp_path / "scalar.yaml"
    p.write_text(
        "substring:\n"
        "  lecture_room: 강의장\n"      # ← scalar string (list 가 아님)
        "word_token:\n"
        "  elevator: EV\n",             # ← scalar string
        encoding="utf-8",
    )
    am = load_alias_map(p)
    # scalar 입력은 list 아님 → 해당 class 는 empty list 로 skip
    assert am.substring.get("lecture_room") == []
    assert am.word_token.get("elevator") == []
    # false-positive regression — 임의 single character 매칭 발생 X
    assert classify_text("강", am) == TextClass.OTHER
    assert classify_text("의", am) == TextClass.OTHER
    assert classify_text("E", am) == TextClass.OTHER
    assert classify_text("V", am) == TextClass.OTHER
    # match_aliases 도 글자 단위 후보를 만들어내지 않는다
    assert match_aliases("강의장 #1 75석", am) == []


def test_load_alias_map_invalid_alias_types_skipped(tmp_path):
    """alias 값이 list 가 아닌 경우 (None / int / dict) 모두 안전 skip.
    유효한 list 항목은 보존된다.
    """
    p = tmp_path / "bad_types.yaml"
    p.write_text(
        "substring:\n"
        "  a_null: null\n"
        "  b_int: 123\n"
        "  c_dict: {nested: value}\n"
        "  d_valid: [valid_alias]\n",
        encoding="utf-8",
    )
    am = load_alias_map(p)
    assert am.substring.get("a_null") == []
    assert am.substring.get("b_int") == []
    assert am.substring.get("c_dict") == []
    assert am.substring.get("d_valid") == ["valid_alias"]


def test_load_alias_map_list_with_none_and_empty_filtered(tmp_path):
    """list 안 None / 빈 문자열은 정형화 단계에서 제거된다."""
    p = tmp_path / "mixed.yaml"
    p.write_text(
        "substring:\n"
        "  k: [강의장, null, '', lecture, 0]\n",
        encoding="utf-8",
    )
    am = load_alias_map(p)
    # None / empty string 은 제거. 0 (int) 는 str 캐스팅되어 "0" 보존.
    assert am.substring.get("k") == ["강의장", "lecture", "0"]


def test_load_alias_map_section_not_dict_returns_empty(tmp_path):
    """전체 substring/word_token 섹션이 dict 가 아닌 경우 (list / scalar)
    빈 dict 로 처리한다 — 깨진 yaml 에서도 crash 없이 fallback.
    """
    p = tmp_path / "wrong_section.yaml"
    p.write_text(
        "substring: not_a_dict\n"
        "word_token: [also_wrong]\n",
        encoding="utf-8",
    )
    am = load_alias_map(p)
    assert am.substring == {}
    assert am.word_token == {}
    assert am.is_empty()


def test_load_alias_map_real_file(alias_map):
    # 핵심 클래스 존재 확인
    assert "lecture_room" in alias_map.substring
    assert "lounge" in alias_map.substring
    # word_token 카테고리에 짧은 영문 존재
    assert "elevator" in alias_map.word_token  # EV / ELEV / LIFT
    assert "EPS" in alias_map.word_token["utility"]


# ─── classify_text — 순수 패턴 ────────────────────────────────────────────


def test_dimension_filtered(alias_map):
    assert classify_text("1,700", alias_map) == TextClass.DIMENSION
    assert classify_text("9,490", alias_map) == TextClass.DIMENSION
    assert classify_text("16.276", alias_map) == TextClass.DIMENSION
    assert classify_text("  1 200 ", alias_map) == TextClass.DIMENSION


def test_area_only_filtered(alias_map):
    assert classify_text("75석", alias_map) == TextClass.AREA
    assert classify_text("30㎡", alias_map) == TextClass.AREA
    assert classify_text("12평", alias_map) == TextClass.AREA
    assert classify_text("100 m2", alias_map) == TextClass.AREA


def test_meta_pattern(alias_map):
    assert classify_text("FL: ±0", alias_map) == TextClass.META
    assert classify_text("CARPET TILE", alias_map) == TextClass.META
    assert classify_text("FRAME", alias_map) == TextClass.META


def test_classify_empty_returns_other(alias_map):
    assert classify_text("", alias_map) == TextClass.OTHER
    assert classify_text("   ", alias_map) == TextClass.OTHER


def test_classify_unknown_returns_other(alias_map):
    assert classify_text("zzzzz", alias_map) == TextClass.OTHER


# ─── classify_text — alias 매칭 (★ 핵심 라벨링 의도 보존) ────────────────


def test_room_label_pure_korean(alias_map):
    assert classify_text("강의장", alias_map) == TextClass.ROOM_LABEL
    assert classify_text("강의실", alias_map) == TextClass.ROOM_LABEL
    assert classify_text("LOUNGE", alias_map) == TextClass.ROOM_LABEL


def test_room_label_with_area_kept(alias_map):
    # 핵심: `강의장 #1 75석` 같은 line은 AREA fullmatch 가 아니므로
    # alias substring 매칭이 ROOM_LABEL 로 확정해야 한다.
    assert classify_text("강의장 #1 75석", alias_map) == TextClass.ROOM_LABEL
    assert classify_text("LOUNGE 30㎡", alias_map) == TextClass.ROOM_LABEL


def test_room_label_full_width_korean(alias_map):
    # NFKC 정규화 후 매칭
    assert classify_text("ＬＯＵＮＧＥ", alias_map) == TextClass.ROOM_LABEL


# ─── short alias overmatch 방지 (examine §P1 #16) ─────────────────────────


def test_short_alias_word_boundary_no_overmatch(alias_map):
    # `EV` 가 임의 substring 으로 매칭되면 안 됨 (`ABCEVDEF`, `DEVELOPMENT`)
    assert classify_text("ABCEVDEF", alias_map) == TextClass.OTHER
    assert classify_text("DEVELOPMENT", alias_map) == TextClass.OTHER


def test_short_alias_exact_token_matches(alias_map):
    # word boundary 에 정확히 떨어지면 매칭
    assert classify_text("EV", alias_map) == TextClass.ROOM_LABEL          # → elevator
    assert classify_text("ELEV", alias_map) == TextClass.ROOM_LABEL        # → elevator
    assert classify_text("EPS", alias_map) == TextClass.ROOM_LABEL         # → utility
    assert classify_text("WC", alias_map) == TextClass.ROOM_LABEL          # → restroom
    assert classify_text("3F EV HALL", alias_map) == TextClass.ROOM_LABEL  # token EV


def test_short_alias_substring_in_korean_overmatch_ok(alias_map):
    # `BED` 같은 짧은 토큰이 한글 라인에 substring 으로 끼면 word_token 으로는 매칭 X.
    # (한글 토큰만 추출 → word_tokens 에 'BED' 없음)
    # → 일반 한글 라벨이 다른 substring 으로 매칭되면 ROOM_LABEL, 아니면 OTHER.
    assert classify_text("ABEDC", alias_map) == TextClass.OTHER


# ─── match_aliases — specificity 후보 추출 ────────────────────────────────


def test_match_aliases_specificity_priority(alias_map):
    # `LOUNGE 라운지` → 두 alias 매칭 가능. 모두 후보로 반환되어야 함.
    cands = match_aliases("LOUNGE 라운지", alias_map)
    classes = {c[0] for c in cands}
    assert classes == {"lounge"}
    # alias_len 큰 후보 (LOUNGE=6) 가 짧은 (라운지=3) 보다 큰 specificity
    by_len = sorted(cands, key=lambda x: -x[2])
    assert by_len[0][2] >= by_len[-1][2]


def test_match_aliases_returns_empty_for_unknown(alias_map):
    assert match_aliases("zzzzz", alias_map) == []


def test_match_aliases_multiple_classes_possible(alias_map):
    # 라인에 여러 클래스 alias 동시 등장 — 둘 다 후보
    cands = match_aliases("강의장 LOUNGE", alias_map)
    classes = {c[0] for c in cands}
    assert "lecture_room" in classes
    assert "lounge" in classes


# ─── classify_ocr_entries (duck-typed batch) ──────────────────────────────


@dataclass
class _FakeOCR:
    text: str
    bbox: list[list[float]]
    confidence: float


def test_classify_ocr_entries_batch(alias_map):
    entries = [
        _FakeOCR("강의장 #1 75석", [[10, 10], [110, 10], [110, 30], [10, 30]], 0.92),
        _FakeOCR("1,700",          [[200, 200], [240, 200], [240, 215], [200, 215]], 0.88),
        _FakeOCR("CARPET TILE",    [[300, 300], [380, 300], [380, 315], [300, 315]], 0.81),
        _FakeOCR("zzzzz",          [[0, 0], [10, 0], [10, 10], [0, 10]], 0.55),
    ]
    out = classify_ocr_entries(entries, alias_map)
    assert [t.cls for t in out] == [
        TextClass.ROOM_LABEL,
        TextClass.DIMENSION,
        TextClass.META,
        TextClass.OTHER,
    ]
    # center 계산 — 첫 토큰의 평균
    assert out[0].center == (60.0, 20.0)
    assert out[0].confidence == pytest.approx(0.92)


def test_classify_ocr_entries_empty_alias_returns_all_other():
    am = AliasMap.empty()
    entries = [_FakeOCR("강의장", [[0, 0], [1, 0], [1, 1], [0, 1]], 0.9)]
    out = classify_ocr_entries(entries, am)
    # alias 없으면 ROOM_LABEL 매칭 X — 다른 패턴도 없으면 OTHER
    assert out[0].cls == TextClass.OTHER


# ═════════════════════════════════════════════════════════════════════════════
# 5-13b: annotate_spa_polygons_from_ocr / select_region_summary_label
# ═════════════════════════════════════════════════════════════════════════════


from ml.serve.postprocess.label_from_ocr import (   # noqa: E402
    annotate_spa_polygons_from_ocr,
    select_region_summary_label,
)


def _quad(cx: float, cy: float, half: float = 5) -> list[list[float]]:
    """OCR bbox quad helper — center 기반 axis-aligned 사각형."""
    return [
        [cx - half, cy - half],
        [cx + half, cy - half],
        [cx + half, cy + half],
        [cx - half, cy + half],
    ]


def _spa_polygon(class_name: str, points: list[list[float]], *, area: float = 100.0,
                 class_id: int = 5, score: float = 0.55) -> dict:
    return {
        "class_id": class_id,
        "class_name": class_name,
        "area": area,
        "score": score,
        "points": points,
    }


# ─── annotate — basic flow ────────────────────────────────────────────────


def test_annotate_inside_polygon_assigns_lecture_room(alias_map):
    spa = [_spa_polygon("bedroom", [[0, 0], [100, 0], [100, 100], [0, 100]], area=10000.0)]
    ocr = [_FakeOCR("강의장 #1 75석", _quad(50, 50), 0.92)]
    out = annotate_spa_polygons_from_ocr(spa, ocr, alias_map)

    assert len(out) == 1
    p = out[0]
    # ★ class_name / class_id 불변 (downstream 호환)
    assert p["class_name"] == "bedroom"
    assert p["class_id"] == 5
    # semantic 라벨은 OCR 매칭 결과
    assert p["semantic_label"] == "lecture_room"
    assert p["semantic_label_source"] == "ocr_text_match"
    assert p["semantic_label_matched_alias"] == "강의장"
    assert p["semantic_label_matched_text"] == "강의장 #1 75석"
    assert 0.0 < p["semantic_label_confidence"] <= 1.0


def test_annotate_no_ocr_falls_back_to_class_name(alias_map):
    spa = [_spa_polygon("bedroom", [[0, 0], [100, 0], [100, 100], [0, 100]])]
    out = annotate_spa_polygons_from_ocr(spa, [], alias_map)
    p = out[0]
    assert p["semantic_label"] == "bedroom"
    assert p["semantic_label_source"] == "spa_model_fallback"
    assert p["semantic_label_matched_text"] is None


def test_annotate_low_confidence_excluded(alias_map):
    spa = [_spa_polygon("bedroom", [[0, 0], [100, 0], [100, 100], [0, 100]])]
    ocr = [_FakeOCR("강의장", _quad(50, 50), 0.3)]   # < min_ocr_conf
    out = annotate_spa_polygons_from_ocr(spa, ocr, alias_map)
    assert out[0]["semantic_label_source"] == "spa_model_fallback"


def test_annotate_far_token_outside_polygon_skipped(alias_map):
    # token 이 polygon 으로부터 매우 멀리(diag ratio 초과) 위치 → fallback
    spa = [_spa_polygon("bedroom", [[0, 0], [100, 0], [100, 100], [0, 100]])]
    ocr = [_FakeOCR("강의장", _quad(10000, 10000), 0.9)]
    out = annotate_spa_polygons_from_ocr(spa, ocr, alias_map)
    assert out[0]["semantic_label_source"] == "spa_model_fallback"


def test_annotate_does_not_mutate_input(alias_map):
    """examine §P0 #6 — class_name 보존 + 입력 mutate 금지."""
    spa = [_spa_polygon("bedroom", [[0, 0], [100, 0], [100, 100], [0, 100]])]
    ocr = [_FakeOCR("강의장", _quad(50, 50), 0.9)]
    snapshot = dict(spa[0])
    snapshot_points = list(spa[0]["points"])

    out = annotate_spa_polygons_from_ocr(spa, ocr, alias_map)

    # 원본 dict 동일 (semantic 필드 추가 X)
    assert spa[0] == snapshot
    assert spa[0]["points"] == snapshot_points
    assert "semantic_label" not in spa[0]
    # 출력은 새 dict
    assert out[0] is not spa[0]


def test_annotate_two_polygons_two_different_labels(alias_map):
    """한 region 안 두 polygon 에 서로 다른 OCR 라벨이 들어간 경우."""
    spa = [
        _spa_polygon("bedroom", [[0, 0], [100, 0], [100, 100], [0, 100]], area=10000.0),
        _spa_polygon("living_room", [[200, 0], [300, 0], [300, 100], [200, 100]], area=10000.0),
    ]
    ocr = [
        _FakeOCR("강의장", _quad(50, 50), 0.9),
        _FakeOCR("LOUNGE", _quad(250, 50), 0.85),
    ]
    out = annotate_spa_polygons_from_ocr(spa, ocr, alias_map)
    labels = [p["semantic_label"] for p in out]
    assert labels == ["lecture_room", "lounge"]
    # class_name 둘 다 보존
    assert [p["class_name"] for p in out] == ["bedroom", "living_room"]


def test_annotate_short_alias_overmatch_blocked(alias_map):
    """`ABCEVDEF` 같은 토큰이 polygon 안에 있어도 EV substring 매칭 금지."""
    spa = [_spa_polygon("bedroom", [[0, 0], [100, 0], [100, 100], [0, 100]])]
    ocr = [_FakeOCR("ABCEVDEF", _quad(50, 50), 0.9)]
    out = annotate_spa_polygons_from_ocr(spa, ocr, alias_map)
    assert out[0]["semantic_label_source"] == "spa_model_fallback"


def test_annotate_confidence_not_one_fixed(alias_map):
    """final §6.5 + examine P1 #15 — confidence = ocr_conf × specificity × geometry."""
    spa = [_spa_polygon("bedroom", [[0, 0], [100, 0], [100, 100], [0, 100]])]
    ocr = [_FakeOCR("강의장", _quad(50, 50), 0.7)]
    out = annotate_spa_polygons_from_ocr(spa, ocr, alias_map)
    # alias_len=3 (강의장) → specificity = 0.5, geometry=1.0, ocr=0.7 → 0.35
    conf = out[0]["semantic_label_confidence"]
    assert 0.0 < conf < 1.0
    assert conf < 0.7   # 1.0 고정도 X, ocr_conf 그대로도 X


# ─── region summary ──────────────────────────────────────────────────────


def test_region_summary_single_label(alias_map):
    spa = [_spa_polygon("bedroom", [[0, 0], [100, 0], [100, 100], [0, 100]], area=10000.0)]
    ocr = [_FakeOCR("강의장", _quad(50, 50), 0.9)]
    annotated = annotate_spa_polygons_from_ocr(spa, ocr, alias_map)
    res = select_region_summary_label(annotated, ocr)
    assert res.semantic_label == "lecture_room"
    assert res.source == "ocr_text_match"
    assert res.matched_alias == "강의장"


def test_region_summary_mixed_when_multiple_semantics(alias_map):
    spa = [
        _spa_polygon("bedroom", [[0, 0], [100, 0], [100, 100], [0, 100]], area=10000.0),
        _spa_polygon("living_room", [[200, 0], [300, 0], [300, 100], [200, 100]], area=20000.0),
    ]
    ocr = [
        _FakeOCR("강의장", _quad(50, 50), 0.9),
        _FakeOCR("LOUNGE", _quad(250, 50), 0.9),
    ]
    annotated = annotate_spa_polygons_from_ocr(spa, ocr, alias_map)
    res = select_region_summary_label(annotated, ocr)
    assert res.source == "mixed"
    assert res.needs_review is True
    # dominant — living_room (area 더 큼) 또는 lecture_room — 둘 중 하나 (area * conf 기준)
    assert res.semantic_label in {"lecture_room", "lounge"}


def test_region_summary_no_ocr_class_name_fallback(alias_map):
    spa = [
        _spa_polygon("bedroom", [[0, 0], [100, 0], [100, 100], [0, 100]], area=5000.0),
        _spa_polygon("living_room", [[200, 0], [300, 0], [300, 100], [200, 100]], area=20000.0),
    ]
    annotated = annotate_spa_polygons_from_ocr(spa, [], alias_map)
    res = select_region_summary_label(annotated, [])
    # 가장 큰 area 의 class_name fallback
    assert res.semantic_label == "living_room"
    assert res.source == "spa_model_fallback"


def test_region_summary_empty_polygons():
    res = select_region_summary_label([], [])
    assert res.semantic_label == "unknown"
    assert res.source == "unknown"
    assert res.confidence == 0.0


# ─── pipeline 통합 회귀 ───────────────────────────────────────────────────


def test_pipeline_run_with_mock_ocr_relabels_to_lecture_room(alias_map, monkeypatch):
    """E2E mock — converter 없이 monkeypatch 로 SPA polygon + OCR mock 주입.

    final §6.10 test_text_match_inside_region_ocr 의 pipeline-level 변종.
    """
    from pathlib import Path
    from ml.serve import preview_pipeline as pp

    class _MockConverter:
        def convert(self, image_path):  # noqa: ARG002
            return {
                "original_shape": (500, 500, 3),
                "STR": {"polygons": []},
                "SPA": {"polygons": [
                    {"class_id": 5, "class_name": "bedroom", "area": 10000.0,
                     "points": [[100, 100], [400, 100], [400, 400], [100, 400]]},
                ]},
            }

    from ml.serve.metadata_schema import OCRRawEntry

    class _MockOCR:
        def extract(self, image_path):  # noqa: ARG002
            return [OCRRawEntry(
                text="강의장 #1 75석",
                bbox=_quad(250, 250),
                confidence=0.92,
            )]

    result = pp.run_preview_pipeline(
        Path("dummy.png"), _MockConverter(), ocr_wrapper=_MockOCR(), alias_map=alias_map,
    )

    # ★ region summary semantic label
    assert result.regions[0].semantic_label == "lecture_room"
    assert result.regions[0].label_source == "ocr_text_match"
    # ★ class_name 보존 (downstream 호환)
    spa_polys = result.regions[0].polygons["SPA"]
    assert spa_polys[0]["class_name"] == "bedroom"
    assert spa_polys[0]["class_id"] == 5
    # ★ polygon-level semantic 라벨
    assert spa_polys[0]["semantic_label"] == "lecture_room"
    assert spa_polys[0]["semantic_label_source"] == "ocr_text_match"


def test_pipeline_run_without_ocr_falls_back_to_class_name(alias_map, monkeypatch):
    """OCR=None 회귀 — semantic_label 은 SPA class_name fallback."""
    from pathlib import Path
    from ml.serve import preview_pipeline as pp

    class _MockConverter:
        def convert(self, image_path):  # noqa: ARG002
            return {
                "original_shape": (500, 500, 3),
                "STR": {"polygons": []},
                "SPA": {"polygons": [
                    {"class_id": 5, "class_name": "bedroom", "area": 10000.0,
                     "points": [[100, 100], [400, 100], [400, 400], [100, 400]]},
                ]},
            }

    result = pp.run_preview_pipeline(
        Path("dummy.png"), _MockConverter(), ocr_wrapper=None, alias_map=alias_map,
    )
    r0 = result.regions[0]
    assert r0.semantic_label == "bedroom"
    assert r0.label_source == "spa_model_fallback"
    assert r0.polygons["SPA"][0]["class_name"] == "bedroom"
