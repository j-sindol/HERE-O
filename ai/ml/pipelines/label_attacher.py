"""Event-to-label rules for CSI collection segment generation."""

from __future__ import annotations

from typing import Any


STATIC_LABELS = {
    "vacant",
    "vacant_changed",
    "occupied_static",
    "breathing_normal",
    "breathing_deep",
    "breathing_hold",
    "breathing_recovery",
}

DYNAMIC_LABELS = {
    "entering",
    "exiting",
    "moving",
    "occupied_moving",
}

EXCLUDED_LABELS = {"bad_segment"}

EVENT_LABEL_MAP = {
    "vacant": "vacant",
    "vacant_start": "vacant",
    "baseline_start": "vacant",
    "baseline_started": "vacant",
    "vacant_changed": "vacant_changed",
    "furniture_changed": "vacant_changed",
    "object_moved": "vacant_changed",
    "occupied": "occupied_static",
    "occupied_static": "occupied_static",
    "person_present": "occupied_static",
    "person_entered": "entering",
    "entering": "entering",
    "person_exited": "exiting",
    "exiting": "exiting",
    "moving": "moving",
    "occupied_moving": "occupied_moving",
    "breathing_normal": "breathing_normal",
    "breathing_deep": "breathing_deep",
    "breathing_hold": "breathing_hold",
    "breathing_recovery": "breathing_recovery",
    "bad_segment": "bad_segment",
}


def normalize_event_label(event: dict[str, Any]) -> str | None:
    """Return the training label represented by a collection event.

    Session lifecycle events are boundaries only and intentionally return None.
    Unknown event types are ignored by v0 instead of being coerced into labels.
    """
    event_type = str(event.get("event_type") or "").strip().lower()
    if not event_type or event_type in {"session_start", "session_end"}:
        return None

    mapped = EVENT_LABEL_MAP.get(event_type)
    if mapped:
        return mapped

    occupancy_label = event.get("occupancy_label")
    posture = event.get("posture")
    if occupancy_label == 0:
        return "vacant"
    if occupancy_label == 1 and posture == "moving":
        return "occupied_moving"
    if occupancy_label == 1:
        return "occupied_static"
    return None


def segment_tier_for_label(label: str) -> str:
    """Map a normalized label to a training tier."""
    if label in EXCLUDED_LABELS:
        return "excluded"
    if label in DYNAMIC_LABELS:
        return "transition"
    return "core"
