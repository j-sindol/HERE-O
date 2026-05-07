"""M1 readiness scaffold (3-6a) smoke + contract tests.

This file does NOT exercise candidate fit/predict, MLflow, or Registry. It
only validates the readiness pipeline (loader, validator, slicer, mask,
FeatureSpec) and the smoke fixture round-trip.

`test_no_deferred_training_registry_imports` is the static guard that
training / Registry / MLflow imports do not leak into the readiness modules.
"""

from __future__ import annotations

import ast
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from ml.datasets.fixtures.m1_smoke_fixture import (
    REPORT_BLOCKED_TEXT,
    build_m1_smoke_fixture,
    write_fixture_to_dir,
)
from ml.datasets.m1_label_contract import (
    LABEL_0_NAME,
    LABEL_1_NAME,
    LabelContract,
    LabelContractError,
    validate_record,
)
from ml.datasets.m1_loader import M1Record, adapt_raw_row, load_jsonl
from ml.datasets.m1_window_slicer import (
    Segment,
    SlicerError,
    derive_segments,
    slice_windows,
)
from ml.features.m1_feature_spec import (
    EXPECTED_DIM_DEFAULT,
    FeatureDimError,
    M1FeatureSpec,
    build_feature_vector,
)
from ml.features.m1_subcarriers import (
    DEFAULT_VALID_SUBCARRIER_IDX,
    DEFAULT_ZERO_COLS,
    EXPECTED_VALID_COUNT,
    SubcarrierMaskError,
    apply_mask_2d,
    compute_fixed_mask,
)


# ---------- helpers ----------

VALID_META = {
    "label": 1,
    "session_id": "s1",
    "segment_id": 0,
    "label_source": "operator",
    "node_id": 1,
    "link_id": "L1",
    "fs_hz": 10.0,
    "environment_memo": "lab seat A",
}


def _valid_contract() -> dict:
    return {
        "label_0": "vacant",
        "label_1": "occupied",
        "source": "operator-confirmed",
        "confirmed_at": "2026-05-07",
        "notes": "test",
    }


def _make_raw_csi(
    ts: int,
    label: int,
    *,
    seg_id=0,
    session: str = "s1",
    node_id: int = 1,
    link_id: str = "L1",
) -> dict:
    return {
        "building_id": "B",
        "household_id": "H",
        "node_id": node_id,
        "link_id": link_id,
        "timestamp_ms": ts,
        "sequence_number": ts,
        "subcarrier_count": 64,
        "amplitude": [1.0] * 64,
        "phase": [0.0] * 64,
        "channel": 11,
        "rssi_dbm": -30,
        "label": label,
        "session_id": session,
        "segment_id": seg_id,
        "label_source": "operator",
        "fs_hz": 10.0,
        "environment_memo": "memo",
    }


def _records_from_raws(raws: list[dict]) -> list[M1Record]:
    out: list[M1Record] = []
    for i, r in enumerate(raws):
        c, m = adapt_raw_row(r)
        out.append(M1Record(csi=c, meta=validate_record(m, idx=i)))
    return out


# ---------- E-01 ----------

def test_record_adapter_separates_label_and_dto():
    raw = _make_raw_csi(ts=1, label=1)
    raw["rssi"] = -25
    del raw["rssi_dbm"]
    csi, meta = adapt_raw_row(raw)
    assert csi.rssi_dbm == -25
    assert "label" not in csi.model_dump()
    assert csi.schema_version == "1.0.0"
    assert meta["label"] == 1
    assert meta["session_id"] == "s1"
    assert meta["environment_memo"] == "memo"


# ---------- E-02 ----------

def test_label_contract_rejects_invalid_label():
    for bad in (
        {**_valid_contract(), "label_0": "empty"},
        {**_valid_contract(), "label_1": "person"},
    ):
        with pytest.raises(LabelContractError, match=r"label_[01]"):
            LabelContract.from_dict(bad)
    for bad_label in (2, -1, "0"):
        bad = {**VALID_META, "label": bad_label}
        with pytest.raises(LabelContractError, match=r"label must be 0 or 1"):
            validate_record(bad, idx=0)


# ---------- E-03 ----------

def test_label_contract_rejects_missing_metadata():
    for field_name in VALID_META:
        bad = {k: v for k, v in VALID_META.items() if k != field_name}
        with pytest.raises(LabelContractError, match=field_name):
            validate_record(bad, idx=0)


# ---------- E-04 ----------

def test_label_contract_rejects_empty_environment_memo():
    for memo in ("", "   ", "\n\t"):
        bad = {**VALID_META, "environment_memo": memo}
        with pytest.raises(LabelContractError, match="environment_memo"):
            validate_record(bad, idx=0)


