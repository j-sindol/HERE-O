# ai/ml/serve — 서빙 모듈

도면 영역분할 polygon 변환 파이프라인 + (추후) Cold/Warm phase switcher / lifespan warm-up.

## 5-1 (S14P31A206-233) — `floorplan_converter`

`feat/fe/three-d-floorplan-prototype-S14P31A206-157` 브랜치의 `floorplan-ai/` 코드를
`ai/ml/serve`로 마이그레이션 + 클래스 기반 재구성한 결과.

### 파이프라인

```
도면 이미지 (.png/.jpg)
        ↓
    cv2.imread (한글 path 안전)
        ↓
preprocess: 32-배수 crop + 비율 유지 resize (436x620 or 620x436) + frame padding (448x640 or 640x448)
        ↓
    STR 모델 추론 ──▶ pred mask ──▶ extract_polygons (door / window / wall)
    SPA 모델 추론 ──▶ pred mask ──▶ extract_polygons (living_room / bedroom / kitchen / ... 13종)
        ↓
postprocess: 원본 해상도 mask + orthogonal polygon (직각 보정)
        ↓
    FloorplanPolygon JSON {STR: [...], SPA: [...]}
```

### 모델

| 모델 | 입력 | 출력 클래스 | weight |
|------|------|-------------|--------|
| **STR** (Structure) | 도면 RGB | door / window / wall | `STR_FP_test_model.pth` (~183MB) |
| **SPA** (Space) | 도면 RGB | multipurpose / living_room / bedroom / ... (13종) | `SPA_FP_test_model.pth` (~183MB) |

> 학습 환경 (AI Hub `시험환경.txt`): Ubuntu 20.04 / CUDA 11.8 / torch 1.13.2 / A100 GPU.
> 본 모듈은 CPU에서도 추론 가능 (torch 2.5~2.7).
> `weights_only=False` 사용 — AI Hub 모델은 `nn.Module` 자체를 pickle 직렬화 (신뢰 가능).

### 모델 weight 경로

기본값 (사용자 SSAFY 환경 기준):
```
~/Downloads/건축 도면 데이터/AI모델/extracted/STR/STR_FP_test_model.pth
~/Downloads/건축 도면 데이터/AI모델/extracted/SPA/SPA_FP_test_model.pth
```

다른 위치 사용 시 `FloorplanConverter(str_model_path=..., spa_model_path=...)` 또는 CLI `--str-model / --spa-model`로 override.

### 사용법

#### Python API

```python
from ml.serve import FloorplanConverter

converter = FloorplanConverter(
    str_model_path="<path>/STR_FP_test_model.pth",
    spa_model_path="<path>/SPA_FP_test_model.pth",
)
result = converter.convert("<path>/floorplan.png")
# result["STR"]["polygons"] → list of {class_id, class_name, area, points, [holes]}
# result["SPA"]["polygons"] → 동일 구조
```

#### CLI (디버깅·검증용 artifact까지 출력)

```bash
cd ai
uv run python -m ml.serve.floorplan_converter \
    --image "<path>/APT_FP_STR_013947302.PNG" \
    --out-dir ml/serve/outputs
```

→ `outputs/<stem>_{STR,SPA}_mask.png`, `<stem>_{STR,SPA}_overlay.png`, `<stem>_polygons.json` 출력.

#### 검증 (raster mask vs rebuilt polygon IoU)

```bash
cd ai
uv run python -m ml.serve.verify_polygons --sample APT_FP_STR_013947302 --out ml/serve/outputs
```

→ 각 클래스별 IoU + `<stem>_polygons_clean.json` (검증된 결과) 출력.

## 디렉토리 구조

```
ai/ml/serve/
├── __init__.py                  # public API re-export
├── floorplan_converter.py       # FloorplanConverter (메인 추론 + polygon)
├── polygon_utils.py             # mask → orthogonal polygon 유틸 (재사용)
├── verify_polygons.py           # raster ↔ polygon IoU 검증 CLI
├── outputs/                     # 추론 산출물 (.gitignore — 큰 mask/overlay PNG)
├── .gitignore
└── README.md (본 문서)
```

## 출력 polygon JSON 스키마

```json
{
  "input": "/path/to/image.png",
  "original_shape": [3509, 4963, 3],
  "STR": {
    "inference_time_sec": 1.234,
    "polygon_count": 12,
    "polygons": [
      {
        "class_id": 3,
        "class_name": "wall",
        "area": 12345.6,
        "points": [[x, y], [x, y], ...],
        "holes": [[[x, y], ...], ...]   // wall 클래스만 (RETR_CCOMP)
      }
    ]
  },
  "SPA": { /* 동일 구조 */ }
}
```

## 5-1 IoU baseline (Local CPU)

대표 sample (`APT_FP_STR_013947302.PNG`, 4963×3509 해상도) 단일 도면 추론 결과:

| 모델 | 추론 시간 (초) | polygon 수 | 클래스별 IoU (raster mask vs rebuilt polygon) |
|------|-----------:|----------:|-----------------------------------------------|
| **STR** | 0.415 | 10 (door 7 / window 2 / wall 1) | door **0.9835** / window **0.9517** / wall **0.9610** |
| **SPA** | 0.359 | 13 (room 9 / other 4) | living_room **0.9973** / bedroom **0.9969** / kitchen **0.9958** / entrance **0.9912** / balcony **0.9916** / bathroom **0.9918** / dressroom **0.9893** / other **0.9890** |

→ **모든 클래스 IoU ≥ 0.95** — orthogonal polygon 추출이 raster mask를 매우 정확하게 보존.
→ 5-2(`m4-polygon-refinement`)에서 더 정교한 후처리 적용 시 IoU 추가 향상 가능.

> IoU 측정 방식: `verify_polygons.py`가 저장된 mask PNG를 다시 polygon으로 재구성 + `render_mask_from_polygons`로 raster 복원 → 원 mask와 픽셀 수준 비교 (`compute_iou`).
> 본 baseline은 단일 sample 기준. Validation set 전체 IoU는 5-2에서 측정.

## 5-2 (후속 — `m4-polygon-refinement`) 예정 작업

본 5-1은 raw polygon 추출까지. 5-2에서 추가:
- Douglas-Peucker 추가 단순화 (현재 grid-snap orthogonal만 적용됨)
- 작은 hole/노이즈 제거 강화 (min_area 동적 결정)
- 인접 polygon 병합/분리
- 방 라벨 영→한 매핑 (`living_room` → `거실` 등)
- (선택) PaddleOCR fallback — SPA 카테고리 외 라벨 보강
- IoU 검증 리포트 자동 생성 (Validation set)

## 자료 출처 / 라이선스

- **모델**: AI Hub 건축 도면 데이터 (dataSetSn=71465) — 한국정보화진흥원(NIA) 약관 준수, 연구·개발 비상업 용도
- **참고 자료** (S14P31A206-231 cancelled scope archive — OCR 후보 비교 결과):
  - 원격 브랜치: `feat/ai/m4-floorplan-ocr-candidates-S14P31A206-231`
  - PaddleOCR best (avg 1초, conf 0.89) — 5-2 라벨 매칭 fallback 후보
