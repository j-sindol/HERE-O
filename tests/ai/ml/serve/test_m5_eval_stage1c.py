from pathlib import Path

import numpy as np
from PIL import Image

from ml.serve.m5.eval_vs_answer import evaluate, extract_zones_from_answer
from ml.serve.m5.stage0_preprocess import (
    FloorplanPreprocessConfig,
    preprocess_floorplan_image,
)
from ml.serve.m5.stage0_gemini_cleanup import (
    GeminiCleanupConfig,
    apply_cleanup_regions,
    parse_cleanup_regions,
)
from ml.serve.m5.stage1c_space_candidates import (
    SpaceCandidateConfig,
    _merge_corridor_fragments,
    _suppress_furniture_enclosed_spaces,
    extract_space_candidates,
)
from ml.serve.m5.stage1c_vlm_seg import aggregate_zones_5pass
from ml.serve.m5.stage1e_geometry_refine import refine_geometry_labels
from ml.serve.m5.stage1f_polygonize import (
    PolygonizeConfig,
    polygonize_geometry_result,
    polygonize_space_polygon,
)
from ml.serve.m5.run_pipeline import (
    _geometry_config,
    _geometry_scale_for_size,
    _preprocess_config,
    _score_geometry_profile,
    _select_best_geometry_profile,
)
from ml.serve.floorplan_drawing_adapter import build_floorplan_drawing_from_zones


def _save_rgb(path: Path, arr: np.ndarray) -> None:
    Image.fromarray(arr.astype(np.uint8), mode="RGB").save(path)


def test_geometry_pipeline_scales_pixel_thresholds_for_high_res_exports() -> None:
    scale = _geometry_scale_for_size((2868, 1584))
    geometry_cfg = _geometry_config("fine", scale)
    preprocess_cfg = _preprocess_config("fine", scale)

    assert 2.1 < scale < 2.3
    assert 85 <= geometry_cfg.min_line_length_px <= 100
    assert 120 <= geometry_cfg.door_gap_max_px <= 150
    assert geometry_cfg.wall_dilate_px < 10
    assert geometry_cfg.augment_footprint_with_row_spans is True
    assert geometry_cfg.filter_detached_wall_components is True
    assert preprocess_cfg.wall_line_length_px >= 110
    assert preprocess_cfg.min_component_area_px >= 95


def test_geometry_profile_scoring_rejects_empty_undersegmented_result() -> None:
    score = _score_geometry_profile({
        "image_size": [1000, 600],
        "footprint_pixels": 300_000,
        "wall_pixels": 20_000,
        "free_components": 1,
        "zones": [],
        "rejected_components": [{"reason": "area_too_large"}],
    })

    assert score["score"] < 0
    assert "no_space_candidates" in score["failure_types"]


def test_geometry_profile_selection_prefers_balanced_on_close_scores() -> None:
    selected = _select_best_geometry_profile([
        {"profile": "coarse", "score": 90.0},
        {"profile": "balanced", "score": 91.0},
        {"profile": "fine", "score": 91.0},
        {"profile": "aggressive", "score": 91.0},
    ])

    assert selected["profile"] == "balanced"


def test_answer_extraction_splits_connected_components(tmp_path: Path) -> None:
    img = np.full((100, 100, 3), 255, dtype=np.uint8)
    img[10:30, 10:30] = [200, 100, 100]
    img[70:90, 70:90] = [200, 100, 100]
    path = tmp_path / "answer.png"
    _save_rgb(path, img)

    zones = extract_zones_from_answer(path, min_pixels=50, min_area_ratio=0.0)

    assert len(zones) == 2
    assert sorted(z["bbox"] for z in zones) == [[10, 10, 29, 29], [70, 70, 89, 89]]


def test_answer_extraction_rescales_to_target_size(tmp_path: Path) -> None:
    img = np.full((100, 100, 3), 255, dtype=np.uint8)
    img[10:30, 10:30] = [200, 100, 100]
    path = tmp_path / "answer.png"
    _save_rgb(path, img)

    zones = extract_zones_from_answer(
        path,
        min_pixels=50,
        min_area_ratio=0.0,
        target_size=(50, 50),
    )

    assert len(zones) == 1
    assert zones[0]["mask"].shape == (50, 50)
    assert zones[0]["bbox"] == [5, 5, 14, 14]


