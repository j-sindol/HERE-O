"""M2 호흡 감지 FastAPI 서빙 엔드포인트.

실행 방법:
    cd ai
    uvicorn serve.m2_serve:app --host 0.0.0.0 --port 8000

환경변수:
    DEVICE_SERIAL   RPi 게이트웨이 식별자 (예: RPI-MAC-aa:bb:cc:dd:ee:ff)
                    빈 문자열이면 device_serial 검증 생략
    BUILDING_ID     건물 ID (기본: "unknown")
    HOUSEHOLD_ID    세대 ID (기본: "unknown")
    UDP_HOST        UDP 바인드 주소 (기본: 0.0.0.0)
    UDP_CSI_PORT    CSI uplink 수신 포트 (기본: 5001, device-device-spec §0.3)
    WIFI_CHANNEL    Wi-Fi 채널 번호 1~13 (기본: 6)
    UDP_ENABLED     UDP 수신기 활성화 여부 (기본: true, 테스트 시 false)
"""

from __future__ import annotations

import asyncio
import json
import logging
import math
import os
import time
import uuid
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from ml.datasets.schema_input import CSIFrame
from ml.datasets.schema_output import BreathingResult
from ml.models.m2_breathing.fft_rule import FFTRuleDetector
from ml.models.m2_breathing.lstm_model import LSTMDetector

logger = logging.getLogger(__name__)

# ---------- 설정 ----------

ARTIFACT_PATH = Path("ml/models/m2_breathing/artifacts/lstm_final.pkl")
_FFT_FALLBACK_THRESHOLD = 3.5

UDP_HOST = os.getenv("UDP_HOST", "0.0.0.0")
UDP_PORT = int(os.getenv("UDP_CSI_PORT", "5001"))
DEVICE_SERIAL = os.getenv("DEVICE_SERIAL", "").strip().lower()
BUILDING_ID = os.getenv("BUILDING_ID", "unknown")
HOUSEHOLD_ID = os.getenv("HOUSEHOLD_ID", "unknown")
CHANNEL = int(os.getenv("WIFI_CHANNEL", "6"))
BUFFER_SIZE = 300  # 300프레임 = 30초 @ 10Hz

# ---------- 모델 로드 ----------

def _load_model() -> tuple:
    """LSTM 아티팩트 로드 시도, 실패하면 FFT Rule fallback."""
    if ARTIFACT_PATH.exists():
        try:
            detector = LSTMDetector.load(ARTIFACT_PATH)
            logger.info("LSTM 모델 로드 완료: %s", ARTIFACT_PATH)
            return detector, "lstm_v1.0.0"
        except Exception as exc:
            logger.warning("LSTM 로드 실패 → FFT fallback: %s", exc)
    else:
        logger.info("LSTM 아티팩트 없음 (%s) → FFT fallback", ARTIFACT_PATH)

    fft = FFTRuleDetector()
    fft.threshold_ = _FFT_FALLBACK_THRESHOLD
    logger.info("FFT Rule fallback 초기화 (threshold=%.2f)", _FFT_FALLBACK_THRESHOLD)
    return fft, "fft_rule_v1.0.0"


_detector, _model_version = _load_model()

# ---------- 링크별 CSI 버퍼 ----------

# key: (tx_mac, rx_mac)  ← device-device-spec §1.8: tx_mac 기준 source 판별
_link_buffers: dict[tuple[str, str], deque] = defaultdict(
    lambda: deque(maxlen=BUFFER_SIZE)
)

# ---------- CSI 파싱 헬퍼 ----------

def _parse_raw_csi(raw_csi: list) -> tuple[list[float], list[float]]:
    """[I, Q, I, Q, ...] → (amplitude[N], phase[N]).

    null 서브캐리어(I=0 AND Q=0): amplitude=0.0, phase=0.0으로 보존.
    이렇게 하면 서브캐리어 수가 프레임 간 일정하게 유지된다.
    """
    n = len(raw_csi) // 2
    amplitude: list[float] = []
    phase: list[float] = []
    for k in range(n):
        i_val = float(raw_csi[2 * k])
        q_val = float(raw_csi[2 * k + 1])
        amplitude.append(math.sqrt(i_val ** 2 + q_val ** 2))
        # null 서브캐리어(0,0)는 atan2(0,0)=0으로 처리
        phase.append(math.atan2(q_val, i_val) if (i_val != 0.0 or q_val != 0.0) else 0.0)
    return amplitude, phase


def _mac_to_node_id(mac: str) -> int:
    """MAC 마지막 2바이트 → 16비트 정수 node_id."""
    try:
        return int(mac.replace(":", "")[-4:], 16)
    except ValueError:
        return 0


def _iso_to_ms(ts: str) -> int:
    """ISO 8601 UTC 문자열 → Unix milliseconds."""
    try:
        dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
        return int(dt.timestamp() * 1000)
    except Exception:
        return int(time.time() * 1000)


# ---------- UDP 프로토콜 (device-device-spec §1.8) ----------

