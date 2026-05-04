"""kNN 9-class 후보 — fit/predict/save/load smoke + n_neighbors clamp."""

from __future__ import annotations

import numpy as np

from ml.models.m3_location import KNN9ClassCandidate, M3Prediction, N_BLOCKS


def _assert_block_invariant(p: M3Prediction):
    assert isinstance(p, M3Prediction)
    assert 0 <= p.label < N_BLOCKS
    heatmap = p.evidence["block_heatmap"]
    assert heatmap.shape == (N_BLOCKS,)
    assert heatmap.dtype == np.float64
    assert np.isclose(heatmap.sum(), 1.0)


def test_fit_predict_invariant(synthetic_block_dataset, single_block_fv):
    X, y = synthetic_block_dataset
    model = KNN9ClassCandidate(n_neighbors=5).fit(X, y)
    p = model.predict(single_block_fv)
    _assert_block_invariant(p)
    assert p.model_version.startswith("m3_knn_")
    assert p.evidence["effective_k"] == 5


def test_n_neighbors_clamp_to_n_samples(small_block_dataset, single_block_fv):
    """학습 샘플 수 27, n_neighbors=100 요청 → 27 로 clamp."""
    X, y = small_block_dataset
    model = KNN9ClassCandidate(n_neighbors=100).fit(X, y)
    assert model._effective_k == len(X)
    p = model.predict(single_block_fv)
    _assert_block_invariant(p)


def test_save_load_round_trip(tmp_path, synthetic_block_dataset, single_block_fv):
    X, y = synthetic_block_dataset
    model = KNN9ClassCandidate(n_neighbors=3).fit(X, y)
    path = tmp_path / "knn_9class.pkl"
    model.save(path)
    loaded = KNN9ClassCandidate.load(path)
    p1 = model.predict(single_block_fv)
    p2 = loaded.predict(single_block_fv)
    np.testing.assert_allclose(p1.evidence["block_heatmap"], p2.evidence["block_heatmap"])
    assert p1.label == p2.label
