"""verify_polygons 단위 테스트 — 모델 무관, 합성 mask + monkeypatch 집계."""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from ml.serve import verify_polygons as vp
from ml.serve.verify_polygons import (
    SPA_CLASS_NAMES,
    STR_CLASS_NAMES,
    compute_iou,
    discover_samples_from_glob,
    evaluate_sample,
    evaluate_set,
    imwrite_unicode,
    load_samples_from_file,
    report_to_markdown,
)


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


# ---------------------------------------------------------------------
# evaluate_sample — synthetic mask 기반 smoke
# ---------------------------------------------------------------------


def _write_synthetic_sample(tmp_path: Path, stem: str = "synth") -> tuple[int, int]:
    """tmp_path에 합성 STR/SPA mask PNG + polygons.json 생성. (h, w) 반환."""
    h, w = 100, 100

    # STR: 위쪽 절반 wall(3), 아래쪽 절반 0
    str_mask = np.zeros((h, w), dtype=np.uint8)
    str_mask[:50, :] = 3
    str_scale = 255 // max(STR_CLASS_NAMES.keys())  # 255 // 3 = 85
    imwrite_unicode(str(tmp_path / f"{stem}_STR_mask.png"), (str_mask * str_scale).astype(np.uint8))

    # SPA: 전체 living_room(4)
    spa_mask = np.full((h, w), 4, dtype=np.uint8)
    spa_scale = 255 // max(SPA_CLASS_NAMES.keys())  # 255 // 13 = 19
    imwrite_unicode(str(tmp_path / f"{stem}_SPA_mask.png"), (spa_mask * spa_scale).astype(np.uint8))

    json_data = {
        "input": "synth.png",
        "original_shape": [h, w, 3],
        "STR": {"inference_time_sec": 0.0, "polygon_count": 0, "polygons": []},
        "SPA": {"inference_time_sec": 0.0, "polygon_count": 0, "polygons": []},
    }
    with (tmp_path / f"{stem}_polygons.json").open("w", encoding="utf-8") as fp:
        json.dump(json_data, fp)

    return h, w


def test_evaluate_sample_returns_structure_no_artifacts(tmp_path: Path):
    """기본 비파괴 — diff PNG / clean JSON 미작성."""
    _write_synthetic_sample(tmp_path)
    result = evaluate_sample("synth", tmp_path)

    assert result["sample"] == "synth"
    assert result["mode"] == "raw"
    # wall과 living_room은 mask에 존재 → IoU dict에 포함
    assert "wall" in result["STR"]
    assert "living_room" in result["SPA"]
    # 부재 클래스(door, window, bedroom 등)는 NaN → dict 미포함
    assert "door" not in result["STR"]
    assert "bedroom" not in result["SPA"]
    # artifacts 미작성
    assert not (tmp_path / "VERIFY_synth_STR_diff.png").exists()
    assert not (tmp_path / "synth_polygons_clean.json").exists()
    assert "artifacts" not in result


def test_evaluate_sample_write_artifacts_creates_files(tmp_path: Path):
    """write_artifacts=True — diff PNG + clean JSON 생성."""
    _write_synthetic_sample(tmp_path)
    result = evaluate_sample("synth", tmp_path, write_artifacts=True)

    assert (tmp_path / "VERIFY_synth_STR_diff.png").exists()
    assert (tmp_path / "VERIFY_synth_SPA_diff.png").exists()
    assert (tmp_path / "synth_polygons_clean.json").exists()
    assert "artifacts" in result

    # clean JSON 구조 검증
    with (tmp_path / "synth_polygons_clean.json").open("r", encoding="utf-8") as fp:
        data = json.load(fp)
    assert data["mode"] == "raw"
    assert "iou" in data
    assert "STR" in data["iou"]


def test_evaluate_sample_refine_changes_mode(tmp_path: Path):
    """refine=True → mode='refined'."""
    _write_synthetic_sample(tmp_path)
    result = evaluate_sample("synth", tmp_path, refine=True)
    assert result["mode"] == "refined"


