"""Unit tests for ml.datasets.floorplan_ssafy.extract_pptx (5-9 / S14P31A206-432).

Pure function 단위 테스트 + argparse --help smoke. PPT 실파일은 외부 의존이라
extract() 통합 테스트는 본 모듈에서 다루지 않음 (별도 evidence 첨부 정책).
"""
from __future__ import annotations

import sys
from types import SimpleNamespace

import pytest

from ml.datasets.floorplan_ssafy import extract_pptx as ep


# -----------------------------------------------------------------------------
# safe_filename — 파일명 sanitize
# -----------------------------------------------------------------------------

@pytest.mark.parametrize("label,expected", [
    ("8F", "8F"),
    ("B1F", "B1F"),
    ("B3~5F", "B3-5F"),       # tilde -> hyphen
    ("ground floor", "groundfloor"),  # space removed
    ("a/b", "a_b"),            # slash -> underscore
])
def test_safe_filename(label: str, expected: str) -> None:
    assert ep.safe_filename(label) == expected


# -----------------------------------------------------------------------------
# picture_area — None/예외 방어
# -----------------------------------------------------------------------------

def test_picture_area_normal() -> None:
    pic = SimpleNamespace(width=914400, height=914400)  # 1x1 inch in EMU
    assert ep.picture_area(pic) == 914400 * 914400


def test_picture_area_none_returns_zero() -> None:
    pic = SimpleNamespace(width=None, height=None)
    assert ep.picture_area(pic) == 0


def test_picture_area_exception_returns_zero() -> None:
    class Boom:
        @property
        def width(self) -> int:
            raise RuntimeError("EMU read fail")

        @property
        def height(self) -> int:
            return 100

    assert ep.picture_area(Boom()) == 0


# -----------------------------------------------------------------------------
# get_floor_label — 텍스트 프레임 mock
# -----------------------------------------------------------------------------

def _mk_shape(text: str | None) -> SimpleNamespace:
    """text=None 이면 has_text_frame=False, 아니면 True."""
    if text is None:
        return SimpleNamespace(has_text_frame=False)
    return SimpleNamespace(
        has_text_frame=True,
        text_frame=SimpleNamespace(text=text),
    )


def _mk_slide(shapes: list) -> SimpleNamespace:
    return SimpleNamespace(shapes=shapes)


def test_get_floor_label_finds_8F() -> None:
    slide = _mk_slide([_mk_shape(None), _mk_shape("8F"), _mk_shape("LOUNGE")])
    assert ep.get_floor_label(slide) == "8F"


def test_get_floor_label_finds_B1F() -> None:
    slide = _mk_slide([_mk_shape("B1F")])
    assert ep.get_floor_label(slide) == "B1F"


def test_get_floor_label_returns_none_when_no_text() -> None:
    slide = _mk_slide([_mk_shape(None), _mk_shape(None)])
    assert ep.get_floor_label(slide) is None


def test_get_floor_label_returns_none_when_no_F() -> None:
    slide = _mk_slide([_mk_shape("LOUNGE"), _mk_shape("HALL")])
    assert ep.get_floor_label(slide) is None


def test_get_floor_label_skips_long_text() -> None:
    """길이 > 10 인 텍스트는 floor label 후보에서 제외 (false positive 방어)."""
    slide = _mk_slide([_mk_shape("FLOOR PLAN — DETAILED DRAWING")])  # F 포함 + 길이 > 10
    assert ep.get_floor_label(slide) is None


def test_get_floor_label_returns_first_match() -> None:
    """첫 매칭 반환 — 시연 도면 layout 정합 (직사각형 = 첫 shape 가정)."""
    slide = _mk_slide([_mk_shape("8F"), _mk_shape("FL: ±0")])
    assert ep.get_floor_label(slide) == "8F"


# -----------------------------------------------------------------------------
# CLI --help smoke
# -----------------------------------------------------------------------------

def test_cli_help_exits_zero(capsys: pytest.CaptureFixture[str]) -> None:
    """argparse --help 정상 종료 (exit 0)."""
    saved = sys.argv
    sys.argv = ["extract_pptx.py", "--help"]
    try:
        with pytest.raises(SystemExit) as exc:
            ep.main()
        assert exc.value.code == 0
        out = capsys.readouterr().out
        assert "--source" in out
        assert "--dest" in out
        assert "--demo-target" in out
    finally:
        sys.argv = saved


# -----------------------------------------------------------------------------
# 상수 sanity
# -----------------------------------------------------------------------------

def test_default_demo_target_is_8F() -> None:
    assert ep.DEFAULT_DEMO_TARGET == "8F"


def test_demo_target_overlay_threshold_is_3() -> None:
    """3 미만 overlay 는 보존 X (false positive 노이즈 방어)."""
    assert ep.DEMO_TARGET_OVERLAY_THRESHOLD == 3
