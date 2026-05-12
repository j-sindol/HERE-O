"""Gemini-assisted cleanup region detection for floorplan normalization.

Gemini is used only as a detector for non-structural clutter regions. Pixel
editing remains deterministic so the original coordinate system is preserved.
"""
from __future__ import annotations

import json
import logging
import os
import re
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from PIL import Image, ImageDraw

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class GeminiCleanupConfig:
    model: str = "gemini-2.5-flash"
    min_confidence: float = 0.35
    max_regions: int = 24
    cleanup_line_length_px: int = 60
    max_region_area_ratio: float = 0.30
    bbox_padding_px: int = 2
    component_cleanup_max_area_px: int = 2500
    component_cleanup_max_side_px: int = 190
    component_preserve_aspect_min: float = 6.0
    protect_boundary_margin_px: int = 40


DEFAULT_CONFIG = GeminiCleanupConfig()


PROMPT_TEMPLATE = """You are helping clean an architectural floorplan image for geometry polygonization.

Image size: {width} x {height} pixels.

Find only NON-STRUCTURAL clutter that should be erased before wall-based room extraction:
- desks, chairs, tables, seat rows, classroom furniture clusters
- parking stall stripes and repeated parking symbols
- large furniture-like repeated symbol groups

Do NOT include structural walls, room boundaries, exterior boundaries, doors, stairs, elevators,
toilets/plumbing fixtures, columns, or windows.

Return at most {max_regions} regions. Return JSON only, no markdown:
{{
  "regions": [
    {{
      "label": "furniture|parking|dimension|annotation|text|symbol",
      "box_2d": [ymin, xmin, ymax, xmax],
      "confidence": 0.0,
      "reason": "short reason"
    }}
  ]
}}

Use Gemini box_2d coordinates normalized to 0..1000, in [ymin, xmin, ymax, xmax] order.
Use tight boxes around clutter. If uncertain, return fewer regions.
"""


def _extract_json_object(text: str) -> dict[str, Any]:
    cleaned = (text or "").strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned, flags=re.IGNORECASE)
        cleaned = re.sub(r"\s*```$", "", cleaned)

    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        start = cleaned.find("{")
        end = cleaned.rfind("}")
        if start < 0 or end <= start:
            raise
        return json.loads(cleaned[start : end + 1])


def parse_cleanup_regions(
    text: str,
    image_size: tuple[int, int],
    cfg: GeminiCleanupConfig = DEFAULT_CONFIG,
) -> list[dict[str, Any]]:
    try:
        payload = _extract_json_object(text)
    except json.JSONDecodeError:
        payload = {"regions": _extract_region_objects_fallback(text)}
    width, height = image_size
    image_area = max(1, width * height)
    regions: list[dict[str, Any]] = []

    for raw in payload.get("regions", [])[: cfg.max_regions]:
        bbox = raw.get("bbox")
        box_2d = raw.get("box_2d")
        if isinstance(box_2d, list) and len(box_2d) == 4:
            try:
                y1n, x1n, y2n, x2n = [float(v) for v in box_2d]
                bbox = [
                    round(x1n / 1000.0 * (width - 1)),
                    round(y1n / 1000.0 * (height - 1)),
                    round(x2n / 1000.0 * (width - 1)),
                    round(y2n / 1000.0 * (height - 1)),
                ]
            except (TypeError, ValueError):
                bbox = None

        if not isinstance(bbox, list) or len(bbox) != 4:
            continue
        try:
            x1, y1, x2, y2 = [int(round(float(v))) for v in bbox]
            confidence = float(raw.get("confidence", 0.65))
        except (TypeError, ValueError):
            continue

        x1, x2 = sorted((max(0, x1), min(width - 1, x2)))
        y1, y2 = sorted((max(0, y1), min(height - 1, y2)))
        if x2 <= x1 or y2 <= y1:
            continue
        if confidence < cfg.min_confidence:
            continue
        area_ratio = ((x2 - x1 + 1) * (y2 - y1 + 1)) / image_area
        if area_ratio > cfg.max_region_area_ratio:
            continue

        region = {
            "label": str(raw.get("label", "clutter")),
            "bbox": [x1, y1, x2, y2],
            "confidence": round(confidence, 3),
            "reason": str(raw.get("reason", ""))[:160],
            "area_ratio": round(float(area_ratio), 4),
        }
        if isinstance(box_2d, list):
            region["box_2d"] = box_2d
        regions.append(region)

    return regions


def _extract_region_objects_fallback(text: str) -> list[dict[str, Any]]:
    """Recover complete bbox objects from a truncated or otherwise invalid JSON response."""
    regions: list[dict[str, Any]] = []
    pattern = re.compile(
        r"\{[^{}]*[\"'](?:bbox|box_2d)[\"']\s*:\s*\[[^\]]+\][^{}]*\}",
        re.DOTALL,
    )
    for match in pattern.finditer(text or ""):
        obj_text = match.group(0)
        obj_text = re.sub(r",\s*}", "}", obj_text)
        try:
            obj = json.loads(obj_text)
        except json.JSONDecodeError:
            continue
        if isinstance(obj, dict):
            regions.append(obj)
    return regions


