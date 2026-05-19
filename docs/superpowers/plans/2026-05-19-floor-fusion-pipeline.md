# Floor Zone Fusion Pipeline Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** FLOOR 카테고리 OCR 처리를 stage1c(geometry) + OpenCV CV zone fusion으로 대체하는 `M5FusionFloorPipeline`을 production에 연결하고, v5 버그 픽스(gap corridor 보호 + elevator residual 보존)를 적용한다.

**Architecture:** `opencv_floorplan_experiment.py`의 핵심 로직을 `ml/serve/m5/opencv_zone_extractor.py`로, `fuse_floorplan_zones.py`의 fusion 로직을 `ml/serve/m5/fuse_zones.py`로 이동하면서 v5 픽스를 적용한다. `pipeline.py`에 `M5FusionFloorPipeline` 클래스를 추가하고, `runner.py`의 FLOOR 기본 파이프라인을 교체한다.

**Tech Stack:** Python 3.12, OpenCV (cv2), NumPy, pytest (monkeypatch), `uv run pytest`

---

## 파일 맵

| 작업 | 경로 |
|---|---|
| 신규 생성 | `ai/ml/serve/m5/opencv_zone_extractor.py` |
| 신규 생성 | `ai/ml/serve/m5/fuse_zones.py` |
| 수정 | `ai/ml/serve/ocr_worker/pipeline.py` |
| 수정 | `ai/ml/serve/ocr_worker/runner.py` |
| 수정 | `ai/ml/serve/ocr_worker/tests/test_pipeline.py` |
| 수정 | `ai/test/fuse_floorplan_zones.py` |
| 신규 생성 | `ai/test/test_fuse_zones_v5.py` |

---

### Task 1: `opencv_zone_extractor.py` 생성

**Files:**
- Create: `ai/ml/serve/m5/opencv_zone_extractor.py`

- [ ] **Step 1: 파일 생성 (test 전용 코드 제외 복사)**

`ai/test/opencv_floorplan_experiment.py`를 복사하되 다음 함수/블록을 **제거**한다:
- `build_report_board()` (line 804–845)
- `build_version_compare_board()` (line 846–873)
- `main()` (line 874–919)
- `if __name__ == "__main__":` 블록 (line 920+)

위 항목 외 전체 내용(imports, 모든 dataclass, 모든 helper, `process_image` 포함) 그대로 유지.

파일 맨 앞 docstring을 아래로 교체:

```python
"""OpenCV-based floor plan zone extractor (production module).

Core functions moved from ai/test/opencv_floorplan_experiment.py.
Entry point: process_image(image_path, out_dir) -> dict
"""
```

- [ ] **Step 2: import 검증**

```bash
cd ai
uv run python -c "from ml.serve.m5.opencv_zone_extractor import ZoneCandidate, process_image; print('ok')"
```

Expected output: `ok`

- [ ] **Step 3: 커밋**

```bash
git add ai/ml/serve/m5/opencv_zone_extractor.py
git commit -m "feat(ai): add opencv_zone_extractor production module (moved from test)"
```

---

### Task 2: `fuse_zones.py` 생성 (v5 픽스 포함)

**Files:**
- Create: `ai/ml/serve/m5/fuse_zones.py`

- [ ] **Step 1: 파일 생성 — imports + dataclasses + helpers**

`ai/test/fuse_floorplan_zones.py`에서 다음 항목을 **포함**한다:
- imports 블록 (단, `from ai.test.opencv_floorplan_experiment import ...` 제거)
- `RuleZone`, `FusedZone` dataclass
- `_zone_mask`, `_mask_to_zone`, `_to_rule_zone`
- `_build_overlap_groups`, `_select_merge_groups`
- `_bbox_contains`, `_intersection_area`, `_bbox_area`, `_bbox_size`
- `_extract_mask_components`, `_mask_bbox`, `_mask_centroid`, `_is_reasonable_small_zone`
- `_overlap_metrics`, `_subtract_opencv_overlap`, `_subtract_entry_overlap`
- `_mask_overlap_ratio`, `_find_best_rule_match`, `_find_rule_matches`

