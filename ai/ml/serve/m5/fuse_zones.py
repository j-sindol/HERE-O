"""Floor plan zone fusion — production module (v5).

Fuses rule-based polygon zones (stage1c) with OpenCV CV zones to produce
a cleaner, more complete set of floor plan space candidates.

v5 fixes:
  - Fix 1: _is_in_gap_corridor() — prevents small supplements from filling
    corridor gaps between opencv_primary hosts.
  - Fix 2: elevator residual fallback — if non-small rule zone residual is
    < 12% of original, retry with primary-only subtract to recover larger pieces.

Entry point: fuse_zones(rule_zones, exp_zones, image_size) -> list[FusedZone]
"""
from __future__ import annotations

import cv2
import numpy as np
from dataclasses import dataclass

from ml.serve.m5.opencv_zone_extractor import ZoneCandidate


@dataclass
class RuleZone:
    zone_id: str
    area: int
    bbox: list[int]
    centroid: list[float]
    polygon: list[list[int]]
    source: str
    small_enclosed_space: bool
    label: str = "room_candidate"


@dataclass
class FusedZone:
    zone_id: str
    area: int
    bbox: list[int]
    centroid: list[float]
    polygon: list[list[int]]
    label: str
    source: str
    members: list[str]


def _zone_mask(image_size: tuple[int, int], polygon: list[list[int]]) -> np.ndarray:
    h, w = image_size
    mask = np.zeros((h, w), dtype=np.uint8)
    pts = np.array(polygon, dtype=np.int32)
    if len(pts) >= 3:
        cv2.fillPoly(mask, [pts], 1)
    return mask


def _mask_to_zone(mask: np.ndarray, zone_id: str, label: str, source: str, members: list[str]) -> FusedZone | None:
    ys, xs = np.where(mask > 0)
    if len(xs) == 0:
        return None
    contour_mask = (mask > 0).astype(np.uint8) * 255
    contours, _ = cv2.findContours(contour_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not contours:
        return None
    contour = max(contours, key=cv2.contourArea)
    epsilon = 0.0035 * cv2.arcLength(contour, True)
    poly = cv2.approxPolyDP(contour, epsilon, True)
    points = [[int(p[0][0]), int(p[0][1])] for p in poly]
    if len(points) < 3:
        return None
    return FusedZone(
        zone_id=zone_id,
        area=int(mask.sum()),
        bbox=[int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())],
        centroid=[round(float(xs.mean()), 2), round(float(ys.mean()), 2)],
        polygon=points,
        label=label,
        source=source,
        members=members,
    )


def _to_rule_zone(raw: dict) -> RuleZone:
    return RuleZone(
        zone_id=str(raw["id"]),
        area=int(raw["area"]),
        bbox=[int(v) for v in raw["bbox"]],
        centroid=[float(raw["centroid"][0]), float(raw["centroid"][1])],
        polygon=[[int(p[0]), int(p[1])] for p in raw["polygon"]],
        source=str(raw.get("source") or "rule_based"),
        small_enclosed_space=bool(raw.get("small_enclosed_space")),
    )


def _build_overlap_groups(
    rule_zones: list[RuleZone],
    exp_zones: list[ZoneCandidate],
    image_size: tuple[int, int],
) -> tuple[list[dict], dict[str, np.ndarray], dict[str, np.ndarray]]:
    rule_masks = {zone.zone_id: _zone_mask(image_size, zone.polygon) for zone in rule_zones}
    exp_masks = {zone.zone_id: _zone_mask(image_size, zone.polygon) for zone in exp_zones}
    groups: list[dict] = []
    for exp in exp_zones:
        exp_mask = exp_masks[exp.zone_id]
        members: list[str] = []
        for rule in rule_zones:
            overlap = int(np.logical_and(exp_mask > 0, rule_masks[rule.zone_id] > 0).sum())
            if overlap <= 0:
                continue
            overlap_vs_rule = overlap / max(1, rule.area)
            overlap_vs_exp = overlap / max(1, exp.area)
            if overlap_vs_rule >= 0.18 or overlap_vs_exp >= 0.10:
                members.append(rule.zone_id)
        if members:
            groups.append(
                {
                    "exp_zone_id": exp.zone_id,
                    "exp_label": exp.label,
                    "exp_area": exp.area,
                    "member_ids": members,
                }
            )
    return groups, rule_masks, exp_masks