def detect_cleanup_regions_with_gemini(
    image_path: Path,
    cfg: GeminiCleanupConfig = DEFAULT_CONFIG,
) -> dict[str, Any]:
    image = Image.open(image_path).convert("RGB")
    width, height = image.size
    prompt = PROMPT_TEMPLATE.format(width=width, height=height, max_regions=cfg.max_regions)

    from google import genai
    from google.genai import types as gtypes

    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY is not configured")

    client = genai.Client(api_key=api_key)
    response = client.models.generate_content(
        model=cfg.model,
        contents=[image, prompt],
        config=gtypes.GenerateContentConfig(
            temperature=0.0,
            topP=0.1,
            maxOutputTokens=2048,
            responseMimeType="application/json",
            thinkingConfig=gtypes.ThinkingConfig(thinkingBudget=0),
        ),
    )
    text = response.text or ""
    regions = parse_cleanup_regions(text, (width, height), cfg)
    usage = {}
    meta = getattr(response, "usage_metadata", None)
    if meta is not None:
        usage = {
            "input_tokens": getattr(meta, "prompt_token_count", 0),
            "output_tokens": getattr(meta, "candidates_token_count", 0),
        }

    return {
        "provider": f"gemini:{cfg.model}",
        "image": str(image_path),
        "image_size": [width, height],
        "config": asdict(cfg),
        "regions": regions,
        "raw_response": text,
        "usage": usage,
    }


def _preserve_long_strokes(mask: np.ndarray, line_length: int) -> np.ndarray:
    line_length = max(8, int(line_length))
    h_kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (line_length, 1))
    v_kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (1, line_length))
    horizontal = cv2.morphologyEx(mask, cv2.MORPH_OPEN, h_kernel)
    vertical = cv2.morphologyEx(mask, cv2.MORPH_OPEN, v_kernel)
    return np.maximum(horizontal, vertical).astype(np.uint8)


def apply_cleanup_regions(
    normalized_image_path: Path,
    regions: list[dict[str, Any]],
    out_path: Path,
    cfg: GeminiCleanupConfig = DEFAULT_CONFIG,
    debug_dir: Path | None = None,
    protected_bbox: list[int] | None = None,
) -> dict[str, Any]:
    image = Image.open(normalized_image_path).convert("RGB")
    arr = np.array(image)
    gray = cv2.cvtColor(arr, cv2.COLOR_RGB2GRAY)
    mask = (gray < 200).astype(np.uint8)
    h, w = mask.shape[:2]
    before_pixels = int(mask.sum())

    applied = []
    skipped = []
    for region in regions[: cfg.max_regions]:
        x1, y1, x2, y2 = [int(v) for v in region["bbox"]]
        pad = int(cfg.bbox_padding_px)
        x1 = max(0, x1 - pad)
        y1 = max(0, y1 - pad)
        x2 = min(w - 1, x2 + pad)
        y2 = min(h - 1, y2 + pad)

        if protected_bbox is not None:
            px1, py1, px2, py2 = protected_bbox
            margin = int(cfg.protect_boundary_margin_px)
            near_boundary = (
                x1 <= px1 + margin
                or y1 <= py1 + margin
                or x2 >= px2 - margin
                or y2 >= py2 - margin
            )
            if near_boundary:
                skipped.append({**region, "skip_reason": "near_protected_boundary"})
                continue

        roi = mask[y1 : y2 + 1, x1 : x2 + 1]
        before_roi = int(roi.sum())
        if before_roi == 0:
            continue

        local_len = min(
            max(12, cfg.cleanup_line_length_px),
            max(12, max(x2 - x1 + 1, y2 - y1 + 1) // 2),
        )
        preserved = _preserve_long_strokes(roi, local_len)
        removed = int(before_roi - preserved.sum())

        if removed <= 0:
            continue
        mask[y1 : y2 + 1, x1 : x2 + 1] = preserved

        applied.append({
            **region,
            "applied_bbox": [x1, y1, x2, y2],
            "removed_pixels": removed,
            "preserved_pixels": int(preserved.sum()),
        })

    cleaned = np.full_like(arr, 255)
    cleaned[mask > 0] = [0, 0, 0]
    out_path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(cleaned).save(out_path)

    metadata = {
        "stage": "stage0_gemini_cleanup",
        "normalized_input": str(normalized_image_path),
        "cleaned_image": str(out_path),
        "regions_requested": len(regions),
        "regions_applied": len(applied),
        "dark_pixels_before": before_pixels,
        "dark_pixels_after": int(mask.sum()),
        "removed_pixels": int(before_pixels - mask.sum()),
        "applied_regions": applied,
        "skipped_regions": skipped,
    }
    if debug_dir is not None:
        save_cleanup_debug(debug_dir, normalized_image_path, cleaned, applied, metadata)
    return metadata


def save_cleanup_debug(
    debug_dir: Path,
    normalized_image_path: Path,
    cleaned: np.ndarray,
    applied_regions: list[dict[str, Any]],
    metadata: dict[str, Any],
) -> None:
    debug_dir.mkdir(parents=True, exist_ok=True)
    Image.fromarray(cleaned).save(debug_dir / "02_gemini_cleaned.png")

    overlay = Image.open(normalized_image_path).convert("RGB")
    draw = ImageDraw.Draw(overlay)
    for region in applied_regions:
        bbox = region.get("applied_bbox") or region.get("bbox")
        if bbox:
            draw.rectangle(bbox, outline=(255, 0, 0), width=3)
            draw.text((bbox[0], max(0, bbox[1] - 14)), str(region.get("label", "clutter")), fill=(255, 0, 0))
    overlay.save(debug_dir / "01_gemini_regions.png")

    (debug_dir / "cleanup_metadata.json").write_text(
        json.dumps(metadata, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
