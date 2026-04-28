"""Mock vs Real CSI 3-way 비교 실행 스크립트 (Task 2-3.2 개선 검증 도구).

본 도구는 Task 2-3.2 real-like Mock CSI 시나리오 생성기 개선이 실제로 real CSI에
가까워졌는지 시각·수치로 확인하는 검증 유틸이다. **학습 데이터 검증 X.**

3-way 비교:
  - mock_basic_*    Task 2-3 기본 모드 (회귀 골든 마스터, 정규화 unit, 독립 subcarrier)
  - mock_real_like_* Task 2-3.2 개선 모드 (scale·corr·jitter·burst 도입)
  - real_*          NIST BreatheSmart + HuggingFace WIFI-CSI

usage:
  cd ai && uv run python -m ml.datasets.realism.compare

산출물 (reports/realism/, gitignored):
  - metrics_table.md         — 모든 세션 × 12 metric 비교
  - metrics_table.csv        — 동일 내용 CSV
  - mock_vs_real_summary.png — 4-패널 요약 (basic/real_like/real 색상 구분)
  - time_series_compare.png  — 시간축 amplitude 비교
  - fft_compare.png          — FFT 스펙트럼 비교
  - subcarrier_corr.png      — subcarrier × subcarrier 상관 heatmap
"""

from __future__ import annotations

import json
from pathlib import Path

import matplotlib
import matplotlib.pyplot as plt
import numpy as np

from ml.datasets.mock_generator import MockCSIGenerator
from ml.datasets.realism import EXTERNAL_DATA_ROOT, REPORTS_ROOT
from ml.datasets.realism.hf_loader import load_hf_session
from ml.datasets.realism.metrics import (
    BREATHING_BAND_HZ,
    CsiMetrics,
    compute_metrics,
)
from ml.datasets.realism.nist_loader import first_session_under

matplotlib.rcParams["font.family"] = "Malgun Gothic"
matplotlib.rcParams["axes.unicode_minus"] = False


# ---------- 데이터 로드 ----------

def load_mock_session(
    scenario: str,
    n_frames: int = 600,
    sample_rate_hz: float = 10.0,
    realism: str = "basic",
):
    """NIST와 동일한 sample rate(10Hz) + 600 frames(60s)로 mock 생성.

    realism="basic" (Task 2-3 회귀 골든) | "real_like" (Task 2-3.2 개선).
    """
    gen = MockCSIGenerator(
        sample_rate_hz=sample_rate_hz, seed=42, realism=realism  # type: ignore[arg-type]
    )
    frames = gen.generate(scenario, n_frames=n_frames)  # type: ignore[arg-type]
    amp = np.array([f.amplitude for f in frames])
    ts = np.array([f.timestamp_ms for f in frames]) / 1000.0
    return amp, ts - ts[0]


def collect_all_sessions() -> dict[str, tuple[np.ndarray, np.ndarray, float]]:
    """라벨 → (amplitude, timestamps_sec, expected_breath_freq_hz).

    3-way: basic mock × 4 + real_like mock × 4 + real (NIST + HF when available).
    """
    out: dict[str, tuple[np.ndarray, np.ndarray, float]] = {}

    # Mock 4 시나리오 × 2 realism 모드 (3-way 비교의 mock 절반)
    for realism in ("basic", "real_like"):
        for scenario in ("empty", "breathing", "motion", "env_noise"):
            amp, ts = load_mock_session(scenario, realism=realism)
            expected = 0.25 if scenario == "breathing" else 0.0
            out[f"mock_{realism}_{scenario}"] = (amp, ts, expected)

    # NIST BreathingPattern1 (config0001)
    nist_root = EXTERNAL_DATA_ROOT / "nist_breathesmart" / "extracted_sample" / "BreathingPattern1"
    if nist_root.exists():
        sess = first_session_under(nist_root)
        out["nist_breathing_p1"] = (
            sess.amplitude,
            sess.timestamps_sec - sess.timestamps_sec[0],
            sess.meta.breathing_freq_hz,
        )

    # HuggingFace label_00 / test_01 / dev1
    hf_root = EXTERNAL_DATA_ROOT / "hf_wifi_csi" / "id_person_01_label_00_test_01"
    hf_files = sorted(hf_root.glob("*.data")) if hf_root.exists() else []
    if hf_files:
        sess = load_hf_session(hf_files[0], label="hf_label00_test01_dev1")
        out["hf_label00_dev1"] = (sess.amplitude, sess.timestamps_sec, 0.0)

    return out


