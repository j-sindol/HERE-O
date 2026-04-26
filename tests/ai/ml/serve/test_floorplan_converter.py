"""FloorplanConverter smoke test — 모델 + sample 도면 둘 다 있을 때만 실행."""
from __future__ import annotations

from pathlib import Path

import pytest

from ml.serve.floorplan_converter import (
    SPA_CLASS_NAMES,
    STR_CLASS_NAMES,
    FloorplanConverter,
)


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
