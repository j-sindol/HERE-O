"""ocr_paddleocr.py 단위 테스트 — PaddleOCR 미설치 시 친절 에러 / 설치 시 auto-skip."""
from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

from ml.serve.ocr_paddleocr import (
    PaddleOCRWrapper,
    _normalize_bbox,
    _parse_paddle_result,
)


PADDLEOCR_AVAILABLE = importlib.util.find_spec("paddleocr") is not None


# ---- friendly import error (PaddleOCR 미설치 시) ----


@pytest.mark.skipif(PADDLEOCR_AVAILABLE, reason="paddleocr installed — friendly error path 검증 불가")
def test_paddleocr_wrapper_friendly_install_error():
    """PaddleOCR 미설치 환경 — 친절한 에러 + 설치 안내."""
    wrapper = PaddleOCRWrapper()
    with pytest.raises(ImportError, match="uv sync --extra ocr"):
        _ = wrapper.ocr   # property 접근 시 lazy import → ImportError


# ---- _normalize_bbox 단위 ----


def test_normalize_bbox_valid_quad():
    quad = [[0, 0], [10, 0], [10, 5], [0, 5]]
    assert _normalize_bbox(quad) == [[0.0, 0.0], [10.0, 0.0], [10.0, 5.0], [0.0, 5.0]]


def test_normalize_bbox_wrong_point_count():
    assert _normalize_bbox([[0, 0], [1, 1], [2, 2]]) is None


def test_normalize_bbox_wrong_coord_count():
    assert _normalize_bbox([[0, 0], [1, 1, 2], [2, 2], [3, 3]]) is None


def test_normalize_bbox_non_numeric():
    assert _normalize_bbox([["a", "b"], [1, 1], [2, 2], [3, 3]]) is None


def test_normalize_bbox_numpy_array():
    np = pytest.importorskip("numpy")
    quad = np.array([[0, 0], [10, 0], [10, 5], [0, 5]], dtype=np.float32)
    out = _normalize_bbox(quad)
    assert out == [[0.0, 0.0], [10.0, 0.0], [10.0, 5.0], [0.0, 5.0]]


# ---- _parse_paddle_result 단위 ----


def test_parse_paddle_result_v2_format():
    """v2.x: [[bbox_quad, (text, conf)], ...]"""
    raw = [
        [
            [[[0, 0], [10, 0], [10, 5], [0, 5]], ("래미안", 0.95)],
            [[[0, 10], [10, 10], [10, 15], [0, 15]], ("84A형", 0.88)],
        ]
    ]
    out = _parse_paddle_result(raw)
    assert len(out) == 2
    assert out[0].text == "래미안"
    assert out[0].confidence == 0.95
    assert out[1].text == "84A형"


def test_parse_paddle_result_v3_dict_format():
    """v3+: [{rec_texts, rec_scores, rec_polys}, ...]"""
    raw = [{
        "rec_texts": ["래미안", "84A"],
        "rec_scores": [0.95, 0.88],
        "rec_polys": [
            [[0, 0], [10, 0], [10, 5], [0, 5]],
            [[0, 10], [10, 10], [10, 15], [0, 15]],
        ],
    }]
    out = _parse_paddle_result(raw)
    assert len(out) == 2
    assert out[0].text == "래미안"
    assert out[1].text == "84A"


def test_parse_paddle_result_empty():
    assert _parse_paddle_result([]) == []
    assert _parse_paddle_result(None) == []


def test_parse_paddle_result_skip_invalid_bbox():
    """bbox 형식 어긋나는 항목은 skip."""
    raw = [
        [
            [[[0, 0], [10, 0], [10, 5]], ("bad_bbox", 0.9)],   # 3 points only
            [[[0, 10], [10, 10], [10, 15], [0, 15]], ("good", 0.85)],
        ]
    ]
    out = _parse_paddle_result(raw)
    assert len(out) == 1
    assert out[0].text == "good"


# ---- 실 PaddleOCR 사용 (paddleocr 설치 시만) ----


@pytest.mark.skipif(not PADDLEOCR_AVAILABLE, reason="paddleocr not installed")
def test_paddleocr_wrapper_extract_smoke(tmp_path: Path, sample_image_path: Path):
    """실 PaddleOCR + 기존 sample 도면 1건 — 추출 결과 dict 구조 + 0건 이상."""
    wrapper = PaddleOCRWrapper(use_gpu=False)
    boxes = wrapper.extract(sample_image_path)
    # 실 OCR 결과는 sample마다 다름 — 구조만 검증
    assert isinstance(boxes, list)
    for box in boxes:
        assert 0.0 <= box.confidence <= 1.0
        assert len(box.bbox) == 4
        assert all(len(p) == 2 for p in box.bbox)
