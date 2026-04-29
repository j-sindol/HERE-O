"""NIST BreatheSmart v2 CSI 데이터 로더 (Mock CSI 현실성 비교용).

데이터셋: https://datapub.nist.gov/od/id/mds2-2978 (BreatheSmart v2, public)
Citation: Souryal & Shrivastava, NIST, "BreatheSmart" Wi-Fi CSI dataset, 2023.

ZIP 구조:
  BreatheSmartv2.zip
  └─ Figure 11 a/BreathingPatternN.tar.gz
       └─ BreathingPatternN/
            ├─ BreathingPatternN.csv         ground-truth motor breathing pattern
            ├─ total_test_input_shuffled.csv
            └─ configNNNN/
                 ├─ configNNNN.csv                     (Var1,Value: bpm/msgFreq/mm/...)
                 ├─ configNNNN_csi_real_log.csv        (T x 1026, real part)
                 ├─ configNNNN_csi_imag_log.csv        (T x 1026, imag part)
                 └─ configNNNN_csi_status_log.csv      (T x 16, status meta)

CSI 매트릭스 1026 cols 해석 (NIST 802.11ac 80MHz, 256 subcarriers × 4 spatial 경로 + 2 meta)는
본 비교 목적상 raw amplitude (sqrt(real^2+imag^2)) 매트릭스로만 다룬다.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd


@dataclass(frozen=True)
class NistConfigMeta:
    """configNNNN.csv 파싱 결과."""

    bpm: float           # ground-truth breathing rate (breaths per minute)
    msg_freq_hz: float   # 패킷 송신 주파수 (Hz)
    motor_mm: float      # 모터 변위 진폭 (mm) — 호흡 강도 surrogate
    tx_duration_sec: int
    pattern: str

    @property
    def breathing_freq_hz(self) -> float:
        return self.bpm / 60.0


@dataclass(frozen=True)
class NistSession:
    """NIST 한 config 세션의 CSI."""

    pattern: str                 # BreathingPattern1..9
    config_id: str               # config0001 등
    meta: NistConfigMeta
    amplitude: np.ndarray        # (T, S=1026)
    timestamps_sec: np.ndarray   # (T,) status_log 첫 컬럼 (UNIX seconds)

    @property
    def n_frames(self) -> int:
        return self.amplitude.shape[0]

    @property
    def sample_rate_hz(self) -> float:
        if len(self.timestamps_sec) < 2:
            return self.meta.msg_freq_hz
        dt = float(np.median(np.diff(self.timestamps_sec)))
        return 1.0 / dt if dt > 0 else self.meta.msg_freq_hz


def parse_config_csv(path: Path) -> NistConfigMeta:
    """configNNNN.csv (Var1,Value) → NistConfigMeta."""
    df = pd.read_csv(path)
    # Var1 컬럼을 인덱스로 (값은 문자열)
    kv = dict(zip(df["Var1"].astype(str), df["Value"].astype(str)))
    return NistConfigMeta(
        bpm=float(kv["bpm"]),
        msg_freq_hz=float(kv["msgFreq"]),
        motor_mm=float(kv["mm"]),
        tx_duration_sec=int(float(kv["txDuration"])),
        pattern=str(kv.get("Pattern", path.parent.parent.name)),
    )


def load_nist_session(config_dir: Path) -> NistSession:
    """configNNNN/ 디렉토리 → NistSession.

    Args:
        config_dir: BreathingPatternN/configNNNN/ 절대 경로
    """
    config_id = config_dir.name
    meta = parse_config_csv(config_dir / f"{config_id}.csv")

    # CSI real / imag (header 없음, T x 1026)
    real = pd.read_csv(
        config_dir / f"{config_id}_csi_real_log.csv", header=None
    ).to_numpy(dtype=np.float64)
    imag = pd.read_csv(
        config_dir / f"{config_id}_csi_imag_log.csv", header=None
    ).to_numpy(dtype=np.float64)
    if real.shape != imag.shape:
        raise ValueError(
            f"real/imag shape mismatch: {real.shape} vs {imag.shape}"
        )

    amplitude = np.sqrt(real * real + imag * imag)

    # status log 첫 컬럼 = UNIX timestamp
    status = pd.read_csv(
        config_dir / f"{config_id}_csi_status_log.csv", header=None
    ).to_numpy(dtype=np.float64)
    timestamps_sec = status[:, 0]

    # T 정렬 검증 — status·CSI 행 수가 같아야 함
    if status.shape[0] != real.shape[0]:
        # 일부 sample은 status가 1행 더 있음 (overflow). 짧은 쪽 기준 절단
        n = min(status.shape[0], real.shape[0])
        amplitude = amplitude[:n]
        timestamps_sec = timestamps_sec[:n]

    pattern_name = config_dir.parent.name  # BreathingPatternN
    return NistSession(
        pattern=pattern_name,
        config_id=config_id,
        meta=meta,
        amplitude=amplitude,
        timestamps_sec=timestamps_sec,
    )


def first_session_under(extracted_root: Path) -> NistSession:
    """extracted/BreathingPatternN/ 하위 첫 configNNNN을 로드.

    여러 config 중 첫 번째만 사용 (단순 비교 목적).
    """
    config_dirs = sorted(p for p in extracted_root.iterdir() if p.is_dir() and p.name.startswith("config"))
    if not config_dirs:
        raise FileNotFoundError(f"no config* dirs under {extracted_root}")
    return load_nist_session(config_dirs[0])


__all__ = [
    "NistConfigMeta",
    "NistSession",
    "parse_config_csv",
    "load_nist_session",
    "first_session_under",
]
