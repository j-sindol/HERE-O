"""M1 readiness scaffold — JSONL loader + record adapter.

Each row is split into a strict CSIFrame DTO (allow-list) plus a separate
training metadata dict, which is then validated against the label contract.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ml.datasets.m1_label_contract import (
    LabelContract,
    LabelContractError,
    MetadataSchema,
    validate_dataset,
)
from ml.datasets.schema_input import CSIFrame

CSI_FIELDS: set[str] = set(CSIFrame.model_fields.keys())
# Fields that belong to BOTH the CSI DTO and the M1 training metadata schema.
DUAL_FIELDS: frozenset[str] = frozenset({"node_id", "link_id"})


@dataclass(frozen=True)
class M1Record:
    csi: CSIFrame
    meta: MetadataSchema


def adapt_raw_row(row: dict) -> tuple[CSIFrame, dict[str, Any]]:
    """Split a raw JSONL row into (CSIFrame, raw_meta_dict)."""
    if not isinstance(row, dict):
        raise LabelContractError("row must be dict")
    csi_payload: dict[str, Any] = {}
    meta_payload: dict[str, Any] = {}
    for k, v in row.items():
        if k == "rssi" and "rssi_dbm" not in row and "rssi_dbm" in CSI_FIELDS:
            csi_payload["rssi_dbm"] = v
            continue
        if k in CSI_FIELDS:
            csi_payload[k] = v
            if k in DUAL_FIELDS:
                meta_payload[k] = v
            continue
        meta_payload[k] = v
    csi_payload.setdefault("schema_version", "1.0.0")
    csi = CSIFrame(**csi_payload)
    return csi, meta_payload


def load_jsonl(
    path: str | Path,
    contract: LabelContract,
) -> list[M1Record]:
    p = Path(path)
    if not p.exists():
        raise LabelContractError(f"data path not found: {p}")
    raws: list[tuple[CSIFrame, dict[str, Any]]] = []
    with p.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            row = json.loads(line)
            raws.append(adapt_raw_row(row))
    metas = validate_dataset([m for _, m in raws], contract)
    return [M1Record(csi=c, meta=m) for (c, _), m in zip(raws, metas)]
