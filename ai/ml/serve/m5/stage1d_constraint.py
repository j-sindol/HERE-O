"""M5 Stage 1d — Constraint solver: VLM bbox + STR wall + OCR text fusion.

각 VLM zone에 대해:
  1. STR wall mask로 bbox 안 wall-bounded closed region → 정밀 polygon (snap)
  2. polygon 안 OCR text가 vlm_label과 일치하는지 검증
  3. 라벨 정규화 (강의실/라운지/화장실 등 한국어 표준)
"""
from __future__ import annotations

import json
import logging
from pathlib import Path

import cv2
import numpy as np

log = logging.getLogger(__name__)

# 한국 도면 표준 라벨 + alias (확장 가능)
LABEL_ALIASES: dict[str, list[str]] = {
    "강의실":       ["강의실", "강의장", "lecture_room", "lecture", "classroom", "교실"],
    "라운지":       ["라운지", "lounge", "휴게실", "휴게"],
    "노트북보관함": ["노트북보관함", "노트북 보관함", "노트북", "보관함", "laptop", "locker"],
    "화장실":       ["화장실", "남자화장실", "여자화장실", "남화장실", "여화장실",
                    "남자 화장실", "여자 화장실", "WC", "toilet", "lavatory", "bathroom"],
    "엘리베이터홀": ["엘리베이터홀", "엘리베이터 홀", "엘리베이터", "EV홀", "EV 홀", "EV",
                    "elevator", "elevator_hall"],
    "계단":         ["계단", "stairs", "stair", "staircase"],
    "사무실":       ["사무실", "office"],
    "복도":         ["복도", "corridor", "hallway"],
    "기계실":       ["기계실", "EPS", "PPS", "machine_room", "전기실", "통신실"],
    "창고":         ["창고", "warehouse", "storage"],
    "현관":         ["현관", "entrance", "lobby", "로비"],
    "기타":         ["기타", "other", "etc", "multipurpose", "다목적실"],
}

MIN_VLM_AGREEMENT = 0.60
MIN_LABEL_CONSISTENCY = 0.60
MIN_VLM_BBOX_AREA_RATIO = 0.001
MAX_VLM_BBOX_AREA_RATIO = 0.65


def normalize_label(label: str) -> str:
    """모델 출력 라벨 → 표준 한국어 라벨."""
    if not label:
        return "기타"
    lo = label.lower().strip()
    for canonical, aliases in LABEL_ALIASES.items():
        for alias in aliases:
            if alias.lower() == lo or alias.lower() in lo or lo in alias.lower():
                return canonical
    return label  # 알 수 없으면 원본


def bbox_to_polygon(bbox: list[float]) -> list[list[int]]:
    x1, y1, x2, y2 = (int(v) for v in bbox)
    return [[x1, y1], [x2, y1], [x2, y2], [x1, y2]]


def _bbox_gate_reason(
    bbox: list[float],
    image_shape: tuple[int, int],
) -> str | None:
    """VLM hallucination bbox를 Stage 1d 진입 전에 차단."""
    H, W = image_shape
    if len(bbox) != 4:
        return "invalid_bbox_len"
    x1, y1, x2, y2 = [float(v) for v in bbox]
    if x2 <= x1 or y2 <= y1:
        return "invalid_bbox_order"
    if x1 < 0 or y1 < 0 or x2 > W or y2 > H:
        return "bbox_out_of_image"
    area_ratio = ((x2 - x1) * (y2 - y1)) / float(W * H)
    if area_ratio < MIN_VLM_BBOX_AREA_RATIO:
        return f"bbox_too_small_{area_ratio:.4f}"
    if area_ratio > MAX_VLM_BBOX_AREA_RATIO:
        return f"bbox_too_large_{area_ratio:.3f}"
    return None


