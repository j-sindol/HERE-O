"""M4 도면 OCR 후보 3종 비교 벤치마크.

3 엔진(PaddleOCR/EasyOCR/OpenCV+morphology)을 동일 샘플 도면에 실행하여
처리 시간(ms) · 박스 검출 수 · 평균 신뢰도를 측정·표 출력한다.

사용:
    uv run python -m ml.models.m4_floorplan.benchmark \\
        --samples-dir ml/models/m4_floorplan/samples \\
        --out-csv ml/models/m4_floorplan/benchmark.csv \\
        --out-json ml/models/m4_floorplan/benchmark.json
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

from .base import FloorplanOCR, OCRResult


def collect_samples(samples_dir: Path) -> list[Path]:
    exts = ("*.png", "*.PNG", "*.jpg", "*.JPG", "*.jpeg")
    files: list[Path] = []
    for ext in exts:
        files.extend(samples_dir.glob(ext))
    return sorted(set(files))


def run_engine(engine: FloorplanOCR, image_paths: list[Path]) -> list[OCRResult]:
    results: list[OCRResult] = []
    for p in image_paths:
        try:
            r = engine.detect(p)
        except Exception as exc:  # noqa: BLE001 — 엔진별 다양한 예외 정상화
            sys.stderr.write(f"[{engine.name}] {p.name}: {type(exc).__name__}: {exc}\n")
            r = OCRResult(boxes=[], elapsed_ms=0.0, engine=engine.name)
        results.append(r)
    return results


def aggregate(samples: list[Path], engine_results: dict[str, list[OCRResult]]) -> list[dict]:
    rows: list[dict] = []
    for s_idx, sample in enumerate(samples):
        for engine_name, results in engine_results.items():
            r = results[s_idx]
            n_boxes = len(r.boxes)
            n_text = sum(1 for b in r.boxes if b.text.strip())
            avg_conf = (sum(b.confidence for b in r.boxes) / n_boxes) if n_boxes else 0.0
            rows.append(
                {
                    "sample": sample.name,
                    "engine": engine_name,
                    "elapsed_ms": round(r.elapsed_ms, 1),
                    "n_boxes": n_boxes,
                    "n_text_boxes": n_text,
                    "avg_conf": round(avg_conf, 3),
                }
            )
    return rows


def print_table(rows: list[dict]) -> None:
    headers = ["sample", "engine", "elapsed_ms", "n_boxes", "n_text_boxes", "avg_conf"]
    widths = [max(len(h), max((len(str(r[h])) for r in rows), default=0)) for h in headers]
    fmt = "  ".join(f"{{:<{w}}}" for w in widths)
    print(fmt.format(*headers))
    print("  ".join("-" * w for w in widths))
    for row in rows:
        print(fmt.format(*(str(row[h]) for h in headers)))


def build_engines(selected: list[str]) -> list[FloorplanOCR]:
    engines: list[FloorplanOCR] = []
    if "paddleocr" in selected:
        from .paddle_ocr import PaddleOCREngine

        engines.append(PaddleOCREngine(lang="korean"))
    if "easyocr" in selected:
        from .easy_ocr import EasyOCREngine

        engines.append(EasyOCREngine(langs=["ko", "en"]))
    if "opencv_morph" in selected:
        from .opencv_morph import OpenCVMorphEngine

        engines.append(OpenCVMorphEngine())
    return engines


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="M4 OCR 후보 3종 벤치마크")
    p.add_argument(
        "--samples-dir",
        type=Path,
        default=Path(__file__).parent / "samples",
        help="샘플 도면 디렉토리 (기본: m4_floorplan/samples)",
    )
    p.add_argument(
        "--engines",
        default="paddleocr,easyocr,opencv_morph",
        help="콤마 구분 엔진 이름 (paddleocr,easyocr,opencv_morph)",
    )
    p.add_argument("--out-csv", type=Path, default=None, help="결과 CSV 저장 경로")
    p.add_argument("--out-json", type=Path, default=None, help="결과 JSON 저장 경로")
    args = p.parse_args(argv)

    samples = collect_samples(args.samples_dir)
    if not samples:
        print(f"sample empty: {args.samples_dir}", file=sys.stderr)
        return 2

    selected = [e.strip() for e in args.engines.split(",") if e.strip()]
    engines = build_engines(selected)

    print("=== M4 OCR Benchmark ===")
    print(f"samples : {len(samples)} files ({args.samples_dir})")
    print(f"engines : {[e.name for e in engines]}")
    print()

    engine_results: dict[str, list[OCRResult]] = {}
    for engine in engines:
        print(f"[{engine.name}] running…", flush=True)
        engine_results[engine.name] = run_engine(engine, samples)

    print()
    rows = aggregate(samples, engine_results)
    print_table(rows)

    if args.out_csv:
        args.out_csv.parent.mkdir(parents=True, exist_ok=True)
        with open(args.out_csv, "w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
            w.writeheader()
            w.writerows(rows)
        print(f"\nCSV saved: {args.out_csv}")
    if args.out_json:
        args.out_json.parent.mkdir(parents=True, exist_ok=True)
        args.out_json.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"JSON saved: {args.out_json}")

    return 0


if __name__ == "__main__":
    sys.exit(main())
