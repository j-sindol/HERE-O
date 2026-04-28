"""FloorplanConverter smoke test — 모델 + sample 도면 둘 다 있을 때만 실행.

postprocess() 단위 테스트는 모델 무관(합성 numpy)이라 항상 실행.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from ml.serve.floorplan_converter import (
    SPA_CLASS_NAMES,
    STR_CLASS_NAMES,
    FloorplanConverter,
    postprocess,
)


# ---------- postprocess() 단위 테스트 (모델 무관, 합성 입력) ----------

# meta = (base_h, base_w, frame_w, frame_h, resized_h, resized_w)
# 32×32 단일 해상도 — frame=resized=base, crop align ok
_META_32 = (32, 32, 32, 32, 32, 32)
_SHAPE_32 = (32, 32, 3)


def test_postprocess_logits_argmax_to_class_id():
    """raw logits 입력 — 가장 큰 채널 logit이 1-indexed class_id로 변환."""
    pred = np.full((3, 32, 32), -5.0, dtype=np.float32)
    pred[1, :, :] = 10.0  # channel index 1 → class_id 2 (1-indexed)

    mask = postprocess(pred, _META_32, _SHAPE_32)

    assert mask.shape == (32, 32)
    assert mask.dtype == np.uint8
    assert (mask == 2).all(), "class_id 2가 모든 픽셀에 매핑되어야 함"


def test_postprocess_low_confidence_is_background():
    """모든 채널 동일 확률 → max conf = 1/C < 0.5 → 0 (background)."""
    prob = np.full((3, 32, 32), 1.0 / 3.0, dtype=np.float32)  # max = 0.333 < 0.5

    mask = postprocess(prob, _META_32, _SHAPE_32)

    assert (mask == 0).all(), "낮은 confidence 픽셀은 background(0)이어야 함"


def test_postprocess_probability_input_preserves_argmax():
    """[0,1] 확률 입력 — softmax 미적용, argmax 그대로 사용."""
    prob = np.zeros((3, 32, 32), dtype=np.float32)
    prob[2, :, :] = 0.9  # channel 2 → class_id 3
    prob[0, :, :] = 0.05
    prob[1, :, :] = 0.05

    mask = postprocess(prob, _META_32, _SHAPE_32)

    assert (mask == 3).all(), "확률 입력에서 argmax가 그대로 class_id로 매핑되어야 함"


def test_postprocess_conf_threshold_override():
    """conf_threshold 명시 — 기본 0.5보다 낮춰 confidence 0.4를 채택."""
    prob = np.zeros((3, 32, 32), dtype=np.float32)
    prob[0, :, :] = 0.4   # default 0.5에선 background, 0.3에선 채택

    mask_default = postprocess(prob, _META_32, _SHAPE_32)
    mask_lower = postprocess(prob, _META_32, _SHAPE_32, conf_threshold=0.3)

    assert (mask_default == 0).all(), "기본 임계 0.5에서 max conf 0.4는 background"
    assert (mask_lower == 1).all(), "임계 0.3에서 channel 0 → class_id 1"


def test_postprocess_logits_softmax_idempotent_on_probabilities():
    """이미 [0,1] 범위 입력은 softmax 재적용 X — argmax 결과 동일."""
    # 확률처럼 [0,1] 범위지만 합이 1이 아닌 경우(sigmoid 출력 패턴)도 그대로 처리
    prob = np.array(
        [[[0.7]], [[0.1]], [[0.2]]],
        dtype=np.float32,
    ).repeat(32, axis=1).repeat(32, axis=2)

    mask = postprocess(prob, _META_32, _SHAPE_32)

    assert (mask == 1).all(), "channel 0 max=0.7 ≥ 0.5 → class_id 1"


# ---------- FloorplanConverter integration (모델 weight 필요) ----------


def test_class_name_constants():
    """STR/SPA 카테고리 ID 매핑 안정성."""
    assert STR_CLASS_NAMES[1] == "door"
    assert STR_CLASS_NAMES[3] == "wall"
    assert SPA_CLASS_NAMES[4] == "living_room"
    assert SPA_CLASS_NAMES[8] == "balcony"
    assert len(SPA_CLASS_NAMES) == 13


def test_converter_lazy_load(str_model_path: Path, spa_model_path: Path):
    """모델은 첫 호출 시 lazy load — 생성자 시점엔 None."""
    converter = FloorplanConverter(str_model_path=str_model_path, spa_model_path=spa_model_path)
    assert converter._str_model is None
    assert converter._spa_model is None
    # property 접근으로 load
    _ = converter.str_model
    assert converter._str_model is not None


def test_convert_smoke(converter: FloorplanConverter, sample_image_path: Path):
    """단일 도면 추론 → 결과 dict 구조 검증."""
    result = converter.convert(sample_image_path)

    assert result["input"] == str(sample_image_path)
    assert isinstance(result["original_shape"], list)
    assert len(result["original_shape"]) == 3  # H, W, C

    for model_name in ("STR", "SPA"):
        section = result[model_name]
        assert "inference_time_sec" in section
        assert section["inference_time_sec"] > 0
        assert "polygon_count" in section
        assert "polygons" in section
        assert isinstance(section["polygons"], list)

    # STR과 SPA 모두 적어도 하나 이상 polygon 검출 (정상 도면 가정)
    assert result["STR"]["polygon_count"] > 0, "STR polygon이 0 — 모델 또는 입력 확인 필요"
    assert result["SPA"]["polygon_count"] > 0, "SPA polygon이 0 — 모델 또는 입력 확인 필요"


def test_convert_polygon_structure(converter: FloorplanConverter, sample_image_path: Path):
    """polygon entry 필드 안정성."""
    result = converter.convert(sample_image_path)
    for polygon in result["STR"]["polygons"]:
        assert "class_id" in polygon
        assert "class_name" in polygon
        assert "area" in polygon
        assert "points" in polygon
        assert polygon["class_name"] in STR_CLASS_NAMES.values()
        assert polygon["area"] > 0
        assert len(polygon["points"]) >= 3
        # 각 점은 [x, y] 정수 쌍
        for point in polygon["points"]:
            assert len(point) == 2
            assert isinstance(point[0], int)
            assert isinstance(point[1], int)


def test_convert_with_artifacts(
    converter: FloorplanConverter, sample_image_path: Path, tmp_path: Path
):
    """artifact 출력 — mask/overlay PNG + polygons.json 파일 존재 확인."""
    result = converter.convert_with_artifacts(sample_image_path, tmp_path)

    stem = sample_image_path.stem
    assert (tmp_path / f"{stem}_STR_mask.png").exists()
    assert (tmp_path / f"{stem}_SPA_mask.png").exists()
    assert (tmp_path / f"{stem}_STR_overlay.png").exists()
    assert (tmp_path / f"{stem}_SPA_overlay.png").exists()
    assert (tmp_path / f"{stem}_polygons.json").exists()

    assert result["json_path"] == str(tmp_path / f"{stem}_polygons.json")
    assert result["STR"]["mask_path"].endswith(f"{stem}_STR_mask.png")


def test_convert_invalid_path_raises(converter: FloorplanConverter, tmp_path: Path):
    """존재하지 않는 이미지 path → FileNotFoundError."""
    with pytest.raises(FileNotFoundError):
        converter.convert(tmp_path / "nonexistent.png")
