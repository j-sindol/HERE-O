"""정답 (answer_8F.png) vs 결과 (final.json) 정량 비교.

answer 이미지의 색깔 영역 → GT zones (bbox + dominant color).
final.json polygons → Pred zones (bbox).
IoU greedy 매칭 → 매칭 수, 평균 IoU, 누락 / false positive.

사용:
  python -m ml.serve.m5.eval_vs_answer \\
    --final ~/floorplan-runs/<run_id>/final.json \\
    --answer ~/floorplan-data/answer_8F.png \\
    --report ~/floorplan-runs/<run_id>/eval.md
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image


def _is_ignored_color(color: np.ndarray) -> bool:
    """배경/벽선/무채색 anti-alias 픽셀 제외."""
    color_i = color.astype(int)
    if bool(np.all(color_i >= 224)):  # 흰색 배경
        return True
    if bool(np.all(color_i <= 32)):  # 검정 벽선/텍스트
        return True
    if int(color_i.max() - color_i.min()) < 24:  # 회색 계열 noise
        return True
    return False


def _bbox_from_mask(mask: np.ndarray) -> list[int]:
    ys, xs = np.where(mask > 0)
    if len(xs) == 0:
        return [0, 0, 0, 0]
    return [int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())]


def _resize_mask(mask: np.ndarray, target_size: tuple[int, int] | None) -> np.ndarray:
    if target_size is None:
        return mask.astype(bool)
    target_w, target_h = target_size
    if mask.shape[:2] == (target_h, target_w):
        return mask.astype(bool)
    resized = cv2.resize(
        mask.astype(np.uint8),
        (target_w, target_h),
        interpolation=cv2.INTER_NEAREST,
    )
    return resized.astype(bool)


def extract_zones_from_answer(
    answer_image_path: Path,
    min_pixels: int = 1000,
    *,
    target_size: tuple[int, int] | None = None,
    quantize_step: int = 32,
    min_area_ratio: float = 0.005,
    max_bbox_area_ratio: float = 0.50,
    min_fill_ratio: float = 0.25,
) -> list[dict]:
    """answer 이미지의 색깔 영역 → GT zones.

    기존 방식은 같은 색 픽셀을 이미지 전체에서 한 bbox로 합쳐서 anti-aliasing
    noise가 거대한 GT zone으로 잡혔다. 색상별 connected component를 분리하고,
    answer 좌표계를 target_size(입력 도면 좌표계)로 맞춘 mask를 함께 보관한다.
    """
    img = np.array(Image.open(answer_image_path).convert("RGB"))
    H, W = img.shape[:2]

    if quantize_step <= 0:
        raise ValueError("quantize_step must be positive")

    img_q = (img // quantize_step) * quantize_step
    flat = img_q.reshape(-1, 3)
    unique_colors = np.unique(flat, axis=0)

    zones = []
    min_component_pixels = max(min_pixels, int(H * W * min_area_ratio))
    max_bbox_area = H * W * max_bbox_area_ratio

    for color in unique_colors:
        if _is_ignored_color(color):
            continue

        mask = np.all(img_q == color, axis=2).astype(np.uint8)
        n_labels, labels, stats, centroids = cv2.connectedComponentsWithStats(
            mask,
            connectivity=8,
        )

        for label_idx in range(1, n_labels):
            x, y, w, h, area = [int(v) for v in stats[label_idx]]
            if area < min_component_pixels:
                continue
            bbox_area = w * h
            if bbox_area <= 0 or bbox_area > max_bbox_area:
                continue
            fill_ratio = area / bbox_area
            if fill_ratio < min_fill_ratio:
                continue

            component = labels == label_idx
            target_mask = _resize_mask(component, target_size)
            bbox = _bbox_from_mask(target_mask)
            cx, cy = centroids[label_idx]
            if target_size is not None:
                sx = target_size[0] / W
                sy = target_size[1] / H
                centroid = [int(round(cx * sx)), int(round(cy * sy))]
            else:
                centroid = [int(round(cx)), int(round(cy))]

            zones.append({
                "color": [int(c) for c in color],
                "bbox": bbox,
                "bbox_answer": [x, y, x + w - 1, y + h - 1],
                "n_pixels": area,
                "bbox_fill_ratio": float(fill_ratio),
                "centroid": centroid,
                "mask": target_mask,
            })

    # 큰 zone 부터
    zones.sort(key=lambda z: -z["n_pixels"])
    return zones


def bbox_iou(a: list[float], b: list[float]) -> float:
    x1 = max(a[0], b[0])
    y1 = max(a[1], b[1])
    x2 = min(a[2], b[2])
    y2 = min(a[3], b[3])
    inter = max(0, x2 - x1) * max(0, y2 - y1)
    union = ((a[2] - a[0]) * (a[3] - a[1])
             + (b[2] - b[0]) * (b[3] - b[1]) - inter)
    return inter / union if union > 0 else 0.0


def polygon_to_bbox(polygon: list[list[int]]) -> list[int]:
    if not polygon:
        return [0, 0, 0, 0]
    xs = [p[0] for p in polygon]
    ys = [p[1] for p in polygon]
    return [min(xs), min(ys), max(xs), max(ys)]


def _infer_image_size(final_json: dict, pred_zones: list[dict]) -> tuple[int, int] | None:
    raw = final_json.get("image_size")
    if isinstance(raw, (list, tuple)) and len(raw) == 2:
        return (int(raw[0]), int(raw[1]))

    max_x = 0
    max_y = 0
    for zone in pred_zones:
        for x, y in zone.get("polygon") or []:
            max_x = max(max_x, int(round(x)))
            max_y = max(max_y, int(round(y)))
    if max_x > 0 and max_y > 0:
        return (max_x + 1, max_y + 1)
    return None


def rasterize_polygon(
    polygon: list[list[int | float]],
    image_size: tuple[int, int],
) -> np.ndarray:
    """polygon을 image_size=(W,H) bool mask로 rasterize."""
    width, height = image_size
    mask = np.zeros((height, width), dtype=np.uint8)
    if len(polygon) < 3:
        return mask.astype(bool)
    pts = np.array(polygon, dtype=np.float32)
    pts[:, 0] = np.clip(pts[:, 0], 0, width - 1)
    pts[:, 1] = np.clip(pts[:, 1], 0, height - 1)
    pts = np.round(pts).astype(np.int32)
    cv2.fillPoly(mask, [pts], 1)
    return mask.astype(bool)


def mask_iou(mask_a: np.ndarray, mask_b: np.ndarray) -> float:
    inter = np.logical_and(mask_a, mask_b).sum()
    union = np.logical_or(mask_a, mask_b).sum()
    return float(inter / union) if union > 0 else 0.0


def extract_predicted_zones(final_json: dict) -> list[dict]:
    """final.json zones → bbox + label list."""
    out = []
    for z in final_json.get("zones", []):
        polygon = (z.get("polygon") or {}).get("final") or []
        if len(polygon) < 3:
            continue
        label_obj = z.get("label") or {}
        label = label_obj.get("final") if isinstance(label_obj, dict) else label_obj
        out.append({
            "zone_id": z.get("zone_id") or z.get("id"),
            "label": label,
            "bbox": polygon_to_bbox(polygon),
            "polygon": polygon,
            "label_source": label_obj.get("source") if isinstance(label_obj, dict) else None,
        })
    return out


def evaluate(
    final: dict,
    gt_zones: list[dict],
    iou_threshold: float = 0.3,
    *,
    image_size: tuple[int, int] | None = None,
    metric: str = "mask",
) -> dict:
    pred = extract_predicted_zones(final)
    target_size = image_size or _infer_image_size(final, pred)

    use_mask_metric = metric == "mask" and target_size is not None
    if metric not in ("mask", "bbox"):
        raise ValueError("metric must be 'mask' or 'bbox'")

    pred_masks = []
    if use_mask_metric:
        pred_masks = [rasterize_polygon(p["polygon"], target_size) for p in pred]

    iou_matrix = np.zeros((len(gt_zones), len(pred)), dtype=np.float32)
    for gi, gt in enumerate(gt_zones):
        for pi, p in enumerate(pred):
            if use_mask_metric and "mask" in gt:
                iou_matrix[gi, pi] = mask_iou(gt["mask"], pred_masks[pi])
            else:
                iou_matrix[gi, pi] = bbox_iou(gt["bbox"], p["bbox"])

    matches = []
    if iou_matrix.size:
        try:
            from scipy.optimize import linear_sum_assignment

            gt_idx, pred_idx = linear_sum_assignment(-iou_matrix)
            pairs = zip(gt_idx.tolist(), pred_idx.tolist(), strict=False)
        except Exception:  # pragma: no cover - scipy 없는 환경 fallback
            used_pred: set[int] = set()
            greedy_pairs = []
            for gi in range(len(gt_zones)):
                best_pi = -1
                best_iou = 0.0
                for pi in range(len(pred)):
                    if pi in used_pred:
                        continue
                    iou = float(iou_matrix[gi, pi])
                    if iou > best_iou:
                        best_iou = iou
                        best_pi = pi
                if best_pi >= 0:
                    used_pred.add(best_pi)
                    greedy_pairs.append((gi, best_pi))
            pairs = greedy_pairs

        for gi, pi in pairs:
            iou = float(iou_matrix[gi, pi])
            if iou >= iou_threshold:
                matches.append({"gt_idx": int(gi), "pred_idx": int(pi), "iou": iou})

    unmatched_gt = [gi for gi in range(len(gt_zones)) if gi not in {m["gt_idx"] for m in matches}]
    used_pred = {m["pred_idx"] for m in matches}
    false_positives = [pi for pi in range(len(pred)) if pi not in used_pred]

    if matches:
        avg_iou = sum(m["iou"] for m in matches) / len(matches)
    else:
        avg_iou = 0.0

    return {
        "n_gt": len(gt_zones),
        "n_pred": len(pred),
        "n_matched": len(matches),
        "n_unmatched_gt": len(unmatched_gt),
        "n_false_positive": len(false_positives),
        "match_rate": len(matches) / len(gt_zones) if gt_zones else 0.0,
        "avg_iou_matched": avg_iou,
        "metric": "mask" if use_mask_metric else "bbox",
        "image_size": list(target_size) if target_size else None,
        "matches": [
            {
                "gt_idx": m["gt_idx"],
                "gt_color": gt_zones[m["gt_idx"]]["color"],
                "gt_bbox": gt_zones[m["gt_idx"]]["bbox"],
                "pred_idx": m["pred_idx"],
                "pred_label": pred[m["pred_idx"]]["label"],
                "pred_bbox": pred[m["pred_idx"]]["bbox"],
                "iou": m["iou"],
                "label_source": pred[m["pred_idx"]].get("label_source"),
            }
            for m in matches
        ],
        "unmatched_gt": [
            {
                "gt_idx": gi,
                "color": gt_zones[gi]["color"],
                "bbox": gt_zones[gi]["bbox"],
                "n_pixels": gt_zones[gi].get("n_pixels"),
            }
            for gi in unmatched_gt
        ],
        "false_positives": [
            {
                "pred_idx": pi,
                "zone_id": pred[pi]["zone_id"],
                "label": pred[pi]["label"],
                "bbox": pred[pi]["bbox"],
            }
            for pi in false_positives
        ],
    }


def report_markdown(eval_result: dict, gt_zones: list[dict], pred_zones: list[dict]) -> str:
    lines = []
    e = eval_result
    lines.append("# M5 Eval vs answer_8F\n")
    lines.append(f"- GT zones: **{e['n_gt']}**")
    lines.append(f"- Predicted: **{e['n_pred']}**")
    lines.append(f"- IoU metric: **{e.get('metric', 'bbox')}** target_size={e.get('image_size')}")
    lines.append(f"- 매칭: **{e['n_matched']}/{e['n_gt']}** ({e['match_rate']*100:.1f}%)")
    lines.append(f"- 평균 IoU (매칭): **{e['avg_iou_matched']:.3f}**")
    lines.append(f"- 누락: {e['n_unmatched_gt']}, False positive: {e['n_false_positive']}")
    lines.append("")
    lines.append("## Matched")
    lines.append("| GT idx | GT color | Pred label | Pred src | IoU |")
    lines.append("|---|---|---|---|---|")
    for m in e["matches"]:
        lines.append(
            f"| {m['gt_idx']} | RGB{tuple(m['gt_color'])} | {m['pred_label']} "
            f"| {m['label_source']} | {m['iou']:.3f} |"
        )
    if e["unmatched_gt"]:
        lines.append("\n## Unmatched GT (모델이 놓친 것)")
        for u in e["unmatched_gt"]:
            lines.append(f"- gt_idx {u['gt_idx']} RGB{tuple(u['color'])} bbox={u['bbox']}")
    if e["false_positives"]:
        lines.append("\n## False Positives (모델이 추가로 만든 것)")
        for f in e["false_positives"]:
            lines.append(f"- {f['zone_id']} '{f['label']}' bbox={f['bbox']}")
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--final", required=True, type=Path)
    ap.add_argument("--answer", required=True, type=Path)
    ap.add_argument("--report", type=Path, default=None)
    ap.add_argument("--image", type=Path, default=None,
                    help="입력 도면 PNG. answer 좌표계를 이 이미지 크기로 정렬.")
    ap.add_argument("--iou-threshold", type=float, default=0.3)
    ap.add_argument("--min-pixels", type=int, default=1000)
    ap.add_argument("--quantize-step", type=int, default=32)
    ap.add_argument("--min-area-ratio", type=float, default=0.005)
    ap.add_argument("--max-bbox-area-ratio", type=float, default=0.50)
    ap.add_argument("--min-fill-ratio", type=float, default=0.25)
    ap.add_argument("--metric", choices=["mask", "bbox"], default="mask")
    args = ap.parse_args(argv)

    if not args.final.exists():
        print(f"[ERROR] final.json not found: {args.final}", file=sys.stderr)
        return 1
    if not args.answer.exists():
        print(f"[ERROR] answer image not found: {args.answer}", file=sys.stderr)
        return 1
    if args.image is not None and not args.image.exists():
        print(f"[ERROR] image not found: {args.image}", file=sys.stderr)
        return 1

    final = json.loads(args.final.read_text(encoding="utf-8"))
    pred_zones = extract_predicted_zones(final)
    target_size = None
    if args.image is not None:
        target_size = Image.open(args.image).size
    elif isinstance(final.get("image_size"), list) and len(final["image_size"]) == 2:
        target_size = (int(final["image_size"][0]), int(final["image_size"][1]))

    gt_zones = extract_zones_from_answer(
        args.answer,
        min_pixels=args.min_pixels,
        target_size=target_size,
        quantize_step=args.quantize_step,
        min_area_ratio=args.min_area_ratio,
        max_bbox_area_ratio=args.max_bbox_area_ratio,
        min_fill_ratio=args.min_fill_ratio,
    )
    eval_result = evaluate(
        final,
        gt_zones,
        iou_threshold=args.iou_threshold,
        image_size=target_size,
        metric=args.metric,
    )

    print(json.dumps({
        "summary": {
            "n_gt": eval_result["n_gt"],
            "n_pred": eval_result["n_pred"],
            "n_matched": eval_result["n_matched"],
            "match_rate": eval_result["match_rate"],
            "avg_iou_matched": eval_result["avg_iou_matched"],
        }
    }, indent=2))

    md = report_markdown(eval_result, gt_zones, pred_zones)
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(md, encoding="utf-8")
        print(f"\n[report] {args.report}")
    else:
        print("\n" + md)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