# ---------- 시각화 ----------

def _color_for(name: str) -> str:
    """3-way 색상 — basic mock(C0 파랑) / real_like mock(C1 주황) / real(C3 빨강)."""
    if name.startswith("mock_basic_"):
        return "C0"
    if name.startswith("mock_real_like_"):
        return "C1"
    return "C3"


# ---------- 3-way gap closure 산출 ----------

def _real_reference_metric(metrics: dict[str, CsiMetrics], attr: str) -> float | None:
    """real 세션 평균값 (NIST + HF). 없으면 None."""
    real_keys = [k for k in metrics if not k.startswith("mock_")]
    if not real_keys:
        return None
    return float(np.mean([getattr(metrics[k], attr) for k in real_keys]))


def write_gap_closure_table(metrics: dict[str, CsiMetrics], md_path: Path) -> None:
    """basic vs real_like의 real 거리 비교 표 (4 metric × 4 시나리오).

    각 metric에서 |basic - real_avg| vs |real_like - real_avg| 산출 →
    real_like가 더 작으면 ✅ 표기.
    """
    metrics_to_check = [
        "amp_mean",
        "amp_std",
        "subcarrier_corr_mean",
        "packet_interval_cv",
    ]
    rows = ["| scenario | metric | basic | real_like | real_avg | basic 거리 | real_like 거리 | improvement |",
            "|---|---|---|---|---|---|---|---|"]
    for scenario in ("empty", "breathing", "motion", "env_noise"):
        for attr in metrics_to_check:
            basic_key = f"mock_basic_{scenario}"
            rl_key = f"mock_real_like_{scenario}"
            if basic_key not in metrics or rl_key not in metrics:
                continue
            real_avg = _real_reference_metric(metrics, attr)
            if real_avg is None:
                continue
            b = getattr(metrics[basic_key], attr)
            r = getattr(metrics[rl_key], attr)
            d_basic = abs(b - real_avg)
            d_rl = abs(r - real_avg)
            improved = "✅" if d_rl < d_basic else "—"
            rows.append(
                f"| {scenario} | {attr} | {b:.3f} | {r:.3f} | {real_avg:.3f} | "
                f"{d_basic:.3f} | {d_rl:.3f} | {improved} |"
            )
    md_path.write_text("\n".join(rows) + "\n", encoding="utf-8")


def fig_summary(metrics: dict[str, CsiMetrics], path: Path) -> None:
    fig, axes = plt.subplots(2, 2, figsize=(14, 9))
    names = list(metrics.keys())

    # 1) amplitude std (분산성)
    ax = axes[0, 0]
    vals = [metrics[n].amp_std for n in names]
    ax.bar(names, vals, color=[_color_for(n) for n in names])
    ax.set_title("amplitude std — mock vs real")
    ax.set_ylabel("amp std")
    ax.tick_params(axis="x", rotation=30)
    ax.grid(alpha=0.3, axis="y")

    # 2) FFT dominant freq
    ax = axes[0, 1]
    vals = [metrics[n].fft_dominant_hz for n in names]
    ax.bar(names, vals, color=[_color_for(n) for n in names])
    ax.axhspan(*BREATHING_BAND_HZ, color="C2", alpha=0.10, label="breathing band 0.1~0.5Hz")
    ax.set_title("FFT dominant frequency")
    ax.set_ylabel("Hz")
    ax.legend(fontsize=8)
    ax.tick_params(axis="x", rotation=30)
    ax.grid(alpha=0.3, axis="y")

    # 3) subcarrier correlation
    ax = axes[1, 0]
    vals = [metrics[n].subcarrier_corr_mean for n in names]
    ax.bar(names, vals, color=[_color_for(n) for n in names])
    ax.set_title("subcarrier off-diag mean correlation")
    ax.set_ylabel("corr (-1~1)")
    ax.set_ylim(-0.2, 1.05)
    ax.tick_params(axis="x", rotation=30)
    ax.grid(alpha=0.3, axis="y")

    # 4) packet interval CV
    ax = axes[1, 1]
    vals = [metrics[n].packet_interval_cv for n in names]
    ax.bar(names, vals, color=[_color_for(n) for n in names])
    ax.set_title("packet interval CV (jitter)")
    ax.set_ylabel("CV (std/mean)")
    ax.tick_params(axis="x", rotation=30)
    ax.grid(alpha=0.3, axis="y")

    fig.suptitle(
        "Mock CSI vs Real (NIST BreatheSmart + HF WIFI-CSI) — gap 요약 (Task 2-3.1)",
        y=0.995, fontsize=12,
    )
    fig.tight_layout()
    fig.savefig(path, dpi=110)
    plt.close(fig)


