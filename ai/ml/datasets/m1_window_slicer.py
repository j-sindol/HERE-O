"""M1 readiness scaffold — segment derivation + window slicer.

Segments are split on label transition or timestamp gap > threshold.
Windows live strictly inside a single segment and are dropped if any
intra-window timestamp gap exceeds `window_gap_threshold_ms`.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Sequence

from ml.datasets.m1_loader import M1Record


class SlicerError(AssertionError):
    """Window/segment invariant violated."""


@dataclass(frozen=True)
class Segment:
    segment_id: int
    label: int
    start_idx: int
    end_idx: int  # exclusive
    ts_start_ms: int
    ts_end_ms: int
    reason: str  # "start" | "label_change" | "ts_gap"


@dataclass(frozen=True)
class Window:
    segment_id: int
    label: int
    start_idx: int
    end_idx: int  # exclusive
    ts_start_ms: int
    ts_end_ms: int


@dataclass
class DropSummary:
    total_segments: int = 0
    total_windows_attempted: int = 0
    emitted: int = 0
    dropped_by_gap: int = 0
    dropped_by_short_segment: int = 0
    by_segment: dict[int, dict[str, int]] = field(default_factory=dict)


def derive_segments(
    records: Sequence[M1Record],
    *,
    segment_gap_threshold_ms: int = 1000,
) -> list[Segment]:
    if not records:
        return []
    if records[0].csi.timestamp_ms < 0:
        raise SlicerError("timestamps must be non-negative")
    segments: list[Segment] = []
    seg_id = 0
    seg_start = 0
    prev_label = records[0].meta.label
    prev_ts = records[0].csi.timestamp_ms
    reason = "start"
    for i in range(1, len(records)):
        rec = records[i]
        ts = rec.csi.timestamp_ms
        if ts < prev_ts:
            raise SlicerError(
                f"timestamps must be monotonic non-decreasing at idx={i}"
            )
        gap = ts - prev_ts
        new_seg = False
        new_reason = ""
        if rec.meta.label != prev_label:
            new_seg = True
            new_reason = "label_change"
        elif gap > segment_gap_threshold_ms:
            new_seg = True
            new_reason = "ts_gap"
        if new_seg:
            segments.append(
                Segment(
                    segment_id=seg_id,
                    label=prev_label,
                    start_idx=seg_start,
                    end_idx=i,
                    ts_start_ms=records[seg_start].csi.timestamp_ms,
                    ts_end_ms=records[i - 1].csi.timestamp_ms,
                    reason=reason,
                )
            )
            seg_id += 1
            seg_start = i
            prev_label = rec.meta.label
            reason = new_reason
        prev_ts = ts
    segments.append(
        Segment(
            segment_id=seg_id,
            label=prev_label,
            start_idx=seg_start,
            end_idx=len(records),
            ts_start_ms=records[seg_start].csi.timestamp_ms,
            ts_end_ms=records[-1].csi.timestamp_ms,
            reason=reason,
        )
    )
    return segments


def slice_windows(
    records: Sequence[M1Record],
    segments: Sequence[Segment],
    *,
    window_size: int = 50,
    stride: int = 25,
    window_gap_threshold_ms: int = 200,
) -> tuple[list[Window], DropSummary]:
    if window_size < 2:
        raise SlicerError("window_size must be >= 2")
    if stride < 1:
        raise SlicerError("stride must be >= 1")
    out: list[Window] = []
    drop = DropSummary()
    drop.total_segments = len(segments)
    for seg in segments:
        seg_len = seg.end_idx - seg.start_idx
        bucket = drop.by_segment.setdefault(seg.segment_id, {})
        if seg_len < window_size:
            drop.dropped_by_short_segment += 1
            bucket["too_short"] = bucket.get("too_short", 0) + 1
            continue
        for w_start in range(seg.start_idx, seg.end_idx - window_size + 1, stride):
            drop.total_windows_attempted += 1
            w_end = w_start + window_size
            window_records = records[w_start:w_end]
            labels_in = {r.meta.label for r in window_records}
            if len(labels_in) != 1:
                raise SlicerError(
                    f"label inconsistency inside segment {seg.segment_id} window"
                )
            ts = [r.csi.timestamp_ms for r in window_records]
            max_gap = max(ts[k + 1] - ts[k] for k in range(len(ts) - 1))
            if max_gap > window_gap_threshold_ms:
                drop.dropped_by_gap += 1
                bucket["gap_drop"] = bucket.get("gap_drop", 0) + 1
                continue
            out.append(
                Window(
                    segment_id=seg.segment_id,
                    label=seg.label,
                    start_idx=w_start,
                    end_idx=w_end,
                    ts_start_ms=ts[0],
                    ts_end_ms=ts[-1],
                )
            )
            drop.emitted += 1
            bucket["emitted"] = bucket.get("emitted", 0) + 1
    return out, drop