def _select_merge_groups(rule_zones: list[RuleZone], exp_groups: list[dict]) -> list[dict]:
    zone_map = {zone.zone_id: zone for zone in rule_zones}
    selected: list[dict] = []
    used: set[str] = set()

    corridor_groups = [g for g in exp_groups if g["exp_label"] == "corridor"]
    room_groups = [g for g in exp_groups if g["exp_label"] != "corridor"]

    for group in corridor_groups + room_groups:
        members = [zone_map[mid] for mid in group["member_ids"] if mid in zone_map]
        if group["exp_label"] == "corridor":
            eligible = [zone.zone_id for zone in members if not zone.small_enclosed_space]
            if len(eligible) >= 2 and not any(mid in used for mid in eligible):
                selected.append(
                    {
                        "label": "corridor",
                        "source": "fusion_corridor_from_experiment",
                        "member_ids": eligible,
                    }
                )
                used.update(eligible)
            continue

        eligible_members = [zone for zone in members if not zone.small_enclosed_space and zone.zone_id not in used]
        if len(eligible_members) < 2:
            continue
        total_area = sum(zone.area for zone in eligible_members)
        largest_area = max(zone.area for zone in eligible_members)
        if largest_area / max(1, total_area) > 0.88:
            continue
        if len(eligible_members) > 4:
            continue
        selected.append(
            {
                "label": "room_candidate",
                "source": "fusion_room_merge_from_experiment",
                "member_ids": [zone.zone_id for zone in eligible_members],
            }
        )
        used.update(zone.zone_id for zone in eligible_members)

    return selected


def _bbox_contains(outer: list[int], inner: list[int], margin: int = 0) -> bool:
    return (
        outer[0] - margin <= inner[0]
        and outer[1] - margin <= inner[1]
        and outer[2] + margin >= inner[2]
        and outer[3] + margin >= inner[3]
    )


def _intersection_area(a: list[int], b: list[int]) -> int:
    x1 = max(a[0], b[0])
    y1 = max(a[1], b[1])
    x2 = min(a[2], b[2])
    y2 = min(a[3], b[3])
    if x2 < x1 or y2 < y1:
        return 0
    return int((x2 - x1 + 1) * (y2 - y1 + 1))


def _bbox_area(bbox: list[int]) -> int:
    return int(max(0, bbox[2] - bbox[0] + 1) * max(0, bbox[3] - bbox[1] + 1))


def _bbox_size(bbox: list[int]) -> tuple[int, int]:
    return bbox[2] - bbox[0] + 1, bbox[3] - bbox[1] + 1


def _extract_mask_components(mask: np.ndarray, min_area: int) -> list[np.ndarray]:
    num_labels, labels, stats, _ = cv2.connectedComponentsWithStats(mask.astype(np.uint8), connectivity=8)
    parts: list[np.ndarray] = []
    for idx in range(1, num_labels):
        area = int(stats[idx, cv2.CC_STAT_AREA])
        if area < min_area:
            continue
        part = np.zeros_like(mask, dtype=np.uint8)
        part[labels == idx] = 1
        parts.append(part)
    return parts


def _mask_bbox(mask: np.ndarray) -> list[int] | None:
    ys, xs = np.where(mask > 0)
    if len(xs) == 0:
        return None
    return [int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())]


def _mask_centroid(mask: np.ndarray) -> list[float] | None:
    ys, xs = np.where(mask > 0)
    if len(xs) == 0:
        return None
    return [float(xs.mean()), float(ys.mean())]


def _is_reasonable_small_zone(mask: np.ndarray, image_size: tuple[int, int]) -> bool:
    bbox = _mask_bbox(mask)
    centroid = _mask_centroid(mask)
    if bbox is None or centroid is None:
        return False
    h, w = image_size
    bw, bh = _bbox_size(bbox)
    area = int(mask.sum())
    image_area = h * w
    aspect = max(bw / max(1, bh), bh / max(1, bw))
    if area < max(60, int(image_area * 0.0008)):
        return False
    if bw < 10 or bh < 10:
        return False
    if aspect > 8.0:
        return False
    fill_ratio = area / max(1, bw * bh)
    if fill_ratio < 0.22:
        return False
    return True