def fig_time_series(sessions: dict, path: Path) -> None:
    n = len(sessions)
    fig, axes = plt.subplots(n, 1, figsize=(13, 1.8 * n), sharex=False)
    if n == 1:
        axes = [axes]
    for ax, (name, (amp, ts, _)) in zip(axes, sessions.items()):
        active = amp.std(axis=0) > 1e-9
        sig = amp[:, active].mean(axis=1) if active.any() else amp.mean(axis=1)
        ax.plot(ts, sig, lw=0.9, color="C0" if name.startswith("mock") else "C3")
        ax.set_title(f"{name}  (T={amp.shape[0]}, S={amp.shape[1]}, fs≈{1.0/np.median(np.diff(ts)) if len(ts)>1 else 0:.1f}Hz)", fontsize=9)
        ax.set_ylabel("amp", fontsize=8)
        ax.grid(alpha=0.3)
    axes[-1].set_xlabel("time (s)")
    fig.suptitle("Mock vs Real — time-series amplitude (active subcarrier 평균)", y=0.998, fontsize=12)
    fig.tight_layout()
    fig.savefig(path, dpi=110)
    plt.close(fig)


def fig_fft(sessions: dict, path: Path) -> None:
    n = len(sessions)
    fig, axes = plt.subplots(n, 1, figsize=(13, 1.8 * n), sharex=False)
    if n == 1:
        axes = [axes]
    for ax, (name, (amp, ts, expected_breath)) in zip(axes, sessions.items()):
        if len(ts) < 2:
            continue
        fs = 1.0 / np.median(np.diff(ts))
        active = amp.std(axis=0) > 1e-9
        sig = amp[:, active].mean(axis=1) if active.any() else amp.mean(axis=1)
        sig = sig - sig.mean()
        spec = np.abs(np.fft.rfft(sig))
        freqs = np.fft.rfftfreq(len(sig), d=1.0 / fs)
        ax.plot(freqs, spec, lw=0.9, color=_color_for(name))
        ax.axvspan(*BREATHING_BAND_HZ, color="C2", alpha=0.10)
        if expected_breath > 0:
            ax.axvline(expected_breath, color="k", ls="--", lw=0.7, alpha=0.5,
                       label=f"GT {expected_breath:.2f}Hz")
            ax.legend(fontsize=8, loc="upper right")
        ax.set_title(f"{name}  fs≈{fs:.1f}Hz", fontsize=9)
        ax.set_ylabel("|FFT|", fontsize=8)
        ax.set_xlim(0, min(5.0, fs / 2))
        ax.grid(alpha=0.3)
    axes[-1].set_xlabel("frequency (Hz)")
    fig.suptitle("Mock vs Real — FFT 스펙트럼 (DC 제거, breathing band 음영)", y=0.998, fontsize=12)
    fig.tight_layout()
    fig.savefig(path, dpi=110)
    plt.close(fig)


