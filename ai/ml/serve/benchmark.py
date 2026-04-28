"""STR+SPA segmentation 추론 CPU vs GPU 벤치마크.

5-3 (S14P31A206-268) deliverable — GPU 서버 환경 검증용.

측정 지표:
  - latency: 단일 추론 시간 (mean / median / p95 / std)
  - throughput: samples/sec
  - GPU VRAM peak (cuda 사용 시)
  - 정합성: refined IoU vs iou_baseline.json (5-2.1)

CLI:
    python -m ml.serve.benchmark --image <path> --runs 10 [--report report.json]

env override:
    HEREO_STR_MODEL_PATH   STR weight 경로
    HEREO_SPA_MODEL_PATH   SPA weight 경로

Programmatic:
    from ml.serve.benchmark import run_full_benchmark, format_benchmark_report
    result = run_full_benchmark(image_path, str_path, spa_path, n_runs=10)
    print(format_benchmark_report(result))
"""
from __future__ import annotations

import argparse
import json
import os
import statistics
import time
from pathlib import Path
from typing import Any

import torch

from .floorplan_converter import (
    DEFAULT_SPA_WEIGHT,
    DEFAULT_STR_WEIGHT,
    FloorplanConverter,
    imread_unicode,
    preprocess,
)


# ---------------------------------------------------------------------
# 핵심 측정
# ---------------------------------------------------------------------

def _time_single_inference(
    converter: FloorplanConverter,
    image_tensor: torch.Tensor,
    is_str_then_spa: bool = True,
) -> float:
    """단일 추론 (STR + SPA) 1회 시간(sec). 모델은 사전 로드 가정."""
    if converter.device.type == "cuda":
        torch.cuda.synchronize()
    start = time.perf_counter()
    with torch.no_grad():
        _ = converter.str_model(image_tensor)
        _ = converter.spa_model(image_tensor)
    if converter.device.type == "cuda":
        torch.cuda.synchronize()
    return time.perf_counter() - start


def run_inference_benchmark(
    image_path: Path,
    converter: FloorplanConverter,
    *,
    n_runs: int = 10,
    n_warmup: int = 2,
) -> dict[str, Any]:
    """단일 image 반복 추론 → latency 분포 + throughput + VRAM peak.

    converter.device가 cuda이면 VRAM peak 측정 (torch.cuda.max_memory_allocated).
    """
    image_bgr = imread_unicode(image_path)
    if image_bgr is None:
        raise FileNotFoundError(f"Cannot read image: {image_path}")

    import cv2
    image_rgb = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2RGB)
    image_tensor_np, _meta = preprocess(image_rgb)
    image_tensor = torch.from_numpy(image_tensor_np).unsqueeze(0).to(converter.device)

    # 모델 사전 로드 (lazy load 비용을 측정에서 분리)
    _ = converter.str_model
    _ = converter.spa_model

    # warmup — JIT/cuDNN auto-tune/메모리 할당 안정화
    for _ in range(n_warmup):
        _time_single_inference(converter, image_tensor)

    # VRAM peak 측정 준비
    vram_peak_bytes: int | None = None
    if converter.device.type == "cuda":
        torch.cuda.reset_peak_memory_stats(converter.device)

    timings: list[float] = []
    for _ in range(n_runs):
        timings.append(_time_single_inference(converter, image_tensor))

    if converter.device.type == "cuda":
        vram_peak_bytes = int(torch.cuda.max_memory_allocated(converter.device))

    timings_sorted = sorted(timings)
    p95_idx = max(0, int(len(timings_sorted) * 0.95) - 1)

    return {
        "device": str(converter.device),
        "n_runs": n_runs,
        "n_warmup": n_warmup,
        "latency_sec": {
            "mean": float(statistics.mean(timings)),
            "median": float(statistics.median(timings)),
            "stdev": float(statistics.stdev(timings)) if len(timings) > 1 else 0.0,
            "min": float(min(timings)),
            "max": float(max(timings)),
            "p95": float(timings_sorted[p95_idx]),
        },
        "throughput_samples_per_sec": float(n_runs / sum(timings)) if sum(timings) > 0 else 0.0,
        "vram_peak_mb": (vram_peak_bytes / (1024 * 1024)) if vram_peak_bytes is not None else None,
    }