def snap_bbox_to_walls(
    bbox: list[float],
    wall_mask: np.ndarray,
    min_area_ratio: float = 0.1,
    simplify_eps_ratio: float = 0.005,
) -> tuple[list[list[int]], str]:
    """bbox 안에서 wall로 둘러싸인 가장 큰 closed region을 polygon으로 추출.

    wall_mask: H x W binary (wall=1, room=0).
    Returns: (polygon, snap_status)
      snap_status: "snapped" | "no_walls_in_bbox" | "fallback_bbox"
    """
    H, W = wall_mask.shape
    x1, y1, x2, y2 = (int(v) for v in bbox)
    x1 = max(0, min(x1, W - 1))
    x2 = max(0, min(x2, W))
    y1 = max(0, min(y1, H - 1))
    y2 = max(0, min(y2, H))

    if x2 <= x1 + 5 or y2 <= y1 + 5:
        return bbox_to_polygon(bbox), "fallback_bbox"

    crop = wall_mask[y1:y2, x1:x2]
    room_mask = (crop == 0).astype(np.uint8)

    n_labels, labels, stats, _ = cv2.connectedComponentsWithStats(room_mask, connectivity=4)
    if n_labels < 2:
        return bbox_to_polygon(bbox), "no_walls_in_bbox"

    crop_area = (x2 - x1) * (y2 - y1)
    best_idx = -1
    best_area = 0
    for i in range(1, n_labels):
        area = int(stats[i, cv2.CC_STAT_AREA])
        if area > best_area and area >= min_area_ratio * crop_area:
            best_area = area
            best_idx = i

    if best_idx < 0:
        return bbox_to_polygon(bbox), "no_room_above_min_ratio"

    component_mask = (labels == best_idx).astype(np.uint8) * 255
    contours, _ = cv2.findContours(component_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_TC89_L1)
    if not contours:
        return bbox_to_polygon(bbox), "fallback_bbox"

    largest = max(contours, key=cv2.contourArea)
    epsilon = simplify_eps_ratio * cv2.arcLength(largest, True)
    simplified = cv2.approxPolyDP(largest, epsilon, True)

    polygon = [[int(p[0][0]) + x1, int(p[0][1]) + y1] for p in simplified]
    if len(polygon) < 3:
        return bbox_to_polygon(bbox), "polygon_degenerate"
    return polygon, "snapped"


def _point_in_polygon(point: tuple[float, float], polygon: list[list[int]]) -> bool:
    x, y = point
    n = len(polygon)
    inside = False
    j = n - 1
    for i in range(n):
        xi, yi = polygon[i][0], polygon[i][1]
        xj, yj = polygon[j][0], polygon[j][1]
        if (yi > y) != (yj > y):
            denom = (yj - yi) if (yj - yi) != 0 else 1e-9
            x_intersect = xi + (y - yi) * (xj - xi) / denom
            if x < x_intersect:
                inside = not inside
        j = i
    return inside


def _bbox_center(bbox_quad: list[list[float]]) -> tuple[float, float]:
    if not bbox_quad:
        return (0.0, 0.0)
    return (
        sum(p[0] for p in bbox_quad) / len(bbox_quad),
        sum(p[1] for p in bbox_quad) / len(bbox_quad),
    )


def verify_label_with_ocr(
    polygon: list[list[int]],
    vlm_label: str,
    ocr_entries: list,
) -> dict:
    """polygon 안의 OCR text가 vlm_label에 매칭되는지."""
    matched_texts = []
    for entry in ocr_entries:
        text = entry.get("text", "") if isinstance(entry, dict) else getattr(entry, "text", "")
        bbox_quad = entry.get("bbox", []) if isinstance(entry, dict) else getattr(entry, "bbox", [])
        if not text or not bbox_quad or len(bbox_quad) < 4:
            continue
        cx, cy = _bbox_center(bbox_quad)
        if _point_in_polygon((cx, cy), polygon):
            conf = (entry.get("confidence", 0.0) if isinstance(entry, dict)
                    else getattr(entry, "confidence", 0.0))
            matched_texts.append({"text": text, "conf": float(conf)})

    if not matched_texts:
        return {"verified": False, "reason": "no_text_in_polygon",
                "matched_texts": []}

    canonical = normalize_label(vlm_label)
    aliases = LABEL_ALIASES.get(canonical, [vlm_label.lower()])

    for mt in matched_texts:
        text_lo = mt["text"].lower()
        for alias in aliases:
            al = alias.lower()
            if al in text_lo or (len(al) >= 2 and al[:2] in text_lo):
                return {
                    "verified": True,
                    "reason": "ocr_text_matches_label",
                    "matched_text": mt["text"],
                    "matched_alias": alias,
                    "label_canonical": canonical,
                    "all_texts": matched_texts,
                }

    # text는 있으나 라벨 매칭 실패 — text가 더 정확한 신호일 수 있음
    # 첫 text를 alternative로 normalize
    alt_normalized = None
    for mt in matched_texts:
        norm = normalize_label(mt["text"])
        if norm in LABEL_ALIASES:
            alt_normalized = norm
            break

    return {
        "verified": False,
        "reason": "ocr_text_does_not_match_label",
        "label_canonical": canonical,
        "alt_label_from_ocr": alt_normalized,
        "all_texts": matched_texts,
    }


