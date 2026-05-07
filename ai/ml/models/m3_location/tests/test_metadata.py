"""M3 readiness — metadata.py validator 테스트."""

from __future__ import annotations

import pytest

from ml.models.m3_location.metadata import (
    REQUIRED_FIELDS,
    SegmentMetadata,
    validate_metadata,
)


def _valid_md_kwargs() -> dict:
    return dict(
        session_id="S00",
        segment_id="S00-T0001",
        label_source="manual",
        node_ids=("N00", "N01"),
        link_ids=("L00", "L01", "L02"),
        fs_hz=10.0,
        environment_memo="room A, daytime",
    )


class TestSegmentMetadataConstruct:
    def test_valid(self) -> None:
        md = SegmentMetadata(**_valid_md_kwargs())
        assert md.session_id == "S00"
        assert md.fs_hz == 10.0

    def test_empty_session_id(self) -> None:
        kw = _valid_md_kwargs()
        kw["session_id"] = ""
        with pytest.raises(ValueError, match=r"session_id"):
            SegmentMetadata(**kw)

    def test_whitespace_only_memo(self) -> None:
        kw = _valid_md_kwargs()
        kw["environment_memo"] = "   "
        with pytest.raises(ValueError, match=r"environment_memo"):
            SegmentMetadata(**kw)


class TestValidateMetadataDict:
    def test_valid_dict(self) -> None:
        validate_metadata(_valid_md_kwargs())

    @pytest.mark.parametrize("missing_field", REQUIRED_FIELDS)
    def test_missing_field(self, missing_field: str) -> None:
        kw = _valid_md_kwargs()
        del kw[missing_field]
        with pytest.raises(ValueError, match=r"missing required"):
            validate_metadata(kw)

    def test_fs_hz_zero(self) -> None:
        kw = _valid_md_kwargs()
        kw["fs_hz"] = 0
        with pytest.raises(ValueError, match=r"fs_hz must be > 0"):
            validate_metadata(kw)

    def test_fs_hz_negative(self) -> None:
        kw = _valid_md_kwargs()
        kw["fs_hz"] = -1.0
        with pytest.raises(ValueError, match=r"fs_hz must be > 0"):
            validate_metadata(kw)

    def test_fs_hz_str(self) -> None:
        kw = _valid_md_kwargs()
        kw["fs_hz"] = "10.0"
        with pytest.raises(ValueError, match=r"fs_hz must be number"):
            validate_metadata(kw)

    def test_fs_hz_bool(self) -> None:
        kw = _valid_md_kwargs()
        kw["fs_hz"] = True
        with pytest.raises(ValueError, match=r"fs_hz must be number"):
            validate_metadata(kw)

    def test_node_ids_empty_tuple(self) -> None:
        kw = _valid_md_kwargs()
        kw["node_ids"] = ()
        with pytest.raises(ValueError, match=r"node_ids must be non-empty"):
            validate_metadata(kw)

    def test_link_ids_empty_list(self) -> None:
        kw = _valid_md_kwargs()
        kw["link_ids"] = []
        with pytest.raises(ValueError, match=r"link_ids must be non-empty"):
            validate_metadata(kw)

    def test_node_ids_wrong_type(self) -> None:
        kw = _valid_md_kwargs()
        kw["node_ids"] = "N00,N01"
        with pytest.raises(ValueError, match=r"node_ids must be tuple or list"):
            validate_metadata(kw)

    def test_node_ids_non_str_element(self) -> None:
        kw = _valid_md_kwargs()
        kw["node_ids"] = (0, 1)
        with pytest.raises(ValueError, match=r"node_ids\[0\] must be str"):
            validate_metadata(kw)

    def test_unsupported_type(self) -> None:
        with pytest.raises(ValueError, match=r"must be SegmentMetadata or dict"):
            validate_metadata("not a metadata")

    def test_segment_metadata_instance(self) -> None:
        md = SegmentMetadata(**_valid_md_kwargs())
        validate_metadata(md)