def _overlap_metrics(mask_a: np.ndarray, mask_b: np.ndarray) -> tuple[int, float, float]:
    inter = int(np.logical_and(mask_a > 0, mask_b > 0).sum())
    if inter <= 0:
        return 0, 0.0, 0.0
    area_a = max(1, int(mask_a.sum()))
    area_b = max(1, int(mask_b.sum()))
    return inter, inter / area_a, inter / area_b


def _subtract_opencv_overlap(
    rule_mask: np.ndarray,
    fused_entries: list[dict],
    *,
    min_area: int,
    gap_px: int,
) -> list[np.ndarray]:
    residual = rule_mask.copy().astype(np.uint8)
    if gap_px > 0:
        kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (gap_px * 2 + 1, gap_px * 2 + 1))
    else:
        kernel = None
    for entry in fused_entries:
        if entry["source"] != "opencv_primary":
            continue
        host_mask = entry["mask"].astype(np.uint8)
        if kernel is not None:
            host_mask = cv2.dilate(host_mask, kernel, iterations=1)
        residual = np.where(host_mask > 0, 0, residual).astype(np.uint8)
    return _extract_mask_components(residual, min_area=min_area)


def _subtract_entry_overlap(
    base_mask: np.ndarray,
    entries: list[dict],
    *,
    min_area: int,
    gap_px: int,
    allowed_sources: set[str] | None = None,
) -> list[np.ndarray]:
    residual = base_mask.copy().astype(np.uint8)
    if gap_px > 0:
        kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (gap_px * 2 + 1, gap_px * 2 + 1))
    else:
        kernel = None
    for entry in entries:
        if allowed_sources is not None and entry["source"] not in allowed_sources:
            continue
        host_mask = entry["mask"].astype(np.uint8)
        if kernel is not None:
            host_mask = cv2.dilate(host_mask, kernel, iterations=1)
        residual = np.where(host_mask > 0, 0, residual).astype(np.uint8)
    return _extract_mask_components(residual, min_area=min_area)


def _mask_overlap_ratio(mask_a: np.ndarray, mask_b: np.ndarray) -> float:
    inter = int(np.logical_and(mask_a > 0, mask_b > 0).sum())
    if inter <= 0:
        return 0.0
    smaller = min(max(1, int(mask_a.sum())), max(1, int(mask_b.sum())))
    return inter / smaller


def _mask_touch(mask_a: np.ndarray, mask_b: np.ndarray, *, gap_px: int) -> int:
    if gap_px <= 0:
        return int(np.logical_and(mask_a > 0, mask_b > 0).sum())
    kernel = cv2.getStructuringElement(
        cv2.MORPH_RECT,
        (gap_px * 2 + 1, gap_px * 2 + 1),
    )
    expanded = cv2.dilate(mask_a.astype(np.uint8), kernel, iterations=1)
    return int(np.logical_and(expanded > 0, mask_b > 0).sum())


def _is_original_space_member(member: str) -> bool:
    return member.startswith("space_")


def _is_composite_opencv_residual(entry: dict) -> bool:
    if entry["source"] != "opencv_primary":
        return False
    members = [str(m) for m in entry.get("members", [])]
    if not members:
        return False
    return not all(_is_original_space_member(member) for member in members)


def _merge_entry_masks(target: dict, source: dict) -> None:
    target["mask"] = np.logical_or(target["mask"] > 0, source["mask"] > 0).astype(np.uint8)
    target["members"] = list(
        dict.fromkeys([*target.get("members", []), *source.get("members", [])])
    )


def _best_touching_neighbor(
    entry: dict,
    entries: list[dict],
    *,
    gap_px: int,
    preferred_sources: set[str] | None = None,
) -> dict | None:
    best = None
    best_score: tuple[int, int, int] | None = None
    for other in entries:
        if other is entry:
            continue
        if preferred_sources is not None and other["source"] not in preferred_sources:
            continue
        touch = _mask_touch(entry["mask"], other["mask"], gap_px=gap_px)
        if touch <= 0:
            continue
        score = (
            touch,
            int(other["mask"].sum()),
            1 if other["label"] == "corridor" else 0,
        )
        if best_score is None or score > best_score:
            best = other
            best_score = score
    return best


