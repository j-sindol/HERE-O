"""Hereo CSI JSONL 데이터 → 라벨링된 CSIFrame 세션 변환.

메모리 최적화: 스트리밍 파싱 + 링 버퍼 윈도우 생성.

데이터 구조:
  csi_stream_NNNN.jsonl : 20Hz ESP32 CSI 원시 데이터 (비어있는 방 + 재실 혼재)
  events.jsonl          : 재실 세션 구간 (session_start / session_end)

라벨:
  label=0 → 비어있는 방 구간 (호흡 없음)
  label=1 → 재실 구간 (호흡 있음, guard_sec 이후부터)

사용법:
    sessions, labels = load_labeled_hereo_data(
        data_dir="/var/lib/.../20260519",
        window_sec=30,
        step_sec=15,
        guard_sec=15,
        max_per_class=300,
    )
"""
from __future__ import annotations

import json
import math
from collections import deque
from pathlib import Path

import numpy as np

TARGET_FS = 20.0
DEFAULT_GUARD_SEC = 15.0
TARGET_SUBCARRIERS = 64  # 모델 입력 고정 크기 (LSTM input_size=128=64+64)


class _Frame:
    """경량 CSI 프레임 (Pydantic 없이 f.amplitude / f.phase 접근만 지원).

    모델들이 f.amplitude, f.phase만 사용하므로 Pydantic 오버헤드 없이 동작.
    """
    __slots__ = ("amplitude", "phase", "timestamp_ms", "sequence_number",
                 "subcarrier_count", "link_id", "building_id", "household_id",
                 "node_id", "channel", "rssi_dbm", "antenna_index", "bandwidth_mhz")

    def __init__(self, amplitude, phase, timestamp_ms=0, sequence_number=0,
                 subcarrier_count=TARGET_SUBCARRIERS, link_id="", building_id="",
                 household_id="", node_id=0, channel=6, rssi_dbm=0,
                 antenna_index=0, bandwidth_mhz=20):
        self.amplitude = amplitude
        self.phase = phase
        self.timestamp_ms = timestamp_ms
        self.sequence_number = sequence_number
        self.subcarrier_count = subcarrier_count
        self.link_id = link_id
        self.building_id = building_id
        self.household_id = household_id
        self.node_id = node_id
        self.channel = channel
        self.rssi_dbm = rssi_dbm
        self.antenna_index = antenna_index
        self.bandwidth_mhz = bandwidth_mhz


def _parse_iq_values(values: list, target_sc: int = TARGET_SUBCARRIERS) -> tuple[list[float], list[float]]:
    """[[I,Q], ...] → (amplitude, phase), target_sc개로 정규화.

    128개 프레임은 앞 64개만 사용 (20MHz HT 유효 대역).
    64개 미만이면 0-패딩.
    """
    amplitude, phase = [], []
    for pair in values[:target_sc]:
        i_val, q_val = float(pair[0]), float(pair[1])
        amplitude.append(math.sqrt(i_val ** 2 + q_val ** 2))
        phase.append(math.atan2(q_val, i_val) if (i_val or q_val) else 0.0)
    # 패딩
    while len(amplitude) < target_sc:
        amplitude.append(0.0)
        phase.append(0.0)
    return amplitude, phase


def _load_occupied_windows(events_path: Path, guard_ms: float) -> list[tuple[int, int]]:
    """events.jsonl → guard 적용된 재실 구간 [(start_ms, end_ms), ...]."""
    pending: dict[str, int] = {}
    windows: list[tuple[int, int]] = []

    with open(events_path) as f:
        for line in f:
            if not line.strip():
                continue
            e = json.loads(line)
            et = e.get("event_type", "")
            sid = e.get("session_id")
            ts = e.get("timestamp_ms", 0)

            if et == "session_start" and (e.get("person_count") or 0) > 0 and sid:
                pending[sid] = ts
            elif et == "session_end" and sid and sid in pending:
                s_ms = pending.pop(sid)
                s_guarded = s_ms + guard_ms
                e_guarded = ts - guard_ms
                if s_guarded < e_guarded:
                    windows.append((int(s_guarded), int(e_guarded)))

    return windows