def test_eval_uses_mask_iou_for_polygon_matching(tmp_path: Path) -> None:
    img = np.full((100, 100, 3), 255, dtype=np.uint8)
    img[10:30, 10:30] = [200, 100, 100]
    path = tmp_path / "answer.png"
    _save_rgb(path, img)

    gt = extract_zones_from_answer(path, min_pixels=50, min_area_ratio=0.0)
    final = {
        "image_size": [100, 100],
        "zones": [
            {
                "zone_id": "z0",
                "label": {"final": "강의실", "source": "test"},
                "polygon": {"final": [[10, 10], [29, 10], [29, 29], [10, 29]]},
            }
        ],
    }

    result = evaluate(final, gt, iou_threshold=0.9, image_size=(100, 100), metric="mask")

    assert result["metric"] == "mask"
    assert result["n_matched"] == 1
    assert result["match_rate"] == 1.0


def test_stage1c_agreement_is_bounded_by_unique_passes() -> None:
    passes = [
        {"zones": [{"label": "A", "bbox": [0, 0, 100, 100]}, {"label": "B", "bbox": [0, 0, 100, 100]}]},
        {"zones": [{"label": "A", "bbox": [0, 0, 100, 100]}, {"label": "C", "bbox": [0, 0, 100, 100]}]},
        {"zones": [{"label": "A", "bbox": [0, 0, 100, 100]}]},
        {"zones": [{"label": "A", "bbox": [0, 0, 100, 100]}]},
        {"zones": [{"label": "A", "bbox": [0, 0, 100, 100]}]},
    ]

    zone = aggregate_zones_5pass(passes, image_size=(200, 200))[0]

    assert zone["agreement_5pass"] == 1.0
    assert zone["n_detected"] == 7
    assert zone["n_passes_detected"] == 5
    assert zone["detections_per_detected_pass"] == 1.4
    assert zone["label_consistency"] == 5 / 7


def test_stage1c_rejects_out_of_bounds_bbox() -> None:
    passes = [{"zones": [{"label": "A", "bbox": [100, 0, 200, 100]}]} for _ in range(5)]

    assert aggregate_zones_5pass(passes, image_size=(100, 100)) == []


def test_geometry_space_candidates_extract_clean_rooms(tmp_path: Path) -> None:
    img = np.full((100, 140, 3), 255, dtype=np.uint8)
    img[10:13, 10:130] = 0
    img[87:90, 10:130] = 0
    img[10:90, 10:13] = 0
    img[10:90, 127:130] = 0
    img[10:90, 68:72] = 0
    path = tmp_path / "floorplan.png"
    _save_rgb(path, img)

    result = extract_space_candidates(
        path,
        SpaceCandidateConfig(
            line_threshold=200,
            min_line_length_px=20,
            wall_dilate_px=3,
            wall_close_px=3,
            min_area_ratio=0.01,
            max_area_ratio=0.9,
            grid=2,
        ),
    )

    assert len(result["zones"]) == 2
    assert len(result["footprint_outline"]) >= 4
    for zone in result["zones"]:
        points = zone["polygon"]
        assert len(points) == 4
        for a, b in zip(points, points[1:] + points[:1], strict=False):
            assert a[0] == b[0] or a[1] == b[1]


def test_geometry_polygonize_promotes_space_candidate_to_clean_polygon() -> None:
    raw = [[10.2, 10.1], [59.8, 10.0], [60.0, 40.1], [10.1, 40.0]]

    polygon, meta = polygonize_space_polygon(raw, PolygonizeConfig(grid=2))

    assert polygon == [[10, 10], [60, 10], [60, 40], [10, 40]]
    assert meta["stage"] == "geometry_polygonize_v1"
    assert meta["final_vertex_count"] == 4


def test_geometry_polygonize_result_updates_final_zone_geometry() -> None:
    geometry = {
        "image_size": [100, 100],
        "zones": [
            {
                "id": "space_0",
                "polygon": [[10.2, 10.1], [59.8, 10], [60, 40.1], [10, 40]],
                "bbox": [10, 10, 60, 40],
                "area": 1500,
            }
        ],
    }

    result = polygonize_geometry_result(geometry, PolygonizeConfig(grid=2))

    zone = result["zones"][0]
    assert zone["polygon"] == [[10, 10], [60, 10], [60, 40], [10, 40]]
    assert zone["bbox"] == [10, 10, 60, 40]
    assert zone["polygonization"]["stage"] == "geometry_polygonize_v1"
    assert result["polygonization"]["zones"] == 1


