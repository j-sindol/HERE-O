from __future__ import annotations

from collections import deque
from datetime import datetime, timezone
from typing import Any


class OccupancyStabilizer:
    """Turn fast occupancy snapshots into provisional and stable live results."""

    def __init__(
        self,
        *,
        window_size: int = 6,
        occupied_min_votes: int = 4,
        empty_min_votes: int = 4,
        sample_interval_s: float = 0.5,
    ) -> None:
        self.window_size = max(1, int(window_size))
        self.occupied_min_votes = max(1, min(int(occupied_min_votes), self.window_size))
        self.empty_min_votes = max(1, min(int(empty_min_votes), self.window_size))
        self.sample_interval_s = float(sample_interval_s)
        self._history: deque[dict[str, Any]] = deque(maxlen=self.window_size)
        self._last_publish: dict[str, Any] | None = None

    def reset(self) -> None:
        self._history.clear()
        self._last_publish = None

    def update(
        self,
        raw_result: dict[str, Any],
        *,
        mode: str,
        alive_node: list[int] | None = None,
        active_csi_node: list[int] | None = None,
    ) -> dict[str, Any]:
        raw_occupied = _is_occupied(raw_result)
        entry = {
            "occupied": raw_occupied,
            "status": str(raw_result.get("status") or "UNKNOWN"),
            "person_count": int(raw_result.get("person_count") or 0),
            "location_zone": _copy_location(raw_result.get("location_zone") or []),
            "timestamp": _ts(),
        }
        self._history.append(entry)

        occupied_votes = sum(1 for item in self._history if item["occupied"])
        empty_votes = len(self._history) - occupied_votes

        if occupied_votes >= self.occupied_min_votes:
            stabilized = {
                "person_count": 1,
                "status": "STABLE",
                "location_zone": _average_location(self._history),
            }
            phase = "stable_occupied"
        elif raw_occupied:
            stabilized = {
                "person_count": 1,
                "status": "WEAK",
                "location_zone": entry["location_zone"],
            }
            phase = "provisional_occupied"
        elif empty_votes >= self.empty_min_votes:
            stabilized = {
                "person_count": 0,
                "status": "NONE",
                "location_zone": [],
            }
            phase = "stable_empty"
        elif self._last_publish and int(self._last_publish.get("person_count") or 0) > 0:
            stabilized = {
                "person_count": 1,
                "status": "WEAK",
                "location_zone": _copy_location(self._last_publish.get("location_zone") or []),
            }
            phase = "hold_previous_occupied"
        else:
            stabilized = {
                "person_count": 0,
                "status": "NONE",
                "location_zone": [],
            }
            phase = "warmup_empty"

        self._last_publish = dict(stabilized)
        return self.snapshot(
            mode=mode,
            raw_result=raw_result,
            stabilized=stabilized,
            phase=phase,
            alive_node=alive_node or [],
            active_csi_node=active_csi_node or [],
        )

    def snapshot(
        self,
        *,
        mode: str,
        raw_result: dict[str, Any] | None = None,
        stabilized: dict[str, Any] | None = None,
        phase: str = "idle",
        alive_node: list[int] | None = None,
        active_csi_node: list[int] | None = None,
    ) -> dict[str, Any]:
        occupied_votes = sum(1 for item in self._history if item["occupied"])
        empty_votes = len(self._history) - occupied_votes
        current = stabilized or self._last_publish or {
            "person_count": 0,
            "status": "UNKNOWN",
            "location_zone": [],
        }
        return {
            "timestamp": _ts(),
            "mode": mode,
            "phase": phase,
            "sample_interval_s": self.sample_interval_s,
            "window_size": self.window_size,
            "history_count": len(self._history),
            "occupied_votes": occupied_votes,
            "empty_votes": empty_votes,
            "occupied_min_votes": self.occupied_min_votes,
            "empty_min_votes": self.empty_min_votes,
            "raw": raw_result or {},
            "stabilized": current,
            "alive_node": alive_node or [],
            "active_csi_node": active_csi_node or [],
        }


def _is_occupied(result: dict[str, Any]) -> bool:
    if int(result.get("person_count") or 0) > 0:
        return True
    return str(result.get("status") or "").upper() in {"WEAK", "STABLE"}


def _copy_location(location_zone: list[Any]) -> list[dict[str, float]]:
    copied: list[dict[str, float]] = []
    for item in location_zone:
        try:
            copied.append({"x": round(float(item["x"]), 4), "y": round(float(item["y"]), 4)})
        except (KeyError, TypeError, ValueError):
            continue
    return copied


def _average_location(history: deque[dict[str, Any]]) -> list[dict[str, float]]:
    points: list[dict[str, float]] = []
    for item in history:
        if not item.get("occupied"):
            continue
        points.extend(_copy_location(item.get("location_zone") or []))
    if not points:
        return []
    return [
        {
            "x": round(sum(point["x"] for point in points) / len(points), 4),
            "y": round(sum(point["y"] for point in points) / len(points), 4),
        }
    ]


def _ts() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"
