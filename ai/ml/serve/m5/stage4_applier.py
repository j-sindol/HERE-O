"""M5 Stage 4 — applier (결정적 결정 트리).

라벨: 보수적 winner-take-all + 합의 게이팅.
Polygon: PoC v1는 'keep_base / needs_refinement' verdict만 추적 (실 좌표 변경 X).
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal
import json

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class ApplierConfig:
    # 라벨
    label_agreement_min_conf:    float = 0.7
    label_disagreement_min_conf: float = 0.85
    label_disagreement_min_gap:  float = 0.15
    label_min_individual_conf:   float = 0.5
    vlm_self_consistency_min:    float = 0.6

    # Polygon (PoC v1: verdict only — 실 좌표 변경은 v2)
    polygon_consensus_min_agreement: float = 1.0  # VLM과 Gemini 둘 다 needs_refinement 시만 표시


DEFAULT_CONFIG = ApplierConfig()

LabelSource = Literal["base", "vlm", "gemini", "tie_kept_base"]


@dataclass
class ApplyResult:
    final: Any
    source: LabelSource
    reason: str
    trace: dict = field(default_factory=dict)


def decide_label(
    base_zone: dict,
    vlm_agg: dict,
    gemini_review: dict | None,
    cfg: ApplierConfig = DEFAULT_CONFIG,
) -> ApplyResult:
    """라벨 결정 트리 (P3a §4.2 그대로)."""
    base_label = base_zone.get("label")
    base_conf = float(base_zone.get("confidence") or 0.0)

    vlm_label = (vlm_agg.get("label") or {}).get("value")
    vlm_conf = float((vlm_agg.get("label") or {}).get("confidence_avg") or 0.0)
    vlm_agree_5pass = float((vlm_agg.get("label") or {}).get("agreement_5pass") or 0.0)

    g_review = (gemini_review or {}).get("label_review") if gemini_review else None
    g_verdict = (g_review or {}).get("verdict") if g_review else None
    g_conf = float((g_review or {}).get("confidence") or 0.0)
    g_alt = (g_review or {}).get("alt_proposal")

    trace = {
        "base":   {"label": base_label, "conf": base_conf},
        "vlm":    {"label": vlm_label, "conf": vlm_conf, "agree_5pass": vlm_agree_5pass},
        "gemini": {"verdict": g_verdict, "conf": g_conf, "alt": g_alt} if g_review else None,
    }

    # Tier 0 — VLM 자체 폐기
    if vlm_agree_5pass < cfg.vlm_self_consistency_min:
        return ApplyResult(base_label, "base", "vlm_self_consistency_low", trace)

    # Gemini 결과 없으면 (API fail 등) — VLM-only fallback mode.
    # 강한 신호 (agreement >= 0.6 + conf >= 0.8)면 VLM 채택, 약하면 base.
    if g_review is None:
        if vlm_label == base_label:
            return ApplyResult(base_label, "base", "no_gemini_vlm_agrees_base", trace)
        VLM_ONLY_STRONG_AGREEMENT = 0.6
        VLM_ONLY_STRONG_CONF = 0.8
        if (vlm_agree_5pass >= VLM_ONLY_STRONG_AGREEMENT
                and vlm_conf >= VLM_ONLY_STRONG_CONF):
            return ApplyResult(
                vlm_label, "vlm",
                f"vlm_only_strong_signal_agree{vlm_agree_5pass:.2f}_conf{vlm_conf:.2f}",
                trace,
            )
        return ApplyResult(base_label, "base", "no_gemini_vlm_signal_weak_kept_base", trace)

    # Gemini 라벨 후보 정규화: agree → vlm_label, disagree+alt → alt
    if g_verdict == "agree":
        gemini_label = vlm_label
    elif g_verdict == "disagree" and g_alt:
        gemini_label = g_alt
    else:
        gemini_label = base_label  # disagree but no alt → fallback

    # Tier 1 — 합의
    if vlm_label == base_label and gemini_label == base_label:
        return ApplyResult(base_label, "base", "3way_agreement_keep_base", trace)

    if vlm_label == gemini_label and vlm_label != base_label:
        avg_conf = (vlm_conf + g_conf) / 2
        if avg_conf >= cfg.label_agreement_min_conf:
            return ApplyResult(vlm_label, "vlm", f"vlm_gemini_2to1_change_avg_conf_{avg_conf:.2f}", trace)
        return ApplyResult(base_label, "tie_kept_base",
                           f"2to1_change_but_low_conf_{avg_conf:.2f}", trace)

    if (vlm_label == base_label) != (gemini_label == base_label):
        return ApplyResult(base_label, "base", "2to1_base_kept", trace)

    # Tier 2 — 3자 분열
    candidates = sorted(
        [(base_label, base_conf), (vlm_label, vlm_conf), (gemini_label, g_conf)],
        key=lambda x: -x[1],
    )
    top_label, top_conf = candidates[0]
    second_conf = candidates[1][1]

    if (top_conf >= cfg.label_disagreement_min_conf
            and (top_conf - second_conf) >= cfg.label_disagreement_min_gap):
        src: LabelSource = (
            "base" if top_label == base_label
            else "vlm" if top_label == vlm_label
            else "gemini"
        )
        return ApplyResult(top_label, src, f"3way_split_top_{top_conf:.2f}", trace)
    return ApplyResult(base_label, "tie_kept_base", "3way_split_ambiguous_kept_base", trace)


def decide_polygon(
    base_zone: dict,
    vlm_agg: dict,
    gemini_review: dict | None,
    cfg: ApplierConfig = DEFAULT_CONFIG,
) -> ApplyResult:
    """Polygon 결정 — PoC v1는 verdict만 추적. 실 좌표 변경 X.

    VLM과 Gemini가 모두 needs_refinement이면 'needs_review' 표시.
    그 외엔 keep_base.
    """
    base_points = base_zone.get("points") or []
    vlm_verdict = (vlm_agg.get("polygon") or {}).get("verdict")
    g_review = (gemini_review or {}).get("polygon_review") if gemini_review else None
    g_verdict = (g_review or {}).get("verdict") if g_review else None

    trace = {
        "base_vertex_count": len(base_points),
        "vlm_verdict": vlm_verdict,
        "gemini_verdict": g_verdict,
    }

    # 두 모델 모두 refinement 필요 → 사람 review 대상으로 표시 (좌표 자체는 base 유지)
    if vlm_verdict == "needs_refinement" and g_verdict == "disagree":
        return ApplyResult(
            base_points, "base",
            "both_models_flag_needs_refinement_BUT_kept_base_in_v1",
            trace,
        )

    return ApplyResult(base_points, "base", "keep_base_default", trace)


def run_stage4(
    base: dict,
    vlm_proposal: dict,
    gemini_review_doc: dict,
    cfg: ApplierConfig = DEFAULT_CONFIG,
) -> dict:
    """base + vlm + gemini → candidate (각 zone당 final 라벨/polygon + trace)."""
    base_zones = {z["id"]: z for z in base.get("zones", [])}
    vlm_zones = {z["zone_id"]: z for z in vlm_proposal.get("zones", [])}
    gemini_reviews = {r["zone_id"]: r for r in gemini_review_doc.get("reviews", [])}

    out = []
    for zone_id, base_zone in base_zones.items():
        vlm_agg = vlm_zones.get(zone_id, {})
        g_review = gemini_reviews.get(zone_id)

        label_result = decide_label(base_zone, vlm_agg, g_review, cfg)
        polygon_result = decide_polygon(base_zone, vlm_agg, g_review, cfg)

        out.append({
            "zone_id": zone_id,
            "label": {
                "final": label_result.final,
                "source": label_result.source,
                "reason": label_result.reason,
                "trace": label_result.trace,
            },
            "polygon": {
                "final": polygon_result.final,
                "source": polygon_result.source,
                "reason": polygon_result.reason,
                "trace": polygon_result.trace,
            },
        })
        log.info(
            f"[Stage 4] zone={zone_id} "
            f"label={label_result.final} ({label_result.source}: {label_result.reason})"
        )

    return {"zones": out, "config": cfg.__dict__}


def save_candidate(result: dict, out_path: Path) -> Path:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    return out_path