def _cleanup_fused_entries(
    fused_entries: list[dict],
    image_size: tuple[int, int],
) -> list[dict]:
    if not fused_entries:
        return fused_entries

    h, w = image_size
    image_area = h * w
    tiny_opencv_area = max(64, int(image_area * 0.00005))
    composite_residual_area = max(10000, int(image_area * 0.006))
    touch_gap = max(3, int(min(w, h) * 0.004))

    active = list(fused_entries)
    removed: set[int] = set()

    for entry in active:
        if entry["source"] != "opencv_primary":
            continue
        area = int(entry["mask"].sum())
        if area > tiny_opencv_area:
            continue
        neighbor = _best_touching_neighbor(entry, active, gap_px=touch_gap)
        if neighbor is not None:
            _merge_entry_masks(neighbor, entry)
        removed.add(id(entry))

    non_opencv_noise_sources = {
        "rule_smaller_preferred",
        "rule_small_polygon_supplement",
        "rule_supplement_missing",
        "pre_split_rule_room",
        "common_area_preferred",
        "rule_polygon_supplement",
    }
    for entry in active:
        if id(entry) in removed or not _is_composite_opencv_residual(entry):
            continue
        area = int(entry["mask"].sum())
        if area > composite_residual_area:
            continue

        touching_noise_neighbors = [
            other
            for other in active
            if other is not entry
            and id(other) not in removed
            and other["source"] in non_opencv_noise_sources
            and _mask_touch(entry["mask"], other["mask"], gap_px=touch_gap) > 0
        ]
        if len(touching_noise_neighbors) < 2:
            continue

        neighbor = _best_touching_neighbor(
            entry,
            touching_noise_neighbors,
            gap_px=touch_gap,
        )
        if neighbor is not None:
            _merge_entry_masks(neighbor, entry)
            removed.add(id(entry))

    return [
        entry
        for entry in active
        if id(entry) not in removed and int(entry["mask"].sum()) > 0
    ]


def _preserve_pre_split_rule_rooms(fused_entries: list[dict]) -> None:
    protected = [
        entry
        for entry in fused_entries
        if entry["source"] == "pre_split_rule_room" and int(entry["mask"].sum()) > 0
    ]
    if not protected:
        return

    for entry in protected:
        protected_mask = entry["mask"]
        for other in fused_entries:
            if other is entry:
                continue
            if other["source"] not in {
                "opencv_primary",
                "rule_smaller_preferred",
                "common_area_preferred",
            }:
                continue
            overlap = int(np.logical_and(other["mask"] > 0, protected_mask > 0).sum())
            if overlap <= 0:
                continue
            other["mask"] = np.where(protected_mask > 0, 0, other["mask"]).astype(np.uint8)


def _is_reasonable_polygon_only_rule_zone(rule: RuleZone, image_size: tuple[int, int]) -> bool:
    h, w = image_size
    image_area = h * w
    bw, bh = _bbox_size(rule.bbox)
    if rule.small_enclosed_space:
        return False
    if rule.area < max(9000, int(image_area * 0.006)):
        return False
    if bw < max(24, int(w * 0.03)) or bh < max(24, int(h * 0.03)):
        return False
    return True


def _find_best_rule_match(
    exp_mask: np.ndarray,
    rule_zones: list[RuleZone],
    rule_masks: dict[str, np.ndarray],
) -> tuple[RuleZone | None, np.ndarray | None, float]:
    best_rule = None
    best_mask = None
    best_score = 0.0
    for rule in rule_zones:
        rule_mask = rule_masks[rule.zone_id]
        score = _mask_overlap_ratio(exp_mask, rule_mask)
        if score > best_score:
            best_score = score
            best_rule = rule
            best_mask = rule_mask
    return best_rule, best_mask, best_score


def _find_rule_matches(
    exp_mask: np.ndarray,
    rule_zones: list[RuleZone],
    rule_masks: dict[str, np.ndarray],
    *,
    min_overlap: float = 0.18,
) -> list[tuple[RuleZone, np.ndarray, float]]:
    matches: list[tuple[RuleZone, np.ndarray, float]] = []
    for rule in rule_zones:
        rule_mask = rule_masks[rule.zone_id]
        score = _mask_overlap_ratio(exp_mask, rule_mask)
        if score >= min_overlap:
            matches.append((rule, rule_mask, score))
    matches.sort(key=lambda item: (item[2], int(item[1].sum())), reverse=True)
    return matches