class CsiUdpProtocol(asyncio.DatagramProtocol):
    """UDP 5001 포트 CSI uplink 수신 프로토콜.

    수신 payload 명세 (§1.8):
        rx_mac, tx_mac, device_serial, sequence, rssi, timestamp, raw_csi
    그룹핑 키: tx_mac + rx_mac (링크 단위 버퍼링)
    """

    def __init__(self, loop: asyncio.AbstractEventLoop) -> None:
        self._loop = loop

    def connection_made(self, transport) -> None:  # noqa: ANN001
        logger.info("UDP CSI 수신기 준비 완료 (%s:%d)", UDP_HOST, UDP_PORT)

    def datagram_received(self, data: bytes, addr: tuple) -> None:
        try:
            payload = json.loads(data.decode("utf-8"))
            self._handle(payload, addr)
        except Exception as exc:
            logger.debug("UDP 패킷 처리 오류 (addr=%s): %s", addr, exc)

    def _handle(self, payload: dict, addr: tuple) -> None:
        # device_serial 검증 (§1.8: 불일치 uplink 폐기)
        if DEVICE_SERIAL:
            incoming = payload.get("device_serial", "").strip().lower()
            if incoming != DEVICE_SERIAL:
                return

        tx_mac = payload.get("tx_mac", "").strip().lower()
        rx_mac = payload.get("rx_mac", "").strip().lower()
        if not tx_mac or not rx_mac:
            return

        raw_csi = payload.get("raw_csi")
        if not raw_csi or len(raw_csi) < 2 or len(raw_csi) % 2 != 0:
            return

        amplitude, phase = _parse_raw_csi(raw_csi)
        n_sc = len(amplitude)

        frame = CSIFrame(
            building_id=BUILDING_ID,
            household_id=HOUSEHOLD_ID,
            node_id=_mac_to_node_id(rx_mac),
            link_id=f"{tx_mac}_to_{rx_mac}",
            timestamp_ms=_iso_to_ms(payload.get("timestamp", "")),
            sequence_number=int(payload.get("sequence", 0)),
            subcarrier_count=n_sc,
            amplitude=amplitude,
            phase=phase,
            channel=CHANNEL,
            rssi_dbm=int(payload.get("rssi", 0)),
        )

        link_key = (tx_mac, rx_mac)
        buf = _link_buffers[link_key]
        buf.append(frame)

        logger.debug("버퍼 %s→%s: %d/%d", tx_mac, rx_mac, len(buf), BUFFER_SIZE)

        if len(buf) == BUFFER_SIZE:
            frames_snapshot = list(buf)
            buf.clear()
            self._loop.run_in_executor(
                None, _run_inference, link_key, frames_snapshot
            )

    def error_received(self, exc: Exception) -> None:
        logger.warning("UDP 오류: %s", exc)


def _run_inference(link_key: tuple[str, str], frames: list[CSIFrame]) -> None:
    """300프레임 도달 시 스레드풀에서 모델 추론 실행."""
    tx_mac, rx_mac = link_key
    try:
        result = _detector.predict(
            frames,
            request_id=str(uuid.uuid4()),
            building_id=BUILDING_ID,
            household_id=HOUSEHOLD_ID,
        )
        logger.info(
            "M2 추론 link=%s→%s | detected=%s bpm=%s conf=%.3f latency=%.1fms",
            tx_mac, rx_mac,
            result.breathing_detected,
            result.estimated_bpm,
            result.confidence,
            result.inference_latency_ms,
        )
    except Exception:
        logger.exception("M2 추론 오류 link=%s→%s", tx_mac, rx_mac)


# ---------- FastAPI 앱 ----------

@asynccontextmanager
async def lifespan(app: FastAPI):
    transport = None
    if os.getenv("UDP_ENABLED", "true").lower() == "true":
        loop = asyncio.get_running_loop()
        transport, _ = await loop.create_datagram_endpoint(
            lambda: CsiUdpProtocol(loop),
            local_addr=(UDP_HOST, UDP_PORT),
        )
        logger.info("UDP CSI 수신기 바인딩 완료 %s:%d", UDP_HOST, UDP_PORT)
    yield
    if transport is not None:
        transport.close()
        logger.info("UDP CSI 수신기 종료")


app = FastAPI(title="M2 호흡 감지", version="1.0.0", lifespan=lifespan)


class PredictRequest(BaseModel):
    frames: list[CSIFrame] = Field(min_length=300, max_length=300)


@app.post("/m2/predict", response_model=BreathingResult)
def predict(body: PredictRequest) -> BreathingResult:
    """300프레임 CSI → 전처리 → 모델 추론 → BreathingResult (테스트용)."""
    first = body.frames[0]
    try:
        return _detector.predict(
            body.frames,
            request_id=str(uuid.uuid4()),
            building_id=first.building_id,
            household_id=first.household_id,
        )
    except Exception as exc:
        logger.exception("추론 오류")
        raise HTTPException(status_code=500, detail=str(exc))


@app.get("/m2/health")
def health() -> dict:
    return {"status": "ok", "model": _model_version, "device": "cpu"}
