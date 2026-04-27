"""verify_polygons.compute_iou 단위 테스트 — 모델 무관, 합성 mask."""
from __future__ import annotations

import numpy as np

from ml.serve.verify_polygons import compute_iou


def test_compute_iou_perfect_overlap():
    gt = np.full((10, 10), 1, dtype=np.uint8)
    pred = np.full((10, 10), 1, dtype=np.uint8)
    assert compute_iou(gt, pred, class_id=1) == 1.0


def test_compute_iou_zero_overlap():
    gt = np.zeros((10, 10), dtype=np.uint8)
    gt[:5, :] = 1
    pred = np.zeros((10, 10), dtype=np.uint8)
    pred[5:, :] = 1
    # gt: 50px (rows 0-4), pred: 50px (rows 5-9), intersection: 0, union: 100
    assert compute_iou(gt, pred, class_id=1) == 0.0


def test_compute_iou_partial_overlap():
    gt = np.zeros((10, 10), dtype=np.uint8)
    gt[:5, :] = 1
    pred = np.zeros((10, 10), dtype=np.uint8)
    pred[2:7, :] = 1
    # gt: 50px (rows 0-4), pred: 50px (rows 2-6), intersection: 30px (rows 2-4), union: 70px
    assert abs(compute_iou(gt, pred, class_id=1) - 30.0 / 70.0) < 1e-6


def test_compute_iou_absent_class_returns_nan():
    """양쪽 mask 모두 해당 class 부재 → NaN (이전 동작 1.0 → 평균 부풀림 방지)."""
    gt = np.zeros((10, 10), dtype=np.uint8)  # class 1 부재
    pred = np.zeros((10, 10), dtype=np.uint8)
    assert np.isnan(compute_iou(gt, pred, class_id=1))


def test_compute_iou_present_in_one_only():
    """한쪽만 존재해도 union>0 → 정상 계산 (NaN 아님)."""
    gt = np.zeros((10, 10), dtype=np.uint8)
    gt[:3, :] = 1  # gt에만 30px
    pred = np.zeros((10, 10), dtype=np.uint8)  # pred 부재
    iou = compute_iou(gt, pred, class_id=1)
    assert iou == 0.0
    assert not np.isnan(iou)


def test_compute_iou_nanmean_excludes_absent():
    """np.nanmean 으로 부재 클래스 자동 제외."""
    gt = np.zeros((10, 10), dtype=np.uint8)
    gt[:5, :] = 1
    pred = np.zeros((10, 10), dtype=np.uint8)
    pred[:5, :] = 1
    iou_class1 = compute_iou(gt, pred, class_id=1)  # 1.0
    iou_class2 = compute_iou(gt, pred, class_id=2)  # NaN (양쪽 부재)
    iou_class3 = compute_iou(gt, pred, class_id=3)  # NaN
    arr = np.array([iou_class1, iou_class2, iou_class3])
    # 이전 동작(1.0 fallback)이라면 평균 1.0으로 부풀려졌을 것
    assert np.nanmean(arr) == 1.0  # NaN 제외 → class 1 IoU만 평균
    assert np.isnan(arr[1]) and np.isnan(arr[2])
