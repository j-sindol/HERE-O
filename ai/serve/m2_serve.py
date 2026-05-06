"""M2 호흡 감지 FastAPI 서빙 엔드포인트.

실행 방법:
    cd ai
    uvicorn serve.m2_serve:app --host 0.0.0.0 --port 8000
"""

from __future__ import annotations

import logging
import uuid
from pathlib import Path

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from ml.datasets.schema_input import CSIFrame
from ml.datasets.schema_output import BreathingResult
from ml.models.m2_breathing.fft_rule import FFTRuleDetector
from ml.models.m2_breathing.lstm_model import LSTMDetector

logger = logging.getLogger(__name__)

ARTIFACT_PATH = Path("ml/models/m2_breathing/artifacts/lstm_final.pkl")
_FFT_FALLBACK_THRESHOLD = 3.5  # breathing 대역 spectral peak ratio 기본 임계값


def _load_model() -> tuple:
    """LSTM 아티팩트 로드 시도, 실패하면 FFT Rule fallback 반환."""
    if ARTIFACT_PATH.exists():
        try:
            detector = LSTMDetector.load(ARTIFACT_PATH)
            logger.info("LSTM 모델 로드 완료: %s", ARTIFACT_PATH)
            return detector, "lstm_v1.0.0"
        except Exception as exc:
            logger.warning("LSTM 로드 실패 → FFT fallback 사용: %s", exc)
    else:
        logger.info("LSTM 아티팩트 없음 (%s) → FFT fallback 사용", ARTIFACT_PATH)

    fft = FFTRuleDetector()
    fft.threshold_ = _FFT_FALLBACK_THRESHOLD
    logger.info("FFT Rule fallback 초기화 (threshold=%.2f)", _FFT_FALLBACK_THRESHOLD)
    return fft, "fft_rule_v1.0.0"


_detector, _model_version = _load_model()

app = FastAPI(title="M2 호흡 감지", version="1.0.0")


class PredictRequest(BaseModel):
    frames: list[CSIFrame] = Field(min_length=300, max_length=300)


@app.post("/m2/predict", response_model=BreathingResult)
def predict(body: PredictRequest) -> BreathingResult:
    """300프레임 CSI → 전처리 → 모델 추론 → BreathingResult."""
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