다음 항목은 **제외**한다:
- `FRAME_NAMES`, `OUTPUT_ROOT` 상수
- `_zone_candidates_from_experiment()`
- `draw_fused_overlay()`, `draw_zone_only()`, `draw_polygon_outline_only()`
- `draw_zone_index_map()`, `draw_comparison_board()`
- `_to_fused_zone_from_rule()`, `_to_fused_zone_from_experiment()`
- `main()`

imports 블록 상단에 아래 추가:

```python
from __future__ import annotations

import cv2
import numpy as np
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    pass
```

파일 상단에 모듈 레벨 import 추가:
```python
from ml.serve.m5.opencv_zone_extractor import ZoneCandidate
```
(opencv_zone_extractor → fuse_zones 방향 의존만 있으므로 순환 없음)

- [ ] **Step 2: `_is_in_gap_corridor()` 추가 — Fix 1**

`_find_rule_matches()` 함수 직후에 아래 함수를 삽입:

```python
def _is_in_gap_corridor(
    candidate_mask: np.ndarray,
    fused_entries: list[dict],
    image_size: tuple[int, int],
    *,
    gap_probe_px: int = 6,
) -> bool:
    """Return True if candidate fills a corridor gap between opencv_primary hosts.

    Detects when a small supplement zone is sandwiched between opencv_primary
    zones on opposing sides (left+right or top+bottom), indicating it fills
    a walkway/corridor that should remain open.
    """
    centroid = _mask_centroid(candidate_mask)
    if centroid is None:
        return False
    cx, cy = centroid

    kernel = cv2.getStructuringElement(
        cv2.MORPH_RECT, (gap_probe_px * 2 + 1, gap_probe_px * 2 + 1)
    )
    expanded = cv2.dilate(candidate_mask.astype(np.uint8), kernel, iterations=1)

    adjacent: list[tuple[float, float]] = []
    for entry in fused_entries:
        if entry["source"] != "opencv_primary":
            continue
        if int(np.logical_and(expanded > 0, entry["mask"] > 0).sum()) <= 0:
            continue
        hc = _mask_centroid(entry["mask"])
        if hc is not None:
            adjacent.append(hc)

    if len(adjacent) < 2:
        return False

    left  = sum(1 for hcx, _   in adjacent if hcx < cx)
    right = sum(1 for hcx, _   in adjacent if hcx > cx)
    above = sum(1 for _,   hcy in adjacent if hcy < cy)
    below = sum(1 for _,   hcy in adjacent if hcy > cy)

    return (left >= 1 and right >= 1) or (above >= 1 and below >= 1)
```

- [ ] **Step 3: `fuse_zones()` 추가 — Fix 1 적용**

`fuse_floorplan_zones.py`의 `fuse_zones()` 함수를 복사하되, step 1 루프 내 `fused_entries.append(...)` 직전에 gap corridor 검사를 추가한다.

적용 위치: `fuse_zones()` 내 step 1, `for part in candidate_parts:` 루프 안의 아래 블록:

```python
# 기존 (v4)
fused_entries.append(
    {
        "mask": part,
        "label": zone.label if zone.label == "corridor" else "small_room_candidate",
        "source": source_name,
        "members": [zone.zone_id, rule.zone_id] if source_name == "common_area_preferred" else [rule.zone_id],
    }
)
```

를 아래로 교체 (v5 Fix 1):

```python
# v5: gap corridor 침범 차단
gap_probe = max(4, int(min(image_size[1], image_size[0]) * 0.004))
if source_name in {"rule_smaller_preferred", "common_area_preferred"}:
    if _is_in_gap_corridor(part, fused_entries, image_size, gap_probe_px=gap_probe):
        continue  # 갭을 메우는 작은 보조존 → 추가 금지

fused_entries.append(
    {
        "mask": part,
        "label": zone.label if zone.label == "corridor" else "small_room_candidate",
        "source": source_name,
        "members": [zone.zone_id, rule.zone_id] if source_name == "common_area_preferred" else [rule.zone_id],
    }
)
```

