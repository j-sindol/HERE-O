# Floor Zone Fusion Pipeline — Design Spec

Date: 2026-05-19
Branch: test/ai/seperate-frame-component

## Goal

FLOOR 카테고리 OCR 처리 시 기존 `M5FloorPipeline`(run_m5_pipeline) 대신
`M5FusionFloorPipeline`을 기본값으로 사용한다.

Fusion 파이프라인은 두 개의 CPU-only zone extractor를 결합한다:
- **rule_zones**: `stage1c_space_candidates.extract_space_candidates()` — 기존 geometry 기반
- **exp_zones**: `opencv_zone_extractor.process_image()` — OpenCV CV 기반 (신규 이동)

GPU 불필요. HOME 카테고리(M4Pipeline)는 변경 없음.

## 파일 변경 범위

| 작업 | 경로 |
|---|---|
| 신규 생성 | `ai/ml/serve/m5/opencv_zone_extractor.py` |
| 신규 생성 | `ai/ml/serve/m5/fuse_zones.py` |
| 수정 | `ai/ml/serve/ocr_worker/pipeline.py` — `M5FusionFloorPipeline` 추가 |
| 수정 | `ai/ml/serve/ocr_worker/runner.py` — `floor_pipeline` 기본값 교체 |

## 파일 내용 출처

### `opencv_zone_extractor.py`
`ai/test/opencv_floorplan_experiment.py` 전체 복사.
- test 코드의 `main()`, CLI argparse, `if __name__ == "__main__"` 블록 제거
- 나머지 함수/클래스 그대로 유지: `ZoneCandidate`, `imread_unicode`, `process_image`, 헬퍼들

### `fuse_zones.py`
`ai/test/fuse_floorplan_zones.py`에서 핵심 로직만 추출.
포함:
- `RuleZone`, `FusedZone` dataclass
- `fuse_zones()` 메인 함수
- 모든 헬퍼 함수 (`_zone_mask`, `_mask_to_zone`, `_to_rule_zone`, `_build_overlap_groups` 등)

제외:
- `draw_*` 시각화 함수
- `main()`, `FRAME_NAMES`, `OUTPUT_ROOT` (test용)

## `M5FusionFloorPipeline` 설계

```python
class M5FusionFloorPipeline:
    def process(self, image_path: Path) -> dict:
        # 1. stage1c rule-based zones
        rule_result = extract_space_candidates(image_path)
        rule_zones = [_to_rule_zone(z) for z in rule_result["zones"]]
        image_size = (rule_result["image_size"][1], rule_result["image_size"][0])  # (H, W)

        # 2. OpenCV experiment zones
        exp_result = process_image(image_path, tmp_dir)
        exp_zones = [ZoneCandidate(...) for z in exp_result["zones"]]

        # 3. Fuse
        h, w = image_size
        fused_zones = fuse_zones(rule_zones, exp_zones, (h, w))

        # 4. polygon_json 변환
        return self._to_polygon_json(fused_zones, w, h, rule_result)
```

## polygon_json 출력 스키마

```json
{
  "schemaVersion": "floorplan_polygon_v2",
  "pipelineCategory": "FLOOR",
  "width": <int>,
  "height": <int>,
  "zones": [
    {
      "id": "zone_00",
      "label": "corridor|small_room_candidate|...",
      "points": [[x, y], ...],
      "source": "opencv_primary|fusion_corridor_from_experiment|...",
      "confidence": 0.72,
      "rawClassName": "<label>",
      "rawClassId": null,
      "regionId": "zone_00",
      "matchedText": null,
      "matchedAlias": null
    }
  ],
  "floorplanDrawing": { ... },
  "rawFusionMeta": {
    "rule_zone_count": <int>,
    "exp_zone_count": <int>,
    "fused_zone_count": <int>
  }
}
```

## runner.py 변경

```python
# 기존
self.floor_pipeline = floor_pipeline or M5FloorPipeline()

# 변경
self.floor_pipeline = floor_pipeline or M5FusionFloorPipeline()
```

`M5FloorPipeline` 클래스는 삭제하지 않고 유지 (테스트/rollback용).

## GPU 서버 배포 및 테스트 가이드