# ---------------------------------------------------------------------
# evaluate_set — monkeypatch evaluate_sample 으로 집계 로직만 검증
# ---------------------------------------------------------------------


def _fake_eval_factory(per_stem_iou: dict[str, dict]):
    """stem → IoU dict 매핑 → fake evaluate_sample."""

    def fake_eval(stem, output_dir, *, refine=False, refine_kwargs=None, write_artifacts=False):
        data = per_stem_iou[stem]
        return {
            "sample": stem,
            "mode": "refined" if refine else "raw",
            "STR": dict(data.get("STR", {})),
            "SPA": dict(data.get("SPA", {})),
            "polygon_count_str": 1,
            "polygon_count_spa": 1,
        }

    return fake_eval


def test_evaluate_set_aggregates_per_class(monkeypatch, tmp_path: Path):
    """클래스별 mean/std/min/max/n 집계 정합."""
    per_stem = {
        "s0": {"STR": {"door": 0.90, "wall": 0.95}, "SPA": {"living_room": 0.99}},
        "s1": {"STR": {"door": 0.92, "wall": 0.96}, "SPA": {"living_room": 0.98}},
        "s2": {"STR": {"door": 0.94, "wall": 0.97}, "SPA": {"living_room": 0.97}},
    }
    monkeypatch.setattr(vp, "evaluate_sample", _fake_eval_factory(per_stem))

    result = evaluate_set(["s0", "s1", "s2"], tmp_path, threshold=0.8)

    assert result["n_samples"] == 3
    door = result["summary"]["STR"]["door"]
    assert door["n"] == 3
    assert abs(door["mean"] - (0.90 + 0.92 + 0.94) / 3) < 1e-9
    assert abs(door["min"] - 0.90) < 1e-9
    assert abs(door["max"] - 0.94) < 1e-9

    living = result["summary"]["SPA"]["living_room"]
    assert living["n"] == 3
    assert abs(living["mean"] - (0.99 + 0.98 + 0.97) / 3) < 1e-9


def test_evaluate_set_excludes_nan_in_aggregation(monkeypatch, tmp_path: Path):
    """sample별 부재 클래스(NaN) → n에서 제외, 평균은 유효 sample만."""
    per_stem = {
        "s0": {"STR": {"door": 0.95, "wall": 0.90}, "SPA": {}},
        "s1": {"STR": {"wall": 0.92}, "SPA": {}},  # door 부재
    }
    monkeypatch.setattr(vp, "evaluate_sample", _fake_eval_factory(per_stem))

    result = evaluate_set(["s0", "s1"], tmp_path, threshold=0.8)

    assert result["summary"]["STR"]["door"]["n"] == 1  # s0만
    assert abs(result["summary"]["STR"]["door"]["mean"] - 0.95) < 1e-9
    assert result["summary"]["STR"]["wall"]["n"] == 2


def test_evaluate_set_threshold_pass_uses_overall_only_when_critical_disabled(monkeypatch, tmp_path: Path):
    """critical_classes=frozenset() 비활성 시 overall_mean_iou만으로 게이트 — door 임계 미달이어도 PASS."""
    # door는 0.7대로 낮음, wall/living_room은 0.99로 높음 → overall mean ≈ 0.92 (>= 0.8)
    per_stem = {
        "s0": {"STR": {"door": 0.70, "wall": 0.99}, "SPA": {"living_room": 0.99}},
        "s1": {"STR": {"door": 0.72, "wall": 0.98}, "SPA": {"living_room": 0.99}},
    }
    monkeypatch.setattr(vp, "evaluate_sample", _fake_eval_factory(per_stem))

    result = evaluate_set(["s0", "s1"], tmp_path, threshold=0.8, critical_classes=frozenset())

    assert result["threshold_pass"] is True
    assert result["overall_mean_iou"] >= 0.8
    # door는 임계 미달 → 경고에 표시 (critical 비활성이라 below에 들어감)
    assert any("door" in entry for entry in result["below_threshold_classes"])
    assert result["critical_failures"] == []


