"""저장된 STR/SPA mask로부터 polygon 재구성 + IoU 검증.

이전 프로토타입의 floorplan-ai/verify_polygons.py를 마이그레이션
(import 경로만 ai/ml/serve 기준으로 변경).

사용:
    cd ai
    uv run python -m ml.serve.verify_polygons --sample <stem> --out <dir>
"""
from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path

import cv2
import numpy as np

from .polygon_utils import extract_polygons, render_mask_from_polygons


STR_CLASS_NAMES: dict[int, str] = {1: "door", 2: "window", 3: "wall"}
SPA_CLASS_NAMES: dict[int, str] = {
    1: "multipurpose",
    2: "elevator_hall",
    3: "stairs",
    4: "living_room",
    5: "bedroom",
    6: "kitchen",
    7: "entrance",
    8: "balcony",
    9: "bathroom",
    10: "utility",
    11: "dressroom",
    12: "other",
    13: "elevator",
}


def imread_unicode(path: str | Path, flags: int = cv2.IMREAD_COLOR) -> np.ndarray | None:
    arr = np.fromfile(str(path), dtype=np.uint8)
    if arr.size == 0:
        return None
    return cv2.imdecode(arr, flags)


def imwrite_unicode(path: str | Path, image: np.ndarray) -> bool:
    ext = Path(path).suffix
    ok, buffer = cv2.imencode(ext, image)
    if ok:
        buffer.tofile(str(path))
    return bool(ok)


def decode_scaled_mask(mask_image: np.ndarray, class_names: dict[int, str]) -> np.ndarray:
    decoded = np.zeros_like(mask_image, dtype=np.uint8)
    scale_value = 255 // max(class_names.keys())
    for value in np.unique(mask_image):
        if value == 0:
            continue
        decoded[mask_image == value] = value // scale_value
    return decoded


def compute_iou(gt_mask: np.ndarray, pred_mask: np.ndarray, class_id: int) -> float:
    """class_id의 IoU.

    양쪽 mask 모두에서 해당 class가 부재(union==0)일 경우 NaN 반환.
    이전 동작(1.0 반환)은 평균 IoU를 부풀려 검증 신뢰도를 떨어뜨림.
    caller는 np.nanmean / np.isnan 으로 부재 클래스를 평균에서 제외.
    """
    gt_pixels = gt_mask == class_id
    pred_pixels = pred_mask == class_id
    intersection = np.logical_and(gt_pixels, pred_pixels).sum()
    union = np.logical_or(gt_pixels, pred_pixels).sum()
    if union == 0:
        return float("nan")
    return float(intersection / union)


def draw_diff_image(gt_mask: np.ndarray, pred_mask: np.ndarray) -> np.ndarray:
    diff = np.zeros((*gt_mask.shape, 3), dtype=np.uint8)
    match = np.logical_and(gt_mask > 0, gt_mask == pred_mask)
    gt_only = np.logical_and(gt_mask > 0, pred_mask == 0)
    pred_only = np.logical_and(gt_mask == 0, pred_mask > 0)
    diff[match] = (255, 255, 255)
    diff[gt_only] = (0, 255, 0)
    diff[pred_only] = (0, 0, 255)
    return diff


def summarize_polygons(title: str, polygons: list[dict]) -> None:
    print(f"\n[{title}] polygon_count = {len(polygons)}")
    counts = Counter(polygon["class_name"] for polygon in polygons)
    for class_name, count in counts.most_common():
        print(f"  {class_name}: {count}")


