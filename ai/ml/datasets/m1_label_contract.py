"""M1 readiness scaffold — Label contract + per-record metadata validator.

Enforces the dataset-level contract (label_0=vacant, label_1=occupied) and
the per-record metadata schema. Rejects unknown-label datasets such that
training cannot start without an explicit operator-confirmed contract.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Sequence

REQUIRED_META_KEYS: tuple[str, ...] = (
    "label",
    "session_id",
    "segment_id",
    "label_source",
    "node_id",
    "link_id",
    "fs_hz",
    "environment_memo",
)
LABEL_0_NAME = "vacant"
LABEL_1_NAME = "occupied"


class LabelContractError(ValueError):
    """Label / metadata contract violation."""


@dataclass(frozen=True)
class LabelContract:
    label_0: str
    label_1: str
    source: str
    confirmed_at: date
    notes: str = ""

    @classmethod
    def from_dict(cls, payload: dict) -> "LabelContract":
        if not isinstance(payload, dict):
            raise LabelContractError(
                "dataset has no valid label_contract — Ops isolation required"
            )
        l0 = payload.get("label_0")
        l1 = payload.get("label_1")
        src = payload.get("source")
        ca_raw = payload.get("confirmed_at")
        notes = payload.get("notes", "")
        if l0 != LABEL_0_NAME:
            raise LabelContractError(
                f"label_0 must be {LABEL_0_NAME!r}, got {l0!r}"
            )
        if l1 != LABEL_1_NAME:
            raise LabelContractError(
                f"label_1 must be {LABEL_1_NAME!r}, got {l1!r}"
            )
        if not isinstance(src, str) or not src.strip():
            raise LabelContractError("label_contract.source required (non-empty)")
        if not isinstance(ca_raw, str) or not ca_raw:
            raise LabelContractError(
                "label_contract.confirmed_at must be YYYY-MM-DD"
            )
        try:
            ca = date.fromisoformat(ca_raw)
        except ValueError as e:
            raise LabelContractError(
                f"label_contract.confirmed_at must be YYYY-MM-DD, got {ca_raw!r}"
            ) from e
        if not isinstance(notes, str):
            raise LabelContractError("label_contract.notes must be str if present")
        return cls(label_0=l0, label_1=l1, source=src, confirmed_at=ca, notes=notes)

    @classmethod
    def from_json(cls, source) -> "LabelContract":
        # dict: direct
        if isinstance(source, dict):
            return cls.from_dict(source)
        # Path: must exist and parse to dict
        if isinstance(source, Path):
            if not source.exists():
                raise LabelContractError(
                    "dataset has no valid label_contract — Ops isolation required"
                )
            try:
                payload = json.loads(source.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, OSError) as e:
                raise LabelContractError(
                    "dataset has no valid label_contract — Ops isolation required"
                ) from e
            return cls.from_dict(payload)
        # str / bytes: try JSON parse first; if it parses to dict, use that.
        if isinstance(source, (str, bytes)):
            try:
                payload = json.loads(source)
            except (json.JSONDecodeError, TypeError):
                raise LabelContractError(
                    "dataset has no valid label_contract — Ops isolation required"
                )
            return cls.from_dict(payload)
        raise LabelContractError(f"unsupported source type: {type(source)!r}")


@dataclass(frozen=True)
class MetadataSchema:
    label: int
    session_id: str
    segment_id: str  # always normalized str (P2): int→str, str passthrough
    label_source: str
    node_id: int
    link_id: str
    fs_hz: float
    environment_memo: str


def _is_clean_int(v) -> bool:
    return isinstance(v, int) and not isinstance(v, bool)


def _normalize_segment_id(value, idx: int) -> str:
    """Normalize meta.segment_id to a non-empty string.

    Accepted: non-empty str (after strip, kept verbatim) or int >= 0 (cast to
    str). Rejected: bool, float, empty/whitespace str, negative int, other
    types — all raise with a message that names `segment_id` as the cause.
    """
    if isinstance(value, bool):
        raise LabelContractError(
            f"record[{idx}] meta.segment_id must be non-empty str or int >= 0, "
            f"got bool {value!r}"
        )
    if isinstance(value, float):
        raise LabelContractError(
            f"record[{idx}] meta.segment_id must be non-empty str or int >= 0, "
            f"got float {value!r}"
        )
    if isinstance(value, int):
        if value < 0:
            raise LabelContractError(
                f"record[{idx}] meta.segment_id must be int >= 0, got {value!r}"
            )
        return str(value)
    if isinstance(value, str):
        if value.strip() == "":
            raise LabelContractError(
                f"record[{idx}] meta.segment_id required "
                f"(non-empty str after strip), got {value!r}"
            )
        return value
    raise LabelContractError(
        f"record[{idx}] meta.segment_id type invalid: {type(value).__name__} "
        f"(value={value!r})"
    )


def validate_record(meta: dict, idx: int = 0) -> MetadataSchema:
    if not isinstance(meta, dict):
        raise LabelContractError(f"record[{idx}] meta must be dict")
    for key in REQUIRED_META_KEYS:
        if key not in meta:
            raise LabelContractError(
                f"record[{idx}] meta.{key} required (missing)"
            )
    lab = meta["label"]
    if not _is_clean_int(lab) or lab not in (0, 1):
        raise LabelContractError(
            f"record[{idx}] label must be 0 or 1, got {lab!r}"
        )
    sid = meta["session_id"]
    if not isinstance(sid, str) or not sid.strip():
        raise LabelContractError(
            f"record[{idx}] meta.session_id required (non-empty str)"
        )
    seg_str = _normalize_segment_id(meta["segment_id"], idx)
    lsrc = meta["label_source"]
    if not isinstance(lsrc, str) or not lsrc.strip():
        raise LabelContractError(
            f"record[{idx}] meta.label_source required (non-empty str)"
        )
    nid = meta["node_id"]
    if not _is_clean_int(nid):
        raise LabelContractError(
            f"record[{idx}] meta.node_id required (int), got {nid!r}"
        )
    lid = meta["link_id"]
    if not isinstance(lid, str) or not lid.strip():
        raise LabelContractError(
            f"record[{idx}] meta.link_id required (non-empty str)"
        )
    fs = meta["fs_hz"]
    if (
        isinstance(fs, bool)
        or not isinstance(fs, (int, float))
        or not math.isfinite(float(fs))
        or float(fs) <= 0
    ):
        raise LabelContractError(
            f"record[{idx}] meta.fs_hz must be positive finite float, got {fs!r}"
        )
    memo = meta["environment_memo"]
    if not isinstance(memo, str) or memo.strip() == "":
        raise LabelContractError(
            f"record[{idx}] meta.environment_memo required (non-empty after strip)"
        )
    return MetadataSchema(
        label=int(lab),
        session_id=sid,
        segment_id=seg_str,
        label_source=lsrc,
        node_id=int(nid),
        link_id=lid,
        fs_hz=float(fs),
        environment_memo=memo,
    )


def validate_dataset(
    records_meta: Sequence[dict],
    contract: LabelContract,
) -> list[MetadataSchema]:
    if not records_meta:
        raise LabelContractError("dataset is empty")
    out = [validate_record(m, i) for i, m in enumerate(records_meta)]
    fs_set = {r.fs_hz for r in out}
    if len(fs_set) != 1:
        raise LabelContractError(f"inconsistent fs_hz across records: {fs_set!r}")
    # contract is intentionally accepted but not used for further constraints
    # at this scaffold stage; presence already enforced upstream.
    _ = contract
    return out
