#!/usr/bin/env python3
"""M2 호흡 데이터 수집 스크립트.

수집 흐름 (--rounds N):
  Round 1/N
    → "방 밖으로 나가세요. 준비되면 엔터" 대기
    → label=0  N프레임 자동 수집
    → "방에 들어와 앉으세요. 준비되면 엔터" 대기
    → label=1  N프레임 자동 수집
    → "Round 1 완료. 다음 Round 시작하려면 엔터" 대기
  ...
  Round N/N
    → 동일 반복 → 전체 완료 후 요약 출력

저장: ai/data/raw/real/YYYYMMDD_HHMMSS/frames_all.jsonl
포맷: CSIFrame 스키마 필드 + {"label": 0|1}

소스:
  --source serial  USB-UART로 노트북에 직접 연결 (기본값)
  --source udp     ESP32 WiFi → 노트북 UDP 직접 수신
  --source file    기존 JSONL 재생 (테스트용, 파일 루프 재생)

ESP32 UART 출력 포맷 (csi_cb JSON lines):
  {"seq":N,"rssi":N,"len":N,"buf":[I,Q,I,Q,...]}
  - 비JSON 줄(ESP_LOGI 로그 등)은 자동으로 무시됨

실행 예:
  cd ai
  python tools/collect_m2.py --source serial --port COM10 --baud 921600
  python tools/collect_m2.py --source serial --port COM10 --baud 921600 --rounds 5
  python tools/collect_m2.py --source udp    --udp-port 5001 --rounds 3
  python tools/collect_m2.py --source file   --file-path data/raw/real/frames_all.jsonl
"""

from __future__ import annotations

import argparse
import json
import os
import socket
import sys
import threading
import time
from collections import deque
from datetime import datetime
from pathlib import Path

import numpy as np

_AI_DIR = Path(__file__).parents[1]
sys.path.insert(0, str(_AI_DIR))

MIN_FRAMES       = 300    # 라벨당 권장 최소 프레임
_PHASE_NAME      = {0: "사람 없음", 1: "호흡 중"}
_DEFAULT_WARMUP  = 5      # 각 페이즈 시작 후 안정화 구간(초)
_DEFAULT_TARGET  = 6000   # 라벨당 기본 목표 프레임 수

# HT20 802.11n null/guard 서브캐리어 (inference.py 와 동일)
_HT20_NULL   = {0, 1, 2, 3, 32, 61, 62, 63}
_COLLECT_FS  = 10.0   # ESP32 CSI 수집 주파수 (Hz)
_BREATH_LOW  = 0.15   # 호흡 대역 하한 (Hz)
_BREATH_HIGH = 0.45   # 호흡 대역 상한 (Hz)


# ── 실시간 신호 품질 점수 ─────────────────────────────────────────────

def _spectral_peak_ratio(signal_2d: np.ndarray, fs: float) -> float:
    """(n_frames, n_sc) 배열에서 호흡 대역 스펙트럴 피크비 계산 (top-5 서브캐리어 최대)."""
    n = signal_2d.shape[0]
    freqs = np.fft.rfftfreq(n, d=1.0 / fs)
    mask = (freqs >= _BREATH_LOW) & (freqs <= _BREATH_HIGH)
    if mask.sum() < 2:
        return 0.0
    ratios = []
    for sc in range(signal_2d.shape[1]):
        if sc in _HT20_NULL:
            continue
        mag = np.abs(np.fft.rfft(signal_2d[:, sc]))
        breath = mag[mask]
        mean = breath.mean()
        if mean < 1e-10:
            continue
        ratios.append(float(breath.max() / mean))
    if not ratios:
        return 0.0
    return float(np.max(sorted(ratios, reverse=True)[:5]))


