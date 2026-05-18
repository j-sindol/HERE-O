from __future__ import annotations

import numpy as np

from ml.train.train_real_csi_mlflow_compare import SingleFeatureThresholdClassifier, _m1_conservative_metrics


def test_single_feature_threshold_classifier_learns_direction() -> None:
    X = np.array([[0.0], [1.0], [9.0], [10.0]], dtype=np.float64)
    y = np.array([0, 0, 1, 1], dtype=np.int64)

    clf = SingleFeatureThresholdClassifier().fit(X, y)

    assert clf.predict(np.array([[0.5], [9.5]], dtype=np.float64)).tolist() == [0, 1]
    assert clf.predict_proba(np.array([[0.5], [9.5]], dtype=np.float64)).shape == (2, 2)


def test_m1_conservative_metrics_names_false_vacant() -> None:
    cm = np.array(
        [
            [8, 2],
            [3, 7],
        ]
    )

    metrics = _m1_conservative_metrics(cm)

    assert metrics["false_occupied_rate"] == 0.2
    assert metrics["false_vacant_rate"] == 0.3
