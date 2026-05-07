"""M1 readiness scaffold — smoke fixture (mock-only, NOT training data).

Thin wrapper around `MockCSIGenerator`:
- Forces sample_rate_hz = 10.0 and subcarrier_count = 64.
- Injects exactly 12 zero subcarrier columns so the fixed mask returns 52.
- Maps `empty -> label 0`, `breathing/motion -> label 1`.
- Emits records with full M1 readiness metadata.

Marker `REPORT_BLOCKED_TEXT` is emitted in the bundle to signal that mock
fixtures are pipeline smoke evidence, not labelled training data.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

from ml.datasets.mock_generator import MockCSIGenerator
from ml.datasets.schema_input import CSIFrame
from ml.features.m1_subcarriers import DEFAULT_ZERO_COLS

DEFAULT_SCENARIO_LABELS: dict[str, int] = {
    "empty": 0,
    "breathing": 1,
    "motion": 1,
}

REPORT_BLOCKED_TEXT = "M1 training blocked by labelled data"


@dataclass(frozen=True)
class FixtureBundle:
    contract_dict: dict
    records: list[dict]
    n_sessions: int
    n_frames_per_session: int
    fs_hz: float
    report_message: str


def _zero_inject(
    frame: CSIFrame,
    zero_cols: Iterable[int],
) -> tuple[list[float], list[float]]:
    amp = list(frame.amplitude)
    phase = list(frame.phase)
    for c in zero_cols:
        if 0 <= c < len(amp):
            amp[c] = 0.0
            phase[c] = 0.0
    return amp, phase


def build_m1_smoke_fixture(
    *,
    seed: int = 42,
    scenarios: dict[str, int] | None = None,
    n_sessions_per_scenario: int = 1,
    n_frames_per_session: int = 600,
    fs_hz: float = 10.0,
    subcarrier_count: int = 64,
    zero_cols: Iterable[int] = DEFAULT_ZERO_COLS,
    environment_memo: str = "smoke fixture (mock-only, not training data)",
    label_source: str = "mock-generator-fixture",
    confirmed_at: str = "2026-05-07",
) -> FixtureBundle:
    if scenarios is None:
        scenarios = dict(DEFAULT_SCENARIO_LABELS)
    if abs(fs_hz - 10.0) > 1e-9:
        raise ValueError("smoke fixture must enforce fs_hz=10.0")
    if subcarrier_count != 64:
        raise ValueError("smoke fixture must use subcarrier_count=64")

    contract = {
        "label_0": "vacant",
        "label_1": "occupied",
        "source": "smoke-fixture",
        "confirmed_at": confirmed_at,
        "notes": "mock fixture — not training evidence",
    }

    records: list[dict] = []
    session_counter = 0
    zero_cols_t = tuple(int(c) for c in zero_cols)
    start_ts = 1_700_000_000_000

    for scenario, label in scenarios.items():
        for s in range(n_sessions_per_scenario):
            session_counter += 1
            session_id = f"smoke_{scenario}_s{s}"
            gen = MockCSIGenerator(
                building_id="bld_smoke",
                household_id="hh_smoke",
                node_id=1,
                link_id="link_smoke_1",
                subcarrier_count=subcarrier_count,
                sample_rate_hz=fs_hz,
                channel=11,
                rssi_dbm=-30,
                seed=seed + session_counter,
                realism="basic",
            )
            frames = gen.generate(
                scenario=scenario,
                n_frames=n_frames_per_session,
                start_timestamp_ms=start_ts,
            )
            # Force a >1 s gap between sessions so segment derivation cuts here too.
            start_ts += int((n_frames_per_session / fs_hz) * 1000) + 5_000
            for fr in frames:
                amp, phase = _zero_inject(fr, zero_cols_t)
                records.append(
                    {
                        "building_id": fr.building_id,
                        "household_id": fr.household_id,
                        "node_id": fr.node_id,
                        "link_id": fr.link_id,
                        "timestamp_ms": fr.timestamp_ms,
                        "sequence_number": fr.sequence_number,
                        "subcarrier_count": fr.subcarrier_count,
                        "amplitude": amp,
                        "phase": phase,
                        "channel": fr.channel,
                        "rssi_dbm": fr.rssi_dbm,
                        "label": int(label),
                        "session_id": session_id,
                        "segment_id": session_counter - 1,
                        "label_source": label_source,
                        "fs_hz": fs_hz,
                        "environment_memo": environment_memo,
                    }
                )

    return FixtureBundle(
        contract_dict=contract,
        records=records,
        n_sessions=session_counter,
        n_frames_per_session=n_frames_per_session,
        fs_hz=fs_hz,
        report_message=REPORT_BLOCKED_TEXT,
    )


def write_fixture_to_dir(bundle: FixtureBundle, out_dir: str | Path) -> dict[str, Path]:
    p = Path(out_dir)
    p.mkdir(parents=True, exist_ok=True)
    contract_path = p / "label_contract.json"
    contract_path.write_text(
        json.dumps(bundle.contract_dict, indent=2), encoding="utf-8"
    )
    jsonl_path = p / "records.jsonl"
    with jsonl_path.open("w", encoding="utf-8") as f:
        for rec in bundle.records:
            f.write(json.dumps(rec, separators=(",", ":")) + "\n")
    return {"contract": contract_path, "records": jsonl_path}
