"""M5 pipeline orchestrator.

mode=refine (기존 PoC v1):
  Stage 1 base → 2 VLM 5-pass → 3 Gemini → 4 applier → 5 validator

mode=hybrid (PoC v2 — 권고):
  Stage 1 base (STR walls + OCR만) → 1c VLM whole-image seg + few-shot
  → 1d constraint solver (wall snap + OCR verify) → 5 validator

mode=geometry:
  원본 도면 선 기반 free-space component → 직각 polygon 후보 → 5 validator

mode=polygon:
  Stage 1 base의 SPA 공간 geometry만 사용하고 라벨은 unknown으로 보류

사용:
  cd ai && source .venv/bin/activate
  source .env.floorplan-ai

  # hybrid (권고)
  python -m ml.serve.m5.run_pipeline --mode hybrid \\
    --image /home/j-k14a206/floorplan-data/8F.png \\
    --fewshot /home/j-k14a206/floorplan-data/answer_8F.png

  # refine (기존)
  python -m ml.serve.m5.run_pipeline --mode refine \\
    --image /home/j-k14a206/floorplan-data/8F.png

provider 변경 (코드 수정 X):
  export VLM_BACKEND=internvl2          # 기본 (GPU 7 무료)
  export VLM_BACKEND=gemini-pro         # paid 활성화 후 (Vertex credit)
  export VLM_BACKEND=gemini-flash       # free quota 안에서
"""
from __future__ import annotations

import os
os.environ.setdefault("CUDA_VISIBLE_DEVICES", "7")
os.environ.setdefault("CUDA_DEVICE_ORDER", "PCI_BUS_ID")

import argparse
import datetime as dt
import json
import logging
import subprocess
import sys
from dataclasses import replace
from pathlib import Path

from dotenv import load_dotenv
from PIL import Image

load_dotenv(Path(__file__).resolve().parents[3] / ".env.floorplan-ai")

from ml.serve.refinement import refine_polygon  # noqa: E402

from .stage0_preprocess import (  # noqa: E402
    FloorplanPreprocessConfig,
    preprocess_floorplan_image,
)
from .stage0_gemini_cleanup import (  # noqa: E402
    GeminiCleanupConfig,
    apply_cleanup_regions,
    detect_cleanup_regions_with_gemini,
)
from .stage1_base import run_stage1, save_base  # noqa: E402
from .stage1c_space_candidates import (  # noqa: E402
    SpaceCandidateConfig,
    extract_space_candidates,
    render_space_candidates,
    save_space_candidates,
    to_final_schema as geometry_to_final_schema,
)
from .stage1e_geometry_refine import (  # noqa: E402
    refine_geometry_labels,
    save_geometry_refinement,
)
from .stage1f_polygonize import (  # noqa: E402
    PolygonizeConfig,
    polygonize_geometry_result,
    save_polygonized_geometry,
)
from .stage1c_vlm_seg import run_stage1c, save_stage1c  # noqa: E402
from .stage1d_constraint import run_stage1d, save_stage1d  # noqa: E402
from .stage2_vlm import VLMRunner, run_stage2, save_vlm_proposal, _assert_gpu_lock  # noqa: E402
from .stage3_gemini import run_stage3, save_gemini_review  # noqa: E402
from .stage4_applier import run_stage4, save_candidate, DEFAULT_CONFIG  # noqa: E402
from .stage5_validator import run_stage5, save_final  # noqa: E402
from .vlm_provider import get_provider  # noqa: E402


GEOMETRY_AUTO_PROFILES = ("coarse", "balanced", "fine", "aggressive")


def _git_sha() -> str:
    try:
        return subprocess.check_output(
            ["git", "rev-parse", "--short", "HEAD"],
            stderr=subprocess.DEVNULL, text=True,
        ).strip()
    except Exception:
        return "unknown"


def _setup_logging(log_path: Path) -> None:
    log_path.parent.mkdir(parents=True, exist_ok=True)
    fmt = "%(asctime)s [%(levelname)s] %(name)s: %(message)s"
    logging.basicConfig(
        level=logging.INFO,
        format=fmt,
        handlers=[logging.StreamHandler(sys.stdout), logging.FileHandler(log_path)],
    )


REFERENCE_GEOMETRY_IMAGE_SIZE = (1289, 709)
MIN_STRUCTURAL_PIXELS_FOR_PREPROCESS = 100


def _geometry_scale_for_size(size: tuple[int, int]) -> float:
    ref_w, ref_h = REFERENCE_GEOMETRY_IMAGE_SIZE
    w, h = size
    if w <= 0 or h <= 0:
        return 1.0
    scale = ((float(w) * float(h)) / float(ref_w * ref_h)) ** 0.5
    return max(0.5, min(4.0, scale))


def _image_size_and_scale(image_path: Path) -> tuple[tuple[int, int], float]:
    with Image.open(image_path) as image:
        size = image.size
    return size, _geometry_scale_for_size(size)


def _preprocess_is_empty(meta: dict | None) -> bool:
    if not meta:
        return False
    return int(meta.get("structural_pixels") or 0) < MIN_STRUCTURAL_PIXELS_FOR_PREPROCESS


def _scale_px(value: int, scale: float, *, min_value: int = 1) -> int:
    return max(min_value, int(round(float(value) * scale)))