# ---------- E-05 ----------

def test_label_contract_rejects_unknown_label_dataset(tmp_path):
    # frames_all-like stub: not a contract dict
    bogus = tmp_path / "frames_all_stub.json"
    bogus.write_text("[]", encoding="utf-8")
    with pytest.raises(LabelContractError):
        LabelContract.from_json(bogus.read_text(encoding="utf-8"))
    # Path missing
    with pytest.raises(LabelContractError):
        LabelContract.from_json(tmp_path / "missing.json")


# ---------- E-06 ----------

def test_segment_derivation_uses_label_or_gap():
    raws: list[dict] = []
    for i in range(60):
        raws.append(_make_raw_csi(ts=1000 + i * 100, label=0, seg_id=0, session="s0"))
    for i in range(60):
        raws.append(_make_raw_csi(ts=7000 + i * 100, label=1, seg_id=1, session="s1"))
    for i in range(60):
        raws.append(_make_raw_csi(ts=15000 + i * 100, label=1, seg_id=2, session="s2"))
    records = _records_from_raws(raws)
    segments = derive_segments(records, segment_gap_threshold_ms=1000)
    assert len(segments) == 3
    assert [s.label for s in segments] == [0, 1, 1]
    assert segments[0].reason == "start"
    assert segments[1].reason == "label_change"
    assert segments[2].reason == "ts_gap"
    assert sum(s.end_idx - s.start_idx for s in segments) == 180


# ---------- E-07 ----------

def test_fixed_subcarrier_mask_requires_52():
    bundle = build_m1_smoke_fixture(
        seed=11,
        scenarios={"empty": 0},
        n_sessions_per_scenario=1,
        n_frames_per_session=200,
    )
    csis = [adapt_raw_row(r)[0] for r in bundle.records]
    valid = compute_fixed_mask(csis)
    assert len(valid) == EXPECTED_VALID_COUNT == 52
    assert set(range(64)) - set(valid) == set(DEFAULT_ZERO_COLS)
    bundle2 = build_m1_smoke_fixture(
        seed=12,
        scenarios={"empty": 0},
        n_sessions_per_scenario=1,
        n_frames_per_session=200,
        zero_cols=DEFAULT_ZERO_COLS[:11],
    )
    csis2 = [adapt_raw_row(r)[0] for r in bundle2.records]
    with pytest.raises(SubcarrierMaskError, match="expected 52"):
        compute_fixed_mask(csis2)


# ---------- E-08 ----------

def test_window_slicer_does_not_cross_segment_or_label():
    raws: list[dict] = []
    for i in range(100):
        raws.append(_make_raw_csi(ts=1000 + i * 100, label=0, seg_id=0, session="s0"))
    for i in range(100):
        raws.append(_make_raw_csi(ts=11000 + i * 100, label=1, seg_id=1, session="s1"))
    records = _records_from_raws(raws)
    segments = derive_segments(records, segment_gap_threshold_ms=1000)
    windows, drop = slice_windows(
        records, segments, window_size=50, stride=25, window_gap_threshold_ms=200
    )
    for w in windows:
        labels_in = {records[i].meta.label for i in range(w.start_idx, w.end_idx)}
        assert len(labels_in) == 1
        assert w.label == next(iter(labels_in))
    # 100-frame seg per side → (100-50)/25+1 = 3 windows × 2 segments
    assert len(windows) == 6
    assert drop.emitted == 6
    assert drop.dropped_by_gap == 0


# ---------- E-09 ----------

def test_window_slicer_drops_large_gap():
    raws: list[dict] = []
    ts = 1000
    for i in range(100):
        raws.append(_make_raw_csi(ts=ts, label=1, seg_id=0, session="s0"))
        # Inject a 350ms gap before frame[60] (>200ms but <segment threshold 1000)
        ts += 350 if i == 59 else 100
    records = _records_from_raws(raws)
    segments = derive_segments(records, segment_gap_threshold_ms=1000)
    assert len(segments) == 1, "350ms gap must not split segments at 1000ms threshold"
    windows, drop = slice_windows(
        records, segments, window_size=50, stride=25, window_gap_threshold_ms=200
    )
    assert drop.dropped_by_gap > 0
    assert drop.emitted + drop.dropped_by_gap == drop.total_windows_attempted


# ---------- E-10 ----------

def test_feature_spec_dim_829():
    spec = M1FeatureSpec.default()
    assert spec.expected_dim == 829 == EXPECTED_DIM_DEFAULT
    rng = np.random.RandomState(0)
    amp = rng.randn(spec.window_size, len(spec.valid_subcarrier_idx))
    phase = rng.randn(spec.window_size, len(spec.valid_subcarrier_idx))
    fv, arr = build_feature_vector(spec, amp, phase)
    assert arr.shape == (829,)
    assert arr.dtype == np.float64
    bad = replace(spec, psd_bands=((0.5, 2.0),))  # band 1 → length drift
    with pytest.raises(FeatureDimError):
        build_feature_vector(bad, amp, phase)