def _quick_quality_score(frames: list, fs: float = _COLLECT_FS) -> tuple[float, float]:
    """호흡 대역 위상/진폭 스펙트럴 피크비 (실시간 품질 확인용).

    Args:
        frames: frame dict 리스트 ("phase", "amplitude" 키 필요)
        fs:     샘플링 주파수 (Hz)

    Returns:
        (phase_ratio, amp_ratio) — 클수록 호흡 신호 명확.
        기준: >2.5 좋음, 1.5~2.5 약함, <1.5 노이즈 수준
    """
    if len(frames) < 30:
        return 0.0, 0.0
    try:
        phase = np.array([f["phase"] for f in frames], dtype=np.float32)
        amp   = np.array([f["amplitude"] for f in frames], dtype=np.float32)

        # 위상: DC 제거 + 언랩핑
        phase = phase - phase.mean(axis=0, keepdims=True)
        phase = np.unwrap(phase, axis=0)

        # 진폭: DC 제거
        amp = amp - amp.mean(axis=0, keepdims=True)

        return (
            _spectral_peak_ratio(phase, fs),
            _spectral_peak_ratio(amp, fs),
        )
    except Exception:
        return 0.0, 0.0


def _quality_label(score: float) -> str:
    if score > 2.5:
        return "좋음"
    if score > 1.5:
        return "약함"
    return "낮음"


# ── IQ → amplitude / phase 변환 ──────────────────────────────────────

def _iq_to_amp_phase(raw_csi: list[int]) -> tuple[list[float], list[float]]:
    """raw_csi [I0,Q0,I1,Q1,...] → amplitude(64) + phase(64).

    64 IQ 쌍(128 정수)을 기대. HT20 null 서브캐리어는 0으로 유지.
    """
    iq = np.array(raw_csi, dtype=np.float32)
    # HT40(256B) 수신 시 앞 128 값(LLTF 부분)만 사용
    iq = iq[:128]
    # 128보다 짧으면 0 패딩
    if len(iq) < 128:
        iq = np.pad(iq, (0, 128 - len(iq)))

    I = iq[0::2]  # 64
    Q = iq[1::2]  # 64

    amplitude = np.sqrt(I ** 2 + Q ** 2)
    phase     = np.arctan2(Q, I)

    # null 서브캐리어 강제 0
    for idx in _HT20_NULL:
        amplitude[idx] = 0.0
        phase[idx]     = 0.0

    return amplitude.tolist(), phase.tolist()


# ── 공통: raw dict → CSIFrame dict ───────────────────────────────────

def _raw_to_frame(
    raw: dict,
    building_id: str,
    household_id: str,
    channel: int,
) -> dict | None:
    """ESP32 csi_cb JSON → CSIFrame 필드 dict.

    지원 포맷:
      신규: {"seq":N, "rssi":N, "len":N, "buf":[I,Q,...]}   ← esp32_rx.c csi_cb
      구형: {"tx_mac":..., "rx_mac":..., "raw_csi":[...]}   ← 하위 호환
    """
    # ── 신규 포맷 ──────────────────────────────────────────────────────
    if "buf" in raw:
        buf = raw.get("buf")
        if not buf:
            return None
        amp, phase = _iq_to_amp_phase(buf)
        return {
            "building_id":      building_id,
            "household_id":     household_id,
            "node_id":          1,
            "link_id":          "node_tx_to_node_rx",
            "timestamp_ms":     int(time.time() * 1000),
            "sequence_number":  int(raw.get("seq", 0)),
            "subcarrier_count": 64,
            "amplitude":        amp,
            "phase":            phase,
            "channel":          channel,
            "rssi_dbm":         int(raw.get("rssi", 0)),
            "antenna_index":    0,
            "bandwidth_mhz":    20,
        }

    # ── 구형 포맷 (하위 호환) ──────────────────────────────────────────
    tx_mac  = str(raw.get("tx_mac", "")).upper().strip()
    rx_mac  = str(raw.get("rx_mac", "")).upper().strip()
    raw_csi = raw.get("raw_csi") or raw.get("csi")
    if not tx_mac or not rx_mac or not raw_csi:
        return None

    # MAC → node_id 자동 매핑 (첫 등장 순서 1, 2, 3…)
    _mac_map: dict[str, int]  # 함수 밖 전역 사용
    amp, phase = _iq_to_amp_phase(raw_csi)
    tx_id = _get_node_id(tx_mac)
    rx_id = _get_node_id(rx_mac)
    return {
        "building_id":      building_id,
        "household_id":     household_id,
        "node_id":          rx_id,
        "link_id":          f"node_{tx_id}_to_node_{rx_id}",
        "timestamp_ms":     int(time.time() * 1000),
        "sequence_number":  0,
        "subcarrier_count": 64,
        "amplitude":        amp,
        "phase":            phase,
        "channel":          channel,
        "rssi_dbm":         int(raw.get("rssi", 0)),
        "antenna_index":    0,
        "bandwidth_mhz":    20,
    }