def test_floorplan_drawing_adapter_derives_boundaries_from_zone_points() -> None:
    zones = [
        {
            "id": "a",
            "label": "room",
            "points": [[0, 0], [10, 0], [10, 10], [0, 10]],
        },
        {
            "id": "b",
            "label": "room",
            "points": [[10, 0], [20, 0], [20, 10], [10, 10]],
        },
    ]

    drawing = build_floorplan_drawing_from_zones(zones, width=20, height=10)

    assert drawing["schemaVersion"] == "floorplan_drawing_v1"
    assert drawing["drawingModel"] == "outline_plus_partitions"
    assert drawing["outline"]["polygon"] == [[0, 0], [20, 0], [20, 10], [0, 10]]
    assert len(drawing["spaces"]) == 2
    assert any(
        segment["kind"] == "shared_boundary"
        and segment["points"] == [[10, 0], [10, 10]]
        for segment in drawing["partitionSegments"]
    )


def test_geometry_keeps_small_wall_enclosed_service_space(tmp_path: Path) -> None:
    img = np.full((120, 180, 3), 255, dtype=np.uint8)
    img[5:8, 5:175] = 0
    img[112:115, 5:175] = 0
    img[5:115, 5:8] = 0
    img[5:115, 172:175] = 0
    img[70:73, 20:60] = 0
    img[105:108, 20:60] = 0
    img[70:108, 20:23] = 0
    img[70:108, 57:60] = 0
    path = tmp_path / "floorplan_small_service.png"
    _save_rgb(path, img)

    result = extract_space_candidates(
        path,
        SpaceCandidateConfig(
            line_threshold=200,
            min_line_length_px=20,
            wall_dilate_px=2,
            wall_close_px=1,
            line_bridge_px=1,
            close_door_gaps=False,
            use_footprint_mask=False,
            min_area_ratio=0.08,
            small_space_min_area_ratio=0.01,
            small_space_min_bbox_side_px=20,
            small_space_min_wall_sides=3,
            small_space_side_support_ratio=0.2,
            max_area_ratio=0.9,
            border_px=1,
            grid=2,
        ),
    )

    small = next(
        z for z in result["zones"] if z["source"] == "geometry_small_enclosed_component"
    )
    assert small["small_enclosed_space"] is True
    assert small["wall_enclosure"]["supported_sides"] >= 3


def test_geometry_closes_door_gap_to_split_rooms(tmp_path: Path) -> None:
    img = np.full((100, 160, 3), 255, dtype=np.uint8)
    img[10:13, 10:150] = 0
    img[87:90, 10:150] = 0
    img[10:90, 10:13] = 0
    img[10:90, 147:150] = 0
    img[10:44, 78:82] = 0
    img[61:90, 78:82] = 0
    path = tmp_path / "floorplan_door_gap.png"
    _save_rgb(path, img)

    result = extract_space_candidates(
        path,
        SpaceCandidateConfig(
            line_threshold=200,
            min_line_length_px=20,
            wall_dilate_px=3,
            wall_close_px=1,
            line_bridge_px=1,
            door_gap_min_px=10,
            door_gap_max_px=25,
            door_gap_support_px=12,
            min_area_ratio=0.01,
            max_area_ratio=0.9,
            grid=2,
        ),
    )

    assert result["door_gap_candidate_count"] >= 1
    assert len(result["zones"]) == 2


def test_geometry_merges_corridor_fragments_split_by_thin_leader(tmp_path: Path) -> None:
    img = np.full((120, 220, 3), 255, dtype=np.uint8)
    img[10:14, 10:210] = 0
    img[106:110, 10:210] = 0
    img[10:110, 10:14] = 0
    img[10:110, 206:210] = 0
    img[55:59, 10:210] = 0  # room/corridor boundary
    img[58:106, 82:84] = 0  # thin annotation leader crossing corridor
    img[58:106, 142:144] = 0  # another leader
    path = tmp_path / "floorplan_corridor_leaders.png"
    _save_rgb(path, img)

    result = extract_space_candidates(
        path,
        SpaceCandidateConfig(
            line_threshold=200,
            min_line_length_px=20,
            wall_dilate_px=3,
            wall_close_px=1,
            line_bridge_px=1,
            close_door_gaps=False,
            corridor_max_height_ratio=0.45,
            corridor_member_min_aspect=1.0,
            min_area_ratio=0.005,
            max_area_ratio=0.9,
            grid=2,
        ),
    )

    assert result["corridor_merge_count"] == 1
    assert any(z["source"] == "geometry_corridor_fragment_merge" for z in result["zones"])
    corridor = next(z for z in result["zones"] if z["source"] == "geometry_corridor_fragment_merge")
    assert corridor["bbox"][0] < 30
    assert corridor["bbox"][2] > 190