def _is_in_gap_corridor(
    candidate_mask: np.ndarray,
    fused_entries: list[dict],
    image_size: tuple[int, int],
    *,
    gap_probe_px: int = 6,
) -> bool:
    """Return True if candidate fills a corridor gap between opencv_primary hosts.

    Detects when a small supplement zone is sandwiched between opencv_primary
    zones on opposing sides (left+right or top+bottom), indicating it fills
    a walkway/corridor that should remain open.
    """
    centroid = _mask_centroid(candidate_mask)
    if centroid is None:
        return False
    cx, cy = centroid

    kernel = cv2.getStructuringElement(
        cv2.MORPH_RECT, (gap_probe_px * 2 + 1, gap_probe_px * 2 + 1)
    )
    expanded = cv2.dilate(candidate_mask.astype(np.uint8), kernel, iterations=1)

    adjacent: list[tuple[float, float]] = []
    for entry in fused_entries:
        if entry["source"] != "opencv_primary":
            continue
        if int(np.logical_and(expanded > 0, entry["mask"] > 0).sum()) <= 0:
            continue
        hc = _mask_centroid(entry["mask"])
        if hc is not None:
            adjacent.append((hc[0], hc[1]))

    if len(adjacent) < 2:
        return False

    left  = sum(1 for hcx, _   in adjacent if hcx < cx)
    right = sum(1 for hcx, _   in adjacent if hcx > cx)
    above = sum(1 for _,   hcy in adjacent if hcy < cy)
    below = sum(1 for _,   hcy in adjacent if hcy > cy)

    return (left >= 1 and right >= 1) or (above >= 1 and below >= 1)