- [ ] **Step 4: `fuse_zones()` — Fix 2 적용 (elevator residual)**

`fuse_zones()` 내 step 2의 `if not rule_is_small_room:` 블록을 아래로 교체:

```python
if not rule_is_small_room:
    residual_parts = _subtract_entry_overlap(
        rule_mask,
        fused_entries,
        min_area=max(55, int(image_area * 0.0009)),
        gap_px=max(1, int(min(w, h) * 0.0015)),
        allowed_sources=None,
    )

    # v5 Fix 2: residual이 원본의 12% 미만이면 primary-only subtract로 재시도
    total_residual_area = sum(
        int(p.sum())
        for p in residual_parts
        if _is_reasonable_small_zone(p, image_size)
    )
    rule_area = max(1, int(rule_mask.sum()))
    if total_residual_area < rule_area * 0.12:
        fallback_parts = _subtract_entry_overlap(
            rule_mask,
            fused_entries,
            min_area=max(55, int(image_area * 0.0009)),
            gap_px=max(1, int(min(w, h) * 0.0015)),
            allowed_sources={"opencv_primary"},
        )
        fallback_total = sum(
            int(p.sum())
            for p in fallback_parts
            if _is_reasonable_small_zone(p, image_size)
        )
        if fallback_total > total_residual_area * 1.5:
            residual_parts = fallback_parts

    for part in residual_parts:
        if not _is_reasonable_small_zone(part, image_size):
            continue
        fused_entries.append(
            {
                "mask": part,
                "label": "polygon_supplement_candidate",
                "source": "rule_polygon_supplement",
                "members": [rule.zone_id],
            }
        )
```

- [ ] **Step 5: import 검증**

```bash
cd ai
uv run python -c "
from ml.serve.m5.fuse_zones import RuleZone, FusedZone, fuse_zones, _to_rule_zone
from ml.serve.m5.opencv_zone_extractor import ZoneCandidate
print('fuse_zones import ok')
"
```

Expected: `fuse_zones import ok`

- [ ] **Step 6: 커밋**

```bash
git add ai/ml/serve/m5/fuse_zones.py
git commit -m "feat(ai): add fuse_zones production module with v5 gap+elevator fixes"
```

---

### Task 3: `M5FusionFloorPipeline` — 테스트 먼저

**Files:**
- Test: `ai/ml/serve/ocr_worker/tests/test_pipeline.py`
- Modify: `ai/ml/serve/ocr_worker/pipeline.py`

- [ ] **Step 1: 실패하는 테스트 추가**

`ai/ml/serve/ocr_worker/tests/test_pipeline.py` 맨 아래에 추가:

```python
# ─── M5FusionFloorPipeline ────────────────────────────────────────────────

def test_m5_fusion_floor_pipeline_polygon_json_envelope(monkeypatch, tmp_path):
    """M5FusionFloorPipeline.process() returns valid polygon_json envelope."""
    from ml.serve.ocr_worker.pipeline import M5FusionFloorPipeline

    mock_rule_result = {
        "image_size": [800, 600],   # [W, H]
        "zones": [
            {
                "id": "space_0",
                "area": 5000,
                "bbox": [10, 10, 200, 200],
                "centroid": [105.0, 105.0],
                "polygon": [[10, 10], [200, 10], [200, 200], [10, 200]],
                "source": "geometry_free_space_component",
                "small_enclosed_space": False,
            }
        ],
        "footprint_outline": [],
    }
    mock_exp_result = {
        "zones": [
            {
                "zone_id": "zone_0",
                "area": 4800,
                "bbox": [12, 12, 198, 198],
                "centroid": [105.0, 105.0],
                "polygon": [[12, 12], [198, 12], [198, 198], [12, 198]],
                "label": "room_candidate",
            }
        ]
    }

    monkeypatch.setattr(
        "ml.serve.m5.stage1c_space_candidates.extract_space_candidates",
        lambda path, cfg=None: mock_rule_result,
    )
    monkeypatch.setattr(
        "ml.serve.m5.opencv_zone_extractor.process_image",
        lambda image_path, out_dir: mock_exp_result,
    )

    p = M5FusionFloorPipeline()
    result = p.process(tmp_path / "test.png")

    assert result["schemaVersion"] == "floorplan_polygon_v2"
    assert result["pipelineCategory"] == "FLOOR"
    assert isinstance(result["zones"], list)
    assert result["width"] == 800
    assert result["height"] == 600
    assert "floorplanDrawing" in result
    assert "rawFusionMeta" in result


def test_m5_fusion_floor_pipeline_zone_fields(monkeypatch, tmp_path):
    """Each zone in M5FusionFloorPipeline output has required FE fields."""
    from ml.serve.ocr_worker.pipeline import M5FusionFloorPipeline

    mock_rule_result = {
        "image_size": [800, 600],
        "zones": [
            {
                "id": "space_0", "area": 5000,
                "bbox": [10, 10, 200, 200],
                "centroid": [105.0, 105.0],
                "polygon": [[10, 10], [200, 10], [200, 200], [10, 200]],
                "source": "geometry_free_space_component",
                "small_enclosed_space": False,
            }
        ],
        "footprint_outline": [],
    }
    mock_exp_result = {
        "zones": [
            {
                "zone_id": "zone_0", "area": 4800,
                "bbox": [12, 12, 198, 198],
                "centroid": [105.0, 105.0],
                "polygon": [[12, 12], [198, 12], [198, 198], [12, 198]],
                "label": "room_candidate",
            }
        ]
    }
    monkeypatch.setattr(
        "ml.serve.m5.stage1c_space_candidates.extract_space_candidates",
        lambda path, cfg=None: mock_rule_result,
    )
    monkeypatch.setattr(
        "ml.serve.m5.opencv_zone_extractor.process_image",
        lambda image_path, out_dir: mock_exp_result,
    )

    p = M5FusionFloorPipeline()
    result = p.process(tmp_path / "test.png")

    if result["zones"]:
        zone = result["zones"][0]
        required = {"id", "label", "points", "source", "confidence",
                    "rawClassName", "rawClassId", "regionId", "matchedText", "matchedAlias"}
        assert required.issubset(zone.keys()), f"Missing fields: {required - zone.keys()}"


def test_m5_fusion_floor_pipeline_process_error_propagates(monkeypatch, tmp_path):
    """process_image failure raises PipelineProcessError."""
    from ml.serve.ocr_worker.pipeline import M5FusionFloorPipeline, PipelineProcessError

    monkeypatch.setattr(
        "ml.serve.m5.stage1c_space_candidates.extract_space_candidates",
        lambda path, cfg=None: {"image_size": [800, 600], "zones": [], "footprint_outline": []},
    )
    from unittest.mock import Mock
    monkeypatch.setattr(
        "ml.serve.m5.opencv_zone_extractor.process_image",
        Mock(side_effect=RuntimeError("cv fail")),
    )

    p = M5FusionFloorPipeline()
    with pytest.raises(PipelineProcessError, match="cv fail"):
        p.process(tmp_path / "test.png")
```

- [ ] **Step 2: 테스트 실패 확인**

```bash
cd ai
uv run pytest ml/serve/ocr_worker/tests/test_pipeline.py::test_m5_fusion_floor_pipeline_polygon_json_envelope -v
```

Expected: `FAILED` — `ImportError: cannot import name 'M5FusionFloorPipeline'`

- [ ] **Step 3: `M5FusionFloorPipeline` 구현**

`ai/ml/serve/ocr_worker/pipeline.py` 에 `M5FloorPipeline` 클래스 직후에 아래 클래스 추가:

```python
class M5FusionFloorPipeline:
    """CPU-only floor plan pipeline using stage1c geometry + OpenCV zone fusion.

    Replaces run_m5_pipeline for FLOOR category. No GPU required.
    HOME category still uses M4Pipeline.
    """

    def process(self, image_path: Path) -> dict:
        """Run fusion pipeline and return polygon_json envelope."""
        try:
            from ml.serve.m5.fuse_zones import FusedZone, fuse_zones, _to_rule_zone
            from ml.serve.m5.opencv_zone_extractor import ZoneCandidate, process_image
            from ml.serve.m5.stage1c_space_candidates import extract_space_candidates
        except ImportError as exc:
            raise PipelineInitError(
                f"M5FusionFloorPipeline import fail: {exc}"
            ) from exc

        # 1. stage1c rule-based zones
        try:
            rule_result = extract_space_candidates(image_path)
        except Exception as exc:  # noqa: BLE001
            raise PipelineProcessError(
                f"extract_space_candidates fail: image={image_path} "
                f"cause={type(exc).__name__}: {exc}"
            ) from exc

        image_size_wh = rule_result.get("image_size") or [None, None]
        w = image_size_wh[0] if len(image_size_wh) >= 1 else None
        h = image_size_wh[1] if len(image_size_wh) >= 2 else None
        if w is None or h is None:
            raise PipelineProcessError(
                f"extract_space_candidates returned no image_size: {image_path}"
            )

        rule_zones = [_to_rule_zone(z) for z in rule_result.get("zones", [])]

        # 2. OpenCV CV zones (writes debug PNGs to tempdir, cleaned up automatically)
        with tempfile.TemporaryDirectory(
            prefix="hereo-m5-fusion-", ignore_cleanup_errors=True
        ) as tmp:
            try:
                exp_result = process_image(image_path, Path(tmp))
            except Exception as exc:  # noqa: BLE001
                raise PipelineProcessError(
                    f"opencv process_image fail: image={image_path} "
                    f"cause={type(exc).__name__}: {exc}"
                ) from exc

        exp_zones: list[ZoneCandidate] = [
            ZoneCandidate(
                zone_id=str(item["zone_id"]),
                area=int(item["area"]),
                bbox=[int(v) for v in item["bbox"]],
                centroid=[float(item["centroid"][0]), float(item["centroid"][1])],
                polygon=[[int(p[0]), int(p[1])] for p in item["polygon"]],
                label=str(item.get("label") or "room_candidate"),
            )
            for item in exp_result.get("zones", [])
        ]

        # 3. Fuse
        try:
            fused_zones: list[FusedZone] = fuse_zones(rule_zones, exp_zones, (h, w))
        except Exception as exc:  # noqa: BLE001
            raise PipelineProcessError(
                f"fuse_zones fail: image={image_path} "
                f"cause={type(exc).__name__}: {exc}"
            ) from exc

        return self._to_polygon_json(fused_zones, w, h, rule_result, len(exp_zones))

    @staticmethod
    def _fused_zone_to_dict(zone: "FusedZone") -> dict:
        return {
            "id": zone.zone_id,
            "label": zone.label,
            "points": zone.polygon,
            "source": zone.source,
            "confidence": 0.72,
            "rawClassName": zone.label,
            "rawClassId": None,
            "regionId": zone.zone_id,
            "matchedText": None,
            "matchedAlias": None,
        }

    def _to_polygon_json(
        self,
        fused_zones: list,
        width: int,
        height: int,
        rule_result: dict,
        exp_zone_count: int,
    ) -> dict:
        zones = [self._fused_zone_to_dict(z) for z in fused_zones]
        out: dict = {
            "schemaVersion": "floorplan_polygon_v2",
            "pipelineCategory": "FLOOR",
            "width": width,
            "height": height,
            "zones": zones,
            "rawFusionMeta": {
                "rule_zone_count": len(rule_result.get("zones", [])),
                "exp_zone_count": exp_zone_count,
                "fused_zone_count": len(fused_zones),
            },
        }
        _attach_floorplan_drawing(out)
        return out
```

- [ ] **Step 4: 테스트 통과 확인**

```bash
cd ai
uv run pytest ml/serve/ocr_worker/tests/test_pipeline.py -k "m5_fusion" -v
```

Expected: `3 passed`

- [ ] **Step 5: 기존 테스트 회귀 없는지 확인**

```bash
cd ai
uv run pytest ml/serve/ocr_worker/tests/test_pipeline.py -v
```

Expected: all pass

- [ ] **Step 6: 커밋**

