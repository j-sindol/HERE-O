"""M3 readiness — labels.py validator 테스트."""

from __future__ import annotations

import numpy as np
import pytest

from ml.models.m3_location.labels import (
    BlockLabel,
    N_BLOCKS,
    validate_label_array,
    validate_label_id,
)


class TestValidateLabelId:
    @pytest.mark.parametrize("v", [0, 1, 4, 7, 8])
    def test_valid_int(self, v: int) -> None:
        validate_label_id(v)

    @pytest.mark.parametrize("v", [-1, 9, 10, 100, -100])
    def test_out_of_range(self, v: int) -> None:
        with pytest.raises(ValueError, match=r"label_id must be in"):
            validate_label_id(v)

    @pytest.mark.parametrize(
        "v", ["0", "1", 1.5, 0.0, None, [0], {"label": 0}, (0,)]
    )
    def test_invalid_type(self, v: object) -> None:
        with pytest.raises(ValueError, match=r"label_id must be int"):
            validate_label_id(v)

    def test_bool_rejected(self) -> None:
        with pytest.raises(ValueError, match=r"got bool"):
            validate_label_id(True)
        with pytest.raises(ValueError, match=r"got bool"):
            validate_label_id(False)

    @pytest.mark.parametrize("v", [np.int32(3), np.int64(7), np.int8(0)])
    def test_numpy_integer_accepted(self, v: object) -> None:
        validate_label_id(v)


class TestBlockLabel:
    def test_construct_valid(self) -> None:
        bl = BlockLabel(label_id=4)
        assert bl.label_id == 4

    def test_construct_invalid(self) -> None:
        with pytest.raises(ValueError):
            BlockLabel(label_id=9)

    def test_construct_negative(self) -> None:
        with pytest.raises(ValueError):
            BlockLabel(label_id=-1)


class TestValidateLabelArray:
    def test_valid_full_range(self) -> None:
        validate_label_array(np.arange(N_BLOCKS, dtype=np.int64))

    def test_empty(self) -> None:
        validate_label_array(np.array([], dtype=np.int64))

    def test_out_of_range_high(self) -> None:
        with pytest.raises(ValueError, match=r"labels must be in"):
            validate_label_array(np.array([0, 9], dtype=np.int64))

    def test_out_of_range_negative(self) -> None:
        with pytest.raises(ValueError, match=r"labels must be in"):
            validate_label_array(np.array([-1, 0], dtype=np.int64))

    def test_non_integer_dtype(self) -> None:
        with pytest.raises(ValueError, match=r"dtype must be integer"):
            validate_label_array(np.array([0.0, 1.0]))

    def test_2d_rejected(self) -> None:
        with pytest.raises(ValueError, match=r"must be 1D"):
            validate_label_array(np.zeros((2, 2), dtype=np.int64))
