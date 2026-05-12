"""M5 Stage 1c — VLM whole-image segmentation (provider-agnostic).

도면 전체 + (있으면) answer few-shot → VLM이 직접 zone bbox + 라벨 추출.
5-pass + IoU 클러스터링으로 self-consistency 집계.
"""
from __future__ import annotations

import json
import logging
from collections import Counter
from pathlib import Path

from PIL import Image

from .prompts import build_whole_image_seg_prompt
from .stage2_vlm import _parse_vlm_json
from .vlm_provider import get_provider

log = logging.getLogger(__name__)

PASS_CONFIGS = [
    {"temperature": 0.3, "top_p": 0.9},
    {"temperature": 0.5, "top_p": 0.9},
    {"temperature": 0.5, "top_p": 0.95},
    {"temperature": 0.7, "top_p": 0.9},
    {"temperature": 0.7, "top_p": 0.95},
]


def _bbox_iou(a: list[float], b: list[float]) -> float:
    x1 = max(a[0], b[0])
    y1 = max(a[1], b[1])
    x2 = min(a[2], b[2])
    y2 = min(a[3], b[3])
    inter = max(0.0, x2 - x1) * max(0.0, y2 - y1)
    area_a = max(0.0, a[2] - a[0]) * max(0.0, a[3] - a[1])
    area_b = max(0.0, b[2] - b[0]) * max(0.0, b[3] - b[1])
    union = area_a + area_b - inter
    return inter / union if union > 0 else 0.0


def _avg_bbox(bboxes: list[list[float]]) -> list[float]:
    n = len(bboxes)
    return [sum(b[i] for b in bboxes) / n for i in range(4)]


def _valid_bbox(bbox) -> bool:
    return (isinstance(bbox, (list, tuple)) and len(bbox) == 4
            and all(isinstance(v, (int, float)) for v in bbox)
            and bbox[2] > bbox[0] and bbox[3] > bbox[1])


def _sanitize_bbox(
    bbox: list[float],
    image_size: tuple[int, int] | None,
    *,
    min_area_ratio: float = 0.001,
    max_area_ratio: float = 0.65,
    min_clip_ratio: float = 0.80,
) -> list[float] | None:
    """좌표계 밖/전체 도면 hallucination bbox를 제거하고 안전 범위로 clip."""
    if image_size is None:
        return [float(v) for v in bbox]

    W, H = image_size
    x1, y1, x2, y2 = [float(v) for v in bbox]
    raw_area = max(0.0, x2 - x1) * max(0.0, y2 - y1)
    if raw_area <= 0:
        return None

    cx1 = max(0.0, min(x1, float(W)))
    cy1 = max(0.0, min(y1, float(H)))
    cx2 = max(0.0, min(x2, float(W)))
    cy2 = max(0.0, min(y2, float(H)))
    clipped_area = max(0.0, cx2 - cx1) * max(0.0, cy2 - cy1)
    if clipped_area <= 0:
        return None
    if clipped_area / raw_area < min_clip_ratio:
        return None

    image_area = float(W * H)
    area_ratio = clipped_area / image_area
    if area_ratio < min_area_ratio or area_ratio > max_area_ratio:
        return None
    return [cx1, cy1, cx2, cy2]