_mac_map: dict[str, int] = {}

def _get_node_id(mac: str) -> int:
    key = mac.upper().strip()
    if key not in _mac_map:
        _mac_map[key] = len(_mac_map) + 1
    return _mac_map[key]


# ── 공유 상태 ─────────────────────────────────────────────────────────

class _State:
    def __init__(
        self,
        warmup_sec: float = 0.0,
        target_frames: int = _DEFAULT_TARGET,
        total_rounds: int = 1,
    ) -> None:
        self.label: int = 0
        self._round_counts: dict[int, int] = {0: 0, 1: 0}   # 현재 라운드
        self._total_counts: dict[int, int] = {0: 0, 1: 0}   # 전체 누적
        self.done = threading.Event()
        self._lock = threading.Lock()
        self._warmup_sec  = warmup_sec
        self._phase_start = time.time()
        self._label_bufs: dict[int, deque] = {
            0: deque(maxlen=900),
            1: deque(maxlen=900),
        }
        self.target_frames = target_frames
        self.total_rounds  = total_rounds
        self.current_round = 1
        self._collecting   = False
        self.phase_complete = threading.Event()

    # ── 웜업 판정 ─────────────────────────────────────────────────────
    def in_warmup(self) -> bool:
        with self._lock:
            return (time.time() - self._phase_start) < self._warmup_sec

    def phase_elapsed(self) -> float:
        with self._lock:
            return time.time() - self._phase_start

    # ── 수집 활성화 제어 ──────────────────────────────────────────────
    def is_collecting(self) -> bool:
        with self._lock:
            return self._collecting

    def pause_collecting(self) -> None:
        with self._lock:
            self._collecting = False

    def start_phase(self, label: int) -> None:
        """새 페이즈 시작: 라운드 카운트 초기화, 웜업 타이머 리셋, 수집 활성화."""
        with self._lock:
            self.label = label
            self._round_counts[label] = 0
            self._phase_start = time.time()
            self._collecting  = True
            self.phase_complete.clear()

    # ── 카운트 / 버퍼 ─────────────────────────────────────────────────
    def inc(self) -> None:
        with self._lock:
            self._round_counts[self.label] += 1
            self._total_counts[self.label] += 1

    def target_reached(self) -> bool:
        with self._lock:
            return self._round_counts[self.label] >= self.target_frames

    def round_counts_snapshot(self) -> dict[int, int]:
        with self._lock:
            return dict(self._round_counts)

    def total_counts_snapshot(self) -> dict[int, int]:
        with self._lock:
            return dict(self._total_counts)

    def add_frame(self, frame: dict) -> None:
        with self._lock:
            self._label_bufs[self.label].append(frame)

    def buf_snapshot(self, label: int) -> list:
        with self._lock:
            return list(self._label_bufs[label])


# ── 파일 저장 ─────────────────────────────────────────────────────────

