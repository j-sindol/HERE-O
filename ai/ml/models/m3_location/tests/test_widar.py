"""Widar LoRA 후보 — Stretch (mock weight). LoRA delta 학습 + 9-class smoke."""

from __future__ import annotations

import numpy as np

from ml.models.m3_location import M3Prediction, N_BLOCKS, WidarLoRACandidate
from ml.models.m3_location.candidates.widar_lora import _LoRALinear


def _assert_block_invariant(p: M3Prediction):
    assert isinstance(p, M3Prediction)
    assert 0 <= p.label < N_BLOCKS
    heatmap = p.evidence["block_heatmap"]
    assert heatmap.shape == (N_BLOCKS,)
    assert heatmap.dtype == np.float64
    assert np.isclose(heatmap.sum(), 1.0)
    assert p.evidence.get("regime") == "widar_lora_finetune"


def test_lora_linear_base_frozen():
    layer = _LoRALinear(8, 8, rank=4, alpha=8.0, seed=0)
    base_params = list(layer.base.parameters())
    assert all(not p.requires_grad for p in base_params)
    assert layer.lora_A.requires_grad and layer.lora_B.requires_grad


def test_lora_invalid_rank():
    import pytest

    with pytest.raises(ValueError, match="rank"):
        _LoRALinear(8, 8, rank=0)
    with pytest.raises(ValueError, match="rank"):
        _LoRALinear(8, 8, rank=100)


def test_fit_predict_invariant(synthetic_block_dataset, single_block_fv):
    X, y = synthetic_block_dataset
    model = WidarLoRACandidate(epochs=5, batch_size=8, rank=4, seed=0).fit(X, y)
    p = model.predict(single_block_fv)
    _assert_block_invariant(p)
    assert p.model_version.startswith("m3_widar_lora_")
    assert p.evidence["rank"] == 4


def test_save_load_round_trip(tmp_path, synthetic_block_dataset, single_block_fv):
    X, y = synthetic_block_dataset
    model = WidarLoRACandidate(epochs=3, batch_size=8, rank=4, seed=0).fit(X, y)
    path = tmp_path / "widar_lora.pkl"
    model.save(path)
    loaded = WidarLoRACandidate.load(path)
    p1 = model.predict(single_block_fv)
    p2 = loaded.predict(single_block_fv)
    np.testing.assert_allclose(p1.evidence["block_heatmap"], p2.evidence["block_heatmap"])
    assert p1.label == p2.label
