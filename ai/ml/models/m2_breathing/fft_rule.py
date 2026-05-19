"""M2 호흡 감지 — FFT 룰 베이스라인.

핵심 지표: spectral_peak_ratio = peak / mean (호흡 대역 내)
  - 호흡 있음: 단일 피크 → 높음
  - 호흡 없음: 분산된 노이즈 → 낮음

반환: BreathingResult DTO (schema_output.py)
"""

from __future__ import annotations

import pickle
import time
import uuid
from pathlib import Path

import numpy as np

from ...features.breathing import (
    SAMPLE_RATE_HZ,
    BREATH_LOW_HZ,
    BREATH_HIGH_HZ,
    remove_dc,
    unwrap_phase,
    bandpass_filter,
)
from ...datasets.schema_output import BreathingResult

MODEL_VERSION = "fft_rule_v1.1.0"


class FFTRuleDetector:
    """FFT 룰 기반 호흡 감지기.

    fit()으로 데이터 기반 threshold 자동 결정.
    predict()로 BreathingResult DTO 반환.
    """

    def __init__(self, fs: float = SAMPLE_RATE_HZ, top_k: int = 5):
        self.fs = fs
        self.top_k = top_k
        self.threshold_: float | None = None
        self.sensitive_scs_: list[int] | None = None

    # ---------- 학습 ----------

    def fit(self, sessions: list, labels: list[int]) -> "FFTRuleDetector":
        """판별 서브캐리어 학습 후 threshold 결정."""
        # 1단계: 서브캐리어별 L0/L1 평균 peak ratio 계산 → 판별력 순위
        n_sc = 64
        sc_ratios: dict[int, dict[int, list[float]]] = {
            0: {sc: [] for sc in range(n_sc)},
            1: {sc: [] for sc in range(n_sc)},
        }
        for frames, label in zip(sessions, labels):
            phase = self._get_phase(frames)
            for sc in range(phase.shape[1]):
                ratio = self._subcarrier_peak_ratio(phase[:, sc])
                sc_ratios[label][sc].append(ratio)

        discrimination = []
        for sc in range(n_sc):
            r0 = float(np.mean(sc_ratios[0][sc])) if sc_ratios[0][sc] else 0.0
            r1 = float(np.mean(sc_ratios[1][sc])) if sc_ratios[1][sc] else 0.0
            discrimination.append((sc, r1 - r0))

        self.sensitive_scs_ = [
            sc for sc, _ in sorted(discrimination, key=lambda x: x[1], reverse=True)[:self.top_k]
        ]

        # 2단계: 판별 서브캐리어 기반 threshold 결정
        scores_0, scores_1 = [], []
        for frames, label in zip(sessions, labels):
            s = self._score(frames)
            (scores_0 if label == 0 else scores_1).append(s)

        max_0 = float(np.percentile(scores_0, 95))
        min_1 = float(np.percentile(scores_1, 5))
        self.threshold_ = (max_0 + min_1) / 2.0

        print(f"[FFTRule] sensitive_scs={self.sensitive_scs_}")
        print(f"[FFTRule] threshold={self.threshold_:.3f} "
              f"(label=0 p95={max_0:.3f}, label=1 p5={min_1:.3f})")
        return self

    # ---------- 추론 ----------

    def predict(
        self,
        frames: list,
        request_id: str | None = None,
        building_id: str = "unknown",
        household_id: str = "unknown",
    ) -> BreathingResult:
        """단일 세션 추론 → BreathingResult DTO 반환.

        Args:
            frames: CSIFrame 리스트 (30초 = 300프레임 권장)
            request_id: 요청 ID (없으면 자동 생성)
            building_id: 건물 ID
            household_id: 세대 ID

        Returns:
            BreathingResult
        """
        if self.threshold_ is None:
            raise RuntimeError("fit()을 먼저 호출하세요.")

        t_start = time.perf_counter()

        score = self._score(frames)
        detected = score >= self.threshold_
        bpm = self._estimate_bpm(frames) if detected else 0.0
        peak_hz = bpm / 60.0 if detected else None

        # confidence: threshold 대비 비율
        if detected:
            confidence = float(min(1.0, score / self.threshold_))
        else:
            confidence = float(min(1.0, self.threshold_ / (score + 1e-10)))
            confidence = 1.0 - confidence  # 없음에 대한 확신 → 있음 확신으로 뒤집기

        latency_ms = (time.perf_counter() - t_start) * 1000

        return BreathingResult(
            request_id=request_id or str(uuid.uuid4()),
            building_id=building_id,
            household_id=household_id,
            timestamp_ms=int(time.time() * 1000),
            breathing_detected=detected,
            confidence=round(confidence, 4),
            estimated_bpm=round(bpm, 2) if detected else None,
            spectral_peak_hz=round(peak_hz, 4) if peak_hz else None,
            model_version=MODEL_VERSION,
            inference_latency_ms=round(latency_ms, 3),
            evidence={
                "spectral_peak_ratio": round(score, 4),
                "threshold": round(self.threshold_, 4),
            },
        )

    def predict_batch(
        self,
        sessions: list,
        building_id: str = "unknown",
        household_id: str = "unknown",
    ) -> list[BreathingResult]:
        return [
            self.predict(f, building_id=building_id, household_id=household_id)
            for f in sessions
        ]

    # ---------- 저장/로드 ----------

    def save(self, path: str | Path) -> None:
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "wb") as f:
            pickle.dump(self, f)
        print(f"[FFTRule] 저장: {path}")

    @classmethod
    def load(cls, path: str | Path) -> "FFTRuleDetector":
        with open(path, "rb") as f:
            return pickle.load(f)

    # ---------- 내부 헬퍼 ----------

    def _get_phase(self, frames: list) -> np.ndarray:
        """(n_frames, 64) 전처리된 위상."""
        phase = np.array([f.phase for f in frames])
        phase = remove_dc(phase)
        phase = unwrap_phase(phase)
        return bandpass_filter(phase, fs=self.fs)

    def _subcarrier_peak_ratio(self, signal_1d: np.ndarray) -> float:
        """단일 서브캐리어 첨두율 (peak / mean in breath band)."""
        n = len(signal_1d)
        freqs = np.fft.rfftfreq(n, d=1.0 / self.fs)
        mag = np.abs(np.fft.rfft(signal_1d))
        mask = (freqs >= BREATH_LOW_HZ) & (freqs <= BREATH_HIGH_HZ)
        if mask.sum() < 2:
            return 0.0
        breath = mag[mask]
        mean = breath.mean()
        if mean < 1e-10:
            return 0.0
        return float(breath.max() / mean)

    def _score(self, frames: list) -> float:
        """판별 서브캐리어 mean peak ratio (fit 전: 전체 top_k max)."""
        phase = self._get_phase(frames)
        if self.sensitive_scs_ is not None:
            ratios = [self._subcarrier_peak_ratio(phase[:, sc]) for sc in self.sensitive_scs_]
            return float(np.mean(ratios))
        ratios = [
            self._subcarrier_peak_ratio(phase[:, sc])
            for sc in range(phase.shape[1])
        ]
        return float(np.max(sorted(ratios, reverse=True)[:self.top_k]))

    def _estimate_bpm(self, frames: list) -> float:
        """첨두율 최대 서브캐리어의 피크 주파수 → BPM."""
        phase = self._get_phase(frames)
        freqs = np.fft.rfftfreq(phase.shape[0], d=1.0 / self.fs)
        mask = (freqs >= BREATH_LOW_HZ) & (freqs <= BREATH_HIGH_HZ)

        best_ratio, best_bpm = -1.0, 0.0
        for sc in range(phase.shape[1]):
            mag = np.abs(np.fft.rfft(phase[:, sc]))
            if mask.sum() < 2:
                continue
            breath = mag[mask]
            mean = breath.mean()
            if mean < 1e-10:
                continue
            ratio = float(breath.max() / mean)
            if ratio > best_ratio:
                best_ratio = ratio
                best_bpm = float(freqs[mask][np.argmax(breath)] * 60.0)

        return best_bpm
