"""Build an outline-first vector floorplan drawing layer.

The top-level ``zones`` contract describes semantic spaces. A building drawing
needs a different shape: one exterior outline plus interior partition segments.
This adapter keeps those concepts separate so FE/M6 can render a clean
floorplan without treating filled room polygons as the drawing itself.
"""
from __future__ import annotations

from typing import Any


Point = list[int]
SegmentKey = tuple[int, int, int, int]


def _as_point(raw: list[int | float]) -> Point:
    return [int(round(raw[0])), int(round(raw[1]))]


def _segment_key(a: Point, b: Point) -> SegmentKey | None:
    if a == b:
        return None
    p1 = (int(a[0]), int(a[1]))
    p2 = (int(b[0]), int(b[1]))
    if p2 < p1:
        p1, p2 = p2, p1
    return (p1[0], p1[1], p2[0], p2[1])


def _segment_points(key: SegmentKey) -> list[Point]:
    return [[key[0], key[1]], [key[2], key[3]]]


def _segment_orientation(key: SegmentKey) -> str:
    x1, y1, x2, y2 = key
    if y1 == y2:
        return "horizontal"
    if x1 == x2:
        return "vertical"
    return "diagonal"


def _segment_length(key: SegmentKey) -> int:
    return abs(key[2] - key[0]) + abs(key[3] - key[1])


def _space_entry(zone: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": zone.get("id"),
        "label": zone.get("label"),
        "polygon": zone.get("points") or [],
        "confidence": zone.get("confidence"),
    }


def _polygon_segment_keys(points: list[Point]) -> list[SegmentKey]:
    keys = []
    if len(points) < 2:
        return keys
    for idx, point in enumerate(points):
        next_point = points[(idx + 1) % len(points)]
        key = _segment_key(point, next_point)
        if key is not None:
            keys.append(key)
    return keys


def _infer_outline_from_zone_bounds(zones: list[dict[str, Any]]) -> list[Point]:
    points = [
        _as_point(point)
        for zone in zones
        for point in zone.get("points") or []
        if len(point) >= 2
    ]
    if not points:
        return []
    xs = [point[0] for point in points]
    ys = [point[1] for point in points]
    return [
        [min(xs), min(ys)],
        [max(xs), min(ys)],
        [max(xs), max(ys)],
        [min(xs), max(ys)],
    ]


def _range_overlap_len(a1: int, a2: int, b1: int, b2: int) -> int:
    left = max(min(a1, a2), min(b1, b2))
    right = min(max(a1, a2), max(b1, b2))
    return max(0, right - left)


def _parallel_overlap_ratio(a: SegmentKey, b: SegmentKey) -> float:
    if _segment_orientation(a) != _segment_orientation(b):
        return 0.0
    if _segment_orientation(a) == "horizontal":
        overlap = _range_overlap_len(a[0], a[2], b[0], b[2])
    elif _segment_orientation(a) == "vertical":
        overlap = _range_overlap_len(a[1], a[3], b[1], b[3])
    else:
        return 0.0
    return overlap / max(1, min(_segment_length(a), _segment_length(b)))


def _near_outline_segment(
    segment: SegmentKey,
    outline_segments: list[SegmentKey],
    *,
    tolerance_px: int,
) -> bool:
    orientation = _segment_orientation(segment)
    for outline in outline_segments:
        if _segment_orientation(outline) != orientation:
            continue
        if _parallel_overlap_ratio(segment, outline) < 0.55:
            continue
        if orientation == "horizontal" and abs(segment[1] - outline[1]) <= tolerance_px:
            return True
        if orientation == "vertical" and abs(segment[0] - outline[0]) <= tolerance_px:
            return True
    return False


def _zone_segment_map(zones: list[dict[str, Any]]) -> dict[SegmentKey, list[str]]:
    segment_map: dict[SegmentKey, list[str]] = {}
    for zone in zones:
        points = [_as_point(point) for point in zone.get("points") or []]
        if len(points) < 3:
            continue
        zone_id = str(zone.get("id") or "")
        for key in _polygon_segment_keys(points):
            space_ids = segment_map.setdefault(key, [])
            if zone_id and zone_id not in space_ids:
                space_ids.append(zone_id)
    return segment_map


def _segment_record(
    idx: int,
    key: SegmentKey,
    *,
    layer: str,
    kind: str,
    space_ids: list[str] | None = None,
) -> dict[str, Any]:
    return {
        "id": f"{layer}_seg_{idx}",
        "layer": layer,
        "kind": kind,
        "points": _segment_points(key),
        "orientation": _segment_orientation(key),
        "spaceIds": space_ids or [],
        "length": _segment_length(key),
    }


def build_floorplan_drawing_from_zones(
    zones: list[dict[str, Any]],
    *,
    width: int | None,
    height: int | None,
    outline_polygon: list[list[int | float]] | None = None,
    outline_tolerance_px: int = 12,
) -> dict[str, Any]:
    """Return a drawing contract: outline first, partitions second.

    ``outlinePolygon`` comes from the structural footprint when available. The
    interior ``partitionSegments`` are derived from space polygon edges after
    removing edges that lie on the outline. ``spaces`` remain available for
    fill/highlight interactions, but they are no longer the primary drawing.
    """
    outline_points = (
        [_as_point(point) for point in outline_polygon]
        if outline_polygon
        else _infer_outline_from_zone_bounds(zones)
    )
    outline_keys = _polygon_segment_keys(outline_points)

    outline_segments = [
        _segment_record(idx, key, layer="outline", kind="outline_boundary")
        for idx, key in enumerate(outline_keys)
    ]
    effective_outline_tolerance_px = outline_tolerance_px if outline_polygon else 0

    partition_segments = []
    for key, space_ids in sorted(_zone_segment_map(zones).items()):
        if _near_outline_segment(
            key,
            outline_keys,
            tolerance_px=effective_outline_tolerance_px,
        ):
            continue
        kind = "shared_boundary" if len(space_ids) >= 2 else "space_partition"
        partition_segments.append(
            _segment_record(
                len(partition_segments),
                key,
                layer="partition",
                kind=kind,
                space_ids=space_ids,
            )
        )

    return {
        "schemaVersion": "floorplan_drawing_v1",
        "coordinateSystem": "image_px",
        "drawingModel": "outline_plus_partitions",
        "width": width,
        "height": height,
        "outline": {
            "id": "building_outline",
            "polygon": outline_points,
            "source": "geometry_footprint" if outline_polygon else "zone_bounds_fallback",
        },
        "outlineSegments": outline_segments,
        "partitionSegments": partition_segments,
        "spaces": [_space_entry(zone) for zone in zones],
        "boundarySegments": outline_segments + partition_segments,
        "outerBoundarySegments": outline_segments,
        "sharedBoundarySegments": [
            segment
            for segment in partition_segments
            if segment["kind"] == "shared_boundary"
        ],
    }