def _frame_label(ts_ms: int, occ_windows: list[tuple[int, int]], guard_ms: float) -> int:
    """타임스탬프 라벨: 1=재실, 0=빈방, -1=guard/불확실."""
    for s, e in occ_windows:
        if s <= ts_ms <= e:
            return 1
    # 재실 구간 주변 guard → 버림
    for s, e in occ_windows:
        if (s - guard_ms) <= ts_ms < s or e < ts_ms <= (e + guard_ms):
            return -1
    return 0


def _make_frame(ts_ms: int, seq: int, amplitude: list, phase: list, link_id: str = ""):
    """경량 프레임 생성 (Pydantic 없음)."""
    return _Frame(
        amplitude=amplitude[:TARGET_SUBCARRIERS],
        phase=phase[:TARGET_SUBCARRIERS],
        timestamp_ms=ts_ms,
        sequence_number=seq,
        link_id=link_id,
    )


def _stream_windows(
    jsonl_path: Path,
    occ_windows: list[tuple[int, int]],
    guard_ms: float,
    window_frames: int,
    step_frames: int,
    max_per_class: int,
    counts: dict[int, int],
    room_id: str,
    home_id: str,
) -> tuple[list, list]:
    """스트리밍 파싱 + 링버퍼 윈도우 생성 → (sessions, labels)."""
    sessions, labels = [], []

    # link별 링버퍼: deque of (ts_ms, label, amp, phase)
    link_bufs: dict[str, deque] = {}
    link_step_counts: dict[str, int] = {}

    with open(jsonl_path) as f:
        for line in f:
            if not line.strip():
                continue

            # 조기 종료: 모든 클래스가 max에 도달
            if all(counts.get(lb, 0) >= max_per_class for lb in [0, 1]):
                break

            try:
                d = json.loads(line)
            except json.JSONDecodeError:
                continue

            csi_data = d.get("csi", {})
            values = csi_data.get("values")
            if not values or len(values) < 10:
                continue

            # null 서브캐리어 체크 (빠른 검사)
            zero_count = sum(1 for v in values if v[0] == 0 and v[1] == 0)
            if zero_count > len(values) * 0.5:
                continue

            link_id = d.get("link_id", "unknown")
            ts_ms = d.get("timestamp_ms", 0)
            label = _frame_label(ts_ms, occ_windows, guard_ms)

            if link_id not in link_bufs:
                link_bufs[link_id] = deque(maxlen=window_frames)
                link_step_counts[link_id] = 0

            amplitude, phase = _parse_iq_values(values)
            link_bufs[link_id].append((ts_ms, label, amplitude, phase))
            link_step_counts[link_id] += 1

            buf = link_bufs[link_id]
            sc = link_step_counts[link_id]

            # 윈도우가 찼고 step 도달
            if len(buf) < window_frames or sc < step_frames:
                continue

            link_step_counts[link_id] = 0

            frame_labels = [e[1] for e in buf]

            # guard 포함 버림
            if -1 in frame_labels:
                continue

            n_occ = sum(1 for l in frame_labels if l == 1)
            ratio = n_occ / window_frames

            if ratio >= 0.8:
                win_label = 1
            elif ratio <= 0.2:
                win_label = 0
            else:
                continue  # 혼재 버림

            # max_per_class 초과 시 skip
            if counts.get(win_label, 0) >= max_per_class:
                continue

            # CSIFrame 리스트 생성
            csi_frames = [
                _make_frame(e[0], seq, e[2], e[3], link_id)
                for seq, e in enumerate(buf)
            ]
            sessions.append(csi_frames)
            labels.append(win_label)
            counts[win_label] = counts.get(win_label, 0) + 1

    return sessions, labels