```bash
git add ai/ml/serve/ocr_worker/pipeline.py ai/ml/serve/ocr_worker/tests/test_pipeline.py
git commit -m "feat(ai): add M5FusionFloorPipeline — CPU-only stage1c+opencv fusion"
```

---

### Task 4: `runner.py` 기본값 교체

**Files:**
- Modify: `ai/ml/serve/ocr_worker/runner.py`

- [ ] **Step 1: import 추가**

`runner.py`의 pipeline imports 블록을 수정:

```python
# 기존
from .pipeline import (
    M4Pipeline,
    M5FloorPipeline,
    PipelineInitError,
    PipelineProcessError,
)
```

→

```python
from .pipeline import (
    M4Pipeline,
    M5FloorPipeline,
    M5FusionFloorPipeline,
    PipelineInitError,
    PipelineProcessError,
)
```

- [ ] **Step 2: 기본값 교체**

`OcrWorker.__init__` 내 아래 줄 수정:

```python
# 기존
self.floor_pipeline = floor_pipeline or M5FloorPipeline()

# 변경
self.floor_pipeline = floor_pipeline or M5FusionFloorPipeline()
```

`M5FloorPipeline`은 삭제하지 않는다 (rollback용 유지).

- [ ] **Step 3: runner dispatch 테스트**

```bash
cd ai
uv run pytest ml/serve/ocr_worker/tests/test_runner_dispatch.py -v
```

Expected: all pass (기존 테스트만)

- [ ] **Step 4: 커밋**

```bash
git add ai/ml/serve/ocr_worker/runner.py
git commit -m "feat(ai): set M5FusionFloorPipeline as default FLOOR pipeline in runner"
```

---

### Task 5: `fuse_floorplan_zones.py` v5 업데이트 + v5 출력

**Files:**
- Modify: `ai/test/fuse_floorplan_zones.py`

- [ ] **Step 1: imports 교체**

파일 상단의 import 블록을 아래로 교체:

```python
from __future__ import annotations

import hashlib
import json
import os
import shutil
from dataclasses import asdict
from pathlib import Path

import cv2
import numpy as np

from ml.serve.m5.opencv_zone_extractor import ZoneCandidate, imread_unicode, process_image
from ml.serve.m5.fuse_zones import (
    RuleZone,
    FusedZone,
    fuse_zones,
    _to_rule_zone,
)
from ml.serve.m5.stage1c_space_candidates import extract_space_candidates
```

- [ ] **Step 2: `_zone_candidates_from_experiment()` 업데이트**

기존 함수 내 import 제거, production 모듈 사용:

```python
def _zone_candidates_from_experiment(frame_path: Path) -> tuple[list[ZoneCandidate], Path]:
    tmp_dir = Path("ai/test/_tmp_fusion_seed")
    tmp_dir.mkdir(parents=True, exist_ok=True)
    result = process_image(frame_path, tmp_dir)
    zones: list[ZoneCandidate] = []
    for item in result["zones"]:
        zones.append(
            ZoneCandidate(
                zone_id=str(item["zone_id"]),
                area=int(item["area"]),
                bbox=[int(v) for v in item["bbox"]],
                centroid=[float(item["centroid"][0]), float(item["centroid"][1])],
                polygon=[[int(p[0]), int(p[1])] for p in item["polygon"]],
                label=str(item.get("label") or "room_candidate"),
            )
        )
    return zones, tmp_dir / frame_path.stem
```

- [ ] **Step 3: OUTPUT_ROOT를 v5로 변경**

```python
OUTPUT_ROOT = Path(os.environ.get("FLOOR_FUSION_OUTPUT_ROOT", "ai/test/opencv_results_fusion_v5"))
```

- [ ] **Step 4: v5 출력 생성**

```bash
cd ai
uv run python test/fuse_floorplan_zones.py
```

Expected output (예시):
```
Frame 2.png rule 18 experiment 12 fused 15
Frame 5.png rule 14 experiment 10 fused 12
```

(정확한 숫자는 다를 수 있음. 에러 없이 완료되어야 함.)