### 배포
```bash
# 1. branch push
git push origin test/ai/seperate-frame-component

# 2. GPU 서버에서 pull & 재시작
cd /path/to/S14P31A206
git pull
cd ai
uv sync
# OCR worker 재시작 (프로세스 매니저 따라 다름)
```

### 로컬 연기 테스트 (GPU 없이)
```bash
cd ai
uv run python -c "
from pathlib import Path
from ml.serve.ocr_worker.pipeline import M5FusionFloorPipeline
p = M5FusionFloorPipeline()
result = p.process(Path('test/frame_data/Frame 2.png'))
import json, sys
print(json.dumps({'zones': len(result['zones']), 'keys': list(result.keys())}, indent=2))
"
```

### 예상 출력 확인 포인트
- `zones[]` 길이가 합리적 (보통 5~25개)
- `label` 값: `corridor`, `small_room_candidate`, `room_candidate`, `polygon_supplement_candidate`
- `source` 값: `opencv_primary`, `fusion_corridor_from_experiment`, `rule_small_room_supplement` 등
- `floorplanDrawing` 키 존재

## fuse_zones v5 — 버그 픽스 (ai/test 포함)

### Fix 1 — Frame 2: gap corridor 침범 방지

**증상**: `rule_smaller_preferred` zone이 두 opencv_primary 호스트 사이 간격(corridor)을 채우는 경우 발생.
예) zone_04, zone_17이 하단 좌측 묶음의 빈 통로를 메워버림.

**원인**: 현재 small supplement 삽입 시 인접 호스트 간 갭 영역 침범 여부를 확인하지 않음.

**픽스**: `fuse_zones.py`에 `_is_in_gap_corridor()` 함수 추가.
- candidate_mask를 약간 dilate하여 주변 opencv_primary 존을 탐색
- 후보 zone의 centroid 기준으로 반대편(left+right or top+bottom)에 호스트가 있으면 갭으로 판정
- `rule_smaller_preferred`/`common_area_preferred` 소스 추가 시 이 체크 적용

```python
def _is_in_gap_corridor(candidate_mask, fused_entries, image_size, *, gap_probe_px=6) -> bool:
    # candidate 주변 opencv_primary 탐색
    # 반대편에 2개 이상 호스트 존재 → gap 판정 → True 반환
```

### Fix 2 — Frame 5: elevator residual 보존

**증상**: space_5(elevator 규칙 폴리곤)의 residual이 zone_00 [52px wide] 작은 조각만 남음.
opencv_primary zone_06이 공간 대부분을 차지한 후 전체 subtract 적용으로 잔여가 극도로 작아짐.

**원인**: `_subtract_entry_overlap(allowed_sources=None)` — 모든 fused entry 대상 subtract.
작은 보조 supplement 존들까지 subtract하여 핵심 residual이 소멸.

**픽스**: non-small rule zone의 residual 계산 시 2단계 전략 적용.
1. 현재와 동일한 전체 subtract 시도
2. 결과 residual이 원본 rule_mask의 12% 미만이면 `allowed_sources={"opencv_primary"}` 로만 재시도
3. 재시도 결과가 더 크면 해당 residual 사용

```python
# residual이 rule zone 면적의 12% 미만일 때 primary-only subtract로 fallback
if total_residual < rule_area * 0.12:
    fallback_parts = _subtract_entry_overlap(..., allowed_sources={"opencv_primary"})
    if sum(fallback_areas) > total_residual * 1.5:
        residual_parts = fallback_parts
```

### v5 테스트 출력

- 수정된 로직으로 `ai/test/` 내 `fuse_floorplan_zones.py` 업데이트
- `opencv_results_fusion_v5/` 디렉토리로 결과 저장
  - Frame 2, Frame 5 각각: `fusion_result.json`, `compare_polygon_opencv_fusion.png`
- 간단한 assertion 테스트 스크립트 `ai/test/test_fuse_zones_v5.py` 추가
  - Frame 2: zone_04/zone_17 같은 gap-filling zone 없는지 확인
  - Frame 5: space_5 residual이 최소 특정 면적 이상인지 확인

## 에러 처리

| 상황 | 동작 |
|---|---|
| `process_image` 실패 | `PipelineProcessError` → worker가 FAILED publish |
| `extract_space_candidates` 실패 | `PipelineProcessError` |
| fused_zones가 빈 리스트 | zones=[] 로 SUCCESS 반환 (BE가 판단) |