def fuse_zones(rule_zones: list[RuleZone], exp_zones: list[ZoneCandidate], image_size: tuple[int, int]) -> list[FusedZone]:
    _exp_groups, rule_masks, exp_masks = _build_overlap_groups(rule_zones, exp_zones, image_size)
    fused_entries: list[dict] = []
    consumed_rule_ids: set[str] = set()
    h, w = image_size
    image_area = h * w

    # 1) Common-area handling:
    # For one OpenCV zone vs many rule zones, prefer smaller common candidates first,
    # subtract them from the host, then keep the remaining OpenCV region as the host.
    for zone in exp_zones:
        base_mask = exp_masks[zone.zone_id].copy()
        matched_rules = _find_rule_matches(base_mask, rule_zones, rule_masks)
        host_mask = base_mask.copy()
        host_members = [zone.zone_id]
        host_source = "opencv_primary"

        if matched_rules:
            local_taken: list[dict] = []
            for rule, rule_mask, score in sorted(matched_rules, key=lambda item: (int(item[1].sum()), -item[2])):
                inter, overlap_vs_host, overlap_vs_rule = _overlap_metrics(host_mask, rule_mask)
                if inter <= 0:
                    continue
                host_area = max(1, int(host_mask.sum()))
                rule_area = max(1, int(rule_mask.sum()))
                common_mask = np.logical_and(host_mask > 0, rule_mask > 0).astype(np.uint8)
                smaller_mask = rule_mask.copy() if rule_area <= host_area else host_mask.copy()
                smaller_source = "rule_smaller_preferred" if rule_area <= host_area else "opencv_primary"

                choose_small = (
                    rule.small_enclosed_space
                    or overlap_vs_rule >= 0.72
                    or overlap_vs_host >= 0.72
                    or rule_area <= host_area * 0.60
                )
                if not choose_small:
                    continue

                candidate_mask = smaller_mask if _is_reasonable_small_zone(smaller_mask, image_size) else common_mask
                if not _is_reasonable_small_zone(candidate_mask, image_size):
                    continue

                candidate_parts = _subtract_entry_overlap(
                    candidate_mask,
                    local_taken,
                    min_area=max(45, int(image_area * 0.0007)),
                    gap_px=max(1, int(min(w, h) * 0.001)),
                    allowed_sources=None,
                )
                if not candidate_parts:
                    candidate_parts = [candidate_mask]

                kept_any = False
                for part in candidate_parts:
                    if not _is_reasonable_small_zone(part, image_size):
                        continue
                    source_name = "pre_split_rule_room" if rule.small_enclosed_space else (
                        "common_area_preferred" if candidate_mask is common_mask else smaller_source
                    )

                    # v5 Fix 1: block supplements that fill corridor gaps between opencv hosts
                    gap_probe = max(4, int(min(w, h) * 0.004))
                    if source_name in {"rule_smaller_preferred", "common_area_preferred"}:
                        if _is_in_gap_corridor(part, fused_entries, image_size, gap_probe_px=gap_probe):
                            continue

                    fused_entries.append(
                        {
                            "mask": part,
                            "label": zone.label if zone.label == "corridor" else "small_room_candidate",
                            "source": source_name,
                            "members": [zone.zone_id, rule.zone_id] if source_name == "common_area_preferred" else [rule.zone_id],
                        }
                    )
                    local_taken.append(
                        {
                            "mask": part,
                            "source": source_name,
                        }
                    )
                    host_mask = np.where(part > 0, 0, host_mask).astype(np.uint8)
                    kept_any = True
                if kept_any:
                    consumed_rule_ids.add(rule.zone_id)

        if int(host_mask.sum()) >= max(70, int(image_area * 0.001)):
            fused_entries.append(
                {
                    "mask": host_mask,
                    "label": zone.label,
                    "source": host_source,
                    "members": host_members,
                }
            )

    # 2) Polygon/rule residual handling:
    # Any rule zone not sufficiently represented after common-area selection is
    # re-queued from its residual pieces.
    for rule in rule_zones:
        overlaps: list[tuple[ZoneCandidate, int]] = []
        rule_mask = rule_masks[rule.zone_id]
        for exp in exp_zones:
            overlap = int(np.logical_and(rule_mask > 0, exp_masks[exp.zone_id] > 0).sum())
            if overlap > 0:
                overlaps.append((exp, overlap))

        rw, rh = _bbox_size(rule.bbox)
        rule_is_small_room = (
            rule.small_enclosed_space
            or (
                rule.area <= image_area * 0.028
                and rw <= w * 0.22
                and rh <= h * 0.22
            )
        )

        if not overlaps:
            if _is_reasonable_polygon_only_rule_zone(rule, image_size):
                residual_parts = _subtract_entry_overlap(
                    rule_mask,
                    fused_entries,
                    min_area=max(120, int(image_area * 0.0012)),
                    gap_px=max(1, int(min(w, h) * 0.0015)),
                    allowed_sources={"opencv_primary"},
                )
                if residual_parts:
                    for part in residual_parts:
                        fused_entries.append(
                            {
                                "mask": part,
                                "label": "small_room_candidate",
                                "source": "rule_polygon_only_room",
                                "members": [rule.zone_id],
                            }
                        )
                else:
                    fused_entries.append(
                        {
                            "mask": rule_mask.copy(),
                            "label": "small_room_candidate",
                            "source": "rule_polygon_only_room",
                            "members": [rule.zone_id],
                        }
                    )
            elif rule_is_small_room:
                residual_parts = _subtract_entry_overlap(
                    rule_mask,
                    fused_entries,
                    min_area=max(40, int(image_area * 0.001)),
                    gap_px=max(2, int(min(w, h) * 0.002)),
                    allowed_sources=None,
                )
                if residual_parts:
                    for part in residual_parts:
                        fused_entries.append(
                            {
                                "mask": part,
                                "label": "small_room_candidate",
                                "source": "rule_supplement_missing",
                                "members": [rule.zone_id],
                            }
                        )
                else:
                    fused_entries.append(
                        {
                            "mask": rule_mask.copy(),
                            "label": "small_room_candidate",
                            "source": "rule_supplement_missing",
                            "members": [rule.zone_id],
                        }
                    )
            continue

        covered_after_fusion = int(
            np.logical_and(
                rule_mask > 0,
                np.logical_or.reduce([entry["mask"] > 0 for entry in fused_entries]) if fused_entries else np.zeros_like(rule_mask, dtype=bool),
            ).sum()
        )
        covered_ratio = covered_after_fusion / max(1, int(rule_mask.sum()))
        if covered_ratio >= 0.94:
            continue

        dominant_zone, dominant_overlap = max(overlaps, key=lambda item: item[1])
        dominant_ratio = dominant_overlap / max(1, rule.area)

        if rule_is_small_room:
            if rule.zone_id not in consumed_rule_ids or dominant_ratio < 0.985 or not _bbox_contains(dominant_zone.bbox, rule.bbox, margin=18):
                residual_parts = _subtract_entry_overlap(
                    rule_mask,
                    fused_entries,
                    min_area=max(40, int(image_area * 0.001)),
                    gap_px=max(2, int(min(w, h) * 0.002)),
                    allowed_sources=None,
                )
                source_name = (
                    "rule_small_room_supplement"
                    if rule.small_enclosed_space
                    else "rule_small_polygon_supplement"
                )
                if residual_parts:
                    for part in residual_parts:
                        fused_entries.append(
                            {
                                "mask": part,
                                "label": "small_room_candidate",
                                "source": source_name,
                                "members": [rule.zone_id],
                            }
                        )
                else:
                    fused_entries.append(
                        {
                            "mask": rule_mask.copy(),
                            "label": "small_room_candidate",
                            "source": source_name,
                            "members": [rule.zone_id],
                        }
                    )
            continue

        if not rule_is_small_room:
            residual_parts = _subtract_entry_overlap(
                rule_mask,
                fused_entries,
                min_area=max(55, int(image_area * 0.0009)),
                gap_px=max(1, int(min(w, h) * 0.0015)),
                allowed_sources=None,
            )

            # v5 Fix 2: if residual is tiny (< 12% of rule zone), retry with primary-only subtract
            total_residual_area = sum(
                int(p.sum())
                for p in residual_parts
                if _is_reasonable_small_zone(p, image_size)
            )
            rule_area = max(1, int(rule_mask.sum()))
            if total_residual_area < rule_area * 0.12:
                fallback_parts = _subtract_entry_overlap(
                    rule_mask,
                    fused_entries,
                    min_area=max(55, int(image_area * 0.0009)),
                    gap_px=max(1, int(min(w, h) * 0.0015)),
                    allowed_sources={"opencv_primary"},
                )
                fallback_total = sum(
                    int(p.sum())
                    for p in fallback_parts
                    if _is_reasonable_small_zone(p, image_size)
                )
                if fallback_total > total_residual_area * 1.5:
                    residual_parts = fallback_parts

            for part in residual_parts:
                if not _is_reasonable_small_zone(part, image_size):
                    continue
                fused_entries.append(
                    {
                        "mask": part,
                        "label": "polygon_supplement_candidate",
                        "source": "rule_polygon_supplement",
                        "members": [rule.zone_id],
                    }
                )

    # Carve polygon-derived small rooms out of large OpenCV hosts so they remain visible.
    for entry in list(fused_entries):
        if entry["source"] not in {
            "rule_small_room_supplement",
            "rule_small_polygon_supplement",
            "rule_supplement_missing",
            "rule_polygon_supplement",
            "pre_split_rule_room",
        }:
            continue
        small_mask = entry["mask"]
        for host in fused_entries:
            if host is entry:
                continue
            if host["source"] not in {"opencv_primary", "rule_smaller_preferred", "common_area_preferred", "rule_supplement_missing"}:
                continue
            overlap = int(np.logical_and(host["mask"] > 0, small_mask > 0).sum())
            if overlap <= 0:
                continue
            overlap_ratio = overlap / max(1, int(small_mask.sum()))
            if overlap_ratio >= 0.25:
                host["mask"] = np.where(small_mask > 0, 0, host["mask"]).astype(np.uint8)

    _preserve_pre_split_rule_rooms(fused_entries)
    fused_entries = _cleanup_fused_entries(fused_entries, image_size)
    _preserve_pre_split_rule_rooms(fused_entries)

    fused: list[FusedZone] = []
    for idx, entry in enumerate(fused_entries):
        fused_zone = _mask_to_zone(
            entry["mask"],
            zone_id=f"zone_{idx:02d}",
            label=entry["label"],
            source=entry["source"],
            members=entry["members"],
        )
        if fused_zone is not None:
            fused.append(fused_zone)

    fused.sort(key=lambda z: (z.bbox[1], z.bbox[0], -z.area))
    for idx, zone in enumerate(fused):
        zone.zone_id = f"zone_{idx:02d}"
    return fused
