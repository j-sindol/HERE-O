from __future__ import annotations

import json
from pathlib import Path


SCHEMA_DIR = Path(__file__).resolve().parents[1]

EXPECTED_SCHEMA_FILES = {
    "raw_csi.schema.json",
    "events.schema.json",
    "labeled_segments.schema.json",
    "segment_quality_report.schema.json",
    "manifest.schema.json",
}

DERIVED_SCHEMA_FILES = {
    "labeled_segments.schema.json",
    "segment_quality_report.schema.json",
    "manifest.schema.json",
}


def _load_schema(name: str) -> dict:
    return json.loads((SCHEMA_DIR / name).read_text(encoding="utf-8"))


def test_schema_file_set_is_exactly_collection_artifact_v1_contracts():
    files = {path.name for path in SCHEMA_DIR.glob("*.schema.json")}

    assert files == EXPECTED_SCHEMA_FILES


def test_all_schemas_declare_json_schema_draft_and_hereo_version_metadata():
    for name in EXPECTED_SCHEMA_FILES:
        schema = _load_schema(name)

        assert schema["$schema"] == "https://json-schema.org/draft/2020-12/schema"
        assert schema["$id"].startswith("https://hereo.ai/schemas/collection/")
        assert schema["type"] == "object"
        assert schema["title"]
        assert schema["description"]
        assert schema["x-hereo-schema-version"].endswith("_v1")


def test_raw_and_event_schemas_preserve_legacy_append_only_artifacts():
    for name in ("raw_csi.schema.json", "events.schema.json"):
        schema = _load_schema(name)
        required = set(schema["required"])
        immutability = schema["x-hereo-immutability"]
        text = json.dumps(schema, ensure_ascii=True).lower()

        assert "schema_version" not in required
        assert immutability["append_only"] is True
        assert immutability["legacy_without_schema_version"] is True
        assert "immutable" in text
        assert "append-only" in text
        assert "legacy" in text


def test_derived_artifacts_require_schema_version_and_disallow_extra_fields():
    for name in DERIVED_SCHEMA_FILES:
        schema = _load_schema(name)
        required = set(schema["required"])
        version = schema["x-hereo-schema-version"]

        assert "schema_version" in required
        assert schema["properties"]["schema_version"]["const"] == version
        assert schema["additionalProperties"] is False


def test_raw_csi_schema_covers_rpi_recorder_record_shape():
    schema = _load_schema("raw_csi.schema.json")
    required = set(schema["required"])
    csi = schema["properties"]["csi"]

    assert {
        "timestamp_ms",
        "timestamp",
        "run_id",
        "room_id",
        "mode",
        "link_id",
        "tx_mac",
        "rx_mac",
        "seq",
        "rssi",
        "freq_mhz",
        "csi",
    }.issubset(required)
    assert set(csi["required"]) == {"format", "subcarrier_count", "values"}
    assert csi["properties"]["format"]["const"] == "complex_iq"
    assert csi["properties"]["values"]["items"]["minItems"] == 2
    assert csi["properties"]["values"]["items"]["maxItems"] == 2


def test_events_schema_covers_collection_ui_label_shape():
    schema = _load_schema("events.schema.json")
    required = set(schema["required"])
    properties = schema["properties"]

    assert {
        "event_id",
        "timestamp_ms",
        "timestamp",
        "event_type",
        "room_id",
        "run_id",
        "label_source",
        "transition_guard_seconds",
        "raw_csi_file_count",
        "active_rx_nodes",
        "registered_nodes",
    }.issubset(required)
    assert properties["occupancy_label"]["enum"] == [0, 1, None]
    assert properties["location_schema"]["enum"] == ["3x3", "2x2", None]
    assert properties["grid_shape"]["items"]["minimum"] == 1


def test_labeled_segments_schema_has_boundary_tier_and_quality_contracts():
    schema = _load_schema("labeled_segments.schema.json")
    props = schema["properties"]
    quality = props["quality"]

    assert props["tier"]["enum"] == ["core", "transition", "excluded"]
    assert props["boundary_source"]["enum"] == [
        "event_only",
        "event+changepoint",
        "rule_window",
    ]
    assert "raw_csi_refs" in schema["required"]
    assert set(quality["required"]).issuperset(
        {"status", "frame_count", "max_gap_ms", "tx_coverage", "rx_coverage"}
    )
    assert "bad_segment_marker" in quality["properties"]["status"]["enum"]


def test_quality_report_and_manifest_keep_reprocessing_auditable():
    quality_report = _load_schema("segment_quality_report.schema.json")
    manifest = _load_schema("manifest.schema.json")

    assert {"summary", "thresholds", "segments"}.issubset(quality_report["required"])
    assert {"usable_seconds", "quality_counts"}.issubset(
        quality_report["properties"]["summary"]["required"]
    )
    assert {"raw_files", "event_files", "derived_artifacts", "source_sha256"}.issubset(
        manifest["properties"]["artifacts"]["required"]
    )
    assert manifest["properties"]["raw_immutability"]["properties"]["source_of_truth"]["const"] is True
    assert manifest["properties"]["raw_immutability"]["properties"]["raw_files_append_only"]["const"] is True
