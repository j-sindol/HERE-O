"""OpenCV-based floor plan zone extractor (production module).

Core functions moved from ai/test/opencv_floorplan_experiment.py.
Entry point: process_image(image_path, out_dir) -> dict
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass
from pathlib import Path

import cv2
import numpy as np
from PIL import Image


Point = list[int]
NORMALIZED_LONG_SIDE = 1800


@dataclass
class ZoneCandidate:
    zone_id: str
    area: int
    bbox: list[int]
    centroid: list[float]
    polygon: list[Point]
    label: str = "room_candidate"


@dataclass
class OpeningCandidate:
    opening_id: str
    kind: str
    area: int
    bbox: list[int]
    centroid: list[float]
    aspect_ratio: float


@dataclass
class StructuralStats:
    threshold_basis: int
    structural_pixels: int
    text_like_removed: int
    text_like_removed_pixels: int


def imread_unicode(path: Path, flags: int = cv2.IMREAD_COLOR) -> np.ndarray:
    data = np.fromfile(str(path), dtype=np.uint8)
    image = cv2.imdecode(data, flags)
    if image is None:
        raise FileNotFoundError(f"failed to read image: {path}")
    return image


def imwrite_unicode(path: Path, image: np.ndarray) -> None:
    ext = path.suffix or ".png"
    ok, encoded = cv2.imencode(ext, image)
    if not ok:
        raise RuntimeError(f"failed to encode image: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    encoded.tofile(str(path))


def resize_for_processing(
    image_bgr: np.ndarray,
    *,
    target_long_side: int = NORMALIZED_LONG_SIDE,
) -> tuple[np.ndarray, float]:
    h, w = image_bgr.shape[:2]
    long_side = max(h, w)
    if long_side <= target_long_side:
        return image_bgr.copy(), 1.0
    scale = target_long_side / float(long_side)
    resized = cv2.resize(
        image_bgr,
        (max(1, int(round(w * scale))), max(1, int(round(h * scale)))),
        interpolation=cv2.INTER_AREA,
    )
    return resized, scale


def _scale_point(point: list[int | float], inv_scale: float) -> list[int]:
    return [int(round(float(point[0]) * inv_scale)), int(round(float(point[1]) * inv_scale))]


def restore_zones_to_original(zones: list[ZoneCandidate], inv_scale: float) -> list[ZoneCandidate]:
    restored: list[ZoneCandidate] = []
    for zone in zones:
        polygon = [_scale_point(point, inv_scale) for point in zone.polygon]
        bbox = [
            int(round(zone.bbox[0] * inv_scale)),
            int(round(zone.bbox[1] * inv_scale)),
            int(round(zone.bbox[2] * inv_scale)),
            int(round(zone.bbox[3] * inv_scale)),
        ]
        centroid = [round(zone.centroid[0] * inv_scale, 2), round(zone.centroid[1] * inv_scale, 2)]
        restored.append(
            ZoneCandidate(
                zone_id=zone.zone_id,
                area=int(round(zone.area * inv_scale * inv_scale)),
                bbox=bbox,
                centroid=centroid,
                polygon=polygon,
                label=zone.label,
            )
        )
    return restored


def restore_openings_to_original(openings: list[OpeningCandidate], inv_scale: float) -> list[OpeningCandidate]:
    restored: list[OpeningCandidate] = []
    for opening in openings:
        bbox = [
            int(round(opening.bbox[0] * inv_scale)),
            int(round(opening.bbox[1] * inv_scale)),
            int(round(opening.bbox[2] * inv_scale)),
            int(round(opening.bbox[3] * inv_scale)),
        ]
        centroid = [round(opening.centroid[0] * inv_scale, 2), round(opening.centroid[1] * inv_scale, 2)]
        restored.append(
            OpeningCandidate(
                opening_id=opening.opening_id,
                kind=opening.kind,
                area=int(round(opening.area * inv_scale * inv_scale)),
                bbox=bbox,
                centroid=centroid,
                aspect_ratio=opening.aspect_ratio,
            )
        )
    return restored


def restore_mask_to_original(mask: np.ndarray, original_size: tuple[int, int]) -> np.ndarray:
    original_w, original_h = original_size
    return cv2.resize(mask, (original_w, original_h), interpolation=cv2.INTER_NEAREST)


def estimate_background(image_bgr: np.ndarray) -> dict:
    gray = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2GRAY)
    pixels = gray.reshape(-1)
    hist = np.bincount(pixels, minlength=256)
    dominant = int(hist.argmax())
    p10 = int(np.percentile(pixels, 10))
    p90 = int(np.percentile(pixels, 90))
    return {
        "dominant_gray": dominant,
        "percentile10": p10,
        "percentile90": p90,
        "dark_background": bool(dominant < 90),
    }


def _remove_text_like_components(mask: np.ndarray) -> tuple[np.ndarray, dict]:
    num_labels, labels, stats, _ = cv2.connectedComponentsWithStats(
        (mask > 0).astype(np.uint8),
        connectivity=8,
    )
    filtered = np.zeros_like(mask, dtype=np.uint8)
    removed_count = 0
    removed_pixels = 0
    h, w = mask.shape
    image_area = h * w

    for idx in range(1, num_labels):
        area = int(stats[idx, cv2.CC_STAT_AREA])
        x = int(stats[idx, cv2.CC_STAT_LEFT])
        y = int(stats[idx, cv2.CC_STAT_TOP])
        cw = int(stats[idx, cv2.CC_STAT_WIDTH])
        ch = int(stats[idx, cv2.CC_STAT_HEIGHT])
        aspect = max(cw / max(ch, 1), ch / max(cw, 1))

        is_tiny = area < max(18, image_area // 150000)
        is_text_box = (
            area < max(200, image_area // 12000)
            and 3 <= cw <= max(100, w // 12)
            and 3 <= ch <= max(60, h // 12)
            and aspect <= 6.0
        )
        is_icon_blob = (
            area < max(350, image_area // 8000)
            and cw < max(80, w // 15)
            and ch < max(80, h // 15)
            and 0.6 <= (cw / max(ch, 1)) <= 1.8
        )

        if is_tiny or is_text_box or is_icon_blob:
            removed_count += 1
            removed_pixels += area
            continue
        filtered[labels == idx] = 255

    return filtered, {
        "text_like_removed": removed_count,
        "text_like_removed_pixels": removed_pixels,
    }


def _normalize_floorplan_gray(gray: np.ndarray, bg: dict) -> np.ndarray:
    if not bool(bg.get("dark_background", False)):
        return gray

    # Frame 4-style images respond better when converted into a white-paper / black-line style.
    inv = cv2.bitwise_not(gray)
    inv = cv2.normalize(inv, None, 0, 255, cv2.NORM_MINMAX)
    inv = cv2.GaussianBlur(inv, (3, 3), 0)
    return inv


def build_structural_mask(image_bgr: np.ndarray, bg: dict, *, use_otsu_fallback: bool = False) -> tuple[np.ndarray, dict]:
    gray_raw = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2GRAY)
    gray = _normalize_floorplan_gray(gray_raw, bg)
    dominant = int(bg["dominant_gray"])
    dark_background = bool(bg.get("dark_background", False))
    if dark_background:
        _thr, binary = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
        binary = cv2.morphologyEx(
            binary,
            cv2.MORPH_CLOSE,
            cv2.getStructuringElement(cv2.MORPH_RECT, (3, 3)),
            iterations=1,
        )
        binary = cv2.dilate(
            binary,
            cv2.getStructuringElement(cv2.MORPH_RECT, (2, 2)),
            iterations=1,
        )
        threshold_basis = int(_thr)
    else:
        delta = np.abs(gray.astype(np.int16) - dominant).astype(np.uint8)
        binary = np.zeros_like(gray, dtype=np.uint8)
        threshold_basis = int(max(18, abs(int(bg["percentile90"]) - dominant) // 3))
        if use_otsu_fallback and threshold_basis < 20:
            # 컬러 도면을 min-channel 변환한 경우 room fill까지 과다 검출되는 것을 방지.
            # 표준 threshold_basis 공식이 유효하지 않을 때만(< 20) Otsu로 폴백.
            otsu_thr, binary = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
            threshold_basis = int(otsu_thr)
        else:
            binary[delta >= threshold_basis] = 255

    close_kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (3, 3))
    open_kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (2, 2))
    structural = cv2.morphologyEx(binary, cv2.MORPH_CLOSE, close_kernel, iterations=1)
    structural = cv2.morphologyEx(structural, cv2.MORPH_OPEN, open_kernel, iterations=1)
    structural = filter_small_components(structural, min_area=24)
    if dark_background:
        structural = filter_small_components(structural, min_area=40)
        text_meta = {"text_like_removed": 0, "text_like_removed_pixels": 0}
    else:
        structural, text_meta = _remove_text_like_components(structural)

    meta = asdict(
        StructuralStats(
            threshold_basis=threshold_basis,
            structural_pixels=int(np.count_nonzero(structural)),
            text_like_removed=int(text_meta["text_like_removed"]),
            text_like_removed_pixels=int(text_meta["text_like_removed_pixels"]),
        )
    )
    return structural, meta


def filter_small_components(mask: np.ndarray, min_area: int) -> np.ndarray:
    num_labels, labels, stats, _ = cv2.connectedComponentsWithStats(
        (mask > 0).astype(np.uint8),
        connectivity=8,
    )
    filtered = np.zeros_like(mask, dtype=np.uint8)
    for idx in range(1, num_labels):
        area = int(stats[idx, cv2.CC_STAT_AREA])
        if area >= min_area:
            filtered[labels == idx] = 255
    return filtered


def _support_ratio(arr: np.ndarray, start: int, end: int) -> float:
    start = max(0, start)
    end = min(arr.shape[0], end)
    if end <= start:
        return 0.0
    return float((arr[start:end] > 0).sum()) / float(end - start)


def _seal_axis_gaps(lines: np.ndarray, *, horizontal: bool, max_gap: int, support: int, min_ratio: float) -> np.ndarray:
    sealed = lines.copy()
    major_count = sealed.shape[0] if horizontal else sealed.shape[1]
    minor_count = sealed.shape[1] if horizontal else sealed.shape[0]

    for major in range(major_count):
        arr = sealed[major, :] if horizontal else sealed[:, major]
        arr = (arr > 0).astype(np.uint8)
        idx = 0
        while idx < minor_count:
            if arr[idx]:
                idx += 1
                continue
            start = idx
            while idx < minor_count and not arr[idx]:
                idx += 1
            end = idx - 1
            gap_len = end - start + 1
            if gap_len < 6 or gap_len > max_gap:
                continue
            left = _support_ratio(arr, start - support, start)
            right = _support_ratio(arr, end + 1, end + 1 + support)
            if left >= min_ratio and right >= min_ratio:
                if horizontal:
                    sealed[major, start:end + 1] = 255
                else:
                    sealed[start:end + 1, major] = 255
    return sealed


def build_separator_mask(structural_mask: np.ndarray, bg: dict) -> np.ndarray:
    h, w = structural_mask.shape
    horizontal_len = max(15, w // 45)
    vertical_len = max(15, h // 28)
    dark_background = int(bg.get("dominant_gray", 255)) < 90
    if dark_background:
        close_gap = max(5, min(15, w // 140))
        square_gap = close_gap
        directional_gap = max(7, close_gap + 2)
    else:
        close_gap = max(7, min(27, w // 100))
        square_gap = close_gap
        directional_gap = max(9, close_gap * 2)

    structural_closed = cv2.morphologyEx(
        structural_mask,
        cv2.MORPH_CLOSE,
        cv2.getStructuringElement(cv2.MORPH_RECT, (square_gap, square_gap)),
        iterations=1,
    )
    structural_closed_h = cv2.morphologyEx(
        structural_closed,
        cv2.MORPH_CLOSE,
        cv2.getStructuringElement(cv2.MORPH_RECT, (directional_gap, 3)),
        iterations=1,
    )
    structural_closed_v = cv2.morphologyEx(
        structural_closed,
        cv2.MORPH_CLOSE,
        cv2.getStructuringElement(cv2.MORPH_RECT, (3, directional_gap)),
        iterations=1,
    )
    structural_closed = cv2.bitwise_or(structural_closed_h, structural_closed_v)
    structural_closed = cv2.bitwise_and(
        structural_closed,
        cv2.dilate(
            structural_mask,
            cv2.getStructuringElement(cv2.MORPH_RECT, (max(3, square_gap // 2), max(3, square_gap // 2))),
            iterations=1,
        ),
    )

    horizontal = cv2.morphologyEx(
        structural_closed,
        cv2.MORPH_OPEN,
        cv2.getStructuringElement(cv2.MORPH_RECT, (horizontal_len, 1)),
        iterations=1,
    )
    vertical = cv2.morphologyEx(
        structural_closed,
        cv2.MORPH_OPEN,
        cv2.getStructuringElement(cv2.MORPH_RECT, (1, vertical_len)),
        iterations=1,
    )

    horizontal = cv2.morphologyEx(
        horizontal,
        cv2.MORPH_CLOSE,
        cv2.getStructuringElement(cv2.MORPH_RECT, (max(9, horizontal_len // 6), 3)),
        iterations=1,
    )
    vertical = cv2.morphologyEx(
        vertical,
        cv2.MORPH_CLOSE,
        cv2.getStructuringElement(cv2.MORPH_RECT, (3, max(9, vertical_len // 6))),
        iterations=1,
    )

    horizontal = _seal_axis_gaps(
        horizontal,
        horizontal=True,
        max_gap=max(18, w // 35),
        support=max(8, w // 120),
        min_ratio=0.55,
    )
    vertical = _seal_axis_gaps(
        vertical,
        horizontal=False,
        max_gap=max(18, h // 18),
        support=max(8, h // 80),
        min_ratio=0.55,
    )

    separator = cv2.bitwise_or(horizontal, vertical)
    separator = cv2.bitwise_or(separator, structural_mask)
    separator = cv2.dilate(
        separator,
        cv2.getStructuringElement(
            cv2.MORPH_RECT,
            (3, 3) if dark_background else (5, 5),
        ),
        iterations=1,
    )
    return filter_small_components(separator, min_area=max(30, (h * w) // 12000))


def build_footprint_mask(structural_mask: np.ndarray) -> tuple[np.ndarray, dict]:
    h, w = structural_mask.shape
    strong = cv2.dilate(
        structural_mask,
        cv2.getStructuringElement(cv2.MORPH_RECT, (5, 5)),
        iterations=2,
    )
    contours, _ = cv2.findContours(strong, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    footprint = np.zeros((h, w), dtype=np.uint8)
    best_area = 0.0
    best_contour = None
    min_area = h * w * 0.08
    for contour in contours:
        area = cv2.contourArea(contour)
        if area >= min_area and area > best_area:
            best_area = area
            best_contour = contour

    if best_contour is None:
        footprint[:, :] = 255
        return footprint, {"footprint_found": False, "footprint_area": h * w}

    cv2.drawContours(footprint, [best_contour], -1, 255, thickness=-1)
    footprint = cv2.morphologyEx(
        footprint,
        cv2.MORPH_CLOSE,
        cv2.getStructuringElement(cv2.MORPH_RECT, (11, 11)),
        iterations=1,
    )
    return footprint, {
        "footprint_found": True,
        "footprint_area": int(np.count_nonzero(footprint)),
    }


def extract_zone_candidates(
    structural_mask: np.ndarray,
    footprint_mask: np.ndarray,
    background: dict,
) -> tuple[list[ZoneCandidate], np.ndarray, np.ndarray]:
    separator_mask = build_separator_mask(structural_mask, background)
    free_space = cv2.bitwise_and(footprint_mask, cv2.bitwise_not(separator_mask))
    free_space = cv2.morphologyEx(
        free_space,
        cv2.MORPH_OPEN,
        cv2.getStructuringElement(cv2.MORPH_RECT, (3, 3)),
        iterations=1,
    )
    free_space = cv2.morphologyEx(
        free_space,
        cv2.MORPH_CLOSE,
        cv2.getStructuringElement(cv2.MORPH_RECT, (9, 9)),
        iterations=1,
    )

    num_labels, labels, stats, centroids = cv2.connectedComponentsWithStats(
        (free_space > 0).astype(np.uint8),
        connectivity=8,
    )
    image_area = free_space.shape[0] * free_space.shape[1]
    min_zone_area = max(600, int(image_area * 0.004))

    zones: list[ZoneCandidate] = []
    for idx in range(1, num_labels):
        area = int(stats[idx, cv2.CC_STAT_AREA])
        if area < min_zone_area:
            continue
        x = int(stats[idx, cv2.CC_STAT_LEFT])
        y = int(stats[idx, cv2.CC_STAT_TOP])
        w = int(stats[idx, cv2.CC_STAT_WIDTH])
        h = int(stats[idx, cv2.CC_STAT_HEIGHT])
        component = np.zeros_like(free_space, dtype=np.uint8)
        component[labels == idx] = 255
        contours, _ = cv2.findContours(component, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        if not contours:
            continue
        contour = max(contours, key=cv2.contourArea)
        epsilon = 0.004 * cv2.arcLength(contour, True)
        poly = cv2.approxPolyDP(contour, epsilon, True)
        points = [[int(p[0][0]), int(p[0][1])] for p in poly]
        if len(points) < 3:
            continue
        zones.append(
            ZoneCandidate(
                zone_id=f"zone_{len(zones):02d}",
                area=area,
                bbox=[x, y, x + w - 1, y + h - 1],
                centroid=[round(float(centroids[idx][0]), 2), round(float(centroids[idx][1]), 2)],
                polygon=points,
            )
        )
    zones.sort(key=lambda z: z.area, reverse=True)
    return zones, free_space, separator_mask


def _bbox_iou(a: list[int], b: list[int]) -> float:
    x1 = max(a[0], b[0])
    y1 = max(a[1], b[1])
    x2 = min(a[2], b[2])
    y2 = min(a[3], b[3])
    if x2 < x1 or y2 < y1:
        return 0.0
    inter = float((x2 - x1 + 1) * (y2 - y1 + 1))
    area_a = float((a[2] - a[0] + 1) * (a[3] - a[1] + 1))
    area_b = float((b[2] - b[0] + 1) * (b[3] - b[1] + 1))
    union = max(1.0, area_a + area_b - inter)
    return inter / union


def _zone_span_ratios(zone: ZoneCandidate, image_size: tuple[int, int]) -> tuple[float, float]:
    h, w = image_size
    bw = max(1, zone.bbox[2] - zone.bbox[0] + 1)
    bh = max(1, zone.bbox[3] - zone.bbox[1] + 1)
    return bw / float(w), bh / float(h)


def refine_zone_layout(
    zones: list[ZoneCandidate],
    image_size: tuple[int, int],
) -> list[ZoneCandidate]:
    if not zones:
        return zones

    h, w = image_size
    refined: list[ZoneCandidate] = []
    corridor_zone_id = None
    corridor_score = -1.0

    for zone in zones:
        span_w, span_h = _zone_span_ratios(zone, image_size)
        cy_ratio = zone.centroid[1] / float(h)
        score = 0.0
        if span_w >= 0.45:
            score += 2.0
        if 0.05 <= span_h <= 0.22:
            score += 2.0
        if 0.28 <= cy_ratio <= 0.72:
            score += 1.0
        if score > corridor_score:
            corridor_score = score
            corridor_zone_id = zone.zone_id

    for zone in zones:
        label = "corridor" if zone.zone_id == corridor_zone_id and corridor_score >= 3.0 else "room_candidate"
        refined.append(
            ZoneCandidate(
                zone_id=zone.zone_id,
                area=zone.area,
                bbox=zone.bbox,
                centroid=zone.centroid,
                polygon=zone.polygon,
                label=label,
            )
        )

    merged: list[ZoneCandidate] = []
    consumed: set[str] = set()
    for zone in refined:
        if zone.zone_id in consumed:
            continue
        if zone.label != "room_candidate":
            merged.append(zone)
            consumed.add(zone.zone_id)
            continue

        current = zone
        current_span_w, current_span_h = _zone_span_ratios(current, image_size)
        if current.area < (h * w * 0.01):
            for other in refined:
                if other.zone_id == current.zone_id or other.zone_id in consumed or other.label != "room_candidate":
                    continue
                other_span_w, other_span_h = _zone_span_ratios(other, image_size)
                close_x = abs(current.centroid[0] - other.centroid[0]) <= w * 0.12
                close_y = abs(current.centroid[1] - other.centroid[1]) <= h * 0.12
                same_band = abs(current.centroid[1] - other.centroid[1]) <= h * 0.08
                overlaps = _bbox_iou(current.bbox, other.bbox) > 0.0
                if (close_x and close_y) or (same_band and overlaps):
                    poly = current.polygon + other.polygon
                    xs = [p[0] for p in poly]
                    ys = [p[1] for p in poly]
                    merged_box = [min(xs), min(ys), max(xs), max(ys)]
                    merged_poly = [
                        [merged_box[0], merged_box[1]],
                        [merged_box[2], merged_box[1]],
                        [merged_box[2], merged_box[3]],
                        [merged_box[0], merged_box[3]],
                    ]
                    current = ZoneCandidate(
                        zone_id=f"{current.zone_id}+{other.zone_id}",
                        area=current.area + other.area,
                        bbox=merged_box,
                        centroid=[
                            round((current.centroid[0] + other.centroid[0]) / 2.0, 2),
                            round((current.centroid[1] + other.centroid[1]) / 2.0, 2),
                        ],
                        polygon=merged_poly,
                        label="room_candidate",
                    )
                    consumed.add(other.zone_id)
                    current_span_w, current_span_h = _zone_span_ratios(current, image_size)
                    if current_span_w > 0.22 or current_span_h > 0.22:
                        break

        merged.append(current)
        consumed.add(zone.zone_id)

    return merged


def extract_opening_candidates(
    image_bgr: np.ndarray,
    structural_mask: np.ndarray,
    footprint_mask: np.ndarray,
) -> list[OpeningCandidate]:
    gray = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2GRAY)
    edge = cv2.Canny(gray, 80, 180)
    edge = cv2.bitwise_and(edge, footprint_mask)

    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (3, 3))
    edge = cv2.dilate(edge, kernel, iterations=1)
    edge = cv2.bitwise_and(edge, cv2.bitwise_not(structural_mask))

    num_labels, labels, stats, centroids = cv2.connectedComponentsWithStats(
        (edge > 0).astype(np.uint8),
        connectivity=8,
    )
    openings: list[OpeningCandidate] = []
    h_img, w_img = edge.shape
    for idx in range(1, num_labels):
        area = int(stats[idx, cv2.CC_STAT_AREA])
        if area < 20 or area > 2500:
            continue
        x = int(stats[idx, cv2.CC_STAT_LEFT])
        y = int(stats[idx, cv2.CC_STAT_TOP])
        w = int(stats[idx, cv2.CC_STAT_WIDTH])
        h = int(stats[idx, cv2.CC_STAT_HEIGHT])
        if min(w, h) < 2:
            continue
        if w < max(8, w_img // 200) and h < max(8, h_img // 200):
            continue
        if area < max(40, (w_img * h_img) // 50000) and max(w, h) < max(24, w_img // 40):
            continue
        aspect = round(max(w / max(h, 1), h / max(w, 1)), 2)
        if aspect >= 5.0:
            kind = "window_candidate"
        elif 1.2 <= aspect <= 4.5:
            kind = "door_candidate"
        else:
            continue
        openings.append(
            OpeningCandidate(
                opening_id=f"opening_{len(openings):02d}",
                kind=kind,
                area=area,
                bbox=[x, y, x + w - 1, y + h - 1],
                centroid=[round(float(centroids[idx][0]), 2), round(float(centroids[idx][1]), 2)],
                aspect_ratio=aspect,
            )
        )
    openings.sort(key=lambda o: (o.kind, -o.area))
    return openings


def draw_overlay(
    image_bgr: np.ndarray,
    zones: list[ZoneCandidate],
    openings: list[OpeningCandidate],
) -> np.ndarray:
    overlay = image_bgr.copy()
    fill = overlay.copy()
    for zone in zones:
        digest = hashlib.md5(zone.zone_id.encode("utf-8")).digest()
        if zone.label == "corridor":
            color = (180, 120, 40)
        else:
            color = (
                40 + digest[0] % 180,
                40 + digest[1] % 180,
                40 + digest[2] % 180,
            )
        pts = np.array(zone.polygon, dtype=np.int32)
        cv2.fillPoly(fill, [pts], color)
        cv2.polylines(overlay, [pts], True, color, 2)
        cx, cy = int(zone.centroid[0]), int(zone.centroid[1])
        cv2.putText(overlay, f"{zone.zone_id}", (cx, cy), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (0, 0, 0), 2, cv2.LINE_AA)
        cv2.putText(overlay, f"{zone.zone_id}", (cx, cy), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (255, 255, 255), 1, cv2.LINE_AA)

    overlay = cv2.addWeighted(fill, 0.25, overlay, 0.75, 0)

    for opening in openings:
        x1, y1, x2, y2 = opening.bbox
        color = (0, 140, 255) if opening.kind == "door_candidate" else (255, 255, 0)
        cv2.rectangle(overlay, (x1, y1), (x2, y2), color, 2)

    return overlay


def serialize_result(
    image_path: Path,
    processing_scale: float,
    background: dict,
    structural_meta: dict,
    footprint_meta: dict,
    zones: list[ZoneCandidate],
    openings: list[OpeningCandidate],
) -> dict:
    image = Image.open(image_path)
    return {
        "image": image_path.name,
        "image_size": {"width": image.width, "height": image.height},
        "processing": {
            "normalized_long_side": NORMALIZED_LONG_SIDE,
            "scale": round(processing_scale, 6),
            "inverse_scale": round(1.0 / processing_scale if processing_scale else 1.0, 6),
        },
        "background": background,
        "structural": structural_meta,
        "footprint": footprint_meta,
        "zone_count": len(zones),
        "opening_count": len(openings),
        "zones": [asdict(zone) for zone in zones],
        "openings": [asdict(opening) for opening in openings],
    }


def extract_color_region_zones(
    image_bgr: np.ndarray,
    *,
    n_hue_bins: int = 12,
    min_saturation: int = 25,
    min_value: int = 60,
    max_value: int = 245,
    close_kernel: int = 9,
) -> list[ZoneCandidate]:
    """HSV 색상 bin 기반 연결 영역 zone 추출.

    경계선 대신 유사 색상(Hue) 픽셀을 connectedComponents로 묶어 zone 후보 생성.
    컬러 room fill이 있는 도면에 적합.

    흰색(배경, V > max_value)과 어두운 색(벽/선, V < min_value, S < min_saturation)을 제외하고
    Hue를 n_hue_bins 개 구간으로 양자화 → 각 구간의 큰 연결 덩어리를 ZoneCandidate로 반환.
    """
    h, w = image_bgr.shape[:2]
    image_area = h * w
    min_zone_area = max(600, int(image_area * 0.003))

    hsv = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2HSV)

    # 배경(흰색), 벽/선(어둡거나 무채색) 마스크 제외
    color_mask = (
        (hsv[:, :, 1] >= min_saturation) &
        (hsv[:, :, 2] >= min_value) &
        (hsv[:, :, 2] <= max_value)
    ).astype(np.uint8)

    if not np.any(color_mask):
        return []

    # Hue (0-179) → n_hue_bins 개 구간
    bin_size = max(1, 180 // n_hue_bins)
    hue_binned = (hsv[:, :, 0] // bin_size).astype(np.uint8)
    hue_binned = np.where(color_mask, hue_binned, 255).astype(np.uint8)

    zones: list[ZoneCandidate] = []
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (close_kernel, close_kernel))

    for bin_idx in range(n_hue_bins):
        bin_mask = (hue_binned == bin_idx).astype(np.uint8) * 255
        if not np.any(bin_mask):
            continue
        # 같은 색 영역 내 작은 틈새 메우기
        bin_mask = cv2.morphologyEx(bin_mask, cv2.MORPH_CLOSE, kernel, iterations=1)

        num_labels, labels, stats, centroids = cv2.connectedComponentsWithStats(
            bin_mask, connectivity=8
        )
        for idx in range(1, num_labels):
            area = int(stats[idx, cv2.CC_STAT_AREA])
            if area < min_zone_area:
                continue
            x = int(stats[idx, cv2.CC_STAT_LEFT])
            y = int(stats[idx, cv2.CC_STAT_TOP])
            cw = int(stats[idx, cv2.CC_STAT_WIDTH])
            ch = int(stats[idx, cv2.CC_STAT_HEIGHT])

            component = np.zeros((h, w), dtype=np.uint8)
            component[labels == idx] = 255
            contours, _ = cv2.findContours(component, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            if not contours:
                continue
            contour = max(contours, key=cv2.contourArea)
            epsilon = 0.005 * cv2.arcLength(contour, True)
            poly = cv2.approxPolyDP(contour, epsilon, True)
            points = [[int(p[0][0]), int(p[0][1])] for p in poly]
            if len(points) < 3:
                continue

            zones.append(ZoneCandidate(
                zone_id=f"color_{bin_idx:02d}_{len(zones):02d}",
                area=area,
                bbox=[x, y, x + cw - 1, y + ch - 1],
                centroid=[round(float(centroids[idx][0]), 2), round(float(centroids[idx][1]), 2)],
                polygon=points,
                label="room_candidate",
            ))

    zones.sort(key=lambda z: z.area, reverse=True)
    return zones


def _normalize_color_to_structural(image_bgr: np.ndarray) -> tuple[np.ndarray, bool]:
    """컬러 도면 이미지를 구조선 추출에 유리한 grayscale-BGR로 변환.

    채널 간 평균 차이가 8 이상이면 컬러 이미지로 판정.
    min-channel(R/G/B 최솟값) → 어떤 색의 벽선이든 어둡게 → 표준 BGR2GRAY 대비 구분력 향상.
    이미 무채색이면 변환 없이 원본 반환.

    Returns:
        (image_bgr_for_analysis, is_color_normalized)
    """
    mean_diff = max(
        float(np.abs(image_bgr[:, :, 0].astype(np.int16) - image_bgr[:, :, 1].astype(np.int16)).mean()),
        float(np.abs(image_bgr[:, :, 1].astype(np.int16) - image_bgr[:, :, 2].astype(np.int16)).mean()),
    )
    if mean_diff < 8.0:
        return image_bgr, False
    gray = np.min(image_bgr, axis=2).astype(np.uint8)
    return cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR), True


def process_image(image_path: Path, out_dir: Path) -> dict:
    image_bgr_original = imread_unicode(image_path)
    image_bgr_for_analysis, is_color_normalized = _normalize_color_to_structural(image_bgr_original)
    # 구조선 분석용: min-channel 변환본 사용
    image_bgr, scale = resize_for_processing(image_bgr_for_analysis)
    # 색상 분석용: 원본 컬러 리사이즈본 별도 보관
    image_bgr_color, _ = resize_for_processing(image_bgr_original)
    inv_scale = 1.0 / scale if scale else 1.0

    background = estimate_background(image_bgr)
    structural_mask, structural_meta = build_structural_mask(image_bgr, background, use_otsu_fallback=is_color_normalized)
    footprint_mask, footprint_meta = build_footprint_mask(structural_mask)
    zones_scaled, free_space, separator_mask = extract_zone_candidates(structural_mask, footprint_mask, background)
    openings_scaled = extract_opening_candidates(image_bgr, structural_mask, footprint_mask)
    zones_scaled = refine_zone_layout(zones_scaled, free_space.shape[:2])

    # 컬러 이미지 전용: 원본 컬러로 색상 영역 기반 zone 보강
    if is_color_normalized:
        color_zones = extract_color_region_zones(image_bgr_color)
        if color_zones:
            existing_ids = {z.zone_id for z in zones_scaled}
            for z in color_zones:
                z = ZoneCandidate(
                    zone_id=f"c_{z.zone_id}" if z.zone_id in existing_ids else z.zone_id,
                    area=z.area, bbox=z.bbox, centroid=z.centroid,
                    polygon=z.polygon, label=z.label,
                )
                zones_scaled.append(z)
            zones_scaled.sort(key=lambda z: z.area, reverse=True)

    zones = restore_zones_to_original(zones_scaled, inv_scale)
    openings = restore_openings_to_original(openings_scaled, inv_scale)

    structural_mask_out = restore_mask_to_original(structural_mask, (image_bgr_original.shape[1], image_bgr_original.shape[0]))
    separator_mask_out = restore_mask_to_original(separator_mask, (image_bgr_original.shape[1], image_bgr_original.shape[0]))
    footprint_mask_out = restore_mask_to_original(footprint_mask, (image_bgr_original.shape[1], image_bgr_original.shape[0]))
    free_space_out = restore_mask_to_original(free_space, (image_bgr_original.shape[1], image_bgr_original.shape[0]))
    overlay = draw_overlay(image_bgr_original, zones, openings)

    stem_dir = out_dir / image_path.stem
    stem_dir.mkdir(parents=True, exist_ok=True)
    imwrite_unicode(stem_dir / "01_structural_mask.png", structural_mask_out)
    imwrite_unicode(stem_dir / "02_separator_mask.png", separator_mask_out)
    imwrite_unicode(stem_dir / "03_footprint_mask.png", footprint_mask_out)
    imwrite_unicode(stem_dir / "04_free_space.png", free_space_out)
    imwrite_unicode(stem_dir / "05_overlay.png", overlay)

    result = serialize_result(
        image_path=image_path,
        processing_scale=scale,
        background=background,
        structural_meta=structural_meta,
        footprint_meta=footprint_meta,
        zones=zones,
        openings=openings,
    )
    (stem_dir / "result.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return result
