"""M2 호흡 감지 스트리밍 엔진.

device-device-spec §1.8 (UDP CSI uplink) 및 §2.3 (JSONL recording) 형식을 모두 수용한다.

  §1.8 UDP uplink 필드:
    rx_mac, tx_mac, device_serial, sequence, rssi, timestamp, raw_csi

  §2.3 JSONL recording 필드:
    type, home_id, sequence, cycle_index, cycle_tx_mac, timestamp,
    freq_mhz, rssi, tx_mac, rx_mac, tx_esp_num, rx_esp_num, esp_num,
    link_id, iq                               ← raw_csi 대신 iq 사용

환경변수:
  DEVICE_SERIAL   소유 게이트웨이 식별자. 설정 시 불일치 프레임 폐기 (§1.8 규칙)
  BUILDING_ID     건물 ID (기본: "unknown")
  HOUSEHOLD_ID    세대 ID (기본: "unknown")
  WIFI_CHANNEL    Wi-Fi 채널 기본값 — freq_mhz 필드 없을 때 사용 (기본: 6)
"""

from __future__ import annotations

import logging
import math
import os
import time
import uuid
from collections import defaultdict, deque
from datetime import datetime
from pathlib import Path

from ml.datasets.schema_input import CSIFrame
from ml.datasets.schema_output import BreathingResult
from ml.models.m2_breathing.fft_rule import FFTRuleDetector
from ml.models.m2_breathing.lstm_model import LSTMDetector
from ml.models.m2_breathing.sklearn_models import SVMDetector

logger = logging.getLogger(__name__)

# ---------- 설정 ----------

BUFFER_SIZE = 600  # 20Hz × 30sec
_FFT_FALLBACK_THRESHOLD = 3.5
_ARTIFACT_DIR = Path(__file__).parent.parent / "ml/models/m2_breathing/artifacts"
_SVM_PATH  = _ARTIFACT_DIR / "svm.pkl"
_LSTM_PATH = _ARTIFACT_DIR / "lstm_final.pkl"

# §0.2: device_serial 비교는 대소문자 구분 없음
DEVICE_SERIAL = os.getenv("DEVICE_SERIAL", "").strip().lower()
BUILDING_ID   = os.getenv("BUILDING_ID", "unknown")
HOUSEHOLD_ID  = os.getenv("HOUSEHOLD_ID", "unknown")
_DEFAULT_CH   = int(os.getenv("WIFI_CHANNEL", "6"))


# ---------- 모델 로드 ----------

def _load_model() -> tuple:
    # SVM 우선 (val F1=0.8421, accuracy=0.8500, latency=26ms — hereo 실데이터 기준 최고)
    if _SVM_PATH.exists():
        try:
            detector = SVMDetector.load(_SVM_PATH)
            logger.info("SVM 모델 로드 완료: %s", _SVM_PATH)
            return detector, "svm_v1.0.0"
        except Exception as exc:
            logger.warning("SVM 로드 실패: %s", exc)

    if _LSTM_PATH.exists():
        try:
            detector = LSTMDetector.load(_LSTM_PATH)
            logger.info("LSTM 모델 로드 완료: %s", _LSTM_PATH)
            return detector, "lstm_v1.0.0"
        except Exception as exc:
            logger.warning("LSTM 로드 실패 → FFT fallback: %s", exc)
    else:
        logger.info("SVM/LSTM 아티팩트 없음 → FFT fallback")

    fft = FFTRuleDetector()
    fft.threshold_ = _FFT_FALLBACK_THRESHOLD
    return fft, "fft_rule_v1.0.0"


# ---------- 헬퍼 ----------

_TARGET_SC = 64


def _parse_raw_csi(raw_csi: list) -> tuple[list[float], list[float]]:
    """[I, Q, I, Q, ...] → (amplitude[64], phase[64]).

    null 서브캐리어(I=0 AND Q=0): amplitude=0.0, phase=0.0 보존.
    서브캐리어 수가 64 초과인 경우 등간격 인덱스로 64개로 다운샘플.
    """
    n = len(raw_csi) // 2
    amplitude: list[float] = []
    phase: list[float] = []
    for k in range(n):
        i_val = float(raw_csi[2 * k])
        q_val = float(raw_csi[2 * k + 1])
        amplitude.append(math.sqrt(i_val ** 2 + q_val ** 2))
        phase.append(math.atan2(q_val, i_val) if (i_val != 0.0 or q_val != 0.0) else 0.0)

    if n > _TARGET_SC:
        import numpy as _np
        idx = _np.linspace(0, n - 1, _TARGET_SC, dtype=int).tolist()
        amplitude = [amplitude[i] for i in idx]
        phase = [phase[i] for i in idx]

    return amplitude, phase


def _iso_to_ms(ts: str) -> int:
    """ISO 8601 UTC 문자열 → Unix milliseconds. 파싱 실패 시 현재 시각."""
    try:
        dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
        return int(dt.timestamp() * 1000)
    except Exception:
        return int(time.time() * 1000)