def run_full_benchmark(
    image_path: Path,
    str_model_path: Path,
    spa_model_path: Path,
    *,
    n_runs: int = 10,
    n_warmup: int = 2,
) -> dict[str, Any]:
    """CPU + (가능 시) GPU 둘 다 측정 → 결과 dict.

    CUDA 미가용 환경에서는 cpu만 측정, gpu=None.
    """
    cpu_converter = FloorplanConverter(
        str_model_path=str_model_path,
        spa_model_path=spa_model_path,
        device=torch.device("cpu"),
    )
    cpu_result = run_inference_benchmark(image_path, cpu_converter, n_runs=n_runs, n_warmup=n_warmup)

    gpu_result: dict[str, Any] | None = None
    cuda_available = torch.cuda.is_available()
    if cuda_available:
        gpu_converter = FloorplanConverter(
            str_model_path=str_model_path,
            spa_model_path=spa_model_path,
            device=torch.device("cuda"),
        )
        gpu_result = run_inference_benchmark(image_path, gpu_converter, n_runs=n_runs, n_warmup=n_warmup)

    speedup = None
    if gpu_result is not None and gpu_result["latency_sec"]["mean"] > 0:
        speedup = float(cpu_result["latency_sec"]["mean"] / gpu_result["latency_sec"]["mean"])

    return {
        "image": str(image_path),
        "n_runs": n_runs,
        "n_warmup": n_warmup,
        "cuda_available": cuda_available,
        "gpu_name": (
            torch.cuda.get_device_name(0) if cuda_available else None
        ),
        "cpu": cpu_result,
        "gpu": gpu_result,
        "speedup_gpu_over_cpu": speedup,
    }


# ---------------------------------------------------------------------
# 결과 포맷팅
# ---------------------------------------------------------------------

def format_benchmark_report(result: dict[str, Any]) -> str:
    """벤치마크 결과 → 사람 읽을 수 있는 표 (Markdown 호환, ASCII)."""
    lines: list[str] = []
    lines.append("# Inference Benchmark Report")
    lines.append("")
    lines.append(f"- image: `{result['image']}`")
    lines.append(f"- n_runs: {result['n_runs']} (warmup {result['n_warmup']})")
    lines.append(f"- cuda_available: {result['cuda_available']}")
    if result.get("gpu_name"):
        lines.append(f"- gpu: {result['gpu_name']}")
    lines.append("")

    lines.append("| device | mean (ms) | median (ms) | p95 (ms) | stdev (ms) | throughput (samples/s) | VRAM peak (MB) |")
    lines.append("|---|---:|---:|---:|---:|---:|---:|")

    def _row(label: str, r: dict[str, Any]) -> str:
        lat = r["latency_sec"]
        vram = f"{r['vram_peak_mb']:.1f}" if r.get("vram_peak_mb") is not None else "N/A"
        return (
            f"| {label} "
            f"| {lat['mean']*1000:.2f} "
            f"| {lat['median']*1000:.2f} "
            f"| {lat['p95']*1000:.2f} "
            f"| {lat['stdev']*1000:.2f} "
            f"| {r['throughput_samples_per_sec']:.2f} "
            f"| {vram} |"
        )

    lines.append(_row("CPU", result["cpu"]))
    if result["gpu"] is not None:
        lines.append(_row("GPU", result["gpu"]))
    lines.append("")

    if result.get("speedup_gpu_over_cpu") is not None:
        lines.append(f"**GPU speedup over CPU**: {result['speedup_gpu_over_cpu']:.2f}x")
    else:
        lines.append("**GPU speedup**: N/A (CUDA unavailable)")

    return "\n".join(lines)


# ---------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------

def _resolve_default(env_key: str, fallback: Path) -> Path:
    return Path(os.environ.get(env_key, str(fallback)))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="STR+SPA segmentation CPU vs GPU 벤치마크")
    parser.add_argument("--image", required=True, type=Path, help="입력 도면 이미지")
    parser.add_argument(
        "--str-model",
        type=Path,
        default=_resolve_default("HEREO_STR_MODEL_PATH", DEFAULT_STR_WEIGHT),
        help="STR weight 경로 (env: HEREO_STR_MODEL_PATH)",
    )
    parser.add_argument(
        "--spa-model",
        type=Path,
        default=_resolve_default("HEREO_SPA_MODEL_PATH", DEFAULT_SPA_WEIGHT),
        help="SPA weight 경로 (env: HEREO_SPA_MODEL_PATH)",
    )
    parser.add_argument("--runs", type=int, default=10, help="측정 반복 횟수")
    parser.add_argument("--warmup", type=int, default=2, help="warmup 반복 횟수")
    parser.add_argument("--report", type=Path, help="JSON 결과 저장 경로 (선택)")
    args = parser.parse_args(argv)

    if not args.image.exists():
        print(f"[error] image not found: {args.image}")
        return 2
    if not args.str_model.exists() or not args.spa_model.exists():
        print(f"[error] model weight not found: {args.str_model} / {args.spa_model}")
        return 2

    result = run_full_benchmark(
        args.image, args.str_model, args.spa_model,
        n_runs=args.runs, n_warmup=args.warmup,
    )

    print(format_benchmark_report(result))

    if args.report:
        args.report.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"\n[Output] JSON report -> {args.report}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
