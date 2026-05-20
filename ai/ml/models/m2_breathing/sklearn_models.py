"""M2 호흡 감지 — SVM / Random Forest 모델.

특징 벡터 기반 분류기.
FFT 룰과 동일한 predict() 인터페이스 (BreathingResult 반환).
"""

from __future__ import annotations

import pickle
import time
import uuid
from pathlib import Path

import numpy as np
from sklearn.svm import SVC
from sklearn.ensemble import RandomForestClassifier
from sklearn.preprocessing import StandardScaler
from sklearn.pipeline import Pipeline

from ...features.breathing import preprocess, extract_features, SAMPLE_RATE_HZ
from ...datasets.schema_output import BreathingResult

MODEL_VERSION_SVM = "svm_v1.0.0"
MODEL_VERSION_RF  = "rf_v1.0.0"


# ---------- 공통 베이스 ----------

class _SklearnDetector:
    """SVM / RF 공통 베이스."""

    def __init__(self, model_version: str, fs: float = SAMPLE_RATE_HZ):
        self.model_version = model_version
        self.fs = fs
        self.pipeline_: Pipeline | None = None
        self.threshold_bpm_: float = 0.0

    # ---------- 학습 ----------

    def fit(
        self,
        sessions: list,
        labels: list[int],
    ) -> "_SklearnDetector":
        """특징 추출 → 분류기 학습."""
        print(f"[{self.model_version}] 특징 추출 중... ({len(sessions)}세션)")
        X = self._extract(sessions)
        y = np.array(labels)

        self.pipeline_.fit(X, y)
        acc = (self.pipeline_.predict(X) == y).mean()
        print(f"[{self.model_version}] train accuracy: {acc:.4f}")
        return self

    # ---------- 추론 ----------

    def predict(
        self,
        frames: list,
        request_id: str | None = None,
        building_id: str = "unknown",
        household_id: str = "unknown",
    ) -> BreathingResult:
        if self.pipeline_ is None:
            raise RuntimeError("fit()을 먼저 호출하세요.")

        t_start = time.perf_counter()

        feat = self._extract([frames])
        label = int(self.pipeline_.predict(feat)[0])
        proba = self.pipeline_.predict_proba(feat)[0]  # [p0, p1]
        confidence = float(proba[label])

        detected = label == 1
        bpm = self._estimate_bpm(frames) if detected else 0.0
        latency_ms = (time.perf_counter() - t_start) * 1000

        return BreathingResult(
            request_id=request_id or str(uuid.uuid4()),
            building_id=building_id,
            household_id=household_id,
            timestamp_ms=int(time.time() * 1000),
            breathing_detected=detected,
            confidence=round(confidence, 4),
            estimated_bpm=round(bpm, 2) if detected else None,
            spectral_peak_hz=round(bpm / 60.0, 4) if detected else None,
            model_version=self.model_version,
            inference_latency_ms=round(latency_ms, 3),
            evidence={
                "proba_0": round(float(proba[0]), 4),
                "proba_1": round(float(proba[1]), 4),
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
        print(f"[{self.model_version}] 저장: {path}")

    @classmethod
    def load(cls, path: str | Path) -> "_SklearnDetector":
        with open(path, "rb") as f:
            return pickle.load(f)

    # ---------- 내부 헬퍼 ----------

    def _extract(self, sessions: list) -> np.ndarray:
        """세션 리스트 → 특징 행렬 (n_sessions, n_features)."""
        feats = []
        for frames in sessions:
            preprocessed = preprocess(frames, fs=self.fs)
            feats.append(extract_features(preprocessed, fs=self.fs))
        return np.array(feats)

    def _estimate_bpm(self, frames: list) -> float:
        """위상 FFT 피크 → BPM 추정."""
        from ...features.breathing import (
            remove_dc, unwrap_phase, bandpass_filter,
            BREATH_LOW_HZ, BREATH_HIGH_HZ, SAMPLE_RATE_HZ,
        )
        phase = np.array([f.phase for f in frames])
        phase = remove_dc(phase)
        phase = unwrap_phase(phase)
        phase = bandpass_filter(phase)

        freqs = np.fft.rfftfreq(phase.shape[0], d=1.0 / SAMPLE_RATE_HZ)
        mask = (freqs >= BREATH_LOW_HZ) & (freqs <= BREATH_HIGH_HZ)

        best_power, best_bpm = -1.0, 0.0
        for sc in range(phase.shape[1]):
            mag = np.abs(np.fft.rfft(phase[:, sc]))
            if mask.sum() < 2:
                continue
            peak_val = mag[mask].max()
            if peak_val > best_power:
                best_power = peak_val
                best_bpm = float(freqs[mask][np.argmax(mag[mask])] * 60.0)
        return best_bpm


# ---------- SVM ----------

class SVMDetector(_SklearnDetector):
    """RBF SVM 기반 호흡 감지기."""

    def __init__(self, C: float = 1.0, gamma: str = "scale", fs: float = SAMPLE_RATE_HZ):
        super().__init__(MODEL_VERSION_SVM, fs=fs)
        self.pipeline_ = Pipeline([
            ("scaler", StandardScaler()),
            ("clf", SVC(
                C=C,
                gamma=gamma,
                kernel="rbf",
                probability=True,
                random_state=42,
            )),
        ])
        self.C = C
        self.gamma = gamma


# ---------- Random Forest ----------

class RandomForestDetector(_SklearnDetector):
    """Random Forest 기반 호흡 감지기."""

    def __init__(self, n_estimators: int = 100, max_depth: int | None = None, fs: float = SAMPLE_RATE_HZ):
        super().__init__(MODEL_VERSION_RF, fs=fs)
        self.pipeline_ = Pipeline([
            ("scaler", StandardScaler()),
            ("clf", RandomForestClassifier(
                n_estimators=n_estimators,
                max_depth=max_depth,
                random_state=42,
                n_jobs=-1,
            )),
        ])
        self.n_estimators = n_estimators
        self.max_depth = max_depth