def test_evaluate_set_critical_gate_fails_when_wall_below(monkeypatch, tmp_path: Path):
    """STR.wall 임계 미달 → overall PASS여도 critical gate에서 FAIL.

    실측 P1 회귀(refined wall 0.6471, raw 0.9610)에 대응한 게이트.
    """
    # wall만 0.6대, 나머지는 0.95+ → overall mean이 0.8 이상이지만 critical 차단
    per_stem = {
        "s0": {"STR": {"door": 0.96, "window": 0.95, "wall": 0.65}, "SPA": {"living_room": 0.99}},
        "s1": {"STR": {"door": 0.95, "window": 0.94, "wall": 0.64}, "SPA": {"living_room": 0.99}},
    }
    monkeypatch.setattr(vp, "evaluate_sample", _fake_eval_factory(per_stem))

    result = evaluate_set(["s0", "s1"], tmp_path, threshold=0.8)   # default critical_classes

    assert result["overall_mean_iou"] >= 0.8, "overall은 통과해야 critical gate 효과 검증 의미"
    assert result["threshold_pass"] is False
    assert any("STR.wall" in entry for entry in result["critical_failures"])
    # critical로 처리된 항목은 below에 중복 등장 X
    assert not any("STR.wall" in entry for entry in result["below_threshold_classes"])


def test_evaluate_set_critical_absent_class_skipped(monkeypatch, tmp_path: Path):
    """critical class가 sample에서 부재(NaN) → 게이트에서 제외, 다른 critical만 평가."""
    per_stem = {
        "s0": {"STR": {"wall": 0.95, "door": 0.95}, "SPA": {}},   # window 부재
    }
    monkeypatch.setattr(vp, "evaluate_sample", _fake_eval_factory(per_stem))

    result = evaluate_set(["s0"], tmp_path, threshold=0.8)
    assert result["threshold_pass"] is True
    assert result["critical_failures"] == []   # window 부재 → critical 체크 skip


def test_evaluate_set_threshold_fails_when_overall_below(monkeypatch, tmp_path: Path):
    """overall mean이 임계 미달이면 FAIL."""
    per_stem = {
        "s0": {"STR": {"door": 0.50, "wall": 0.55}, "SPA": {"living_room": 0.60}},
    }
    monkeypatch.setattr(vp, "evaluate_sample", _fake_eval_factory(per_stem))

    result = evaluate_set(["s0"], tmp_path, threshold=0.8)
    assert result["threshold_pass"] is False
    assert result["overall_mean_iou"] < 0.8


# ---------------------------------------------------------------------
# Markdown report
# ---------------------------------------------------------------------


def test_report_to_markdown_format_pass():
    fake = {
        "n_samples": 2,
        "mode": "refined",
        "per_sample": [
            {"sample": "s0", "STR": {"door": 0.95, "wall": 0.96}, "SPA": {"living_room": 0.99},
             "polygon_count_str": 3, "polygon_count_spa": 1, "mode": "refined"},
            {"sample": "s1", "STR": {"door": 0.93, "wall": 0.97}, "SPA": {"living_room": 0.98},
             "polygon_count_str": 3, "polygon_count_spa": 1, "mode": "refined"},
        ],
        "summary": {
            "STR": {
                "door": {"mean": 0.94, "std": 0.01, "min": 0.93, "max": 0.95, "n": 2},
                "wall": {"mean": 0.965, "std": 0.005, "min": 0.96, "max": 0.97, "n": 2},
            },
            "SPA": {
                "living_room": {"mean": 0.985, "std": 0.005, "min": 0.98, "max": 0.99, "n": 2},
            },
        },
        "overall_mean_iou": 0.965,
        "threshold": 0.8,
        "threshold_pass": True,
        "critical_failures": [],
        "below_threshold_classes": [],
    }
    md = report_to_markdown(fake)
    assert "Validation IoU Report (mode=refined, n=2)" in md
    assert "[PASS]" in md
    # 이모지/em-dash 미포함 → cp949 호환
    for ch in ("✅", "❌", "⚠"):
        assert ch not in md, f"리포트에 cp949 비호환 문자 {ch} 포함"
    # markdown 내부 -> 화살표는 ASCII
    assert "->" in md
    assert "0.9650" in md  # overall
    assert "## STR" in md and "## SPA" in md
    assert "| door |" in md
    assert "| s0 |" in md and "| s1 |" in md


