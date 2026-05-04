"""RuView contrastive + MLP 9-class head 후보."""

from __future__ import annotations

import numpy as np

from ml.models.m3_location import M3Prediction, N_BLOCKS, RuViewMLPHeadCandidate


def _assert_block_invariant(p: M3Prediction):
    assert isinstance(p, M3Prediction)
    assert 0 <= p.label < N_BLOCKS
    heatmap = p.evidence["block_heatmap"]
    assert heatmap.shape == (N_BLOCKS,)
    assert heatmap.dtype == np.float64
    assert np.isclose(heatmap.sum(), 1.0)
    assert p.evidence.get("regime") == "head_fine_tune"


def test_fit_predict_invariant(synthetic_block_dataset, single_block_fv):
    X, y = synthetic_block_dataset
    model = RuViewMLPHeadCandidate(epochs=5, batch_size=8, seed=0).fit(X, y)
    p = model.predict(single_block_fv)
    _assert_block_invariant(p)
    assert p.model_version.startswith("m3_ruview_mlp_head_")


def test_save_load_round_trip(tmp_path, synthetic_block_dataset, single_block_fv):
    X, y = synthetic_block_dataset
    model = RuViewMLPHeadCandidate(epochs=3, batch_size=8, seed=0).fit(X, y)
    path = tmp_path / "ruview_mlp_head.pkl"
    model.save(path)
    loaded = RuViewMLPHeadCandidate.load(path)
    p1 = model.predict(single_block_fv)
    p2 = loaded.predict(single_block_fv)
    np.testing.assert_allclose(p1.evidence["block_heatmap"], p2.evidence["block_heatmap"])
    assert p1.label == p2.label