def build_str_wall_mask(image_path: Path, str_polygons: list[dict]) -> np.ndarray:
    """STR polygons (wall/door/window) → binary wall mask."""
    from PIL import Image as PILImage
    img = PILImage.open(image_path)
    W, H = img.size
    mask = np.zeros((H, W), dtype=np.uint8)
    for poly in str_polygons:
        if poly.get("class_name") not in ("wall", "door", "window"):
            continue
        pts = poly.get("points") or []
        if len(pts) < 3:
            continue
        arr = np.array(pts, dtype=np.int32)
        cv2.fillPoly(mask, [arr], 1)
    return mask


def run_stage1d(
    stage1c_result: dict,
    str_polygons: list[dict],
    ocr_entries: list,
    image_path: Path,
) -> dict:
    """Constraint solver — 1c VLM zones + STR walls + OCR fusion."""
    wall_mask = build_str_wall_mask(image_path, str_polygons)
    log.info(f"[Stage 1d] wall_mask shape={wall_mask.shape} wall_pixels={int(wall_mask.sum())}")

    refined = []
    rejected = []
    for vlm_zone in stage1c_result.get("zones_aggregated", []):
        bbox = vlm_zone.get("bbox")
        if not bbox or len(bbox) != 4:
            rejected.append({"id": vlm_zone.get("id"), "reason": "missing_bbox"})
            continue
        agreement = float(vlm_zone.get("agreement_5pass", 0.0) or 0.0)
        label_consistency = float(vlm_zone.get("label_consistency", 0.0) or 0.0)
        if agreement < MIN_VLM_AGREEMENT:
            reason = f"agreement_low_{agreement:.2f}"
            rejected.append({"id": vlm_zone.get("id"), "reason": reason, "bbox": bbox})
            log.info(f"[Stage 1d] reject {vlm_zone.get('id')} {reason}")
            continue
        if label_consistency < MIN_LABEL_CONSISTENCY:
            reason = f"label_consistency_low_{label_consistency:.2f}"
            rejected.append({"id": vlm_zone.get("id"), "reason": reason, "bbox": bbox})
            log.info(f"[Stage 1d] reject {vlm_zone.get('id')} {reason}")
            continue
        bbox_reason = _bbox_gate_reason(bbox, wall_mask.shape)
        if bbox_reason is not None:
            rejected.append({"id": vlm_zone.get("id"), "reason": bbox_reason, "bbox": bbox})
            log.info(f"[Stage 1d] reject {vlm_zone.get('id')} {bbox_reason}")
            continue

        vlm_label = vlm_zone.get("label", "기타")
        canonical = normalize_label(vlm_label)

        polygon, snap_status = snap_bbox_to_walls(bbox, wall_mask)
        verification = verify_label_with_ocr(polygon, vlm_label, ocr_entries)

        # 라벨 결정: OCR 검증 통과면 canonical, 실패+OCR alt 있으면 alt 우선
        if verification["verified"]:
            final_label = canonical
            label_source = "vlm_ocr_agreed"
        elif verification.get("alt_label_from_ocr"):
            final_label = verification["alt_label_from_ocr"]
            label_source = "ocr_override"
        else:
            final_label = canonical
            label_source = "vlm_only"

        refined.append({
            "id": vlm_zone.get("id"),
            "label_final": final_label,
            "label_source": label_source,
            "label_vlm_raw": vlm_label,
            "label_vlm_canonical": canonical,
            "polygon": polygon,
            "vertex_count": len(polygon),
            "bbox_vlm": bbox,
            "snap_status": snap_status,
            "agreement_5pass": agreement,
            "label_consistency": label_consistency,
            "n_passes_detected": vlm_zone.get("n_passes_detected"),
            "detections_per_detected_pass": vlm_zone.get("detections_per_detected_pass"),
            "ocr_verification": verification,
            "alternatives": vlm_zone.get("alternatives", []),
        })
        log.info(
            f"[Stage 1d] {vlm_zone.get('id')} label={final_label} "
            f"(src={label_source}) snap={snap_status} ocr_verified={verification['verified']}"
        )

    return {
        "image_path": stage1c_result.get("image_path"),
        "image_size": stage1c_result.get("image_size"),
        "provider": stage1c_result.get("provider"),
        "zones": refined,
        "rejected_zones": rejected,
    }


def save_stage1d(result: dict, out_path: Path) -> Path:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    return out_path