def load_labeled_hereo_data(
    data_dir: str | Path,
    window_sec: float = 30.0,
    step_sec: float | None = None,
    guard_sec: float = DEFAULT_GUARD_SEC,
    target_fs: float = TARGET_FS,
    max_per_class: int = 400,
    verbose: bool = True,
) -> tuple[list, list]:
    """Hereo JSONL 데이터 → 라벨링된 세션.

    Args:
        data_dir      : 날짜 디렉터리 (csi_stream_*.jsonl + events.jsonl)
        window_sec    : 세션 윈도우 (초)
        step_sec      : 슬라이딩 step (None → window_sec/2)
        guard_sec     : 재실 전환 guard (초)
        target_fs     : 목표 샘플링 주파수 (Hz)
        max_per_class : 클래스당 최대 세션 수 (메모리 제한)

    Returns:
        (sessions, labels)
    """
    data_dir = Path(data_dir)
    events_path = data_dir / "events.jsonl"
    if not events_path.exists():
        raise FileNotFoundError(f"events.jsonl 없음: {events_path}")

    guard_ms = guard_sec * 1000
    window_frames = int(window_sec * target_fs)
    step_frames = int((step_sec if step_sec else window_sec / 2) * target_fs)

    occ_windows = _load_occupied_windows(events_path, guard_ms)
    if verbose:
        print(f"[HereoLoader] 재실 구간: {len(occ_windows)}개  "
              f"(guard={guard_sec}s, window={window_sec}s, step={step_sec or window_sec/2}s)")

    # room_id / home_id를 첫 번째 파일에서 읽음
    stream_files = sorted(data_dir.glob("csi_stream_*.jsonl"))
    if not stream_files:
        raise FileNotFoundError(f"csi_stream_*.jsonl 없음: {data_dir}")

    room_id, home_id = "unknown", "unknown"
    with open(stream_files[0]) as f:
        try:
            first = json.loads(f.readline())
            room_id = first.get("room_id", "unknown")
            home_id = first.get("home_id", "unknown")
        except Exception:
            pass

    all_sessions: list = []
    all_labels: list = []
    counts: dict[int, int] = {0: 0, 1: 0}

    # occupied_windows의 시간 범위 (ms)
    occ_min_ms = min(s for s, e in occ_windows) if occ_windows else 0
    occ_max_ms = max(e for s, e in occ_windows) if occ_windows else 0

    for f in stream_files:
        if all(counts.get(lb, 0) >= max_per_class for lb in [0, 1]):
            if verbose:
                print(f"  {f.name}: max_per_class={max_per_class} 도달 — 조기 종료")
            break

        # 파일 첫·끝 프레임 타임스탬프로 재실 구간 겹침 여부 확인
        if occ_windows and counts.get(0, 0) >= max_per_class:
            with open(f) as _fh:
                first_line = _fh.readline()
                try:
                    file_start_ms = json.loads(first_line).get("timestamp_ms", 0)
                except Exception:
                    file_start_ms = 0
            # 파일이 occupied 구간보다 이전이거나 이후면 순수 empty → skip
            if file_start_ms < occ_min_ms or file_start_ms > occ_max_ms:
                if verbose:
                    print(f"  {f.name}: label0 완료, 순수 empty 파일 skip")
                continue

        sessions, labels = _stream_windows(
            f, occ_windows, guard_ms,
            window_frames, step_frames,
            max_per_class, counts,
            room_id, home_id,
        )
        all_sessions.extend(sessions)
        all_labels.extend(labels)

        if verbose and (sessions or True):
            print(f"  {f.name}: +label0={sum(1 for l in labels if l==0)} "
                  f"+label1={sum(1 for l in labels if l==1)} "
                  f"→ 누적 label0={counts[0]} label1={counts[1]}")

    if verbose:
        print(f"[HereoLoader] 완료: label=0:{counts[0]} label=1:{counts[1]} "
              f"총 {len(all_sessions)} 세션")

    return all_sessions, all_labels


