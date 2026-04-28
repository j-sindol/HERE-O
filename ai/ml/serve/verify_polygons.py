"""저장된 STR/SPA mask로부터 polygon 재구성 + IoU 검증.

5-2 확장:
  - 단일 sample 평가(`evaluate_sample`)는 기본 비파괴(파일 미작성), `write_artifacts=True` 시
    diff PNG + clean JSON 생성.
  - Validation set 다수 sample 평가(`evaluate_set`) — 클래스별 mean/std/min/max/n 집계 +
    overall mean IoU 기반 threshold 게이트 + below_threshold_classes 경고.
  - Markdown 리포트 (`report_to_markdown`).
  - CLI 서브커맨드 `single` / `set` 도입 + 기존 `--sample <stem> --out <dir>` 호환 유지.

사용:
    cd ai

    # 단일 sample (기존 호환)
    uv run python -m ml.serve.verify_polygons --sample <stem> --out <dir>
    uv run python -m ml.serve.verify_polygons single --sample <stem> --out <dir> [--refine] [--write-artifacts]

    # Validation set
    uv run python -m ml.serve.verify_polygons set --samples-glob --out <dir> [--refine] [--threshold 0.8] [--report report.md]
    uv run python -m ml.serve.verify_polygons set --samples-file list.txt --out <dir>
    uv run python -m ml.serve.verify_polygons set --samples s1,s2,s3 --out <dir>
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

import cv2
import numpy as np

from .polygon_utils import extract_polygons, render_mask_from_polygons
from .refinement import refine_polygons


STR_CLASS_NAMES: dict[int, str] = {1: "door", 2: "window", 3: "wall"}

# 핵심 클래스 — overall mean이 통과해도 이 클래스 중 하나라도 임계 미달이면 FAIL.
# STR(구조) 핵심: wall/door/window — 도면 구조 + 배치 추천 정확도에 직결.
# SPA(공간)는 희소 클래스 표본 부족으로 과한 fail 위험 → 현재 제외.
DEFAULT_CRITICAL_CLASSES: frozenset[str] = frozenset({"STR.wall", "STR.door", "STR.window"})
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


# ---------------------------------------------------------------------
# I/O 헬퍼
# ---------------------------------------------------------------------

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


# ---------------------------------------------------------------------
# IoU & diff
# ---------------------------------------------------------------------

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


# ---------------------------------------------------------------------
# 평가 코어
# ---------------------------------------------------------------------

def _iou_dict(
    gt_mask: np.ndarray,
    rebuilt_mask: np.ndarray,
    class_names: dict[int, str],
) -> dict[str, float]:
    """class_names 순회 — NaN(부재 클래스)은 결과 dict에서 제외."""
    out: dict[str, float] = {}
    for class_id, class_name in class_names.items():
        iou = compute_iou(gt_mask, rebuilt_mask, class_id)
        if not np.isnan(iou):
            out[class_name] = iou
    return out


def evaluate_sample(
    sample_stem: str,
    output_dir: Path,
    *,
    refine: bool = False,
    refine_kwargs: dict | None = None,
    write_artifacts: bool = False,
) -> dict:
    """단일 sample mask 재구성 + IoU 측정. 기본 비파괴(파일 미작성).

    `refine=True` 시 `refinement.refine_polygons` 적용 후 mask 재렌더 → IoU 측정.
    `write_artifacts=True` 일 때만 diff PNG (`VERIFY_<stem>_<MODEL>_diff.png`) +
    clean JSON (`<stem>_polygons_clean.json`) 저장.

    반환:
      {
        "sample": str,
        "mode": "raw" | "refined",
        "STR": {class_name: iou, ...},   # NaN 제외
        "SPA": {class_name: iou, ...},
        "polygon_count_str": int,
        "polygon_count_spa": int,
      }
    """
    json_path = output_dir / f"{sample_stem}_polygons.json"
    str_mask_path = output_dir / f"{sample_stem}_STR_mask.png"
    spa_mask_path = output_dir / f"{sample_stem}_SPA_mask.png"

    with json_path.open("r", encoding="utf-8") as fp:
        current_data = json.load(fp)

    original_height, original_width = current_data["original_shape"][:2]
    str_mask_scaled = imread_unicode(str(str_mask_path), cv2.IMREAD_GRAYSCALE)
    spa_mask_scaled = imread_unicode(str(spa_mask_path), cv2.IMREAD_GRAYSCALE)
    str_mask = decode_scaled_mask(str_mask_scaled, STR_CLASS_NAMES)
    spa_mask = decode_scaled_mask(spa_mask_scaled, SPA_CLASS_NAMES)

    str_polygons = extract_polygons(str_mask, STR_CLASS_NAMES, is_str=True)
    spa_polygons = extract_polygons(spa_mask, SPA_CLASS_NAMES, is_str=False)

    mode = "raw"
    if refine:
        kwargs = refine_kwargs or {}
        str_polygons = refine_polygons(str_polygons, original_height, original_width, **kwargs)
        spa_polygons = refine_polygons(spa_polygons, original_height, original_width, **kwargs)
        mode = "refined"

    rebuilt_str_mask = render_mask_from_polygons(str_polygons, original_height, original_width)
    rebuilt_spa_mask = render_mask_from_polygons(spa_polygons, original_height, original_width)

    str_iou = _iou_dict(str_mask, rebuilt_str_mask, STR_CLASS_NAMES)
    spa_iou = _iou_dict(spa_mask, rebuilt_spa_mask, SPA_CLASS_NAMES)

    result: dict = {
        "sample": sample_stem,
        "mode": mode,
        "STR": str_iou,
        "SPA": spa_iou,
        "polygon_count_str": len(str_polygons),
        "polygon_count_spa": len(spa_polygons),
    }

    if write_artifacts:
        str_diff_path = output_dir / f"VERIFY_{sample_stem}_STR_diff.png"
        spa_diff_path = output_dir / f"VERIFY_{sample_stem}_SPA_diff.png"
        imwrite_unicode(str(str_diff_path), draw_diff_image(str_mask, rebuilt_str_mask))
        imwrite_unicode(str(spa_diff_path), draw_diff_image(spa_mask, rebuilt_spa_mask))

        rebuilt_data = {
            "input": current_data["input"],
            "original_shape": current_data["original_shape"],
            "mode": mode,
            "STR": {
                "inference_time_sec": current_data["STR"]["inference_time_sec"],
                "polygon_count": len(str_polygons),
                "polygons": str_polygons,
            },
            "SPA": {
                "inference_time_sec": current_data["SPA"]["inference_time_sec"],
                "polygon_count": len(spa_polygons),
                "polygons": spa_polygons,
            },
            "iou": {"STR": str_iou, "SPA": spa_iou},
        }
        clean_json_path = output_dir / f"{sample_stem}_polygons_clean.json"
        with clean_json_path.open("w", encoding="utf-8") as fp:
            json.dump(rebuilt_data, fp, ensure_ascii=False, indent=2)

        result["artifacts"] = {
            "str_diff": str(str_diff_path),
            "spa_diff": str(spa_diff_path),
            "clean_json": str(clean_json_path),
        }

    return result


def _aggregate_per_class(
    per_sample: list[dict],
    model_key: str,
    class_names: dict[int, str],
) -> dict[str, dict[str, float]]:
    """sample별 IoU 결과 → 클래스별 mean/std/min/max/n 집계 (NaN 자동 제외)."""
    summary: dict[str, dict[str, float]] = {}
    for class_name in class_names.values():
        values = [s[model_key].get(class_name, float("nan")) for s in per_sample]
        arr = np.array(values, dtype=np.float64)
        valid = arr[~np.isnan(arr)]
        if valid.size == 0:
            continue
        summary[class_name] = {
            "mean": float(np.mean(valid)),
            "std": float(np.std(valid, ddof=0)),
            "min": float(np.min(valid)),
            "max": float(np.max(valid)),
            "n": int(valid.size),
        }
    return summary


def evaluate_set(
    sample_stems: list[str],
    output_dir: Path,
    *,
    refine: bool = False,
    refine_kwargs: dict | None = None,
    threshold: float = 0.8,
    critical_classes: frozenset[str] | set[str] = DEFAULT_CRITICAL_CLASSES,
) -> dict:
    """다수 sample 평가 → 클래스별 집계 + overall mean IoU + critical class gate.

    threshold_pass = (overall_mean_iou >= threshold) AND (모든 critical class >= threshold).
    critical_classes는 "MODEL.class" 형식(예: "STR.wall"). 부재 클래스는 게이트에서 제외.
    critical 미달이 아닌 일반 클래스 미달은 below_threshold_classes 경고만 (게이트 X).

    critical_classes=frozenset() 으로 비활성화 가능 — overall만으로 게이트.
    """
    per_sample = [
        evaluate_sample(stem, output_dir, refine=refine, refine_kwargs=refine_kwargs)
        for stem in sample_stems
    ]

    summary = {
        "STR": _aggregate_per_class(per_sample, "STR", STR_CLASS_NAMES),
        "SPA": _aggregate_per_class(per_sample, "SPA", SPA_CLASS_NAMES),
    }

    all_ious: list[float] = []
    for sample in per_sample:
        all_ious.extend(sample["STR"].values())
        all_ious.extend(sample["SPA"].values())
    overall = float(np.nanmean(all_ious)) if all_ious else float("nan")

    # critical class gate
    critical_failures: list[str] = []
    for fq in critical_classes:
        if "." not in fq:
            continue
        model_key, cname = fq.split(".", 1)
        stats = summary.get(model_key, {}).get(cname)
        if stats is None:
            continue   # 부재 클래스 → critical 체크에서 제외
        if stats["mean"] < threshold:
            critical_failures.append(f"{fq}={stats['mean']:.4f}")

    # 일반 클래스 경고 — critical 미포함 항목만
    below: list[str] = []
    for model_key, classes in summary.items():
        for cname, stats in classes.items():
            fq = f"{model_key}.{cname}"
            if fq in critical_classes:
                continue   # critical로 이미 게이트 처리
            if stats["mean"] < threshold:
                below.append(f"{fq}={stats['mean']:.4f}")

    overall_ok = (not np.isnan(overall)) and overall >= threshold
    critical_ok = len(critical_failures) == 0

    return {
        "n_samples": len(sample_stems),
        "mode": "refined" if refine else "raw",
        "per_sample": per_sample,
        "summary": summary,
        "overall_mean_iou": overall,
        "threshold": threshold,
        "threshold_pass": overall_ok and critical_ok,
        "critical_failures": critical_failures,
        "below_threshold_classes": below,
    }


# ---------------------------------------------------------------------
# 리포트 (Markdown)
# ---------------------------------------------------------------------

def _format_mean_iou(values: list[float]) -> str:
    if not values:
        return "N/A"
    arr = np.array(values, dtype=np.float64)
    valid = arr[~np.isnan(arr)]
    if valid.size == 0:
        return "N/A"
    return f"{float(np.mean(valid)):.4f}"


def report_to_markdown(result: dict) -> str:
    """evaluate_set 결과 → Markdown 리포트 문자열.

    출력은 ASCII 전용([PASS]/[FAIL]/FAIL:/WARN:) — Windows 기본 콘솔(cp949) 호환.
    """
    lines: list[str] = []
    n = result["n_samples"]
    mode = result["mode"]
    overall = result["overall_mean_iou"]
    threshold = result["threshold"]
    status = "[PASS]" if result["threshold_pass"] else "[FAIL]"

    lines.append(f"# Validation IoU Report (mode={mode}, n={n})")
    lines.append("")
    overall_str = "N/A" if np.isnan(overall) else f"{overall:.4f}"
    lines.append(f"**Overall mean IoU**: {overall_str} / threshold {threshold:.2f} -> {status}")
    lines.append("")

    if result.get("critical_failures"):
        lines.append(
            f"FAIL: 핵심 클래스 임계 미달 (게이트 차단): {', '.join(result['critical_failures'])}"
        )
        lines.append("")
    if result["below_threshold_classes"]:
        lines.append(
            f"WARN: 임계 미달 (비핵심, 게이트 통과): {', '.join(result['below_threshold_classes'])}"
        )
        lines.append("")

    for model_key in ("STR", "SPA"):
        cls_summary = result["summary"].get(model_key, {})
        if not cls_summary:
            continue
        lines.append(f"## {model_key}")
        lines.append("")
        lines.append("| class | mean | std | min | max | n |")
        lines.append("|---|---|---|---|---|---|")
        for cname, stats in cls_summary.items():
            lines.append(
                f"| {cname} | {stats['mean']:.4f} | {stats['std']:.4f} "
                f"| {stats['min']:.4f} | {stats['max']:.4f} | {stats['n']} |"
            )
        lines.append("")

    lines.append("## Per-sample")
    lines.append("")
    lines.append("| sample | STR mean | SPA mean |")
    lines.append("|---|---|---|")
    for sample in result["per_sample"]:
        str_mean = _format_mean_iou(list(sample["STR"].values()))
        spa_mean = _format_mean_iou(list(sample["SPA"].values()))
        lines.append(f"| {sample['sample']} | {str_mean} | {spa_mean} |")
    lines.append("")

    return "\n".join(lines)


# ---------------------------------------------------------------------
# Sample 발견 헬퍼
# ---------------------------------------------------------------------

def discover_samples_from_glob(output_dir: Path, pattern: str = "*_polygons.json") -> list[str]:
    """output_dir에서 polygons.json 파일 → stem 추출. *_polygons_clean.json은 제외."""
    stems: list[str] = []
    suffix = "_polygons.json"
    clean_suffix = "_polygons_clean.json"
    for path in output_dir.glob(pattern):
        name = path.name
        if name.endswith(clean_suffix):
            continue
        if name.endswith(suffix):
            stems.append(name[: -len(suffix)])
    return sorted(stems)


def load_samples_from_file(file_path: Path) -> list[str]:
    return [
        line.strip()
        for line in file_path.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.strip().startswith("#")
    ]


# ---------------------------------------------------------------------
# 후방 호환 — 기존 rebuild()
# ---------------------------------------------------------------------

def rebuild(sample_stem: str, output_dir: Path) -> dict:
    """후방 호환 — evaluate_sample(write_artifacts=True) 호출 + 콘솔 IoU 출력.

    기존 코드/노트북에서 이 함수를 직접 import 한 케이스 보호.
    """
    result = evaluate_sample(sample_stem, output_dir, write_artifacts=True)
    summarize_polygons("STR", _polygons_for_summary(result, "STR"))
    summarize_polygons("SPA", _polygons_for_summary(result, "SPA"))

    print("\nClass IoU")
    for class_name, iou in result["STR"].items():
        print(f"  STR {class_name:12s}: {iou:.4f}")
    for class_name, iou in result["SPA"].items():
        print(f"  SPA {class_name:12s}: {iou:.4f}")

    artifacts = result.get("artifacts", {})
    if artifacts:
        print(f"\n[Output] clean polygons -> {artifacts['clean_json']}")
        print(f"[Output] STR diff -> {artifacts['str_diff']}")
        print(f"[Output] SPA diff -> {artifacts['spa_diff']}")
    return result


def _polygons_for_summary(result: dict, model_key: str) -> list[dict]:
    """summarize_polygons는 polygon list가 필요 — IoU dict에서 dummy entry 생성."""
    return [{"class_name": cn} for cn in result[model_key].keys()]


# ---------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------

def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="STR/SPA polygon 재구성 + IoU 검증")
    sub = parser.add_subparsers(dest="cmd", required=True)

    default_out = str(Path(__file__).parent / "outputs")

    p_single = sub.add_parser("single", help="단일 sample IoU 평가")
    p_single.add_argument("--sample", required=True, help="output filename stem")
    p_single.add_argument("--out", default=default_out, help="결과 디렉토리")
    p_single.add_argument("--refine", action="store_true", help="refinement 적용 후 IoU 측정")
    p_single.add_argument("--write-artifacts", action="store_true", help="diff PNG + clean JSON 저장")

    p_set = sub.add_parser("set", help="Validation set 다수 sample IoU 평가")
    grp = p_set.add_mutually_exclusive_group(required=True)
    grp.add_argument("--samples", help="comma-separated stems")
    grp.add_argument("--samples-file", help="텍스트 파일 (한 줄 한 stem, # 주석 허용)")
    grp.add_argument("--samples-glob", action="store_true",
                     help="--out 디렉토리의 *_polygons.json 자동 발견 (clean.json 제외)")
    p_set.add_argument("--out", default=default_out, help="결과 디렉토리")
    p_set.add_argument("--refine", action="store_true", help="refinement 적용 후 IoU 측정")
    p_set.add_argument("--threshold", type=float, default=0.8, help="overall mean IoU 임계")
    p_set.add_argument("--report", help="Markdown 리포트 출력 경로 (선택)")

    return parser


def main(argv: list[str] | None = None) -> int:
    raw_argv = sys.argv[1:] if argv is None else list(argv)

    # 후방 호환 — 첫 인자가 '--sample'/'--out'으로 시작하면 'single' 서브커맨드 선두 추가
    if raw_argv and raw_argv[0].startswith("--") and raw_argv[0] not in ("--help", "-h"):
        raw_argv = ["single", *raw_argv]

    parser = _build_parser()
    args = parser.parse_args(raw_argv)
    out_dir = Path(args.out)

    if args.cmd == "single":
        result = evaluate_sample(
            args.sample,
            out_dir,
            refine=args.refine,
            write_artifacts=args.write_artifacts,
        )
        print(f"\n[{result['sample']}] mode={result['mode']}")
        print(f"  polygon_count: STR={result['polygon_count_str']}, SPA={result['polygon_count_spa']}")
        print("  Class IoU:")
        for class_name, iou in result["STR"].items():
            print(f"    STR {class_name:12s}: {iou:.4f}")
        for class_name, iou in result["SPA"].items():
            print(f"    SPA {class_name:12s}: {iou:.4f}")
        return 0

    # set
    if args.samples_glob:
        stems = discover_samples_from_glob(out_dir)
    elif args.samples_file:
        stems = load_samples_from_file(Path(args.samples_file))
    else:
        stems = [s.strip() for s in args.samples.split(",") if s.strip()]

    if not stems:
        print("[error] sample stems가 비어있음", file=sys.stderr)
        return 2

    result = evaluate_set(stems, out_dir, refine=args.refine, threshold=args.threshold)
    md = report_to_markdown(result)
    print(md)

    if args.report:
        Path(args.report).write_text(md, encoding="utf-8")
        print(f"\n[Output] report -> {args.report}")

    return 0 if result["threshold_pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
