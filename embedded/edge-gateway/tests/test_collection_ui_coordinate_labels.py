from pathlib import Path


SOURCE = Path(__file__).resolve().parents[1] / "src" / "app" / "collection_ui.py"


def test_location_ui_uses_room_coordinate_map_contract() -> None:
    source = SOURCE.read_text(encoding="utf-8")

    assert "const ROOM_WIDTH_M = 4.0;" in source
    assert "const ROOM_HEIGHT_M = 1.5;" in source
    assert "aspect-ratio: 8 / 3" in source
    assert '<option value="east" selected>' in source
    assert 'class="room-map door-east"' in source
    assert "location_schema: 'room_xy_v1'" in source


def test_coordinate_label_payload_persists_norm_and_meter_fields() -> None:
    source = SOURCE.read_text(encoding="utf-8")

    assert "room_x_norm" in source
    assert "room_y_norm" in source
    assert "room_x_m" in source
    assert "room_y_m" in source
    assert "floorplan_x_norm" in source
    assert "floorplan_y_norm" in source
    assert "sensing_roi_x_norm" in source
    assert "sensing_roi_y_norm" in source