def load_labeled_from_tmp(
    occupied_gz: str | Path,
    empty_files: list[str | Path],
    window_sec: float = 30.0,
    step_sec: float | None = None,
    target_fs: float = TARGET_FS,
    max_per_class: int = 400,
    verbose: bool = True,
) -> tuple[list, list]:
    """전처리된 tmp 파일에서 직접 로드.

    Args:
        occupied_gz : hereo_m3_*_latest.jsonl.gz (재실 프레임)
        empty_files : hereo_empty_*.jsonl.gz 리스트 (공실 프레임)
        window_sec  : 윈도우 크기 (초)
        step_sec    : 슬라이딩 step (None → window_sec/2)
        target_fs   : 목표 주파수 (Hz)
        max_per_class: 클래스당 최대 세션 수
    """
    import gzip

    window_frames = int(window_sec * target_fs)
    step_frames = int((step_sec if step_sec else window_sec / 2) * target_fs)

    def _open(path):
        p = Path(path)
        return gzip.open(p, "rt") if p.suffix == ".gz" else open(p)

    def _collect_windows(files, win_label: int, max_n: int) -> tuple[list, list]:
        sessions, labels = [], []
        link_bufs: dict[str, deque] = {}
        link_sc_counts: dict[str, int] = {}

        for fpath in files:
            if len(sessions) >= max_n:
                break
            try:
                fh = _open(fpath)
            except Exception:
                continue

            with fh:
                for line in fh:
                    if len(sessions) >= max_n:
                        break
                    if not line.strip():
                        continue
                    try:
                        d = json.loads(line)
                    except json.JSONDecodeError:
                        continue

                    csi_data = d.get("csi", {})
                    values = csi_data.get("values")
                    if not values or len(values) < 10:
                        continue

                    zero_count = sum(1 for v in values if v[0] == 0 and v[1] == 0)
                    if zero_count > len(values) * 0.5:
                        continue

                    link_id = d.get("link_id", "unknown")
                    ts_ms = d.get("timestamp_ms", 0)
                    amplitude, phase = _parse_iq_values(values)

                    if link_id not in link_bufs:
                        link_bufs[link_id] = deque(maxlen=window_frames)
                        link_sc_counts[link_id] = 0

                    link_bufs[link_id].append((ts_ms, amplitude, phase))
                    link_sc_counts[link_id] += 1

                    buf = link_bufs[link_id]
                    if len(buf) < window_frames or link_sc_counts[link_id] < step_frames:
                        continue

                    link_sc_counts[link_id] = 0
                    csi_frames = [
                        _make_frame(e[0], seq, e[1], e[2], link_id)
                        for seq, e in enumerate(buf)
                    ]
                    sessions.append(csi_frames)
                    labels.append(win_label)

        return sessions, labels

    if verbose:
        print(f"[HereoLoader/tmp] 재실 로드 중: {Path(occupied_gz).name}")
    occ_s, occ_l = _collect_windows([occupied_gz], 1, max_per_class)
    if verbose:
        print(f"  재실 세션: {len(occ_s)}")
        print(f"[HereoLoader/tmp] 공실 로드 중: {len(empty_files)}개 파일")
    emp_s, emp_l = _collect_windows(empty_files, 0, max_per_class)
    if verbose:
        print(f"  공실 세션: {len(emp_s)}")
        print(f"[HereoLoader/tmp] 완료: label=0:{len(emp_s)} label=1:{len(occ_s)} 총 {len(occ_s)+len(emp_s)} 세션")

    return occ_s + emp_s, occ_l + emp_l


def load_real_data(
    data_dir: str | Path,
    window_sec: float = 30.0,
    target_fs: float = TARGET_FS,
) -> dict[str, list]:
    """링크별 CSIFrame 리스트 반환 (라벨 없음 — FFT 예측용)."""
    data_dir = Path(data_dir)
    result: dict[str, list] = {}

    for f in sorted(data_dir.glob("csi_stream_*.jsonl")):
        with open(f) as fh:
            for line in fh:
                if not line.strip():
                    continue
                try:
                    d = json.loads(line)
                except json.JSONDecodeError:
                    continue
                csi_data = d.get("csi", {})
                values = csi_data.get("values")
                if not values:
                    continue
                link_id = d.get("link_id", "unknown")
                ts_ms = d.get("timestamp_ms", 0)
                amplitude, phase = _parse_iq_values(values)
                from .schema_input import CSIFrame
                frame = CSIFrame(
                    building_id=d.get("room_id", "unknown"),
                    household_id=d.get("home_id", "unknown"),
                    node_id=0,
                    link_id=link_id,
                    timestamp_ms=ts_ms,
                    sequence_number=0,
                    subcarrier_count=len(amplitude),
                    amplitude=amplitude,
                    phase=phase,
                    channel=6,
                    rssi_dbm=0,
                )
                result.setdefault(link_id, []).append(frame)

    return result