def _scale_area(value: int, scale: float, *, min_value: int = 1) -> int:
    return max(min_value, int(round(float(value) * scale * scale)))


def _morphology_scale(scale: float) -> float:
    if scale <= 1.0:
        return scale
    return min(1.6, scale**0.5)


def _line_feature_scale(scale: float) -> float:
    if scale <= 1.0:
        return scale
    return min(scale, scale**0.75)


def _hybrid_to_final_schema(stage1d_result: dict) -> dict:
    """Stage 1d 결과 → Stage 5 validator가 이해하는 schema로 변환."""
    out_zones = []
    for z in stage1d_result.get("zones", []):
        out_zones.append({
            "zone_id": z["id"],
            "label": {
                "final": z["label_final"],
                "source": z["label_source"],
                "reason": (
                    f"hybrid_{z['label_source']}_snap_{z['snap_status']}"
                    f"_ocr_{z['ocr_verification']['reason']}"
                ),
                "trace": {
                    "vlm_raw_label": z["label_vlm_raw"],
                    "vlm_canonical": z["label_vlm_canonical"],
                    "agreement_5pass": z["agreement_5pass"],
                    "label_consistency": z["label_consistency"],
                    "alternatives": z.get("alternatives", []),
                    "ocr": z["ocr_verification"],
                },
            },
            "polygon": {
                "final": z["polygon"],
                "source": "hybrid",
                "reason": z["snap_status"],
                "trace": {
                    "bbox_vlm": z["bbox_vlm"],
                    "vertex_count": z["vertex_count"],
                    "snap_status": z["snap_status"],
                },
            },
        })
    return {
        "image_path": stage1d_result.get("image_path"),
        "image_size": stage1d_result.get("image_size"),
        "provider": stage1d_result.get("provider"),
        "zones": out_zones,
        "rejected_zones": stage1d_result.get("rejected_zones", []),
    }


def render_visual(image_path: Path, base: dict, final: dict, out_path: Path) -> Path:
    """before(base label) vs after(final label) overlay PNG."""
    from PIL import Image, ImageDraw, ImageFont
    img_base = Image.open(image_path).convert("RGB")
    img_final = img_base.copy()
    draw_b = ImageDraw.Draw(img_base)
    draw_f = ImageDraw.Draw(img_final)

    try:
        font = ImageFont.truetype(
            "/usr/share/fonts/truetype/nanum/NanumGothic.ttf", 18
        )
    except Exception:
        try:
            font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 18)
        except Exception:
            font = ImageFont.load_default()

    base_zones = {z["id"]: z for z in base.get("zones", [])}
    final_zones = {z["zone_id"]: z for z in final.get("zones", [])}

    # base (좌측)
    for zone_id, bz in base_zones.items():
        pts = bz.get("points") or []
        if len(pts) < 3:
            continue
        flat = [(float(p[0]), float(p[1])) for p in pts]
        draw_b.polygon(flat, outline=(0, 120, 200), width=2)
        cx = sum(p[0] for p in flat) / len(flat)
        cy = sum(p[1] for p in flat) / len(flat)
        draw_b.text((cx, cy), bz.get("label", "?"), fill=(0, 0, 0), font=font)

    # final (우측)
    for zone_id, fz in final_zones.items():
        poly = (fz.get("polygon") or {}).get("final") or []
        if len(poly) < 3:
            continue
        flat = [(float(p[0]), float(p[1])) for p in poly]
        final_label = (fz.get("label") or {}).get("final") or "?"
        draw_f.polygon(flat, outline=(220, 0, 0), width=3)
        cx = sum(p[0] for p in flat) / len(flat)
        cy = sum(p[1] for p in flat) / len(flat)
        draw_f.text((cx, cy), final_label, fill=(0, 0, 0), font=font)

    w, h = img_base.size
    combined = Image.new("RGB", (w * 2 + 20, h + 40), (255, 255, 255))
    combined.paste(img_base, (0, 40))
    combined.paste(img_final, (w + 20, 40))
    draw_c = ImageDraw.Draw(combined)
    draw_c.text((10, 10), "BEFORE (base)", fill=(0, 0, 0), font=font)
    draw_c.text((w + 30, 10), "AFTER (final)", fill=(0, 0, 0), font=font)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    combined.save(out_path)
    return out_path


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="M5 floorplan correction pipeline")
    ap.add_argument("--mode", choices=["refine", "hybrid", "geometry", "polygon"], default="hybrid",
                    help="polygon/geometry = no VLM. refine/hybrid = VLM modes")
    ap.add_argument("--image", "-i", required=True, type=Path)
    ap.add_argument("--fewshot", type=Path, default=None,
                    help="hybrid 모드용 정답 예시 이미지 (예: answer_8F.png)")
    ap.add_argument("--runs-dir", type=Path, default=Path.home() / "floorplan-runs")
    ap.add_argument("--str-weight", type=Path, default=None)
    ap.add_argument("--spa-weight", type=Path, default=None)
    ap.add_argument("--skip-vlm", action="store_true")
    ap.add_argument("--skip-gemini", action="store_true",
                    help="refine 모드에서 Gemini Stage 3 skip")
    ap.add_argument("--skip-ocr", action="store_true",
                    help="geometry mode: skip optional OCR label refinement")
    ap.add_argument("--geometry-detail", choices=["auto", "balanced", "fine", "coarse", "aggressive"], default="auto",
                    help="geometry mode splitter profile. auto runs profile selection")
    ap.add_argument("--geometry-preprocess", choices=["none", "structural"], default="none",
                    help="geometry mode: normalize drawing before polygon extraction")
    ap.add_argument("--geometry-ai-cleanup", choices=["none", "gemini"], default="none",
                    help="geometry mode: use Gemini to detect clutter bbox before polygon extraction")
    ap.add_argument("--geometry-ai-model", default="gemini-2.5-flash",
                    help="Gemini model for --geometry-ai-cleanup gemini")
    ap.add_argument("--include-vlm-raw", action="store_true")
    args = ap.parse_args(argv)

    if not args.image.exists():
        print(f"[ERROR] image not found: {args.image}", file=sys.stderr)
        return 1

    run_id = dt.datetime.now().strftime("%Y%m%d_%H%M%S")
    run_dir = args.runs_dir / run_id
    run_dir.mkdir(parents=True, exist_ok=True)

    _setup_logging(run_dir / "log.txt")
    log = logging.getLogger("m5.run_pipeline")
    log.info(f"mode    = {args.mode}")
    log.info(f"run_dir = {run_dir}")
    log.info(f"image   = {args.image}")
    log.info(f"fewshot = {args.fewshot}")
    log.info(f"VLM_BACKEND = {os.environ.get('VLM_BACKEND', 'internvl2')}")

    if args.mode not in ("geometry", "polygon") and not args.skip_vlm:
        _assert_gpu_lock()

    image_size, geometry_scale = _image_size_and_scale(args.image)
    log.info(
        "image_size = %sx%s geometry_px_scale=%.3f",
        image_size[0],
        image_size[1],
        geometry_scale,
    )

    manifest = {
        "run_id": run_id,
        "mode": args.mode,
        "image": str(args.image),
        "image_size": list(image_size),
        "geometry_px_scale": round(geometry_scale, 4),
        "geometry_reference_image_size": list(REFERENCE_GEOMETRY_IMAGE_SIZE),
        "fewshot": str(args.fewshot) if args.fewshot else None,
        "git_sha": _git_sha(),
        "started_at": dt.datetime.now().isoformat(),
        "vlm_backend": os.environ.get("VLM_BACKEND", "internvl2"),
        "args": {k: str(v) if isinstance(v, Path) else v for k, v in vars(args).items()},
        "applier_config": DEFAULT_CONFIG.__dict__,
    }
    (run_dir / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2))

    if args.mode == "geometry":
        return _run_geometry(args, run_dir, log)

    # Stage 1 (VLM mode와 polygon mode 공통 — STR/SPA polygons + OCR + base zones 생성)
    log.info("===== Stage 1: base 생성 =====")
    base = run_stage1(args.image, args.str_weight, args.spa_weight)
    save_base(base, run_dir / "base.json")
    log.info(f"base zones={len(base.get('zones', []))}")

    if args.mode == "polygon":
        return _run_polygon_from_base(args, base, run_dir, log)
    if args.mode == "hybrid":
        return _run_hybrid(args, base, run_dir, log)
    else:
        return _run_refine(args, base, run_dir, log)