def fig_subcarrier_corr(sessions: dict, path: Path) -> None:
    """active subcarrier 간 correlation heatmap — basic / real_like / NIST / HF 4개 (가독성)."""
    targets = [
        "mock_basic_motion",
        "mock_real_like_motion",
        "nist_breathing_p1",
        "hf_label00_dev1",
    ]
    targets = [t for t in targets if t in sessions]
    if len(targets) == 0:
        return
    fig, axes = plt.subplots(1, len(targets), figsize=(5.5 * len(targets), 5))
    if len(targets) == 1:
        axes = [axes]
    for ax, name in zip(axes, targets):
        amp = sessions[name][0]
        active = amp.std(axis=0) > 1e-9
        n_active = int(active.sum())
        if n_active < 2:
            ax.text(0.5, 0.5, "no active sc", ha="center", va="center")
            ax.set_title(name)
            continue
        active_amp = amp[:, active]
        # subcarrier 너무 많으면 thinning
        max_sc = 64
        if active_amp.shape[1] > max_sc:
            idx = np.linspace(0, active_amp.shape[1] - 1, max_sc, dtype=int)
            active_amp = active_amp[:, idx]
        corr = np.corrcoef(active_amp.T)
        im = ax.imshow(corr, cmap="RdBu_r", vmin=-1, vmax=1)
        ax.set_title(f"{name} (n_sc={active_amp.shape[1]})", fontsize=10)
        ax.set_xlabel("subcarrier idx")
        ax.set_ylabel("subcarrier idx")
        plt.colorbar(im, ax=ax, fraction=0.045)
    fig.suptitle("subcarrier × subcarrier 상관 — mock vs real 구조 차이", y=1.0, fontsize=12)
    fig.tight_layout()
    fig.savefig(path, dpi=110)
    plt.close(fig)


# ---------- 표 출력 ----------

def write_metrics_table(metrics: dict[str, CsiMetrics], md_path: Path, csv_path: Path) -> None:
    rows = [{"name": name, **m.to_dict()} for name, m in metrics.items()]
    # CSV
    keys = list(rows[0].keys())
    csv_path.write_text(
        ",".join(keys) + "\n" + "\n".join(",".join(f"{r[k]}" for k in keys) for r in rows),
        encoding="utf-8",
    )
    # Markdown
    md = ["| " + " | ".join(keys) + " |", "|" + "|".join("---" for _ in keys) + "|"]
    for r in rows:
        md.append("| " + " | ".join(
            f"{r[k]:.4f}" if isinstance(r[k], float) else str(r[k]) for k in keys
        ) + " |")
    md_path.write_text("\n".join(md) + "\n", encoding="utf-8")


# ---------- main ----------

def main() -> None:
    REPORTS_ROOT.mkdir(parents=True, exist_ok=True)
    print(f"reports → {REPORTS_ROOT}")

    print("loading sessions...")
    sessions = collect_all_sessions()
    print(f"  {len(sessions)} sessions: {list(sessions.keys())}")

    print("computing metrics...")
    metrics = {
        name: compute_metrics(amp, ts) for name, (amp, ts, _) in sessions.items()
    }
    write_metrics_table(
        metrics,
        REPORTS_ROOT / "metrics_table.md",
        REPORTS_ROOT / "metrics_table.csv",
    )
    # 3-way gap closure (basic vs real_like 거리 비교)
    write_gap_closure_table(metrics, REPORTS_ROOT / "gap_closure.md")

    # raw metrics 저장 (json)
    json_dump = {name: m.to_dict() for name, m in metrics.items()}
    (REPORTS_ROOT / "metrics_raw.json").write_text(
        json.dumps(json_dump, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    print("rendering figures...")
    fig_summary(metrics, REPORTS_ROOT / "mock_vs_real_summary.png")
    fig_time_series(sessions, REPORTS_ROOT / "time_series_compare.png")
    fig_fft(sessions, REPORTS_ROOT / "fft_compare.png")
    fig_subcarrier_corr(sessions, REPORTS_ROOT / "subcarrier_corr.png")

    for f in sorted(REPORTS_ROOT.glob("*")):
        size = f.stat().st_size
        print(f"  {f.name}  ({size//1024} KB)")


if __name__ == "__main__":  # pragma: no cover
    main()