def test_report_to_markdown_critical_failure_section():
    """critical_failures 있으면 FAIL: 라인 출력 + 게이트 [FAIL]."""
    fake = {
        "n_samples": 1,
        "mode": "refined",
        "per_sample": [
            {"sample": "s0", "STR": {"wall": 0.65, "door": 0.95, "window": 0.94},
             "SPA": {}, "polygon_count_str": 3, "polygon_count_spa": 0, "mode": "refined"},
        ],
        "summary": {
            "STR": {
                "wall": {"mean": 0.65, "std": 0.0, "min": 0.65, "max": 0.65, "n": 1},
                "door": {"mean": 0.95, "std": 0.0, "min": 0.95, "max": 0.95, "n": 1},
                "window": {"mean": 0.94, "std": 0.0, "min": 0.94, "max": 0.94, "n": 1},
            },
            "SPA": {},
        },
        "overall_mean_iou": 0.846,
        "threshold": 0.8,
        "threshold_pass": False,
        "critical_failures": ["STR.wall=0.6500"],
        "below_threshold_classes": [],
    }
    md = report_to_markdown(fake)
    assert "[FAIL]" in md
    assert "FAIL: 핵심 클래스" in md
    assert "STR.wall" in md


def test_report_to_markdown_warns_below_non_critical():
    """비핵심 임계 미달 → WARN: 라인만, 게이트는 통과 가능."""
    fake = {
        "n_samples": 1,
        "mode": "raw",
        "per_sample": [
            {"sample": "s0", "STR": {"door": 0.95, "window": 0.94, "wall": 0.96},
             "SPA": {"bedroom": 0.5},
             "polygon_count_str": 3, "polygon_count_spa": 1, "mode": "raw"},
        ],
        "summary": {
            "STR": {
                "door": {"mean": 0.95, "std": 0.0, "min": 0.95, "max": 0.95, "n": 1},
                "window": {"mean": 0.94, "std": 0.0, "min": 0.94, "max": 0.94, "n": 1},
                "wall": {"mean": 0.96, "std": 0.0, "min": 0.96, "max": 0.96, "n": 1},
            },
            "SPA": {"bedroom": {"mean": 0.5, "std": 0.0, "min": 0.5, "max": 0.5, "n": 1}},
        },
        "overall_mean_iou": 0.838,
        "threshold": 0.8,
        "threshold_pass": True,
        "critical_failures": [],
        "below_threshold_classes": ["SPA.bedroom=0.5000"],
    }
    md = report_to_markdown(fake)
    assert "[PASS]" in md
    assert "WARN: 임계 미달" in md
    assert "SPA.bedroom" in md
    # 이모지 X
    for ch in ("✅", "❌", "⚠"):
        assert ch not in md


# ---------------------------------------------------------------------
# Sample 발견 헬퍼
# ---------------------------------------------------------------------


def test_discover_samples_from_glob_excludes_clean_json(tmp_path: Path):
    (tmp_path / "a_polygons.json").write_text("{}", encoding="utf-8")
    (tmp_path / "b_polygons.json").write_text("{}", encoding="utf-8")
    (tmp_path / "a_polygons_clean.json").write_text("{}", encoding="utf-8")  # 제외
    (tmp_path / "noise.txt").write_text("", encoding="utf-8")

    stems = discover_samples_from_glob(tmp_path)
    assert stems == ["a", "b"]


def test_load_samples_from_file_strips_blanks_and_comments(tmp_path: Path):
    list_path = tmp_path / "samples.txt"
    list_path.write_text(
        "# 헤더 주석\n"
        "APT_FP_STR_001\n"
        "\n"
        "  APT_FP_STR_002  \n"
        "# 중간 주석\n"
        "APT_FP_STR_003\n",
        encoding="utf-8",
    )
    stems = load_samples_from_file(list_path)
    assert stems == ["APT_FP_STR_001", "APT_FP_STR_002", "APT_FP_STR_003"]
