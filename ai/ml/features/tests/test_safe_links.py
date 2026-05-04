"""ai/ml/features/safe_links.py 단위 테스트.

본 테스트는 학습/평가 결과를 보고하지 않는다.
입력은 합성 mesh CSI 윈도우이며 link variance 기반 선택 invariant 만 검증한다.
"""

from __future__ import annotations

import numpy as np
import pytest

from ml.features.safe_links import SafeLinkResult, select_safe_links


def _stable_mesh(t: int = 20, n_links: int = 28, n_sub: int = 52, seed: int = 0) -> np.ndarray:
    rng = np.random.default_rng(seed)
    return 1.0 + rng.normal(0, 0.05, size=(t, n_links, n_sub))


def _inject_unstable_links(mesh: np.ndarray, indices: list[int], scale: float = 5.0, seed: int = 1) -> np.ndarray:
    out = mesh.copy()
    rng = np.random.default_rng(seed)
    for i in indices:
        out[:, i, :] = 1.0 + rng.normal(0, scale, size=(mesh.shape[0], mesh.shape[2]))
    return out


# ---------- selection ----------

def test_all_stable_returns_full_mask():
    mesh = _stable_mesh()
    result = select_safe_links(mesh, safe_link_ratio=1.5, min_safe_links=8)
    assert isinstance(result, SafeLinkResult)
    assert result.fallback is False
    # 균질한 noise 라 일부 링크가 median 위로 갈 수 있음. 안정 링크 ≥ min.
    assert result.mask.sum() >= 8


def test_few_unstable_links_excluded():
    mesh = _stable_mesh()
    unstable = [0, 1, 2, 3]
    mesh = _inject_unstable_links(mesh, unstable, scale=10.0)
    result = select_safe_links(mesh, safe_link_ratio=1.5, min_safe_links=8)
    assert result.fallback is False
    for i in unstable:
        assert result.mask[i] == False  # noqa: E712
    assert result.mask.sum() >= 20


def test_fallback_too_few_safe():
    """tight ratio (<1.0) → threshold < median → 거의 모든 링크가 unstable 판정.

    decisions/05 §4-2 의 'safe link 8 미만 → 모두 unstable, transient 처리' 분기
    검증. 균질 noise 에서 ratio=0.5 면 threshold 가 median 아래라 0 개 안전.
    """
    mesh = _stable_mesh(seed=42)
    result = select_safe_links(mesh, safe_link_ratio=0.5, min_safe_links=8)
    assert result.fallback is True
    assert result.mask.sum() == 0
    assert result.selected_indices == []


# ---------- shape / debug info ----------

def test_mask_shape_matches_n_links():
    mesh = _stable_mesh(n_links=28)
    result = select_safe_links(mesh)
    assert result.mask.shape == (28,)
    assert result.per_link_var.shape == (28,)


def test_per_link_var_returned():
    mesh = _stable_mesh()
    result = select_safe_links(mesh)
    assert np.all(np.isfinite(result.per_link_var))
    assert result.threshold > 0


def test_n_links_variable():
    mesh = _stable_mesh(n_links=10)
    result = select_safe_links(mesh, min_safe_links=3)
    assert result.mask.shape == (10,)


# ---------- invalid input ----------

def test_invalid_2d_raises():
    rng = np.random.default_rng(0)
    win_2d = rng.normal(0, 1.0, size=(20, 52))
    with pytest.raises(ValueError, match=r"3D"):
        select_safe_links(win_2d)


def test_invalid_min_safe_links_zero_raises():
    mesh = _stable_mesh()
    with pytest.raises(ValueError, match=r"≥1"):
        select_safe_links(mesh, min_safe_links=0)
