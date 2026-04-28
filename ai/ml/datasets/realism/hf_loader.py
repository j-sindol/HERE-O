"""HuggingFace `ilyakolosov/WIFI-CSI-Dataset` 로더 (ESP-IDF CSI_DATA 라인포맷).

데이터셋: https://huggingface.co/datasets/ilyakolosov/WIFI-CSI-Dataset (MIT)
라인 포맷 (한 줄 = 1 frame):
  TIMESTAMP CSI_DATA, mac, rssi, ..., "[r0,i0,r1,i1, ... r63,i63]"

- 128 int (real/imag 교차) → 64 complex subcarriers
- 0 패딩(가드 밴드) 다수 — ESP-IDF HT20 표준
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np


@dataclass(frozen=True)
class HfSession:
    pattern: str            # "label_XX/test_YY"
    mac_address: str
    amplitude: np.ndarray   # (T, 64) — sqrt(real^2+imag^2)
    timestamps_sec: np.ndarray  # (T,) UNIX-like (시작 0 기준 상대 초도 OK)

    @property
    def n_frames(self) -> int:
        return self.amplitude.shape[0]

    @property
    def sample_rate_hz(self) -> float:
        if len(self.timestamps_sec) < 2:
            return 0.0
        dt = float(np.median(np.diff(self.timestamps_sec)))
        return 1.0 / dt if dt > 0 else 0.0


def _parse_data_line(line: str) -> tuple[float, str, list[int]] | None:
    """1 라인 → (timestamp_sec, mac, [128 int array]). 실패 시 None."""
    line = line.strip()
    if "CSI_DATA" not in line:
        return None
    head, _, tail = line.partition("[")
    if not tail:
        return None
    arr_str, _, _ = tail.partition("]")
    try:
        arr = [int(x) for x in arr_str.split(",")]
    except ValueError:
        return None
    if len(arr) < 128:
        return None
    # head: "DD.MM.YYYY HH:MM:SS.mmm +TZ:00 CSI_DATA, mac, rssi, ..."
    parts = head.split()
    if len(parts) < 3:
        return None
    # timestamp 단순화: HH:MM:SS.mmm 만 추출하여 초로 변환 (상대 시각)
    time_part = parts[1]  # HH:MM:SS.mmm
    h, m, s = time_part.split(":")
    timestamp_sec = int(h) * 3600 + int(m) * 60 + float(s)
    # mac 추출
    csv_after_csi_data = head.split("CSI_DATA,", 1)[-1].strip().split(",")
    mac = csv_after_csi_data[0].strip() if csv_after_csi_data else ""
    return timestamp_sec, mac, arr[:128]


def load_hf_session(file_path: Path, label: str = "unknown") -> HfSession:
    """HuggingFace `.data` 한 파일 → HfSession."""
    rows: list[tuple[float, str, list[int]]] = []
    with file_path.open(encoding="utf-8", errors="replace") as f:
        for raw in f:
            parsed = _parse_data_line(raw)
            if parsed is not None:
                rows.append(parsed)
    if not rows:
        raise ValueError(f"no valid CSI_DATA rows in {file_path}")

    timestamps = np.array([r[0] for r in rows], dtype=np.float64)
    # 상대 시각 보정: 시작점 0 기준
    timestamps = timestamps - timestamps[0]
    macs = [r[1] for r in rows]
    primary_mac = macs[0]

    arr = np.array([r[2] for r in rows], dtype=np.int64)  # (T, 128)
    real = arr[:, 0::2].astype(np.float64)  # 64
    imag = arr[:, 1::2].astype(np.float64)
    amplitude = np.sqrt(real * real + imag * imag)

    return HfSession(
        pattern=label,
        mac_address=primary_mac,
        amplitude=amplitude,
        timestamps_sec=timestamps,
    )


__all__ = ["HfSession", "load_hf_session"]