def aggregate_zones_5pass(
    passes: list[dict | None],
    iou_match_threshold: float = 0.5,
    *,
    image_size: tuple[int, int] | None = None,
    min_agreement: float = 0.0,
    min_label_consistency: float = 0.0,
) -> list[dict]:
    """각 pass 가 만든 zone들을 IoU 매칭으로 클러스터링 → 같은 그룹 내 다수결."""
    valid_passes = [p for p in passes if isinstance(p, dict) and "zones" in p]
    n_total_passes = len(passes)
    if not valid_passes or n_total_passes == 0:
        return []

    # zone 펼치기
    flat: list[dict] = []
    for pi, p in enumerate(passes):
        if not isinstance(p, dict) or "zones" not in p:
            continue
        zones = p.get("zones") or []
        if not isinstance(zones, list):
            continue
        for z in zones:
            if not isinstance(z, dict):
                continue
            bbox = z.get("bbox")
            label = z.get("label")
            if not _valid_bbox(bbox) or not isinstance(label, str):
                continue
            safe_bbox = _sanitize_bbox(list(bbox), image_size)
            if safe_bbox is None:
                continue
            flat.append({"pass": pi, "label": label.strip(), "bbox": safe_bbox})

    if not flat:
        return []

    # Greedy IoU clustering (큰 bbox부터 — area desc)
    flat.sort(key=lambda x: -((x["bbox"][2] - x["bbox"][0]) * (x["bbox"][3] - x["bbox"][1])))
    clusters: list[list[dict]] = []
    for item in flat:
        matched = False
        for cluster in clusters:
            avg_b = _avg_bbox([c["bbox"] for c in cluster])
            if _bbox_iou(item["bbox"], avg_b) >= iou_match_threshold:
                cluster.append(item)
                matched = True
                break
        if not matched:
            clusters.append([item])

    # 각 cluster → 집계
    aggregated = []
    for ci, cluster in enumerate(clusters):
        pass_ids = sorted({int(c["pass"]) for c in cluster})
        labels = [c["label"] for c in cluster]
        per_pass_labels = []
        per_pass_bboxes = []
        for pass_id in pass_ids:
            items = [c for c in cluster if int(c["pass"]) == pass_id]
            per_pass_labels.append(Counter(c["label"] for c in items).most_common(1)[0][0])
            per_pass_bboxes.append(_avg_bbox([c["bbox"] for c in items]))

        label_count = Counter(labels)
        pass_label_count = Counter(per_pass_labels)
        top_label, top_count = label_count.most_common(1)[0]
        n_passes_detected = len(pass_ids)
        agreement = n_passes_detected / n_total_passes
        label_consistency = top_count / len(cluster)
        label_consistency_by_pass = (
            pass_label_count.get(top_label, 0) / n_passes_detected
            if n_passes_detected else 0.0
        )
        if agreement < min_agreement or label_consistency < min_label_consistency:
            continue

        aggregated.append({
            "id": f"vlm_seg_{ci}",
            "label": top_label,
            "bbox": _avg_bbox(per_pass_bboxes),
            "agreement_5pass": float(agreement),
            "label_consistency": float(label_consistency),
            "label_consistency_by_pass": float(label_consistency_by_pass),
            "n_detected": len(cluster),
            "n_passes_detected": n_passes_detected,
            "detections_per_detected_pass": float(len(cluster) / max(n_passes_detected, 1)),
            "alternatives": [
                {"label": label, "count": count}
                for label, count in label_count.most_common() if label != top_label
            ],
        })

    # n_detected desc + agreement desc
    aggregated.sort(key=lambda z: (-z["n_detected"], -z["agreement_5pass"]))
    return aggregated


def run_stage1c(
    image_path: Path,
    fewshot_image_path: Path | None = None,
    provider=None,
) -> dict:
    image = Image.open(image_path)
    image_size = image.size  # (w, h)

    if fewshot_image_path is not None and fewshot_image_path.exists():
        fewshot_image = Image.open(fewshot_image_path)
        images = [fewshot_image, image]
        log.info(f"[Stage 1c] few-shot 사용: {fewshot_image_path}")
    else:
        images = [image]
        log.info("[Stage 1c] zero-shot (few-shot 이미지 없음)")

    if provider is None:
        provider = get_provider()
    log.info(f"[Stage 1c] provider={provider.name}")

    prompt = build_whole_image_seg_prompt(
        image_size=image_size,
        has_fewshot=len(images) > 1,
    )

    raw_outputs = []
    parsed = []
    for ci, cfg in enumerate(PASS_CONFIGS):
        log.info(f"[Stage 1c] pass {ci+1}/{len(PASS_CONFIGS)} (T={cfg['temperature']})")
        resp = provider.chat(prompt, images, max_tokens=2048, **cfg)
        raw_outputs.append(resp.text)
        if resp.finish_reason == "ok":
            parsed.append(_parse_vlm_json(resp.text))
        else:
            parsed.append(None)

    aggregated = aggregate_zones_5pass(parsed, image_size=image_size)
    log.info(
        f"[Stage 1c] 집계: {len(aggregated)} zones "
        f"(raw 합계 {sum(len((p or {}).get('zones', []) or []) for p in parsed)})"
    )

    return {
        "image_path": str(image_path),
        "image_size": list(image_size),
        "fewshot_path": str(fewshot_image_path) if fewshot_image_path else None,
        "provider": provider.name,
        "zones_aggregated": aggregated,
        "raw_passes": raw_outputs,
        "n_pass_valid": sum(1 for p in parsed if p is not None),
        "n_pass_total": len(parsed),
    }


def save_stage1c(result: dict, out_path: Path, include_raw: bool = False) -> Path:
    out = result if include_raw else {k: v for k, v in result.items() if k != "raw_passes"}
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
    return out_path