def rebuild(sample_stem: str, output_dir: Path) -> dict:
    """sample_stem의 mask 결과로부터 polygon 재구성 + IoU 측정. 결과 dict 리턴."""
    json_path = output_dir / f"{sample_stem}_polygons.json"
    str_mask_path = output_dir / f"{sample_stem}_STR_mask.png"
    spa_mask_path = output_dir / f"{sample_stem}_SPA_mask.png"

    with json_path.open("r", encoding="utf-8") as file:
        current_data = json.load(file)

    original_height, original_width = current_data["original_shape"][:2]
    str_mask_scaled = imread_unicode(str(str_mask_path), cv2.IMREAD_GRAYSCALE)
    spa_mask_scaled = imread_unicode(str(spa_mask_path), cv2.IMREAD_GRAYSCALE)
    str_mask = decode_scaled_mask(str_mask_scaled, STR_CLASS_NAMES)
    spa_mask = decode_scaled_mask(spa_mask_scaled, SPA_CLASS_NAMES)

    rebuilt_str_polygons = extract_polygons(str_mask, STR_CLASS_NAMES, is_str=True)
    rebuilt_spa_polygons = extract_polygons(spa_mask, SPA_CLASS_NAMES, is_str=False)

    summarize_polygons("STR", rebuilt_str_polygons)
    summarize_polygons("SPA", rebuilt_spa_polygons)

    rebuilt_str_mask = render_mask_from_polygons(rebuilt_str_polygons, original_height, original_width)
    rebuilt_spa_mask = render_mask_from_polygons(rebuilt_spa_polygons, original_height, original_width)

    iou_results: dict[str, dict[str, float]] = {"STR": {}, "SPA": {}}
    print("\nClass IoU")
    for class_id, class_name in STR_CLASS_NAMES.items():
        iou = compute_iou(str_mask, rebuilt_str_mask, class_id)
        if not np.isnan(iou):
            iou_results["STR"][class_name] = iou
            print(f"  STR {class_name:12s}: {iou:.4f}")
        else:
            print(f"  STR {class_name:12s}: N/A (absent)")
    for class_id, class_name in SPA_CLASS_NAMES.items():
        iou = compute_iou(spa_mask, rebuilt_spa_mask, class_id)
        if not np.isnan(iou):
            iou_results["SPA"][class_name] = iou
            print(f"  SPA {class_name:12s}: {iou:.4f}")

    str_diff_path = output_dir / f"VERIFY_{sample_stem}_STR_diff.png"
    spa_diff_path = output_dir / f"VERIFY_{sample_stem}_SPA_diff.png"
    imwrite_unicode(str(str_diff_path), draw_diff_image(str_mask, rebuilt_str_mask))
    imwrite_unicode(str(spa_diff_path), draw_diff_image(spa_mask, rebuilt_spa_mask))

    rebuilt_data = {
        "input": current_data["input"],
        "original_shape": current_data["original_shape"],
        "STR": {
            "inference_time_sec": current_data["STR"]["inference_time_sec"],
            "polygon_count": len(rebuilt_str_polygons),
            "polygons": rebuilt_str_polygons,
        },
        "SPA": {
            "inference_time_sec": current_data["SPA"]["inference_time_sec"],
            "polygon_count": len(rebuilt_spa_polygons),
            "polygons": rebuilt_spa_polygons,
        },
        "iou": iou_results,
    }
    clean_json_path = output_dir / f"{sample_stem}_polygons_clean.json"
    with clean_json_path.open("w", encoding="utf-8") as file:
        json.dump(rebuilt_data, file, ensure_ascii=False, indent=2)

    print(f"\n[Output] clean polygons -> {clean_json_path}")
    print(f"[Output] STR diff -> {str_diff_path}")
    print(f"[Output] SPA diff -> {spa_diff_path}")
    return rebuilt_data


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="STR/SPA polygon 재구성 + IoU 검증")
    parser.add_argument("--sample", required=True, help="output filename stem (예: APT_FP_STR_013947302)")
    parser.add_argument(
        "--out",
        default=str(Path(__file__).parent / "outputs"),
        help="결과 디렉토리 (floorplan_converter --out-dir와 동일)",
    )
    args = parser.parse_args(argv)
    rebuild(args.sample, Path(args.out))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