def _run_geometry(args, run_dir, log) -> int:
    """geometry-only: pth semantic/VLM 없이 원본 선 기반 공간 polygon 추출."""
    geometry_image = args.image
    image_size, geometry_scale = _image_size_and_scale(args.image)
    log.info(
        "geometry adaptive px scale=%.3f for image_size=%sx%s",
        geometry_scale,
        image_size[0],
        image_size[1],
    )
    if args.geometry_detail == "auto":
        log.info("===== Stage G0: auto profile selection =====")
        selected_profile, profile_summary = _select_geometry_profile(
            args,
            run_dir,
            log,
            geometry_scale,
        )
        (run_dir / "geometry_auto_profiles.json").write_text(
            json.dumps(profile_summary, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        log.info(
            "selected geometry profile=%s score=%.2f failures=%s",
            selected_profile,
            profile_summary["selected"]["score"],
            profile_summary["selected"]["failure_types"],
        )
        args.geometry_detail = selected_profile
    preprocess_meta = None
    if args.geometry_preprocess == "structural":
        log.info("===== Stage 0: structural drawing normalization =====")
        stage0_dir = run_dir / "stage0"
        geometry_image = stage0_dir / f"{args.image.stem}_structural.png"
        preprocess_meta = preprocess_floorplan_image(
            args.image,
            geometry_image,
            _preprocess_config(args.geometry_detail, geometry_scale),
            debug_dir=stage0_dir,
        )
        (run_dir / "stage0_preprocess.json").write_text(
            json.dumps(preprocess_meta, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        log.info(
            "stage0 structural_pixels=%s removed_dark_pixels=%s core_bbox=%s",
            preprocess_meta["structural_pixels"],
            preprocess_meta["removed_dark_pixels"],
            preprocess_meta["core_bbox"],
        )
        if _preprocess_is_empty(preprocess_meta):
            preprocess_meta["fallback_to_original"] = True
            preprocess_meta["fallback_reason"] = "structural_preprocess_empty"
            geometry_image = args.image
            (run_dir / "stage0_preprocess.json").write_text(
                json.dumps(preprocess_meta, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            log.warning(
                "structural preprocess produced too few pixels; using original image"
            )

    ai_cleanup_meta = None
    if args.geometry_ai_cleanup == "gemini":
        if args.geometry_preprocess == "none":
            log.warning("--geometry-ai-cleanup gemini works best with --geometry-preprocess structural")
        log.info("===== Stage 0b: Gemini cleanup region detection =====")
        ai_dir = run_dir / "stage0_ai"
        ai_cfg = GeminiCleanupConfig(model=args.geometry_ai_model)
        detection = detect_cleanup_regions_with_gemini(args.image, ai_cfg)
        (run_dir / "stage0_gemini_detection.json").write_text(
            json.dumps(detection, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        cleaned_image = ai_dir / f"{args.image.stem}_gemini_cleaned.png"
        ai_cleanup_meta = apply_cleanup_regions(
            geometry_image,
            detection.get("regions", []),
            cleaned_image,
            ai_cfg,
            debug_dir=ai_dir,
            protected_bbox=(preprocess_meta or {}).get("core_bbox"),
        )
        (run_dir / "stage0_gemini_cleanup.json").write_text(
            json.dumps(ai_cleanup_meta, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        geometry_image = cleaned_image
        log.info(
            "gemini cleanup regions=%s applied=%s removed_pixels=%s",
            len(detection.get("regions", [])),
            ai_cleanup_meta.get("regions_applied"),
            ai_cleanup_meta.get("removed_pixels"),
        )

    log.info("===== Stage G1: geometry free-space candidates =====")
    geometry_cfg = _geometry_config(args.geometry_detail, geometry_scale)
    geometry = extract_space_candidates(geometry_image, geometry_cfg)
    geometry["geometry_px_scale"] = round(geometry_scale, 4)
    geometry["geometry_reference_image_size"] = list(REFERENCE_GEOMETRY_IMAGE_SIZE)
    if preprocess_meta is not None:
        geometry["image_path"] = str(args.image)
        geometry["geometry_source_image"] = str(geometry_image)
        geometry["preprocess"] = preprocess_meta
    if ai_cleanup_meta is not None:
        geometry["ai_cleanup"] = ai_cleanup_meta
    save_space_candidates(geometry, run_dir / "geometry_candidates.json")
    log.info(
        "geometry zones=%s free_components=%s rejected=%s",
        len(geometry.get("zones", [])),
        geometry.get("free_components"),
        len(geometry.get("rejected_components", [])),
    )

    log.info("===== Stage G2: geometry label refinement =====")
    ocr_entries = [] if args.skip_ocr else _extract_ocr_entries_optional(args.image, log)
    geometry_refined = refine_geometry_labels(geometry, ocr_entries)
    save_geometry_refinement(geometry_refined, run_dir / "geometry_refined.json")
    log.info(
        "geometry refined labels=%s review_required=%s ocr_entries=%s",
        {z.get("label") for z in geometry_refined.get("zones", [])},
        (geometry_refined.get("refinement") or {}).get("review_required"),
        len(ocr_entries),
    )

    log.info("===== Stage G3: geometry polygonization =====")
    polygonize_cfg = PolygonizeConfig(grid=max(1, geometry_cfg.grid // 2))
    geometry_polygonized = polygonize_geometry_result(
        geometry_refined,
        polygonize_cfg,
    )
    save_polygonized_geometry(
        geometry_polygonized,
        run_dir / "geometry_polygonized.json",
    )
    log.info(
        "geometry polygonized zones=%s changed=%s",
        len(geometry_polygonized.get("zones", [])),
        (geometry_polygonized.get("polygonization") or {}).get("changed_zones"),
    )

    candidate = geometry_to_final_schema(geometry_polygonized)
    (run_dir / "candidate.json").write_text(json.dumps(candidate, ensure_ascii=False, indent=2))

    log.info("===== Stage 5: validator =====")
    final = run_stage5(candidate, {"zones": []})
    save_final(final, run_dir / "final.json")

    visual_dir = run_dir / "visual"
    render_space_candidates(
        args.image,
        geometry_polygonized,
        visual_dir / f"geometry_{args.image.stem}.png",
    )

    log.info("===== DONE (geometry) =====")
    log.info(f"zones={len(final.get('zones', []))}")
    log.info(f"결과: {run_dir}")
    return 0


def _select_geometry_profile(args, run_dir: Path, log, geometry_scale: float) -> tuple[str, dict]:
    summaries = []
    profiles_dir = run_dir / "profiles"
    for profile in GEOMETRY_AUTO_PROFILES:
        profile_dir = profiles_dir / profile
        geometry_image = args.image
        preprocess_meta = None
        if args.geometry_preprocess == "structural":
            stage0_dir = profile_dir / "stage0"
            geometry_image = stage0_dir / f"{args.image.stem}_structural.png"
            preprocess_meta = preprocess_floorplan_image(
                args.image,
                geometry_image,
                _preprocess_config(profile, geometry_scale),
                debug_dir=stage0_dir,
            )
            (profile_dir / "stage0_preprocess.json").write_text(
                json.dumps(preprocess_meta, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            if _preprocess_is_empty(preprocess_meta):
                preprocess_meta["fallback_to_original"] = True
                preprocess_meta["fallback_reason"] = "structural_preprocess_empty"
                geometry_image = args.image
                (profile_dir / "stage0_preprocess.json").write_text(
                    json.dumps(preprocess_meta, ensure_ascii=False, indent=2),
                    encoding="utf-8",
                )

        geometry = extract_space_candidates(
            geometry_image,
            _geometry_config(profile, geometry_scale),
        )
        geometry["geometry_px_scale"] = round(geometry_scale, 4)
        geometry["geometry_reference_image_size"] = list(REFERENCE_GEOMETRY_IMAGE_SIZE)
        geometry["geometry_profile"] = profile
        geometry["image_path"] = str(args.image)
        geometry["geometry_source_image"] = str(geometry_image)
        if preprocess_meta is not None:
            geometry["preprocess"] = preprocess_meta

        score = _score_geometry_profile(geometry)
        geometry["auto_profile_score"] = score
        save_space_candidates(geometry, profile_dir / "geometry_candidates.json")
        visual_path = profile_dir / "visual" / f"geometry_{args.image.stem}_{profile}.png"
        render_space_candidates(args.image, geometry, visual_path)

        summaries.append({
            "profile": profile,
            **score,
            "zones": len(geometry.get("zones", [])),
            "free_components": geometry.get("free_components"),
            "rejected_components": len(geometry.get("rejected_components", [])),
            "corridor_merge_count": geometry.get("corridor_merge_count", 0),
            "suppressed_furniture_component_count": geometry.get(
                "suppressed_furniture_component_count",
                0,
            ),
            "preprocess_core_bbox": (preprocess_meta or {}).get("core_bbox"),
            "visual": str(visual_path),
        })
        log.info(
            "profile=%s score=%.2f zones=%s free=%s rejected=%s failures=%s",
            profile,
            score["score"],
            len(geometry.get("zones", [])),
            geometry.get("free_components"),
            len(geometry.get("rejected_components", [])),
            score["failure_types"],
        )

    selected = _select_best_geometry_profile(summaries)
    return selected["profile"], {
        "profiles": summaries,
        "selected": selected,
        "selection_policy": "quality_score_with_balanced_profile_prior",
    }


def _select_best_geometry_profile(summaries: list[dict]) -> dict:
    tie_break = {
        "balanced": 6.0,
        "fine": 4.0,
        "coarse": 0.0,
        "aggressive": -1.0,
    }
    return max(
        summaries,
        key=lambda item: (float(item["score"]) + tie_break.get(item["profile"], 0.0)),
    )


def _score_geometry_profile(result: dict) -> dict:
    zones = result.get("zones", [])
    zone_count = len(zones)
    W, H = result.get("image_size", [1, 1])
    image_area = max(1, int(W) * int(H))
    footprint_pixels = max(1, int(result.get("footprint_pixels") or image_area))
    zone_area = sum(int(zone.get("area", 0)) for zone in zones)
    coverage_ratio = zone_area / footprint_pixels
    footprint_ratio = footprint_pixels / image_area
    largest_ratio = (
        max((int(zone.get("area", 0)) for zone in zones), default=0) / image_area
    )
    small_zone_count = sum(
        1 for zone in zones if int(zone.get("area", 0)) < image_area * 0.01
    )
    free_components = int(result.get("free_components") or 0)
    rejected_count = len(result.get("rejected_components", []))
    rejected_ratio = rejected_count / max(1, free_components)
    wall_ratio = int(result.get("wall_pixels") or 0) / footprint_pixels

    score = 100.0
    failure_types: list[str] = []
    if image_area >= 2_000_000:
        target_min = 14
        target_max = 34
    elif image_area >= 500_000:
        target_min = 12
        target_max = 28
    else:
        target_min = 8
        target_max = 22

    if zone_count == 0:
        score -= 120.0
        failure_types.append("no_space_candidates")
    elif zone_count < target_min:
        score -= float(target_min - zone_count) * 4.0
        failure_types.append("under_segmented")
    elif zone_count > target_max:
        score -= float(zone_count - target_max) * 2.5
        failure_types.append("over_segmented")

    if footprint_ratio < 0.25:
        score -= 25.0
        failure_types.append("footprint_too_small")
    elif footprint_ratio > 0.90:
        score -= 8.0
        failure_types.append("footprint_too_large")

    if coverage_ratio < 0.35:
        score -= (0.35 - coverage_ratio) * 80.0
        failure_types.append("low_space_coverage")
    if largest_ratio < 0.07 and zone_count > 0:
        score -= (0.07 - largest_ratio) * 120.0
        failure_types.append("large_room_missing")
    if largest_ratio > 0.35:
        score -= (largest_ratio - 0.35) * 60.0
        failure_types.append("large_region_under_split")

    noisy_small_limit = max(4, int(zone_count * 0.55))
    if small_zone_count > noisy_small_limit:
        score -= float(small_zone_count - noisy_small_limit) * 1.8
        failure_types.append("small_fragment_noise")

    if rejected_ratio > 0.60:
        score -= (rejected_ratio - 0.60) * 18.0
        failure_types.append("unstable_component_filtering")

    fragmented_free_components = max(0, free_components - zone_count * 2)
    if fragmented_free_components:
        score -= min(18.0, fragmented_free_components * 0.7)
        failure_types.append("free_space_fragmented")

    if wall_ratio < 0.04:
        score -= 12.0
        failure_types.append("wall_mask_too_sparse")
    elif wall_ratio > 0.48:
        score -= 10.0
        failure_types.append("wall_mask_too_dense")

    if int(result.get("corridor_merge_count") or 0) > 0:
        score += 1.5
    if int(result.get("suppressed_furniture_component_count") or 0) > 0:
        score += min(3.0, float(result["suppressed_furniture_component_count"]))

    return {
        "score": round(score, 3),
        "failure_types": failure_types,
        "metrics": {
            "zone_count": zone_count,
            "target_min": target_min,
            "target_max": target_max,
            "coverage_ratio": round(coverage_ratio, 4),
            "footprint_ratio": round(footprint_ratio, 4),
            "largest_zone_ratio": round(largest_ratio, 4),
            "small_zone_count": small_zone_count,
            "free_components": free_components,
            "rejected_ratio": round(rejected_ratio, 4),
            "wall_ratio": round(wall_ratio, 4),
        },
    }


def _scale_geometry_config(cfg: SpaceCandidateConfig, scale: float) -> SpaceCandidateConfig:
    line_scale = _line_feature_scale(scale)
    morph_scale = _morphology_scale(scale)
    return replace(
        cfg,
        min_line_length_px=_scale_px(cfg.min_line_length_px, line_scale, min_value=3),
        wall_dilate_px=_scale_px(cfg.wall_dilate_px, morph_scale),
        wall_close_px=_scale_px(cfg.wall_close_px, morph_scale),
        line_bridge_px=_scale_px(cfg.line_bridge_px, morph_scale),
        footprint_close_px=_scale_px(cfg.footprint_close_px, morph_scale),
        footprint_dilate_px=_scale_px(cfg.footprint_dilate_px, morph_scale),
        footprint_boundary_px=_scale_px(cfg.footprint_boundary_px, morph_scale),
        annotation_leader_max_width_px=_scale_px(
            cfg.annotation_leader_max_width_px,
            morph_scale,
        ),
        annotation_leader_min_length_px=_scale_px(
            cfg.annotation_leader_min_length_px,
            line_scale,
        ),
        core_wall_erode_px=_scale_px(cfg.core_wall_erode_px, morph_scale),
        core_wall_close_px=_scale_px(cfg.core_wall_close_px, morph_scale),
        door_gap_min_px=_scale_px(cfg.door_gap_min_px, morph_scale),
        door_gap_max_px=_scale_px(cfg.door_gap_max_px, morph_scale),
        door_gap_support_px=_scale_px(cfg.door_gap_support_px, morph_scale),
        door_gap_patch_thickness_px=_scale_px(cfg.door_gap_patch_thickness_px, morph_scale),
        corridor_merge_gap_px=_scale_px(cfg.corridor_merge_gap_px, line_scale),
        corridor_mask_close_px=_scale_px(cfg.corridor_mask_close_px, morph_scale),
        grid=_scale_px(cfg.grid, morph_scale),
        min_bbox_side_px=_scale_px(cfg.min_bbox_side_px, line_scale),
        small_space_min_bbox_side_px=_scale_px(cfg.small_space_min_bbox_side_px, line_scale),
        small_space_wall_probe_px=_scale_px(cfg.small_space_wall_probe_px, morph_scale),
        furniture_enclosed_containment_margin_px=_scale_px(
            cfg.furniture_enclosed_containment_margin_px,
            morph_scale,
        ),
        border_px=_scale_px(cfg.border_px, morph_scale),
    )


def _geometry_config(detail: str, scale: float = 1.0) -> SpaceCandidateConfig:
    if detail == "aggressive":
        cfg = SpaceCandidateConfig(
            min_line_length_px=45,
            line_bridge_px=40,
            wall_dilate_px=5,
            wall_close_px=9,
            close_door_gaps=True,
            door_gap_max_px=120,
            door_gap_support_px=14,
            door_gap_min_support_ratio=0.25,
            min_area_ratio=0.0015,
            max_area_ratio=0.65,
            approx_epsilon_ratio=0.0015,
        )
    elif detail == "fine":
        cfg = SpaceCandidateConfig(
            min_line_length_px=50,
            line_bridge_px=30,
            approx_epsilon_ratio=0.001,
        )
    elif detail == "coarse":
        cfg = SpaceCandidateConfig(min_line_length_px=90, line_bridge_px=30)
    else:
        cfg = SpaceCandidateConfig(
            min_line_length_px=60,
            line_bridge_px=30,
            approx_epsilon_ratio=0.002,
        )
    return _scale_geometry_config(cfg, scale)


def _scale_preprocess_config(
    cfg: FloorplanPreprocessConfig,
    scale: float,
) -> FloorplanPreprocessConfig:
    return replace(
        cfg,
        min_structural_radius_px=max(0.5, cfg.min_structural_radius_px * scale),
        restore_dilate_px=_scale_px(cfg.restore_dilate_px, scale),
        structural_close_px=_scale_px(cfg.structural_close_px, scale),
        min_component_area_px=_scale_area(cfg.min_component_area_px, scale),
        symbol_max_area_px=_scale_area(cfg.symbol_max_area_px, scale),
        symbol_max_bbox_px=_scale_px(cfg.symbol_max_bbox_px, scale),
        thin_noise_max_length_px=_scale_px(cfg.thin_noise_max_length_px, scale),
        wall_line_length_px=_scale_px(cfg.wall_line_length_px, scale),
        wall_long_line_keep_side_px=_scale_px(cfg.wall_long_line_keep_side_px, scale),
        wall_keep_component_area_px=_scale_area(cfg.wall_keep_component_area_px, scale),
        wall_keep_component_side_px=_scale_px(cfg.wall_keep_component_side_px, scale),
        wall_keep_component_max_short_side_px=_scale_px(
            cfg.wall_keep_component_max_short_side_px,
            scale,
        ),
        wall_keep_boundary_margin_px=_scale_px(cfg.wall_keep_boundary_margin_px, scale),
        core_close_px=_scale_px(cfg.core_close_px, scale),
        core_dilate_px=_scale_px(cfg.core_dilate_px, scale),
        core_margin_px=_scale_px(cfg.core_margin_px, scale),
    )


def _preprocess_config(detail: str, scale: float = 1.0) -> FloorplanPreprocessConfig:
    if detail == "aggressive":
        cfg = FloorplanPreprocessConfig(
            min_structural_radius_px=1.05,
            restore_dilate_px=5,
            structural_close_px=5,
            min_component_area_px=20,
            wall_line_length_px=50,
        )
    elif detail == "fine":
        cfg = FloorplanPreprocessConfig(
            min_structural_radius_px=1.05,
            restore_dilate_px=5,
            structural_close_px=5,
            min_component_area_px=20,
            wall_line_length_px=50,
        )
    elif detail == "coarse":
        cfg = FloorplanPreprocessConfig(
            min_structural_radius_px=1.35,
            restore_dilate_px=5,
            structural_close_px=7,
            min_component_area_px=60,
            wall_line_length_px=90,
        )
    else:
        cfg = FloorplanPreprocessConfig()
    return _scale_preprocess_config(cfg, scale)


def _extract_ocr_entries_optional(image_path: Path, log) -> list[dict]:
    try:
        from ml.serve.ocr_paddleocr import PaddleOCRWrapper

        wrapper = PaddleOCRWrapper()
        raw_entries = wrapper.extract(image_path)
        entries = [
            {"text": e.text, "bbox": e.bbox, "confidence": e.confidence}
            for e in raw_entries
        ]
        log.info("geometry OCR entries=%s", len(entries))
        return entries
    except Exception as exc:  # noqa: BLE001
        log.warning("geometry OCR unavailable, using geometry heuristics only: %s", exc)
        return []


def _polygon_area(points: list[list[float]]) -> float:
    if len(points) < 3:
        return 0.0
    area = 0.0
    for i, point in enumerate(points):
        nxt = points[(i + 1) % len(points)]
        area += point[0] * nxt[1] - nxt[0] * point[1]
    return abs(area) * 0.5


def _clean_points(points: list[list[float]]) -> list[list[int]]:
    entry = {
        "class_id": 1,
        "class_name": "space",
        "area": _polygon_area(points),
        "points": [[int(round(p[0])), int(round(p[1]))] for p in points],
    }
    refined = refine_polygon(
        entry,
        epsilon_factor=0.0015,
        grid=4,
        min_area=100,
        hole_min_area=100,
    )
    return refined["points"] if refined is not None else entry["points"]


def _run_polygon_from_base(args, base, run_dir, log) -> int:
    """pth SPA geometry만 사용하고 semantic label은 보류."""
    log.info("===== Stage P1: clean base SPA polygons =====")
    zones = []
    for idx, zone in enumerate(base.get("zones", [])):
        points = zone.get("points") or []
        if len(points) < 3:
            continue
        clean = _clean_points(points)
        zones.append({
            "zone_id": zone.get("id") or f"space_{idx}",
            "label": {
                "final": "unknown",
                "source": "labeling_deferred",
                "reason": "polygon_mode_geometry_only",
                "trace": {
                    "raw_label": zone.get("label"),
                    "raw_class_name": zone.get("rawClassName"),
                    "base_confidence": zone.get("confidence"),
                    "matched_text": zone.get("matchedText"),
                },
            },
            "polygon": {
                "final": clean,
                "source": "base_spa_geometry_cleaned",
                "reason": "semantic_label_ignored",
                "trace": {
                    "original_points": points,
                    "area": _polygon_area(clean),
                },
            },
        })

    candidate = {
        "image_path": str(args.image),
        "image_size": [base.get("width"), base.get("height")],
        "provider": "base-spa-geometry-only",
        "zones": zones,
    }
    (run_dir / "candidate.json").write_text(json.dumps(candidate, ensure_ascii=False, indent=2))

    log.info("===== Stage 5: validator =====")
    final = run_stage5(candidate, base)
    save_final(final, run_dir / "final.json")

    visual_dir = run_dir / "visual"
    visual_path = visual_dir / f"polygon_{args.image.stem}.png"
    try:
        render_visual(args.image, base, final, visual_path)
        log.info(f"visual → {visual_path}")
    except Exception as e:  # noqa: BLE001
        log.warning(f"visual render fail: {e}")

    log.info("===== DONE (polygon) =====")
    log.info(f"zones={len(final.get('zones', []))}")
    log.info(f"결과: {run_dir}")
    return 0


def _run_hybrid(args, base, run_dir, log) -> int:
    """v2 hybrid: VLM whole-image seg + constraint solver."""
    if args.skip_vlm:
        log.info("--skip-vlm — Stage 1 만 완료")
        return 0

    # base에서 STR polygons 와 OCR entries 추출
    str_polygons = []
    ocr_entries = []
    raw_preview = base.get("rawPreview") or {}
    for region in raw_preview.get("regions", []):
        polys = region.get("polygons") or {}
        for p in (polys.get("STR") or []):
            str_polygons.append(p)
        # OCR — region.metadata 또는 별도 필드 (preview_pipeline 결과에 따라)
        # PoC: rawPreview의 region.polygons.SPA[i].matchedText 등에서도 확인 가능
    # OCR raw entries는 base에서 직접 노출 안 됨 — preview_pipeline 호출 시 ocr_boxes
    # 우회: preview_pipeline 다시 호출해서 OCR 가져오기
    from ml.serve.preview_pipeline import _get_default_alias_map  # noqa
    from ml.serve.ocr_paddleocr import PaddleOCRWrapper
    try:
        log.info("[Stage 1d] OCR re-extract for constraint solver")
        ocr_wrapper = PaddleOCRWrapper()
        ocr_entries_raw = ocr_wrapper.extract(args.image)
        ocr_entries = [
            {"text": e.text, "bbox": e.bbox, "confidence": e.confidence}
            for e in ocr_entries_raw
        ]
        log.info(f"[Stage 1d] OCR entries: {len(ocr_entries)}")
    except Exception as e:  # noqa: BLE001
        log.warning(f"[Stage 1d] OCR re-extract fail: {e} — empty entries")

    log.info(f"[Stage 1d] STR polygons (wall/door/window): {len(str_polygons)}")

    # Stage 1c — VLM whole-image segmentation
    log.info("===== Stage 1c: VLM whole-image seg + few-shot =====")
    provider = get_provider()
    try:
        stage1c_result = run_stage1c(
            args.image,
            fewshot_image_path=args.fewshot,
            provider=provider,
        )
        save_stage1c(stage1c_result, run_dir / "stage1c.json", include_raw=args.include_vlm_raw)
    finally:
        provider.unload()

    log.info(f"Stage 1c zones = {len(stage1c_result.get('zones_aggregated', []))}")

    # Stage 1d — Constraint solver
    log.info("===== Stage 1d: constraint solver =====")
    stage1d_result = run_stage1d(stage1c_result, str_polygons, ocr_entries, args.image)
    save_stage1d(stage1d_result, run_dir / "stage1d.json")

    # Convert to validator schema
    candidate = _hybrid_to_final_schema(stage1d_result)
    (run_dir / "candidate.json").write_text(
        json.dumps(candidate, ensure_ascii=False, indent=2)
    )

    # Stage 5 validator (sanity)
    log.info("===== Stage 5: validator =====")
    final = run_stage5(candidate, base)
    save_final(final, run_dir / "final.json")

    # Visual
    log.info("===== Visual: before/after =====")
    visual_dir = run_dir / "visual"
    visual_path = visual_dir / f"before_after_{args.image.stem}.png"
    try:
        render_visual(args.image, base, final, visual_path)
        log.info(f"visual → {visual_path}")
    except Exception as e:  # noqa: BLE001
        log.warning(f"visual render fail: {e}")

    # Summary
    log.info("===== DONE (hybrid) =====")
    n_zones = len(final.get("zones", []))
    n_changed = sum(
        1 for z in final.get("zones", [])
        if (z.get("label") or {}).get("source") not in ("base",)
    )
    log.info(f"zones={n_zones} non_base_label={n_changed}")
    log.info(f"결과: {run_dir}")
    return 0


def _run_refine(args, base, run_dir, log) -> int:
    """v1 refine (기존 per-zone)."""
    if args.skip_vlm:
        log.info("--skip-vlm — Stage 1 만 완료")
        return 0

    log.info("===== Stage 2: VLM 5-pass per-zone =====")
    runner = VLMRunner()
    try:
        vlm = run_stage2(args.image, base, runner)
        save_vlm_proposal(vlm, run_dir / "vlm_proposal.json", include_raw=args.include_vlm_raw)
    finally:
        runner.unload()

    if args.skip_gemini:
        log.info("--skip-gemini — Stage 3 skip")
        gemini = {"image_path": str(args.image), "model": None, "reviews": []}
    else:
        log.info("===== Stage 3: Gemini review =====")
        gemini = run_stage3(args.image, base, vlm)
    save_gemini_review(gemini, run_dir / "gemini_review.json")

    log.info("===== Stage 4: applier =====")
    candidate = run_stage4(base, vlm, gemini, DEFAULT_CONFIG)
    save_candidate(candidate, run_dir / "candidate.json")

    log.info("===== Stage 5: validator =====")
    final = run_stage5(candidate, base)
    save_final(final, run_dir / "final.json")

    log.info("===== Visual =====")
    visual_dir = run_dir / "visual"
    visual_path = visual_dir / f"before_after_{args.image.stem}.png"
    try:
        render_visual(args.image, base, final, visual_path)
    except Exception as e:  # noqa: BLE001
        log.warning(f"visual render fail: {e}")

    log.info("===== DONE (refine) =====")
    n_zones = len(final.get("zones", []))
    n_changed = sum(
        1 for z in final.get("zones", [])
        if (z.get("label") or {}).get("source") in ("vlm", "gemini")
    )
    log.info(f"zones={n_zones} label_changed={n_changed}")
    log.info(f"결과: {run_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
