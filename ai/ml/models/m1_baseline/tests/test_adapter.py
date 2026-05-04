"""RuViewAdapter 입력 dim 변환 정합 검증.

mock weight (deterministic random init) 동작 + from_pretrained 인터페이스 검증.
"""

from __future__ import annotations

import numpy as np
import pytest
import torch

from ml.models.m1_baseline.adapters.ruview_adapter import (
    RUVIEW_EMBEDDING_DIM,
    RuViewAdapter,
)


def test_adapter_output_shape_2d():
    adapter = RuViewAdapter(input_dim=52, seed=42)
    x = torch.randn(8, 52)
    out = adapter(x)
    assert out.shape == (8, RUVIEW_EMBEDDING_DIM)


def test_adapter_encode_numpy_1d_to_2d():
    adapter = RuViewAdapter(input_dim=52, seed=42)
    arr = np.random.default_rng(0).standard_normal(52).astype(np.float32)
    emb = adapter.encode(arr)
    assert emb.shape == (1, RUVIEW_EMBEDDING_DIM)


def test_adapter_encode_numpy_2d():
    adapter = RuViewAdapter(input_dim=52, seed=42)
    arr = np.random.default_rng(0).standard_normal((4, 52)).astype(np.float32)
    emb = adapter.encode(arr)
    assert emb.shape == (4, RUVIEW_EMBEDDING_DIM)


def test_adapter_encode_dim_mismatch_raises():
    adapter = RuViewAdapter(input_dim=52, seed=42)
    bad = np.zeros((3, 64), dtype=np.float32)
    with pytest.raises(ValueError, match="input dim mismatch"):
        adapter.encode(bad)


def test_adapter_init_invalid_dim():
    with pytest.raises(ValueError):
        RuViewAdapter(input_dim=0)


def test_adapter_deterministic_init():
    """동일 seed → 동일 가중치."""
    a1 = RuViewAdapter(input_dim=52, seed=42)
    a2 = RuViewAdapter(input_dim=52, seed=42)
    arr = np.random.default_rng(0).standard_normal(52).astype(np.float32)
    np.testing.assert_array_equal(a1.encode(arr), a2.encode(arr))


def test_adapter_from_pretrained_missing_file(tmp_path):
    bad_path = tmp_path / "missing.pt"
    with pytest.raises(FileNotFoundError):
        RuViewAdapter.from_pretrained(bad_path, input_dim=52)


def test_adapter_from_pretrained_state_dict_load(tmp_path):
    """state_dict 저장 → from_pretrained 로드 → forward 결과 일치."""
    src = RuViewAdapter(input_dim=52, seed=7)
    path = tmp_path / "weights.pt"
    torch.save(src.state_dict(), path)

    loaded = RuViewAdapter.from_pretrained(path, input_dim=52)
    arr = np.random.default_rng(0).standard_normal(52).astype(np.float32)
    np.testing.assert_array_almost_equal(src.encode(arr), loaded.encode(arr))