# ---------- E-11 ----------

def test_feature_spec_hash_stable():
    s1 = M1FeatureSpec.default()
    s2 = M1FeatureSpec.default()
    s3 = replace(s1, rolling_window=32)
    h1 = s1.sha256()
    h2 = s2.sha256()
    h3 = s3.sha256()
    assert h1 == h2
    assert h1 != h3
    assert len(h1) == 64
    s1_round = M1FeatureSpec.from_stable_json(s1.to_stable_json())
    assert s1_round.sha256() == h1


# ---------- E-12 ----------

def test_smoke_fixture_pipeline_pass(tmp_path):
    bundle = build_m1_smoke_fixture(
        seed=42,
        scenarios={"empty": 0, "breathing": 1, "motion": 1},
        n_sessions_per_scenario=2,
        n_frames_per_session=600,
    )
    paths = write_fixture_to_dir(bundle, tmp_path)
    assert paths["contract"].exists()
    assert paths["records"].exists()

    contract = LabelContract.from_json(paths["contract"])
    assert contract.label_0 == LABEL_0_NAME
    assert contract.label_1 == LABEL_1_NAME

    records = load_jsonl(paths["records"], contract)
    assert len(records) == 6 * 600  # 3 scenarios × 2 sessions × 600 frames

    csis = [r.csi for r in records]
    valid = compute_fixed_mask(csis)
    assert len(valid) == 52
    assert valid == DEFAULT_VALID_SUBCARRIER_IDX

    segments = derive_segments(records, segment_gap_threshold_ms=1000)
    # 6 sessions are 5s gap-separated and many also straddle label transitions →
    # at least 6 segments expected (one per session).
    assert len(segments) >= 6

    windows, drop = slice_windows(
        records, segments, window_size=50, stride=25, window_gap_threshold_ms=200
    )
    assert len(windows) > 0
    assert drop.emitted == len(windows)
    assert drop.dropped_by_gap == 0  # mock generator emits uniform 100ms cadence

    # Real feature pipeline check on one window.
    spec = M1FeatureSpec.default()
    sample = windows[0]
    sub = records[sample.start_idx : sample.end_idx]
    amp = np.array([list(r.csi.amplitude) for r in sub], dtype=np.float64)
    phase = np.array([list(r.csi.phase) for r in sub], dtype=np.float64)
    amp52 = apply_mask_2d(amp, valid)
    phase52 = apply_mask_2d(phase, valid)
    _fv, arr = build_feature_vector(spec, amp52, phase52)
    assert arr.shape == (829,)

    assert REPORT_BLOCKED_TEXT == bundle.report_message


# ---------- P1: metadata boundary checks (Origin follow-up) ----------

def test_segment_split_on_segment_id_change():
    """Same label / contiguous ts / same session/node/link, but segment_id
    changes mid-stream → must split into 2 segments with reason
    'segment_id_change'."""
    raws: list[dict] = []
    for i in range(50):
        raws.append(_make_raw_csi(ts=1000 + i * 100, label=1, seg_id=0, session="s1"))
    for i in range(50):
        # Continuous ts (gap 100ms), same label/session/node/link, different seg_id
        raws.append(_make_raw_csi(ts=6000 + i * 100, label=1, seg_id=1, session="s1"))
    records = _records_from_raws(raws)
    segments = derive_segments(records, segment_gap_threshold_ms=1000)
    assert len(segments) == 2
    assert segments[0].reason == "start"
    assert segments[1].reason == "segment_id_change"


def test_segment_split_on_session_id_change():
    """Same label / contiguous ts / same seg_id/node/link but different session_id
    → 'session_change'."""
    raws: list[dict] = []
    for i in range(50):
        raws.append(_make_raw_csi(ts=1000 + i * 100, label=1, seg_id=0, session="sA"))
    for i in range(50):
        raws.append(_make_raw_csi(ts=6000 + i * 100, label=1, seg_id=0, session="sB"))
    records = _records_from_raws(raws)
    segments = derive_segments(records, segment_gap_threshold_ms=1000)
    assert len(segments) == 2
    assert segments[1].reason == "session_change"


