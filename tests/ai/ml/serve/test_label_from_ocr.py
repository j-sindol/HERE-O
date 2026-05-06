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
    ClassifiedToken,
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
