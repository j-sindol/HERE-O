"""5-4.3 internal whitespace split — 실 sample 진단 CLI.

목적:
    refine_region_by_internal_whitespace가 실 sample에서 split을 reject하면
    어느 guard(gap / density / area) 때문인지 수치로 확인하는 도구.
    추측 튜닝 대신 데이터 기반 임계 조정용. BE pipeline에서는 호출하지 않음.

사용:
    cd ai
    uv run python -m ml.serve.diagnose_preview_split \\
        --image "<path>/DEH_FP_STR_189546632.png" \\
        --out "<evidence_dir>/DEH_diagnostic.json"

출력:
    JSON 파일 + stdout 표 (region별 H/V split 후보 + decision).
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from .floorplan_converter import (
    DEFAULT_SPA_WEIGHT,
    DEFAULT_STR_WEIGHT,
    FloorplanConverter,
)
from .preview_assigner import assign_polygons_to_regions
from .preview_split import (
    diagnose_internal_whitespace,
    split_by_anchor,
    split_by_whitespace,
    split_single_region,
)


def _detect_initial(original_shape, str_polygons, spa_polygons):
    a_result = split_by_anchor(spa_polygons)
    if a_result is not None:
        return a_result
    c_result = split_by_whitespace(original_shape, str_polygons, spa_polygons)
    if c_result is not None:
        return c_result
    return split_single_region(original_shape)


def _print_summary(payload: dict) -> None:
    print(
        f"\n[{Path(payload['image']).name}] split={payload['split_algorithm']} "
        f"initial_regions={payload['initial_region_count']}"
    )
    for diag in payload["regions"]:
        i = diag["region_index"]
        bbox = diag.get("bbox", [])
        bw = diag.get("bbox_w", 0)
        bh = diag.get("bbox_h", 0)
        pcount = diag.get("polygon_count", 0)
        total_px = diag.get("total_mask_pixels", 0)
        any_pass = diag.get("split_would_pass", False)
        verdict = "WOULD_SPLIT" if any_pass else "WOULD_KEEP"
        print(
            f"\n--- region_{i} bbox=[{int(bbox[0])},{int(bbox[1])},{int(bbox[2])},{int(bbox[3])}] "
            f"{bw}x{bh} polys={pcount} total_px={total_px} -> {verdict}"
        )
        if "skipped" in diag:
            print(f"    skipped: {diag['skipped']}")
            continue
        for c in diag.get("horizontal_candidates", []):
            print(
                f"    H-cand y=[{c['gap_y_start']},{c['gap_y_end']}] "
                f"len={c['gap_length_px']}px ({c['gap_length_ratio']:.1%}) "
                f"u_dens={c['upper_density']:.1%} l_dens={c['lower_density']:.1%} "
                f"u_area={c['upper_area_ratio']:.1%} l_area={c['lower_area_ratio']:.1%} "
                f"-> {c['decision']}"
            )
        for c in diag.get("vertical_candidates", []):
            print(
                f"    V-cand x=[{c['gap_x_start']},{c['gap_x_end']}] "
                f"len={c['gap_length_px']}px ({c['gap_length_ratio']:.1%}) "
                f"l_dens={c['left_density']:.1%} r_dens={c['right_density']:.1%} "
                f"l_area={c['left_area_ratio']:.1%} r_area={c['right_area_ratio']:.1%} "
                f"-> {c['decision']}"
            )


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(
        description="5-4.3 internal whitespace split diagnostic — 실 sample용 수치 진단"
    )
    p.add_argument("--image", "-i", required=True, type=Path)
    p.add_argument(
        "--out",
        "-o",
        type=Path,
        default=Path("outputs/preview_split_diagnostic.json"),
        help="진단 결과 JSON 저장 경로",
    )
    p.add_argument("--str-model", type=Path, default=DEFAULT_STR_WEIGHT)
    p.add_argument("--spa-model", type=Path, default=DEFAULT_SPA_WEIGHT)
    args = p.parse_args(argv)

    converter = FloorplanConverter(
        str_model_path=args.str_model,
        spa_model_path=args.spa_model,
    )
    convert_result = converter.convert(args.image)
    original_shape = convert_result["original_shape"]
    str_polys = convert_result["STR"]["polygons"]
    spa_polys = convert_result["SPA"]["polygons"]

    initial_bboxes, algorithm = _detect_initial(original_shape, str_polys, spa_polys)
    polygons_dict = {"STR": str_polys, "SPA": spa_polys}
    region_polys_list = assign_polygons_to_regions(polygons_dict, initial_bboxes)

    diagnostics: list[dict] = []
    for i, (bbox, region_polys) in enumerate(zip(initial_bboxes, region_polys_list)):
        flat = list(region_polys.get("STR", [])) + list(region_polys.get("SPA", []))
        diag = diagnose_internal_whitespace(bbox, flat, original_shape)
        diag["region_index"] = i
        diagnostics.append(diag)

    payload = {
        "image": str(args.image),
        "original_shape": list(original_shape),
        "split_algorithm": algorithm,
        "initial_region_count": len(initial_bboxes),
        "spa_class_counts": {
            cls: sum(1 for p in spa_polys if p.get("class_name") == cls)
            for cls in ("living_room", "kitchen", "entrance", "bathroom", "bedroom")
        },
        "regions": diagnostics,
    }

    args.out.parent.mkdir(parents=True, exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2, ensure_ascii=False)
    _print_summary(payload)
    print(f"\n[diagnostic] -> {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