def test_segment_split_on_node_or_link_change():
    """node_id or link_id change must split a segment with reason
    'node_link_change'."""
    # node_id change
    raws: list[dict] = []
    for i in range(50):
        raws.append(
            _make_raw_csi(
                ts=1000 + i * 100, label=1, seg_id=0, session="s1",
                node_id=1, link_id="L1",
            )
        )
    for i in range(50):
        raws.append(
            _make_raw_csi(
                ts=6000 + i * 100, label=1, seg_id=0, session="s1",
                node_id=2, link_id="L1",
            )
        )
    records = _records_from_raws(raws)
    segments = derive_segments(records, segment_gap_threshold_ms=1000)
    assert len(segments) == 2
    assert segments[1].reason == "node_link_change"
    # link_id change
    raws = []
    for i in range(50):
        raws.append(
            _make_raw_csi(
                ts=1000 + i * 100, label=1, seg_id=0, session="s1",
                node_id=1, link_id="L1",
            )
        )
    for i in range(50):
        raws.append(
            _make_raw_csi(
                ts=6000 + i * 100, label=1, seg_id=0, session="s1",
                node_id=1, link_id="L2",
            )
        )
    records = _records_from_raws(raws)
    segments = derive_segments(records, segment_gap_threshold_ms=1000)
    assert len(segments) == 2
    assert segments[1].reason == "node_link_change"


def test_window_slicer_defensive_metadata_boundary():
    """Even if a malformed Segment is passed in, slice_windows must not let a
    window cross any of label/session/segment_id/node/link."""
    raws: list[dict] = []
    for i in range(50):
        raws.append(_make_raw_csi(ts=1000 + i * 100, label=1, seg_id=0, session="sA"))
    for i in range(50):
        raws.append(_make_raw_csi(ts=6000 + i * 100, label=1, seg_id=0, session="sB"))
    records = _records_from_raws(raws)
    bad_segment = Segment(
        segment_id=999,
        label=1,
        start_idx=0,
        end_idx=100,
        ts_start_ms=records[0].csi.timestamp_ms,
        ts_end_ms=records[-1].csi.timestamp_ms,
        reason="start",
    )
    with pytest.raises(SlicerError, match=r"metadata boundary violated"):
        slice_windows(
            records,
            [bad_segment],
            window_size=50,
            stride=25,
            window_gap_threshold_ms=200,
        )


# ---------- P2: segment_id type normalization ----------

def test_segment_id_str_passes_and_kept_as_str():
    meta = {**VALID_META, "segment_id": "abc-1"}
    out = validate_record(meta, idx=0)
    assert out.segment_id == "abc-1"
    assert isinstance(out.segment_id, str)


def test_segment_id_int_normalized_to_str():
    meta = {**VALID_META, "segment_id": 7}
    out = validate_record(meta, idx=0)
    assert out.segment_id == "7"
    assert isinstance(out.segment_id, str)


def test_segment_id_invalid_types_rejected():
    invalid_values = [
        "",         # empty str
        "   ",      # whitespace-only
        "\n\t",     # whitespace-only
        -1,         # negative int
        True,       # bool
        False,      # bool
        1.5,        # float
        0.0,        # float
        None,       # None type
        [],         # other type
    ]
    for value in invalid_values:
        bad = {**VALID_META, "segment_id": value}
        with pytest.raises(LabelContractError, match="segment_id"):
            validate_record(bad, idx=0)


# ---------- E-bonus: forbidden imports static guard ----------

FORBIDDEN_IMPORT_PREFIXES: tuple[str, ...] = (
    "mlflow",
    "lightgbm",
    "ml.registry",
    "ml.models.m1_baseline.candidates",
    "ml.models.m1_baseline._base",
)

READINESS_MODULES_REL: tuple[str, ...] = (
    "ml/features/m1_feature_spec.py",
    "ml/features/m1_subcarriers.py",
    "ml/datasets/m1_label_contract.py",
    "ml/datasets/m1_loader.py",
    "ml/datasets/m1_window_slicer.py",
    "ml/datasets/fixtures/m1_smoke_fixture.py",
)


def _module_imports(path: Path) -> set[str]:
    src = path.read_text(encoding="utf-8")
    tree = ast.parse(src)
    mods: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for n in node.names:
                mods.add(n.name)
        elif isinstance(node, ast.ImportFrom):
            mods.add(node.module or "")
    return mods


def _ai_root() -> Path:
    """Resolve ai/ dir from this test file (tests/ → m1_baseline → models → ml → ai)."""
    return Path(__file__).resolve().parents[4]


def test_no_deferred_training_registry_imports():
    base = _ai_root()
    for rel in READINESS_MODULES_REL:
        p = base / rel
        assert p.exists(), f"missing readiness module: {p}"
        imports = _module_imports(p)
        for imp in imports:
            for prefix in FORBIDDEN_IMPORT_PREFIXES:
                assert not imp.startswith(prefix), (
                    f"{rel} imports forbidden module: {imp!r} (prefix={prefix!r})"
                )
