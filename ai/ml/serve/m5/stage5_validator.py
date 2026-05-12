"""M5 Stage 5 — validator gate.

PoC v1는 polygon 좌표 변경이 없으므로 (Stage 4가 keep_base) 주로 sanity 체크.
- 라벨 변경: validator 무관 (categorical 검증 X)
- polygon 좌표: 변경 없으므로 IoU vs base = 1.0 (자동 PASS)

향후 polygon 실 좌표 변경 시:
- shoelace area sanity
- self-intersection
- IoU vs base 임계 (e.g. 0.3 이상)
- critical class STR.wall/door/window IoU (verify_polygons.evaluate_sample 사용)
"""
from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from pathlib import Path

log = logging.getLogger(__name__)


@dataclass
class ValidationResult:
    passed: bool
    reason: str
    metrics: dict


def _polygon_area(points: list[list[float]]) -> float:
    n = len(points)
    if n < 3:
        return 0.0
    s = 0.0
    for i in range(n):
        x1, y1 = points[i]
        x2, y2 = points[(i + 1) % n]
        s += x1 * y2 - x2 * y1
    return abs(s) * 0.5


def _has_self_intersection(points: list[list[float]]) -> bool:
    """비인접 edge segment intersection. PoC v1는 단순 O(n²)."""
    n = len(points)
    if n < 4:
        return False
    for i in range(n):
        a1, a2 = points[i], points[(i + 1) % n]
        for j in range(i + 2, n):
            if i == 0 and j == n - 1:
                continue
            b1, b2 = points[j], points[(j + 1) % n]
            if _segments_intersect(a1, a2, b1, b2):
                return True
    return False


def _orientation(p, q, r) -> int:
    val = (q[1] - p[1]) * (r[0] - q[0]) - (q[0] - p[0]) * (r[1] - q[1])
    if val == 0:
        return 0
    return 1 if val > 0 else 2


def _segments_intersect(p1, p2, p3, p4) -> bool:
    o1 = _orientation(p1, p2, p3)
    o2 = _orientation(p1, p2, p4)
    o3 = _orientation(p3, p4, p1)
    o4 = _orientation(p3, p4, p2)
    return (o1 != o2 and o3 != o4)


def validate_zone(zone_candidate: dict, base_zone: dict) -> ValidationResult:
    """zone candidate 의 final polygon이 sane한지 검사."""
    final_pts = zone_candidate.get("polygon", {}).get("final") or []
    base_pts = base_zone.get("points") or []

    metrics = {
        "vertex_count_final": len(final_pts),
        "vertex_count_base": len(base_pts),
    }

    # 1. min vertex
    if len(final_pts) < 3:
        return ValidationResult(False, "vertex_count_below_3", metrics)

    # 2. area > 0
    area = _polygon_area(final_pts)
    metrics["area"] = area
    if area < 1.0:
        return ValidationResult(False, f"area_too_small_{area:.2f}", metrics)

    # 3. self-intersection
    if _has_self_intersection(final_pts):
        return ValidationResult(False, "self_intersection", metrics)

    return ValidationResult(True, "sanity_passed", metrics)


def run_stage5(candidate: dict, base: dict) -> dict:
    """각 zone에 대해 validator. PASS면 final 그대로, FAIL이면 base로 reset."""
    base_zones = {z["id"]: z for z in base.get("zones", [])}

    out = []
    for cand in candidate.get("zones", []):
        zone_id = cand["zone_id"]
        base_zone = base_zones.get(zone_id, {})
        v = validate_zone(cand, base_zone)

        if v.passed:
            final_zone = cand
            applied = True
        else:
            # validator FAIL → base 강제 복구 (라벨도 base로)
            final_zone = {
                "zone_id": zone_id,
                "label": {
                    "final": base_zone.get("label"),
                    "source": "base",
                    "reason": f"validator_fail_{v.reason}_kept_base",
                    "trace": cand.get("label", {}).get("trace"),
                },
                "polygon": {
                    "final": base_zone.get("points") or [],
                    "source": "base",
                    "reason": f"validator_fail_{v.reason}",
                    "trace": cand.get("polygon", {}).get("trace"),
                },
            }
            applied = False

        out.append({
            **final_zone,
            "validator": {
                "passed": v.passed,
                "reason": v.reason,
                "metrics": v.metrics,
                "applied_candidate": applied,
            },
        })

        log.info(
            f"[Stage 5] zone={zone_id} validator={'PASS' if v.passed else 'FAIL'} "
            f"({v.reason}) → label={final_zone['label']['final']}"
        )

    result = {
        "zones": out,
    }
    for key in (
        "image_path",
        "image_size",
        "provider",
        "geometry_px_scale",
        "geometry_reference_image_size",
        "footprint_found",
        "footprint_outline",
        "footprint_pixels",
        "rejected_zones",
        "rejected_components",
        "door_gap_candidates",
        "door_gap_candidate_count",
        "corridor_merges",
        "corridor_merge_count",
        "suppressed_furniture_components",
        "suppressed_furniture_component_count",
    ):
        if key in candidate:
            result[key] = candidate[key]
    return result


def save_final(result: dict, out_path: Path) -> Path:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    return out_path
