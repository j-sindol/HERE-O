"""M5 Stage 3 — Gemini 2.5 Pro verifier (1-pass).

google-genai SDK. zone당 1회 호출. response_schema로 JSON 강제.
실패 시 verdict='unknown'으로 fallback (Stage 4가 base 유지로 처리).
"""
from __future__ import annotations

import json
import logging
import os
from pathlib import Path
from typing import Any

from PIL import Image

from .prompts import build_gemini_prompt

log = logging.getLogger(__name__)

# gemini-2.5-pro는 Free tier 한도 0 (paid only). gemini-2.5-flash가 적정.
# 환경변수 GEMINI_MODEL로 override 가능 (예: paid 활성화 시 gemini-2.5-pro).
GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-2.5-flash")


def _client():
    from google import genai
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        raise RuntimeError(
            "GEMINI_API_KEY 환경변수 누락 — .env.floorplan-ai 확인 후 source 또는 export"
        )
    return genai.Client(api_key=api_key)


_RESPONSE_SCHEMA = {
    "type": "object",
    "properties": {
        "label_review": {
            "type": "object",
            "properties": {
                "verdict": {"type": "string", "enum": ["agree", "disagree"]},
                "confidence": {"type": "number"},
                "alt_proposal": {"type": "string", "nullable": True},
                "reasoning_kr": {"type": "string"},
            },
            "required": ["verdict", "confidence", "reasoning_kr"],
        },
        "polygon_review": {
            "type": "object",
            "properties": {
                "verdict": {"type": "string", "enum": ["agree", "disagree"]},
                "confidence": {"type": "number"},
                "reasoning_kr": {"type": "string"},
            },
            "required": ["verdict", "confidence", "reasoning_kr"],
        },
    },
    "required": ["label_review", "polygon_review"],
}


def review_zone(
    client: Any,
    image: Image.Image,
    zone: dict,
    vlm_aggregated: dict,
) -> dict | None:
    """단일 zone에 대한 Gemini verdict. 실패 시 None."""
    from google.genai import types as gtypes

    prompt = build_gemini_prompt(zone, vlm_aggregated, image.size)
    try:
        resp = client.models.generate_content(
            model=GEMINI_MODEL,
            contents=[image, prompt],
            config=gtypes.GenerateContentConfig(
                response_mime_type="application/json",
                response_schema=_RESPONSE_SCHEMA,
                temperature=0.2,
            ),
        )
        return json.loads(resp.text)
    except Exception as e:  # noqa: BLE001
        log.warning(f"[Stage 3] gemini fail zone={zone.get('id')}: {e}")
        return None


def run_stage3(
    image_path: Path,
    base: dict,
    vlm_proposal: dict,
) -> dict:
    """base + vlm_proposal → gemini_review."""
    image = Image.open(image_path)
    client = _client()

    # zone_id 매핑
    base_zones = {z["id"]: z for z in base.get("zones", [])}
    vlm_zones = {z["zone_id"]: z for z in vlm_proposal.get("zones", [])}

    reviews = []
    for zone_id, zone in base_zones.items():
        vlm_agg = vlm_zones.get(zone_id)
        if vlm_agg is None:
            log.warning(f"[Stage 3] vlm_proposal에 zone_id={zone_id} 없음 — skip")
            reviews.append({
                "zone_id": zone_id,
                "label_review": None,
                "polygon_review": None,
                "fallback_reason": "no_vlm_input",
            })
            continue

        result = review_zone(client, image, zone, vlm_agg)
        if result is None:
            reviews.append({
                "zone_id": zone_id,
                "label_review": None,
                "polygon_review": None,
                "fallback_reason": "gemini_api_fail",
            })
        else:
            reviews.append({
                "zone_id": zone_id,
                "label_review": result.get("label_review"),
                "polygon_review": result.get("polygon_review"),
            })
        log.info(
            f"[Stage 3] zone={zone_id} "
            f"label_verdict={(result or {}).get('label_review', {}).get('verdict', 'FAIL')}"
        )

    return {"image_path": str(image_path), "model": GEMINI_MODEL, "reviews": reviews}


def save_gemini_review(result: dict, out_path: Path) -> Path:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    return out_path
