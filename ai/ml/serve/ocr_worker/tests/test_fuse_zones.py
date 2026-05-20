from __future__ import annotations

from ml.serve.m5.fuse_zones import RuleZone, fuse_zones
from ml.serve.m5.opencv_zone_extractor import ZoneCandidate


def _rect(x1: int, y1: int, x2: int, y2: int) -> list[list[int]]:
    return [[x1, y1], [x2, y1], [x2, y2], [x1, y2]]


def test_tiny_opencv_primary_crumb_is_removed() -> None:
    exp_zones = [
        ZoneCandidate(
            zone_id="corridor_host",
            area=20000,
            bbox=[40, 70, 220, 120],
            centroid=[130.0, 95.0],
            polygon=_rect(40, 70, 220, 120),
            label="corridor",
        ),
        ZoneCandidate(
            zone_id="tiny_crumb",
            area=25,
            bbox=[120, 88, 124, 92],
            centroid=[122.0, 90.0],
            polygon=_rect(120, 88, 124, 92),
            label="small_room_candidate",
        ),
    ]

    fused = fuse_zones([], exp_zones, (240, 320))

    assert len(fused) == 1
    assert fused[0].label == "corridor"


def test_composite_opencv_residual_is_absorbed_by_touching_rule_fragments() -> None:
    rule_zones = [
        RuleZone(
            zone_id="space_left",
            area=3200,
            bbox=[20, 80, 70, 160],
            centroid=[45.0, 120.0],
            polygon=_rect(20, 80, 70, 160),
            source="rule_based",
            small_enclosed_space=False,
        ),
        RuleZone(
            zone_id="space_right",
            area=3200,
            bbox=[120, 80, 170, 160],
            centroid=[145.0, 120.0],
            polygon=_rect(120, 80, 170, 160),
            source="rule_based",
            small_enclosed_space=False,
        ),
    ]
    exp_zones = [
        ZoneCandidate(
            zone_id="zone_left+zone_right",
            area=1800,
            bbox=[60, 90, 130, 150],
            centroid=[95.0, 120.0],
            polygon=_rect(60, 90, 130, 150),
            label="room_candidate",
        ),
        ZoneCandidate(
            zone_id="space_left",
            area=3200,
            bbox=[20, 80, 74, 160],
            centroid=[47.0, 120.0],
            polygon=_rect(20, 80, 74, 160),
            label="small_room_candidate",
        ),
        ZoneCandidate(
            zone_id="space_right",
            area=3200,
            bbox=[116, 80, 170, 160],
            centroid=[143.0, 120.0],
            polygon=_rect(116, 80, 170, 160),
            label="small_room_candidate",
        ),
    ]

    fused = fuse_zones(rule_zones, exp_zones, (240, 320))

    room_candidates = [zone for zone in fused if zone.source == "opencv_primary"]
    assert len(room_candidates) == 2
    assert all("+" not in member for zone in room_candidates for member in zone.members)


def test_pre_split_rule_room_is_preserved_against_composite_residual_overlap() -> None:
    rule_zones = [
        RuleZone(
            zone_id="space_anchor",
            area=2800,
            bbox=[20, 80, 70, 160],
            centroid=[45.0, 120.0],
            polygon=_rect(20, 80, 70, 160),
            source="rule_based",
            small_enclosed_space=False,
        ),
        RuleZone(
            zone_id="space_small",
            area=900,
            bbox=[80, 108, 120, 132],
            centroid=[100.0, 120.0],
            polygon=_rect(80, 108, 120, 132),
            source="rule_based",
            small_enclosed_space=True,
        ),
    ]
    exp_zones = [
        ZoneCandidate(
            zone_id="host_0",
            area=4200,
            bbox=[18, 78, 140, 170],
            centroid=[79.0, 124.0],
            polygon=_rect(18, 78, 140, 170),
            label="room_candidate",
        )
    ]

    fused = fuse_zones(rule_zones, exp_zones, (240, 320))

    preserved = [zone for zone in fused if "space_small" in zone.members]
    assert preserved, "pre_split rule room should survive as its own fused zone"
    assert all(zone.source == "pre_split_rule_room" for zone in preserved)


def test_polygon_only_non_small_rule_room_is_preserved_without_opencv_overlap() -> None:
    rule_zones = [
        RuleZone(
            zone_id="space_host",
            area=24000,
            bbox=[40, 40, 220, 180],
            centroid=[130.0, 110.0],
            polygon=_rect(40, 40, 220, 180),
            source="rule_based",
            small_enclosed_space=False,
        ),
        RuleZone(
            zone_id="space_polygon_only",
            area=12000,
            bbox=[240, 90, 300, 180],
            centroid=[270.0, 135.0],
            polygon=_rect(240, 90, 300, 180),
            source="rule_based",
            small_enclosed_space=False,
        ),
    ]
    exp_zones = [
        ZoneCandidate(
            zone_id="space_host",
            area=23000,
            bbox=[42, 42, 218, 178],
            centroid=[130.0, 110.0],
            polygon=_rect(42, 42, 218, 178),
            label="room_candidate",
        )
    ]

    fused = fuse_zones(rule_zones, exp_zones, (320, 360))

    preserved = [zone for zone in fused if "space_polygon_only" in zone.members]
    assert preserved, "polygon-only non-small rule room should survive when OpenCV misses it"
    assert all(zone.source == "rule_polygon_only_room" for zone in preserved)