확인:
```bash
ls ai/test/opencv_results_fusion_v5/
# Frame 2/  Frame 5/  summary.json
ls ai/test/opencv_results_fusion_v5/Frame\ 2/
# fusion_result.json  compare_polygon_opencv_fusion.png  ...
```

- [ ] **Step 5: 커밋**

```bash
git add ai/test/fuse_floorplan_zones.py ai/test/opencv_results_fusion_v5/
git commit -m "feat(ai/test): update fuse_floorplan_zones to use production modules, output v5"
```

---

### Task 6: v5 assertion 테스트 작성 + 실행

**Files:**
- Create: `ai/test/test_fuse_zones_v5.py`

- [ ] **Step 1: 실패하는 테스트 먼저 작성 (v4 결과에 대해)**

`ai/test/test_fuse_zones_v5.py` 생성:

```python
"""Sanity checks for fuse_zones v5 output.

Run from repo root:
    cd ai && uv run python test/test_fuse_zones_v5.py

Checks:
- Frame 2: rule_smaller_preferred 소스의 tiny zone이 없어야 함 (gap corridor 보호)
- Frame 5: space_5 (elevator) supplement가 충분한 면적이어야 함
"""
from __future__ import annotations

import json
from pathlib import Path

V5_DIR = Path("ai/test/opencv_results_fusion_v5")


def _load(frame_name: str) -> dict:
    path = V5_DIR / frame_name / "fusion_result.json"
    if not path.is_file():
        raise FileNotFoundError(
            f"v5 output not found: {path}\n"
            "Run first: cd ai && uv run python test/fuse_floorplan_zones.py"
        )
    return json.loads(path.read_text(encoding="utf-8"))


def check_frame2_gap_protection() -> None:
    """rule_smaller_preferred tiny zones (< 400px area) should not exist."""
    data = _load("Frame 2")
    zones = data["zones"]

    gap_suspects = [
        z for z in zones
        if z["source"] in {"rule_smaller_preferred", "common_area_preferred"}
        and z["area"] < 400
    ]
    assert len(gap_suspects) == 0, (
        f"v5 gap protection FAILED — {len(gap_suspects)} tiny supplement(s) remain:\n"
        + "\n".join(
            f"  {z['id']} area={z['area']} source={z['source']} members={z.get('members')}"
            for z in gap_suspects
        )
    )
    rule_smaller = [z for z in zones if z["source"] == "rule_smaller_preferred"]
    print(
        f"[PASS] Frame 2 gap protection: {len(zones)} total zones, "
        f"{len(rule_smaller)} rule_smaller_preferred (none tiny)"
    )


def check_frame5_elevator_residual() -> None:
    """space_5 (elevator) polygon supplement should be > 1500px area."""
    data = _load("Frame 5")
    zones = data["zones"]

    space5_all = [z for z in zones if "space_5" in z.get("members", [])]
    assert len(space5_all) > 0, "No zones reference space_5 at all"

    supplements = [z for z in space5_all if z["source"] == "rule_polygon_supplement"]
    if supplements:
        max_area = max(z["area"] for z in supplements)
        assert max_area > 1500, (
            f"v5 elevator residual FAILED — space_5 supplement max_area={max_area} (expected > 1500)\n"
            + "\n".join(
                f"  {z['id']} area={z['area']} bbox={z.get('bbox')}"
                for z in supplements
            )
        )
    else:
        # space_5 is covered by an opencv_primary zone — acceptable if that zone is large
        opencv_zones = [z for z in space5_all if z["source"] == "opencv_primary"]
        assert opencv_zones, "space_5 has no supplement AND no opencv_primary coverage"
        max_area = max(z["area"] for z in opencv_zones)
        assert max_area > 3000, (
            f"space_5 has no supplement and opencv coverage too small: {max_area}"
        )

    print(
        f"[PASS] Frame 5 elevator: {len(space5_all)} zone(s) cover space_5 "
        f"({'supplement present' if supplements else 'covered by opencv'})"
    )


if __name__ == "__main__":
    print("Running v5 sanity checks...")
    check_frame2_gap_protection()
    check_frame5_elevator_residual()
    print("\nAll v5 sanity checks PASSED!")
```

