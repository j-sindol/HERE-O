"""Real HERE:O CSI dataset utilities.

This package reads edge-gateway raw JSONL files and turns them into:

- labelled collection sessions from ``events.jsonl``
- parsed CSI frames from ``csi_stream_*.jsonl``
- session quality summaries
- fixed-ish tabular window feature rows for first baseline models
"""

from .loader import LabelSession, RealCsiFrame, extract_label_sessions, iter_raw_frames, parse_csi_iq
from .quality import SessionQuality, summarize_sessions
from .windowing import build_window_feature_rows

__all__ = [
    "LabelSession",
    "RealCsiFrame",
    "SessionQuality",
    "build_window_feature_rows",
    "extract_label_sessions",
    "iter_raw_frames",
    "parse_csi_iq",
    "summarize_sessions",
]
