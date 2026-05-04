"""LightGBM 9-class 후보 — fit/predict/save/load smoke + 9-block invariant."""

from __future__ import annotations

import numpy as np
import pytest

from ml.models.m3_location import LightGBM9ClassCandidate, M3Prediction, N_BLOCKS


def _assert_block_invariant(p: M3Prediction):
    assert isinstance(p, M3Prediction)
    assert 0 <= p.label < N_BLOCKS
    heatmap = p.evidence["block_heatmap"]
    assert isinstance(heatmap, np.ndarray)
    assert heatmap.shape == (N_BLOCKS,)
    assert heatmap.dtype == np.float64
    assert np.isclose(heatmap.sum(), 1.0)
    assert np.all(heatmap >= 0)
    assert int(np.argmax(heatmap)) == p.label


def test_fit_predict_invariant(synthetic_block_dataset, single_block_fv):
    X, y = synthetic_block_dataset
    model = LightGBM9ClassCandidate(n_estimators=20, random_state=0).fit(X, y)
    p = model.predict(single_block_fv)
    _assert_block_invariant(p)
    assert p.model_version.startswith("m3_lightgbm_")


def test_save_load_round_trip(tmp_path, synthetic_block_dataset, single_block_fv):
    X, y = synthetic_block_dataset
    model = LightGBM9ClassCandidate(n_estimators=10, random_state=0).fit(X, y)
    path = tmp_path / "lightgbm_9class.pkl"
    model.save(path)
    loaded = LightGBM9ClassCandidate.load(path)
    p1 = model.predict(single_block_fv)
    p2 = loaded.predict(single_block_fv)
    np.testing.assert_allclose(p1.evidence["block_heatmap"], p2.evidence["block_heatmap"])
    assert p1.label == p2.label


def test_y_out_of_range(synthetic_block_dataset):
    X, _ = synthetic_block_dataset
    model = LightGBM9ClassCandidate()
    bad_y = np.full(len(X), N_BLOCKS, dtype=np.int64)
    with pytest.raises(ValueError):
        model.fit(X, bad_y)