def test_corridor_merge_does_not_absorb_near_square_side_room() -> None:
    def zone(zone_id: str, bbox: list[int]) -> dict:
        x1, y1, x2, y2 = bbox
        return {
            "id": zone_id,
            "bbox": bbox,
            "polygon": [[x1, y1], [x2, y1], [x2, y2], [x1, y2]],
            "area": (x2 - x1 + 1) * (y2 - y1 + 1),
            "source": "geometry_free_space_component",
        }

    candidates = [
        zone("side_room", [10, 45, 72, 96]),
        zone("corridor_a", [82, 58, 152, 76]),
        zone("corridor_b", [159, 58, 230, 76]),
    ]

    merged, merge_meta = _merge_corridor_fragments(
        candidates,
        (260, 120),
        SpaceCandidateConfig(
            corridor_max_height_ratio=0.5,
            corridor_member_min_width_ratio=0.05,
            corridor_member_min_aspect=2.0,
            corridor_merge_gap_px=12,
            corridor_min_width_ratio=0.2,
            min_area_ratio=0.001,
            grid=2,
        ),
    )

    assert len(merge_meta) == 1
    assert merge_meta[0]["merged_from"] == ["corridor_a", "corridor_b"]
    mx1, my1, mx2, my2 = merge_meta[0]["bbox"]
    assert 80 <= mx1 <= 84
    assert my1 == 58
    assert 229 <= mx2 <= 232
    assert my2 == 76
    assert any(z["id"] == "side_room" for z in merged)


def test_furniture_suppression_removes_small_enclosed_islands_inside_large_room() -> None:
    candidates = [
        {
            "id": "large_room",
            "bbox": [10, 10, 190, 130],
            "area": 18000,
            "source": "geometry_free_space_component",
            "small_enclosed_space": False,
        },
        {
            "id": "desk_gap",
            "component": 2,
            "bbox": [70, 50, 102, 86],
            "area": 1150,
            "source": "geometry_small_enclosed_component",
            "small_enclosed_space": True,
        },
        {
            "id": "service_room",
            "component": 3,
            "bbox": [30, 148, 86, 190],
            "area": 2400,
            "source": "geometry_small_enclosed_component",
            "small_enclosed_space": True,
        },
    ]

    kept, suppressed = _suppress_furniture_enclosed_spaces(
        candidates,
        (220, 200),
        SpaceCandidateConfig(
            furniture_enclosed_parent_min_area_ratio=0.02,
            furniture_enclosed_max_area_ratio=0.05,
            furniture_enclosed_max_center_y_ratio=0.68,
        ),
    )

    assert [item["id"] for item in suppressed] == ["desk_gap"]
    assert {item["id"] for item in kept} == {"large_room", "service_room"}


def test_stage0_preprocess_removes_thin_furniture_but_keeps_walls(tmp_path: Path) -> None:
    img = np.full((100, 140, 3), 255, dtype=np.uint8)
    img[10:16, 10:130] = 0
    img[84:90, 10:130] = 0
    img[10:90, 10:16] = 0
    img[10:90, 124:130] = 0
    img[44:50, 10:130] = 0
    img[25:26, 30:110] = 0  # thin furniture/annotation line
    path = tmp_path / "floorplan.png"
    out = tmp_path / "normalized.png"
    _save_rgb(path, img)

    meta = preprocess_floorplan_image(
        path,
        out,
        FloorplanPreprocessConfig(
            min_structural_radius_px=1.15,
            min_component_area_px=10,
            core_min_width_ratio=0.2,
            core_min_height_ratio=0.2,
        ),
    )
    normalized = np.array(Image.open(out).convert("RGB"))

    assert meta["image_size"] == [140, 100]
    assert normalized[12, 30].tolist() == [0, 0, 0]
    assert normalized[25, 30].tolist() == [255, 255, 255]