class _Writer:
    def __init__(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self._f    = open(path, "w", encoding="utf-8", buffering=1)
        self._lock = threading.Lock()

    def write(self, frame: dict, label: int) -> None:
        frame["label"] = label
        line = json.dumps(frame, ensure_ascii=False) + "\n"
        with self._lock:
            self._f.write(line)

    def close(self) -> None:
        self._f.close()


# ── 엔터 프롬프트 헬퍼 ────────────────────────────────────────────────

def _wait_enter(plock: threading.Lock, message: str) -> None:
    """메시지 출력 후 엔터 대기. KeyboardInterrupt 재발생."""
    with plock:
        print(f"\n  {message} ", end="", flush=True)
    try:
        sys.stdin.readline()
    except (EOFError, KeyboardInterrupt):
        raise KeyboardInterrupt


# ── 표시 스레드 ───────────────────────────────────────────────────────

def _display_loop(
    state: _State,
    plock: threading.Lock,
) -> None:
    ph_score  = 0.0
    amp_score = 0.0
    quality_t = 0.0

    while not state.done.is_set():
        # 수집 중이 아닐 때는 표시 중단 (프롬프트 덮어쓰기 방지)
        if not state.is_collecting():
            time.sleep(0.4)
            continue

        c          = state.round_counts_snapshot()
        tc         = state.total_counts_snapshot()
        phase_name = _PHASE_NAME[state.label]
        warmup     = state.in_warmup()

        # 3초마다 품질 점수 갱신 (웜업 중엔 스킵)
        now = time.time()
        if not warmup and now - quality_t > 3.0:
            buf = state.buf_snapshot(state.label)
            if len(buf) >= 30:
                ph_score, amp_score = _quick_quality_score(buf)
            quality_t = now

        remaining = max(0, state.target_frames - c[state.label])
        time_str  = f"  남은:{remaining:5d}프레임"

        if warmup:
            status = "  [안정화중...]"
        elif ph_score > 0 or amp_score > 0:
            best = max(ph_score, amp_score)
            status = f"  신호:{best:.1f}[{_quality_label(best)}]"
        else:
            status = ""

        with plock:
            print(
                f"\r  [{state.current_round}/{state.total_rounds}] "
                f"[{phase_name}]{time_str}  "
                f"누적L0:{tc[0]:5d}  누적L1:{tc[1]:5d}{status}  ",
                end="", flush=True,
            )
        time.sleep(0.4)

    with plock:
        print()


# ── 시리얼(UART) 소스 ─────────────────────────────────────────────────

def _run_serial(state: _State, writer: _Writer, plock: threading.Lock,
                args: argparse.Namespace) -> None:
    try:
        import serial
    except ImportError:
        sys.exit("pyserial 미설치 → pip install pyserial")

    with plock:
        print(f"시리얼 포트 열기: {args.port}  {args.baud}baud", flush=True)

    try:
        ser = serial.Serial(args.port, args.baud, timeout=1)
    except serial.SerialException as e:
        sys.exit(f"포트 열기 실패: {e}")

    with plock:
        print("연결됨. ESP32 출력 대기 중...", flush=True)

    buf = ""
    try:
        while not state.done.is_set():
            chunk = ser.read(ser.in_waiting or 1)
            if not chunk:
                continue
            buf += chunk.decode("utf-8", errors="replace")
            while "\n" in buf:
                line, buf = buf.split("\n", 1)
                line = line.strip()
                if not line:
                    continue
                try:
                    raw = json.loads(line)
                except json.JSONDecodeError:
                    continue
                frame = _raw_to_frame(raw, args.building_id, args.household_id, args.channel)
                if frame is None:
                    continue
                if state.in_warmup() or not state.is_collecting():
                    continue
                writer.write(frame, state.label)
                state.add_frame(frame)
                state.inc()
                if state.target_reached():
                    state.pause_collecting()
                    state.phase_complete.set()
    finally:
        ser.close()


# ── UDP 소스 ─────────────────────────────────────────────────────────

def _run_udp(state: _State, writer: _Writer, plock: threading.Lock,
             args: argparse.Namespace) -> None:
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.settimeout(1.0)
    sock.bind(("0.0.0.0", args.udp_port))

    with plock:
        print(f"UDP 수신 대기: 0.0.0.0:{args.udp_port}", flush=True)

    try:
        while not state.done.is_set():
            try:
                data, _ = sock.recvfrom(65535)
            except socket.timeout:
                continue
            try:
                raw = json.loads(data)
            except json.JSONDecodeError:
                continue
            frame = _raw_to_frame(raw, args.building_id, args.household_id, args.channel)
            if frame is None:
                continue
            if state.in_warmup() or not state.is_collecting():
                continue
            writer.write(frame, state.label)
            state.add_frame(frame)
            state.inc()
            if state.target_reached():
                state.pause_collecting()
                state.phase_complete.set()
    finally:
        sock.close()


# ── File 소스 (재생 / 테스트) ─────────────────────────────────────────

def _run_file(state: _State, writer: _Writer, plock: threading.Lock,
              args: argparse.Namespace) -> None:
    src = Path(args.file_path)
    if not src.exists():
        sys.exit(f"파일 없음: {src}")

    with plock:
        print(f"파일 재생: {src}  ({args.replay_hz}Hz)", flush=True)

    known = _csiframe_known_fields()
    interval = 1.0 / args.replay_hz

    # 멀티라운드 지원: 파일을 루프 재생
    while not state.done.is_set():
        with open(src, encoding="utf-8") as f:
            for line in f:
                if state.done.is_set():
                    break
                line = line.strip()
                if not line:
                    continue
                try:
                    row = json.loads(line)
                except json.JSONDecodeError:
                    continue

                # node_id str → int 대응
                if "node_id" in row:
                    try:
                        row["node_id"] = int(row["node_id"])
                    except (TypeError, ValueError):
                        pass

                frame = {k: v for k, v in row.items() if k in known}
                if state.in_warmup() or not state.is_collecting():
                    time.sleep(interval)
                    continue
                writer.write(frame, state.label)
                state.add_frame(frame)
                state.inc()
                if state.target_reached():
                    state.pause_collecting()
                    state.phase_complete.set()
                time.sleep(interval)

    state.done.set()


def _csiframe_known_fields() -> set[str]:
    try:
        from ml.datasets.schema_input import CSIFrame
        return set(CSIFrame.model_fields)
    except Exception:
        return {
            "schema_version", "building_id", "household_id",
            "node_id", "link_id", "timestamp_ms", "sequence_number",
            "subcarrier_count", "amplitude", "phase",
            "channel", "rssi_dbm", "antenna_index", "bandwidth_mhz",
        }


# ── 수집 후 진단 ──────────────────────────────────────────────────────

def _diagnose_collected(state: _State) -> None:
    """두 라벨의 스펙트럴 피크비를 비교해 수집 품질 진단."""
    print("\n[진단] 수집 데이터 신호 품질:")
    ph_scores:  dict[int, float] = {}
    amp_scores: dict[int, float] = {}

    for label in (0, 1):
        frames = state.buf_snapshot(label)
        n = len(frames)
        if n < 30:
            print(f"  label={label} ({_PHASE_NAME[label]}): 샘플 부족 ({n}개)")
            ph_scores[label] = amp_scores[label] = 0.0
            continue
        ph, amp = _quick_quality_score(frames)
        ph_scores[label]  = ph
        amp_scores[label] = amp
        ph_bar  = "=" * min(20, int(ph * 5))
        amp_bar = "=" * min(20, int(amp * 5))
        print(
            f"  label={label} ({_PHASE_NAME[label]}):  "
            f"위상={ph:.2f}[{ph_bar:<20}]  "
            f"진폭={amp:.2f}[{amp_bar:<20}]"
        )

    ph0, ph1   = ph_scores.get(0, 0.0),  ph_scores.get(1, 0.0)
    amp0, amp1 = amp_scores.get(0, 0.0), amp_scores.get(1, 0.0)
    best1 = max(ph1, amp1)
    best0 = max(ph0, amp0)

    print()
    if best1 > 2.5 and best0 < best1 * 0.8:
        print("  [OK] 호흡 신호가 명확합니다. 모델 학습에 적합합니다.")
    elif best1 > best0:
        print("  [주의] 호흡 신호가 약합니다.")
        print("    - TX-RX 정중앙 1~3m 거리에 누워서 깊게 호흡하세요")
        print("    - 금속 가구 / 두꺼운 콘크리트 벽 사이는 피하세요")
        print("    - 에어컨·선풍기를 끄고 재수집하세요")
    else:
        print("  [경고] 두 라벨이 구분되지 않습니다. 재수집 권장:")
        print("    label=0: 방 문 닫고 사람 완전히 밖으로 나간 상태")
        print("    label=1: TX-RX 정중앙에 누워 코로 천천히 호흡 (12~15회/분)")


# ── 종료 요약 ─────────────────────────────────────────────────────────

def _print_summary(state: _State, out_path: Path) -> None:
    c = state.total_counts_snapshot()
    total_target = state.target_frames * state.total_rounds
    print("\n" + "=" * 52)
    print(f"  저장: {out_path}")
    if _mac_map:
        nodes = dict(sorted(_mac_map.items(), key=lambda x: x[1]))
        print(f"  노드: {nodes}")
    print(f"  라운드: {state.total_rounds}회  |  라벨당 목표: {state.target_frames}프레임/회")
    print("-" * 52)
    for lbl, name in _PHASE_NAME.items():
        n    = c[lbl]
        warn = f"  [경고] {total_target}프레임 미만" if n < total_target else ""
        print(f"  label={lbl} ({name}): {n:5d}프레임{warn}")
    total = sum(c.values())
    print(f"  합계: {total}프레임")
    print("=" * 52)


# ── 진입점 ────────────────────────────────────────────────────────────

def main() -> None:
    ap = argparse.ArgumentParser(
        description="M2 호흡 데이터 수집 (라운드 기반 라벨링)",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "예:\n"
            "  python tools/collect_m2.py --source serial --port COM10 --baud 921600\n"
            "  python tools/collect_m2.py --source serial --port COM10 --baud 921600 --rounds 5\n"
            "  python tools/collect_m2.py --source udp    --udp-port 5001 --rounds 3\n"
        ),
    )

    ap.add_argument("--source", choices=["serial", "udp", "file"], default="serial",
                    help="프레임 소스 (기본: serial)")

    # 시리얼 옵션
    ap.add_argument("--port",  default=os.getenv("CSI_SERIAL_PORT", "COM3"),
                    help="시리얼 포트 (기본: COM3 / /dev/ttyUSB0)")
    ap.add_argument("--baud",  type=int, default=int(os.getenv("CSI_BAUD", "921600")),
                    help="보레이트 (기본: 921600)")

    # UDP 옵션
    ap.add_argument("--udp-port", type=int, default=int(os.getenv("CSI_PORT", "5001")),
                    help="UDP 수신 포트 (기본: 5001)")

    # File 옵션
    ap.add_argument("--file-path",
                    default=str(_AI_DIR / "data" / "raw" / "real" / "frames_all.jsonl"),
                    help="재생할 JSONL 파일 경로 (--source file 전용)")
    ap.add_argument("--replay-hz", type=float, default=10.0,
                    help="재생 속도 Hz (기본 10)")

    # 프레임 메타 옵션
    ap.add_argument("--building-id",  default="BLDG-001")
    ap.add_argument("--household-id", default="HOME-TEST-M2")
    ap.add_argument("--channel",      type=int, default=11)  # ESP32 AP 채널과 일치

    # 수집 제어
    ap.add_argument(
        "--target-frames", type=int, default=_DEFAULT_TARGET, metavar="N",
        help=f"라벨당 수집 목표 프레임 수 (기본: {_DEFAULT_TARGET})",
    )
    ap.add_argument(
        "--warmup", type=float, default=_DEFAULT_WARMUP, metavar="SEC",
        help=f"페이즈 시작 후 안정화 구간 (초, 기본: {_DEFAULT_WARMUP}). 이 구간 프레임 폐기",
    )
    ap.add_argument(
        "--rounds", type=int, default=1, metavar="N",
        help="수집 회차 수 (기본: 1). 라운드마다 label=0/1 각각 엔터 후 수집",
    )

    # 출력 경로
    ap.add_argument("--out-dir", default=None,
                    help="저장 디렉토리 (기본: data/raw/real/YYYYMMDD_HHMMSS)")

    args = ap.parse_args()

    if args.rounds < 1:
        ap.error("--rounds 는 1 이상이어야 합니다.")

    ts      = datetime.now().strftime("%Y%m%d_%H%M%S")
    out_dir = (Path(args.out_dir) if args.out_dir
               else _AI_DIR / "data" / "raw" / "real" / ts)
    out_path = out_dir / "frames_all.jsonl"

    state  = _State(
        warmup_sec=args.warmup,
        target_frames=args.target_frames,
        total_rounds=args.rounds,
    )
    writer = _Writer(out_path)
    plock  = threading.Lock()

    print("=" * 52)
    print("  M2 호흡 데이터 수집")
    print(f"  소스  : {args.source.upper()}", end="")
    if args.source == "serial":
        print(f"  ({args.port}, {args.baud}baud)")
    elif args.source == "udp":
        print(f"  (:{args.udp_port})")
    else:
        print()
    print(f"  저장  : {out_path}")
    print(f"  라운드: {args.rounds}회  |  라벨당 목표: {args.target_frames}프레임/회  |  웜업: {args.warmup:.0f}초")
    print("=" * 60)
    print("[수집 가이드]")
    print()
    print("  label=0 (사람 없음)")
    print("    → 방 문 닫고 사람이 완전히 방 밖으로 나가세요")
    print("    → 에어컨/선풍기 끄기")
    print()
    print("  label=1 (호흡 중)")
    print("    → TX-RX 정중앙 1~3m에 누워서")
    print("    → 코로 천천히 깊게 호흡 (12~15회/분, 약 4초 들이쉬기 4초 내쉬기)")
    print("    → 신호 품질이 '좋음(>2.5)' 확인 후 종료")
    print("=" * 60)

    # 소스 스레드 시작 (done 이벤트로 종료)
    src_fn = {"serial": _run_serial, "udp": _run_udp, "file": _run_file}[args.source]
    src_thread  = threading.Thread(target=src_fn,        args=(state, writer, plock, args), daemon=True)
    disp_thread = threading.Thread(target=_display_loop, args=(state, plock), daemon=True)
    src_thread.start()
    disp_thread.start()

    try:
        for round_num in range(1, args.rounds + 1):
            state.current_round = round_num

            with plock:
                print(f"\n{'─' * 52}")
                print(f"  Round {round_num}/{args.rounds}")
                print(f"{'─' * 52}")

            # ── label=0 ──────────────────────────────────────────────
            _wait_enter(plock, "방 밖으로 나가세요. 준비되면 엔터를 누르세요.")
            with plock:
                print(
                    f"\n[label=0] 사람 없음 수집 중...  "
                    f"({args.target_frames}프레임 완료 시 자동 정지)",
                    flush=True,
                )
            state.start_phase(0)
            state.phase_complete.wait()

            # ── label=1 ──────────────────────────────────────────────
            _wait_enter(plock, "방에 들어와 앉으세요. 준비되면 엔터를 누르세요.")
            with plock:
                print(
                    f"\n[label=1] 호흡 수집 중...  "
                    f"({args.target_frames}프레임 완료 시 자동 정지)",
                    flush=True,
                )
            state.start_phase(1)
            state.phase_complete.wait()

            # ── 라운드 완료 ───────────────────────────────────────────
            if round_num < args.rounds:
                _wait_enter(
                    plock,
                    f"Round {round_num} 완료. 다음 Round 시작하려면 엔터를 누르세요.",
                )
            else:
                with plock:
                    print(f"\n  Round {round_num} 완료. 전체 수집 완료.")

    except KeyboardInterrupt:
        with plock:
            print("\n\n[중단] Ctrl+C 감지. 수집 종료 중...", flush=True)
    finally:
        state.done.set()
        writer.close()

    _print_summary(state, out_path)
    _diagnose_collected(state)


if __name__ == "__main__":
    main()
