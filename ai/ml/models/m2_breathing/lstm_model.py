"""M2 호흡 감지 — LSTM 모델.

시계열 패턴 학습 기반 분류기.
입력: (window_frames, 128) → amplitude 64 + phase 64
"""

from __future__ import annotations

import pickle
import time
import uuid
from pathlib import Path

import numpy as np

from ...datasets.schema_output import BreathingResult
from ...features.breathing import (
    remove_dc, unwrap_phase, bandpass_filter,
    SAMPLE_RATE_HZ, BREATH_LOW_HZ, BREATH_HIGH_HZ,
)

MODEL_VERSION = "lstm_v1.0.0"


class LSTMDetector:
    """LSTM 기반 호흡 감지기.

    구조:
        LSTM(128 → 128) → Dropout(0.3)
        LSTM(128 → 64)
        Linear(64 → 2) → Softmax
    """

    def __init__(
        self,
        input_size: int = 128,
        hidden_size: int = 128,
        num_layers: int = 2,
        dropout: float = 0.3,
        lr: float = 1e-4,
        epochs: int = 50,
        batch_size: int = 32,
        device: str | None = None,
        torch_seed: int = 42,
        scheduler_patience: int = 5,
        scheduler_factor: float = 0.5,
        early_stopping_patience: int = 10,
    ):
        self.input_size = input_size
        self.hidden_size = hidden_size
        self.num_layers = num_layers
        self.dropout = dropout
        self.lr = lr
        self.epochs = epochs
        self.batch_size = batch_size
        self.torch_seed = torch_seed
        self.scheduler_patience = scheduler_patience
        self.scheduler_factor = scheduler_factor
        self.early_stopping_patience = early_stopping_patience
        self.model_ = None
        self.device_ = None
        self._device_str = device

    # ---------- 학습 ----------

    def fit(
        self,
        sessions: list,
        labels: list[int],
        val_sessions: list | None = None,
        val_labels: list[int] | None = None,
    ) -> "LSTMDetector":
        import torch
        import torch.nn as nn
        from torch.utils.data import DataLoader, TensorDataset

        torch.manual_seed(self.torch_seed)

        device = self._get_device()
        self.device_ = device

        X = self._sessions_to_tensor(sessions)   # (N, T, 128)
        y = torch.tensor(labels, dtype=torch.long)

        dataset = TensorDataset(X, y)
        loader = DataLoader(dataset, batch_size=self.batch_size, shuffle=True)

        self.model_ = _LSTMNet(
            input_size=self.input_size,
            hidden_size=self.hidden_size,
            num_layers=self.num_layers,
            dropout=self.dropout,
        ).to(device)

        optimizer = torch.optim.Adam(self.model_.parameters(), lr=self.lr)
        criterion = nn.CrossEntropyLoss()
        scheduler = torch.optim.lr_scheduler.ReduceLROnPlateau(
            optimizer, mode="max",
            patience=self.scheduler_patience,
            factor=self.scheduler_factor,
        )

        print(
            f"[LSTM] 학습 시작 "
            f"(epochs={self.epochs}, lr={self.lr:.0e}, "
            f"sched_patience={self.scheduler_patience}, "
            f"es_patience={self.early_stopping_patience}, device={device})"
        )

        best_val_acc = -1.0
        es_counter   = 0
        best_state   = None

        for epoch in range(self.epochs):
            self.model_.train()
            total_loss, correct, total = 0.0, 0, 0

            for xb, yb in loader:
                xb, yb = xb.to(device), yb.to(device)
                optimizer.zero_grad()
                logits = self.model_(xb)
                loss = criterion(logits, yb)
                loss.backward()
                optimizer.step()

                total_loss += loss.item() * len(yb)
                correct += (logits.argmax(1) == yb).sum().item()
                total += len(yb)

            train_acc  = correct / total
            current_lr = optimizer.param_groups[0]["lr"]
            log = (
                f"  epoch {epoch+1:3d}/{self.epochs} | "
                f"loss={total_loss/total:.4f} | acc={train_acc:.4f} | "
                f"lr={current_lr:.2e}"
            )

            if val_sessions and val_labels:
                val_acc = self._eval_accuracy(val_sessions, val_labels)
                log += f" | val_acc={val_acc:.4f}"
                scheduler.step(val_acc)

                if val_acc > best_val_acc:
                    best_val_acc = val_acc
                    es_counter   = 0
                    best_state   = {k: v.clone() for k, v in self.model_.state_dict().items()}
                else:
                    es_counter += 1

            print(log)

            if val_sessions and val_labels and es_counter >= self.early_stopping_patience:
                print(
                    f"  [EarlyStopping] {epoch+1}epoch에서 조기 종료 "
                    f"(best val_acc={best_val_acc:.4f})"
                )
                break

        if best_state is not None:
            self.model_.load_state_dict(best_state)
            print(f"  [Restored] best val_acc={best_val_acc:.4f} 가중치 복원")

        return self

    # ---------- 추론 ----------

    def predict(
        self,
        frames: list,
        request_id: str | None = None,
        building_id: str = "unknown",
        household_id: str = "unknown",
    ) -> BreathingResult:
        if self.model_ is None:
            raise RuntimeError("fit()을 먼저 호출하세요.")

        import torch

        t_start = time.perf_counter()

        self.model_.eval()
        with torch.no_grad():
            x = self._sessions_to_tensor([frames]).to(self.device_)
            logits = self.model_(x)
            proba = torch.softmax(logits, dim=1)[0].cpu().numpy()

        label = int(proba.argmax())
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
            model_version=MODEL_VERSION,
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
        import torch
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        torch.save({
            "model_state": self.model_.state_dict(),
            "config": {
                "input_size": self.input_size,
                "hidden_size": self.hidden_size,
                "num_layers": self.num_layers,
                "dropout": self.dropout,
            },
        }, path)
        print(f"[LSTM] 저장: {path}")

    @classmethod
    def load(cls, path: str | Path) -> "LSTMDetector":
        import torch
        ckpt = torch.load(path, map_location="cpu")
        cfg = ckpt["config"]
        obj = cls(**cfg)
        obj.model_ = _LSTMNet(**cfg)
        obj.model_.load_state_dict(ckpt["model_state"])
        obj.device_ = torch.device("cpu")
        return obj

    # ---------- 내부 헬퍼 ----------

    def _get_device(self):
        import torch
        if self._device_str:
            return torch.device(self._device_str)
        return torch.device("cuda" if torch.cuda.is_available() else "cpu")

    def _sessions_to_tensor(self, sessions: list):
        """CSIFrame 세션 리스트 → (N, T, 128) float32 tensor."""
        import torch
        arrays = []
        for frames in sessions:
            amp = np.array([f.amplitude for f in frames])    # (T, 64)
            phase = np.array([f.phase for f in frames])      # (T, 64)
            x = np.concatenate([amp, phase], axis=1)         # (T, 128)
            arrays.append(x)
        return torch.tensor(np.array(arrays), dtype=torch.float32)

    def _eval_accuracy(self, sessions: list, labels: list[int]) -> float:
        import torch
        self.model_.eval()
        with torch.no_grad():
            X = self._sessions_to_tensor(sessions).to(self.device_)
            preds = self.model_(X).argmax(1).cpu().numpy()
        return float((preds == np.array(labels)).mean())

    def _estimate_bpm(self, frames: list) -> float:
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
            peak = mag[mask].max()
            if peak > best_power:
                best_power = peak
                best_bpm = float(freqs[mask][np.argmax(mag[mask])] * 60.0)
        return best_bpm


# ---------- LSTM 네트워크 ----------

class _LSTMNet:
    """순수 PyTorch LSTM 네트워크."""

    def __new__(cls, input_size, hidden_size, num_layers, dropout):
        import torch.nn as nn

        class Net(nn.Module):
            def __init__(self):
                super().__init__()
                self.lstm = nn.LSTM(
                    input_size=input_size,
                    hidden_size=hidden_size,
                    num_layers=num_layers,
                    dropout=dropout if num_layers > 1 else 0.0,
                    batch_first=True,
                )
                self.dropout = nn.Dropout(dropout)
                self.fc = nn.Linear(hidden_size, 2)

            def forward(self, x):
                out, _ = self.lstm(x)
                out = self.dropout(out[:, -1, :])  # 마지막 타임스텝
                return self.fc(out)

        return Net()
