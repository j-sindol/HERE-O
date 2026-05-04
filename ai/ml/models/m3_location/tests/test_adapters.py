"""SubcarrierAdapter (RuView reuse + Widar 신규) shape / determinism / pretrained 인터페이스."""

from __future__ import annotations

import numpy as np
import pytest

from ml.models.m3_location.adapters import (
    RUVIEW_EMBEDDING_DIM,
    RuViewAdapter,
    WIDAR_LATENT_DIM,
    WIDAR_NATIVE_SUBCARRIERS,
    WidarAdapter,
)


@pytest.mark.parametrize("input_dim", [30, 52, 90, 128])
def test_widar_adapter_forward_shape(input_dim: int):
    adapter = WidarAdapter(input_dim=input_dim)
    arr = np.random.default_rng(0).standard_normal((4, input_dim))
    out = adapter.encode(arr)
    assert out.shape == (4, WIDAR_LATENT_DIM)
    assert out.dtype == np.float32


def test_widar_adapter_constants_r14():
    assert WIDAR_NATIVE_SUBCARRIERS == 90
    assert WIDAR_LATENT_DIM == 64


def test_widar_adapter_1d_input_supported():
    adapter = WidarAdapter(input_dim=52)
    arr = np.random.default_rng(0).standard_normal(52)
    out = adapter.encode(arr)
    assert out.shape == (1, WIDAR_LATENT_DIM)


def test_widar_adapter_dim_mismatch_raises():
    adapter = WidarAdapter(input_dim=52)
    bad = np.zeros((2, 30))
    with pytest.raises(ValueError, match="input dim mismatch"):
        adapter.encode(bad)


def test_widar_adapter_invalid_input_dim_raises():
    with pytest.raises(ValueError, match="input_dim must be positive"):
        WidarAdapter(input_dim=0)


def test_widar_adapter_deterministic_seed():
    a1 = WidarAdapter(input_dim=52, seed=7)
    a2 = WidarAdapter(input_dim=52, seed=7)
    arr = np.random.default_rng(0).standard_normal((3, 52))
    np.testing.assert_allclose(a1.encode(arr), a2.encode(arr))


def test_widar_from_pretrained_missing_file():
    with pytest.raises(FileNotFoundError, match="Pretrained Widar"):
        WidarAdapter.from_pretrained("nonexistent.pt", input_dim=52)


def test_ruview_adapter_reuse_shape():
    """자매 worktree adapter 그대로 reuse 검증."""
    adapter = RuViewAdapter(input_dim=52)
    arr = np.random.default_rng(0).standard_normal((4, 52))
    out = adapter.encode(arr)
    assert out.shape == (4, RUVIEW_EMBEDDING_DIM)
