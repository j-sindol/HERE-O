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
    # NOTE: this `segment_id` is the slicer-assigned counter (int, 0-based) and
    # is intentionally distinct from the per-record metadata `meta.segment_id`
    # (str, normalized in m1_label_contract). Boundary checks compare the
    # metadata field; the slicer counter is only used to identify segments
    # downstream.
    segment_id: int
    label: int
    start_idx: int
    end_idx: int  # exclusive
    ts_start_ms: int
    ts_end_ms: int
    reason: str
    # reason ∈ {
    #   "start",
    #   "label_change",
    #   "ts_gap",
    #   "session_change",
    #   "segment_id_change",
    #   "node_link_change",
    # }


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
    """Split records into segments at any of:

      - label change                                 → reason="label_change"
      - timestamp gap > segment_gap_threshold_ms     → reason="ts_gap"
      - session_id change                            → reason="session_change"
      - meta.segment_id change                       → reason="segment_id_change"
      - node_id or link_id change                    → reason="node_link_change"

    Reason priority (when multiple boundaries fire on the same record) follows
    the order above.
    """
    if not records:
        return []
    if records[0].csi.timestamp_ms < 0:
        raise SlicerError("timestamps must be non-negative")
    segments: list[Segment] = []
    seg_counter = 0
    seg_start = 0
    first = records[0]
    prev_label = first.meta.label
    prev_ts = first.csi.timestamp_ms
    prev_session = first.meta.session_id
    prev_meta_seg = first.meta.segment_id
    prev_node = first.meta.node_id
    prev_link = first.meta.link_id
    reason = "start"
    for i in range(1, len(records)):
        rec = records[i]
        ts = rec.csi.timestamp_ms
        if ts < prev_ts:
            raise SlicerError(
                f"timestamps must be monotonic non-decreasing at idx={i}"
            )
        gap = ts - prev_ts
        new_reason = ""
        if rec.meta.label != prev_label:
            new_reason = "label_change"
        elif gap > segment_gap_threshold_ms:
            new_reason = "ts_gap"
        elif rec.meta.session_id != prev_session:
            new_reason = "session_change"
        elif rec.meta.segment_id != prev_meta_seg:
            new_reason = "segment_id_change"
        elif rec.meta.node_id != prev_node or rec.meta.link_id != prev_link:
            new_reason = "node_link_change"
        if new_reason:
            segments.append(
                Segment(
                    segment_id=seg_counter,
                    label=prev_label,
                    start_idx=seg_start,
                    end_idx=i,
                    ts_start_ms=records[seg_start].csi.timestamp_ms,
                    ts_end_ms=records[i - 1].csi.timestamp_ms,
                    reason=reason,
                )
            )
            seg_counter += 1
            seg_start = i
            prev_label = rec.meta.label
            prev_session = rec.meta.session_id
            prev_meta_seg = rec.meta.segment_id
            prev_node = rec.meta.node_id
            prev_link = rec.meta.link_id
            reason = new_reason
        prev_ts = ts
    segments.append(
        Segment(
            segment_id=seg_counter,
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
            # Defensive metadata boundary check: even if derive_segments was
            # bypassed or a malformed Segment was supplied, never let a window
            # cross any of the boundary fields.
            labels_in = {r.meta.label for r in window_records}
            sessions_in = {r.meta.session_id for r in window_records}
            seg_ids_in = {r.meta.segment_id for r in window_records}
            nodes_in = {r.meta.node_id for r in window_records}
            links_in = {r.meta.link_id for r in window_records}
            if (
                len(labels_in) != 1
                or len(sessions_in) != 1
                or len(seg_ids_in) != 1
                or len(nodes_in) != 1
                or len(links_in) != 1
            ):
                raise SlicerError(
                    "metadata boundary violated inside segment "
                    f"{seg.segment_id}: labels={sorted(labels_in)}, "
                    f"sessions={sorted(sessions_in)}, segments={sorted(seg_ids_in)}, "
                    f"nodes={sorted(nodes_in)}, links={sorted(links_in)}"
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
