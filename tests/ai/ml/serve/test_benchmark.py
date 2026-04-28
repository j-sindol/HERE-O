"""benchmark.py 단위 테스트 — format_benchmark_report 결과 dict 구조 검증.

run_full_benchmark는 모델 weight + sample 도면 필요 (auto-skip 패턴).
"""
from __future__ import annotations

from pathlib import Path

from ml.serve.benchmark import (
    format_benchmark_report,
    run_full_benchmark,
    run_inference_benchmark,
)
from ml.serve.floorplan_converter import FloorplanConverter


def test_format_benchmark_report_cpu_only():
    """gpu=None 입력 — CPU 행만 표에 포함 + speedup N/A."""
    fake_result = {
        "image": "/tmp/x.png",
        "n_runs": 5,
        "n_warmup": 1,
        "cuda_available": False,
        "gpu_name": None,
        "cpu": {
            "device": "cpu",
            "n_runs": 5,
            "n_warmup": 1,
            "latency_sec": {
                "mean": 0.5, "median": 0.49, "stdev": 0.01,
                "min": 0.48, "max": 0.52, "p95": 0.51,
            },
            "throughput_samples_per_sec": 2.0,
            "vram_peak_mb": None,
        },
        "gpu": None,
        "speedup_gpu_over_cpu": None,
    }
    report = format_benchmark_report(fake_result)
    assert "Inference Benchmark Report" in report
    assert "| CPU |" in report
    assert "| GPU |" not in report
    assert "speedup**: N/A" in report
    # ASCII only — cp949 호환
    for ch in ("✅", "❌", "⚠"):
        assert ch not in report


def test_format_benchmark_report_with_gpu():
    """gpu 결과 있음 — speedup 계산 + VRAM MB 표시."""
    fake_result = {
        "image": "/tmp/x.png",
        "n_runs": 10,
        "n_warmup": 2,
        "cuda_available": True,
        "gpu_name": "Tesla V100-SXM2-32GB",
        "cpu": {
            "device": "cpu", "n_runs": 10, "n_warmup": 2,
            "latency_sec": {
                "mean": 0.400, "median": 0.395, "stdev": 0.010,
                "min": 0.380, "max": 0.420, "p95": 0.415,
            },
            "throughput_samples_per_sec": 2.5,
            "vram_peak_mb": None,
        },
        "gpu": {
            "device": "cuda:0", "n_runs": 10, "n_warmup": 2,
            "latency_sec": {
                "mean": 0.025, "median": 0.024, "stdev": 0.002,
                "min": 0.022, "max": 0.030, "p95": 0.028,
            },
            "throughput_samples_per_sec": 40.0,
            "vram_peak_mb": 1240.5,
        },
        "speedup_gpu_over_cpu": 16.0,
    }
    report = format_benchmark_report(fake_result)
    assert "| CPU |" in report and "| GPU |" in report
    assert "16.00x" in report
    assert "1240.5" in report
    assert "Tesla V100" in report


# ---- 실 모델 + sample 필요 테스트 (auto-skip) ----


def test_run_inference_benchmark_cpu_smoke(
    converter: FloorplanConverter,
    sample_image_path: Path,
):
    """CPU 단일 추론 벤치마크 — 결과 dict 구조 + 양수 latency."""
    import torch
    cpu_converter = FloorplanConverter(
        str_model_path=converter.str_model_path,
        spa_model_path=converter.spa_model_path,
        device=torch.device("cpu"),
    )
    result = run_inference_benchmark(
        sample_image_path, cpu_converter, n_runs=2, n_warmup=1,
    )
    assert result["device"] == "cpu"
    assert result["n_runs"] == 2
    assert result["latency_sec"]["mean"] > 0
    assert result["latency_sec"]["median"] > 0
    assert result["throughput_samples_per_sec"] > 0
    assert result["vram_peak_mb"] is None  # cpu mode


def test_run_full_benchmark_returns_structure(
    str_model_path: Path,
    spa_model_path: Path,
    sample_image_path: Path,
):
    """run_full_benchmark — CPU 결과는 항상, GPU는 가용 시만."""
    import torch
    result = run_full_benchmark(
        sample_image_path, str_model_path, spa_model_path,
        n_runs=2, n_warmup=1,
    )
    assert result["image"] == str(sample_image_path)
    assert result["n_runs"] == 2
    assert result["cpu"]["device"] == "cpu"
    assert result["cpu"]["latency_sec"]["mean"] > 0

    if torch.cuda.is_available():
        assert result["gpu"] is not None
        assert result["gpu"]["device"].startswith("cuda")
        assert result["speedup_gpu_over_cpu"] is not None
        assert result["speedup_gpu_over_cpu"] > 0
    else:
        assert result["gpu"] is None
        assert result["speedup_gpu_over_cpu"] is None


def test_format_then_parse_keeps_key_metrics(
    str_model_path: Path,
    spa_model_path: Path,
    sample_image_path: Path,
):
    """run_full_benchmark + format_benchmark_report 통합 — 핵심 metric 표에 포함 확인."""
    result = run_full_benchmark(
        sample_image_path, str_model_path, spa_model_path,
        n_runs=2, n_warmup=1,
    )
    report = format_benchmark_report(result)
    cpu_mean_ms = result["cpu"]["latency_sec"]["mean"] * 1000
    # 표 안에 CPU 평균 latency가 ms 단위로 포함됨
    assert f"{cpu_mean_ms:.2f}" in report