def _freq_to_channel(freq_mhz: int) -> int:
    """2.4 GHz 주파수 → Wi-Fi 채널 번호 (2407 + ch×5 = freq).

    유효 범위: 1~13. 범위 밖이면 클램프.
    """
    return max(1, min(13, (freq_mhz - 2407) // 5))


# ---------- 엔진 ----------

class BreathingEngine:
    """링크별 CSI 스트리밍 버퍼 + 600프레임(30초@20Hz) 도달 시 호흡 추론.

    device-device-spec §1.8 / §2.3 형식 모두 수용.
    모델 우선순위: SVM → LSTM → FFT fallback

    사용 예::

        engine = BreathingEngine()
        result = engine.push(frame_dict)   # 600프레임 차면 BreathingResult, 아니면 None
        last   = engine.get_result()
    """

    def __init__(self) -> None:
        self._detector, self._model_version = _load_model()
        self._buffers: dict[tuple[str, str], deque] = defaultdict(
            lambda: deque(maxlen=BUFFER_SIZE)
        )
        self._last_result: BreathingResult | None = None

    # ------------------------------------------------------------------

    def push(self, frame: dict) -> BreathingResult | None:
        """CSI 프레임 1개를 링크 버퍼에 추가하고, 300프레임이 차면 추론 결과 반환.

        Args:
            frame: device-device-spec §1.8 또는 §2.3 형식의 dict.
                   CSI 데이터는 ``raw_csi`` (§1.8) 또는 ``iq`` (§2.3) 중 하나.

        Returns:
            600프레임 도달 시 BreathingResult, 미만이면 None.
            device_serial 불일치 시 None (§1.8 규칙).
        """
        # §1.8: device_serial 불일치 프레임 폐기
        if DEVICE_SERIAL:
            incoming = str(frame.get("device_serial", "")).strip().lower()
            if incoming and incoming != DEVICE_SERIAL:
                logger.debug(
                    "device_serial 불일치 폐기 (expected=%s, got=%s)",
                    DEVICE_SERIAL, incoming,
                )
                return None

        tx_mac = str(frame.get("tx_mac", "")).strip().lower()
        rx_mac = str(frame.get("rx_mac", "")).strip().lower()

        # §2.3: iq 우선, §1.8: raw_csi fallback
        iq_data: list = frame.get("iq") or frame.get("raw_csi") or []
        if len(iq_data) < 2 or len(iq_data) % 2 != 0:
            logger.debug("CSI 데이터 부족 또는 홀수 길이 — 프레임 폐기 (link=%s→%s)", tx_mac, rx_mac)
            return None

        amplitude, phase = _parse_raw_csi(iq_data)
        n_sc = len(amplitude)

        # §2.3: home_id → building_id. 없으면 env var 기본값
        home_id: str | None = frame.get("home_id")
        building_id = home_id if home_id else BUILDING_ID

        # §2.3: freq_mhz → channel 변환. 없으면 env var 기본값
        freq_mhz = frame.get("freq_mhz")
        channel = _freq_to_channel(int(freq_mhz)) if freq_mhz else _DEFAULT_CH

        # §2.3: link_id 사전 계산값 우선, 없으면 mac 조합
        link_id: str = frame.get("link_id") or f"{tx_mac}_to_{rx_mac}"

        # §1.8 / §2.3: ISO 8601 timestamp → ms. 없으면 현재 시각
        ts_raw: str = frame.get("timestamp", "")
        timestamp_ms = _iso_to_ms(ts_raw) if ts_raw else int(time.time() * 1000)

        csi_frame = CSIFrame(
            building_id=building_id,
            household_id=HOUSEHOLD_ID,
            node_id=int(frame.get("rx_esp_num", 0)),
            link_id=link_id,
            timestamp_ms=timestamp_ms,
            sequence_number=int(frame.get("sequence", 0)),
            subcarrier_count=n_sc,
            amplitude=amplitude,
            phase=phase,
            channel=channel,
            rssi_dbm=int(frame.get("rssi", 0)),
        )

        link_key = (tx_mac, rx_mac)
        buf = self._buffers[link_key]
        buf.append(csi_frame)

        logger.debug("버퍼 %s→%s: %d/%d", tx_mac, rx_mac, len(buf), BUFFER_SIZE)

        if len(buf) < BUFFER_SIZE:
            return None

        frames_snapshot = list(buf)
        for _ in range(BUFFER_SIZE // 2):
            buf.popleft()

        result = self._detector.predict(
            frames_snapshot,
            request_id=str(uuid.uuid4()),
            building_id=building_id,
            household_id=HOUSEHOLD_ID,
        )
        self._last_result = result
        logger.info(
            "M2 추론 link=%s→%s | detected=%s bpm=%s conf=%.3f latency=%.1fms",
            tx_mac, rx_mac,
            result.breathing_detected,
            result.estimated_bpm,
            result.confidence,
            result.inference_latency_ms,
        )
        return result

    def get_result(self) -> BreathingResult | None:
        """가장 최근 추론 결과 반환 (아직 추론 없으면 None)."""
        return self._last_result
