"""Geometry candidate refinement for small functional spaces.

G1 extracts clean room-like polygons. G2 assigns provisional functional labels
using OCR anchors first and conservative geometry rules second. It intentionally
does not call a VLM on the whole image.
"""
from __future__ import annotations

import copy
import json
from pathlib import Path


LABEL_PRIORITY = {
    "restroom": 95,
    "elevator_hall": 90,
    "utility": 85,
    "stairs": 80,
    "lecture_room": 70,
    "lounge": 65,
    "hall": 60,
    "locker_area": 40,
}


TEXT_RULES: list[tuple[str, tuple[str, ...]]] = [
    ("lecture_room", ("lecture", "classroom", "class room", "gangui", "강의")),
    ("lounge", ("lounge", "라운지")),
    ("restroom", ("restroom", "toilet", "lavatory", "bathroom", "wc", "화장", "남자", "여자")),
    ("elevator_hall", ("elev", "elevator", "lift", "ev", "엘리베이터")),
    ("utility", ("eps", "ps", "av", "utility", "machine", "electrical", "기계", "전기", "설비", "통신")),
    ("stairs", ("stair", "stairs", "staircase", "계단", "up", "dn")),
    ("hall", ("hall", "corridor", "hallway", "복도")),
    ("locker_area", ("locker", "락커", "로커", "보관")),
]


def _bbox_center(bbox_quad: list[list[float]]) -> tuple[float, float]:
    if not bbox_quad:
        return (0.0, 0.0)
    return (
        sum(float(p[0]) for p in bbox_quad) / len(bbox_quad),
        sum(float(p[1]) for p in bbox_quad) / len(bbox_quad),
    )


def _point_in_polygon(point: tuple[float, float], polygon: list[list[int]]) -> bool:
    x, y = point
    inside = False
    j = len(polygon) - 1
    for i, pi in enumerate(polygon):
        pj = polygon[j]
        xi, yi = float(pi[0]), float(pi[1])
        xj, yj = float(pj[0]), float(pj[1])
        if (yi > y) != (yj > y):
            denom = yj - yi if yj != yi else 1e-9
            x_intersect = xi + (y - yi) * (xj - xi) / denom
            if x < x_intersect:
                inside = not inside
        j = i
    return inside


def _text_label(text: str) -> str | None:
    lo = (text or "").lower().strip()
    if not lo:
        return None

    for label, aliases in TEXT_RULES:
        for alias in aliases:
            a = alias.lower()
            if a == lo or a in lo:
                return label
    return None


def _ocr_entries_in_zone(zone: dict, ocr_entries: list[dict]) -> list[dict]:
    polygon = zone.get("polygon") or []
    if len(polygon) < 3:
        return []

    matched = []
    for entry in ocr_entries:
        text = entry.get("text", "")
        bbox = entry.get("bbox") or []
        if not text or len(bbox) < 4:
            continue
        cx, cy = _bbox_center(bbox)
        if _point_in_polygon((cx, cy), polygon):
            matched.append(entry)
    return matched


def _label_from_ocr(zone: dict, ocr_entries: list[dict]) -> tuple[str, float, dict] | None:
    hits = []
    for entry in _ocr_entries_in_zone(zone, ocr_entries):
        label = _text_label(str(entry.get("text", "")))
        if not label:
            continue
        conf = float(entry.get("confidence", 0.5) or 0.5)
        score = conf * 0.55 + LABEL_PRIORITY.get(label, 0) / 100.0 * 0.45
        hits.append((score, label, entry))

    if not hits:
        return None

    hits.sort(key=lambda item: (item[0], LABEL_PRIORITY.get(item[1], 0)), reverse=True)
    score, label, entry = hits[0]
    return label, min(0.98, max(0.0, score)), {
        "matched_text": entry.get("text"),
        "matched_confidence": entry.get("confidence"),
        "all_text_labels": [
            {"text": h[2].get("text"), "label": h[1], "score": round(float(h[0]), 3)}
            for h in hits[:8]
        ],
    }


def _label_from_geometry(zone: dict, image_size: list[int]) -> tuple[str, float, dict] | None:
    W, H = image_size
    x1, y1, x2, y2 = [float(v) for v in zone.get("bbox", [0, 0, 0, 0])]
    w = max(1.0, x2 - x1)
    h = max(1.0, y2 - y1)
    area_ratio = float(zone.get("area", w * h)) / max(1.0, float(W * H))
    cx = (x1 + x2) / 2.0
    cy = (y1 + y2) / 2.0
    aspect = w / h

    trace = {
        "bbox": zone.get("bbox"),
        "area_ratio": round(area_ratio, 4),
        "aspect": round(aspect, 3),
        "center_ratio": [round(cx / W, 3), round(cy / H, 3)],
    }

    # Large teaching spaces sit in the upper main footprint.
    if area_ratio >= 0.10 and cy < H * 0.70:
        return "lecture_room", 0.72, trace

    # The 8F lounge is a large left-middle space with furniture clusters.
    if x2 < W * 0.32 and H * 0.25 < cy < H * 0.70 and area_ratio >= 0.035:
        return "lounge", 0.68, trace

    # Right-lower service/restroom blocks must be checked before hall bands.
    if cx > W * 0.73 and cy > H * 0.66:
        if h < H * 0.085:
            return "utility", 0.58, trace
        if cy > H * 0.72 and area_ratio >= 0.010:
            return "restroom", 0.62, trace

    # Small low-left service blocks around parking/elevator/service labels.
    if cx < W * 0.32 and y1 > H * 0.73 and area_ratio < 0.035:
        return "utility", 0.54, trace

    # Lower-center stair/elevator lobby clusters.
    if H * 0.62 < cy < H * 0.90 and W * 0.28 < cx < W * 0.78 and area_ratio < 0.055:
        return "elevator_hall", 0.52, trace

    # Long lower bands are circulation/hall zones unless OCR says otherwise.
    if cy > H * 0.62 and aspect >= 2.3:
        return "hall", 0.62, trace

    return None


def refine_geometry_labels(
    geometry_result: dict,
    ocr_entries: list[dict] | None = None,
) -> dict:
    """Return a copy of the geometry result with provisional labels."""
    ocr_entries = ocr_entries or []
    result = copy.deepcopy(geometry_result)
    image_size = result.get("image_size") or [1, 1]

    for zone in result.get("zones", []):
        refined = _label_from_ocr(zone, ocr_entries)
        source = "geometry_heuristic"
        if refined is None:
            refined = _label_from_geometry(zone, image_size)
        else:
            source = "ocr_anchor"

        if refined is None:
            label, confidence, trace = "unknown", 0.3, {}
            source = "unresolved"
        else:
            label, confidence, trace = refined

        zone["label"] = label
        zone["label_source"] = source
        zone["label_confidence"] = round(float(confidence), 3)
        zone["label_trace"] = trace
        zone["needs_review"] = bool(label == "unknown" or confidence < 0.65)

    result["refinement"] = {
        "stage": "geometry_refine_v1",
        "ocr_entries": len(ocr_entries),
        "strategy": "ocr_anchor_then_geometry_heuristic",
        "review_required": sum(1 for z in result.get("zones", []) if z.get("needs_review")),
    }
    return result


def save_geometry_refinement(result: dict, out_path: Path) -> Path:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return out_path