def test_stage0_preprocess_removes_detached_furniture_island_but_keeps_partition(
    tmp_path: Path,
) -> None:
    img = np.full((150, 180, 3), 255, dtype=np.uint8)
    img[10:16, 10:170] = 0
    img[134:140, 10:170] = 0
    img[10:140, 10:16] = 0
    img[10:140, 164:170] = 0
    img[10:140, 88:94] = 0

    for y in (42, 62, 82):
        img[y : y + 3, 30:76] = 0
    for x in (30, 52, 74):
        img[42:85, x : x + 3] = 0

    path = tmp_path / "floorplan_with_furniture.png"
    out = tmp_path / "normalized.png"
    _save_rgb(path, img)

    preprocess_floorplan_image(
        path,
        out,
        FloorplanPreprocessConfig(
            min_structural_radius_px=1.05,
            restore_dilate_px=5,
            structural_close_px=5,
            min_component_area_px=10,
            wall_line_length_px=30,
            wall_long_line_keep_side_px=80,
            wall_keep_component_side_px=70,
            wall_keep_component_max_short_side_px=18,
            core_min_width_ratio=0.2,
            core_min_height_ratio=0.2,
        ),
    )
    normalized = np.array(Image.open(out).convert("RGB"))

    assert normalized[20:130, 90].min() == 0
    assert normalized[45:80, 35:70].min() == 255


def test_gemini_cleanup_parser_extracts_regions() -> None:
    text = """
    ```json
    {"regions":[{"label":"furniture","bbox":[10, 20, 30, 40],"confidence":0.8,"reason":"desks"}]}
    ```
    """

    regions = parse_cleanup_regions(text, (100, 100))

    assert regions == [
        {
            "label": "furniture",
            "bbox": [10, 20, 30, 40],
            "confidence": 0.8,
            "reason": "desks",
            "area_ratio": 0.0441,
        }
    ]


def test_gemini_cleanup_parser_recovers_truncated_region_objects() -> None:
    text = """
    {"regions":[
      {"label":"furniture","bbox":[1,2,20,30],"confidence":0.7},
      {"label":"text","bbox":[40,50,70,80],"confidence":0.6},
      {
    """

    regions = parse_cleanup_regions(text, (100, 100))

    assert [r["bbox"] for r in regions] == [[1, 2, 20, 30], [40, 50, 70, 80]]


def test_gemini_cleanup_parser_converts_box_2d() -> None:
    text = '{"regions":[{"label":"furniture","box_2d":[250, 100, 500, 300],"confidence":0.9}]}'

    regions = parse_cleanup_regions(text, (1000, 500))

    assert regions[0]["bbox"] == [100, 125, 300, 250]


def test_ai_cleanup_removes_region_clutter_but_keeps_long_wall(tmp_path: Path) -> None:
    img = np.full((80, 120, 3), 255, dtype=np.uint8)
    img[38:42, 10:110] = 0  # long wall
    img[20:30, 48:58] = 0  # clutter block
    path = tmp_path / "normalized.png"
    out = tmp_path / "cleaned.png"
    _save_rgb(path, img)

    apply_cleanup_regions(
        path,
        [{"label": "furniture", "bbox": [35, 15, 70, 45], "confidence": 0.9}],
        out,
        GeminiCleanupConfig(cleanup_line_length_px=20),
    )
    cleaned = np.array(Image.open(out).convert("RGB"))

    assert cleaned[40, 50].tolist() == [0, 0, 0]
    assert cleaned[24, 52].tolist() == [255, 255, 255]


def test_geometry_refinement_uses_ocr_anchor_labels() -> None:
    geometry = {
        "image_size": [100, 100],
        "zones": [
            {
                "id": "space_0",
                "label": "unknown",
                "bbox": [10, 10, 40, 40],
                "polygon": [[10, 10], [40, 10], [40, 40], [10, 40]],
                "area": 900,
            }
        ],
    }
    ocr_entries = [
        {
            "text": "ELEV.",
            "confidence": 0.9,
            "bbox": [[20, 20], [30, 20], [30, 30], [20, 30]],
        }
    ]

    refined = refine_geometry_labels(geometry, ocr_entries)

    zone = refined["zones"][0]
    assert zone["label"] == "elevator_hall"
    assert zone["label_source"] == "ocr_anchor"
    assert zone["label_confidence"] > 0.8