- [ ] **Step 2: 테스트 실행 (v5 output 필요)**

```bash
cd ai
uv run python test/test_fuse_zones_v5.py
```

Expected: `All v5 sanity checks PASSED!`

만약 FAILED 뜨면 → v5 픽스 파라미터(gap_probe_px, 0.12 threshold) 조정 후 Step 4 재실행.

- [ ] **Step 3: 커밋**

```bash
git add ai/test/test_fuse_zones_v5.py
git commit -m "test(ai/test): add v5 sanity checks for gap protection and elevator residual"
```

---

### Task 7: 전체 검증 + 최종 커밋

- [ ] **Step 1: production pytest 전체 통과 확인**

```bash
cd ai
uv run pytest ml/serve/ocr_worker/tests/ -v
```

Expected: all pass (기존 + 신규 3개 테스트)

- [ ] **Step 2: import 사이클 없는지 확인**

```bash
cd ai
uv run python -c "
from ml.serve.ocr_worker.pipeline import M5FusionFloorPipeline, M5FloorPipeline, M4Pipeline
from ml.serve.ocr_worker.runner import OcrWorker
print('all imports ok')
"
```

Expected: `all imports ok`

- [ ] **Step 3: GPU 서버 테스트 준비 — 로컬 smoke**

```bash
cd ai
uv run python -c "
from pathlib import Path
from ml.serve.ocr_worker.pipeline import M5FusionFloorPipeline
p = M5FusionFloorPipeline()
result = p.process(Path('test/frame_data/Frame 2.png'))
import json
meta = result['rawFusionMeta']
print('zones:', len(result['zones']))
print('meta:', json.dumps(meta, indent=2))
print('pipelineCategory:', result['pipelineCategory'])
print('floorplanDrawing keys:', list(result.get('floorplanDrawing', {}).keys()))
"
```

Expected 출력 예시:
```
zones: 15
meta: {
  "rule_zone_count": 18,
  "exp_zone_count": 12,
  "fused_zone_count": 15
}
pipelineCategory: FLOOR
floorplanDrawing keys: [...]
```

- [ ] **Step 4: branch push**

```bash
git push origin test/ai/seperate-frame-component
```

---

## GPU 서버 배포 후 테스트 절차

### 1. GPU 서버에서 코드 업데이트

```bash
cd /path/to/S14P31A206
git pull
cd ai
uv sync
```

### 2. OCR worker 재시작

```bash
# supervisor 사용 시
supervisorctl restart hereo-ocr-worker

# 직접 실행 시
uv run python -m ml.serve.ocr_worker.runner
```

### 3. 테스트 요청 전송 (FastAPI 경유)

```bash
# FastAPI 실행 중이면
curl -X POST http://localhost:8010/api/v1/floorplan/ocr/request \
  -H "Content-Type: application/json" \
  -d '{
    "floorPlanId": 9999,
    "buildingId": 1,
    "category": "FLOOR",
    "s3ImageKey": "floor_plans/smoke/floorplan-test.png",
    "s3ImageUrl": "...",
    "requestedAt": "2026-05-19T10:00:00Z"
  }'
```

### 4. 결과 확인 포인트

RabbitMQ `ocr.result` 큐에서 수신한 메시지:

```json
{
  "floorPlanId": 9999,
  "status": "SUCCESS",
  "polygonJson": {
    "schemaVersion": "floorplan_polygon_v2",
    "pipelineCategory": "FLOOR",
    "width": <int>,
    "height": <int>,
    "zones": [ ... ],
    "floorplanDrawing": { ... },
    "rawFusionMeta": {
      "rule_zone_count": <int>,
      "exp_zone_count": <int>,
      "fused_zone_count": <int>
    }
  }
}
```

확인 사항:
- `pipelineCategory == "FLOOR"`
- `zones[]` 비어있지 않음 (보통 8~20개)
- `floorplanDrawing` 키 존재
- 각 zone에 `id`, `label`, `points`, `source`, `confidence` 존재
- 로그에서 `M5FusionFloor` 관련 에러 없음
