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

기존 단일 sample 호출(legacy 호환):

```bash
cd ai
uv run python -m ml.serve.verify_polygons --sample APT_FP_STR_013947302 --out ml/serve/outputs
```

5-2 확장 — `single` / `set` 서브커맨드 (자세한 옵션은 §5-2 참조):

```bash
# 단일 sample (raw, 비파괴 — IoU만 출력)
uv run python -m ml.serve.verify_polygons single \
    --sample APT_FP_STR_013947302 --out ml/serve/outputs

# Validation set 자동 발견 + Markdown 리포트
uv run python -m ml.serve.verify_polygons set \
    --samples-glob --out ml/serve/outputs --refine \
    --threshold 0.8 --report ml/serve/outputs/iou_report.md
```

→ 각 클래스별 IoU + (단일 sample, `--write-artifacts` 시) `<stem>_polygons_clean.json` 출력.

## 디렉토리 구조

```
ai/ml/serve/
├── __init__.py                  # public API re-export
├── floorplan_converter.py       # FloorplanConverter (메인 추론 + polygon, 5-1)
├── polygon_utils.py             # mask → orthogonal polygon 유틸 (5-1, 재사용)
├── refinement.py                # 5-1 raw polygon → DP/grid/min_area/hole 후처리 (5-2)
├── labels.py                    # SPA/STR 영문 → 한글 라벨 매핑 (5-2)
├── verify_polygons.py           # raster ↔ polygon IoU 검증 + Validation set 리포트 (5-1+5-2)
├── iou_baseline.json            # IoU 회귀 감지 골든값 + tolerance (5-2.1)
├── benchmark.py                 # CPU vs GPU 추론 벤치마크 (5-3)
├── outputs/                     # 추론 산출물 (.gitignore — 큰 mask/overlay PNG)
├── .gitignore
└── README.md (본 문서)
```

> GPU 검증 노트북: `ai/notebooks/m4_gpu_validation.ipynb` + 실행 가이드 `ai/notebooks/README.md`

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

## 5-2 (S14P31A206-266) — refinement + labels + Validation IoU

5-1 raw polygon 출력에 후처리 안정화 + 한글 라벨 매핑 + 다수 sample IoU 검증 추가.

### 후처리 파이프라인

```
5-1 raw polygon (orthogonal grid-snap)
        ↓
1. Douglas-Peucker simplify (cv2.approxPolyDP, ε = perimeter × 0.002)
        ↓
2. 90° grid 재snap (DP가 깨뜨릴 수 있는 직각 정렬 복원)
        ↓
3. collinear/duplicate 제거 (polygon_utils 헬퍼 재사용)
        ↓
4. 동적 min_area 필터 (max(절대 하한, 이미지면적 × 비율))
        ↓
5. hole 필터 (hole_min_area 미달 inner contour 제거)
        ↓
refined polygon (schema 동일, 비파괴 — 입력 dict 추가 key 보존)
```

### 모듈

- **`refinement.py`** — `refine_polygon` / `refine_polygons` (단일/배치)
- **`labels.py`** — `SPA_LABEL_KO` (13종) / `STR_LABEL_KO` (3종) / `to_ko` / `annotate_polygons_ko`
- **`verify_polygons.py` 확장** — `evaluate_sample` / `evaluate_set` / `report_to_markdown`

### refinement 기본값 (보수적 — 5-1 IoU baseline 보존 우선)

| 파라미터 | default | 설명 |
|---|---|---|
| `epsilon_factor` | 0.002 | DP ε = perimeter × factor |
| `grid` | 8 | 90° 재snap 격자 |
| `min_area_abs` | 200 | 절대 하한 (px²) |
| `min_area_rel` | 0.00005 | 이미지 면적 비율 (0.005%) |
| `hole_min_area` | 100 | hole 임계 (px²) |

> `dynamic min_area = max(min_area_abs, image_area × min_area_rel)`

### 한글 라벨 매핑

| 영문 (`class_name`) | 한글 (`class_name_ko`) |
|---|---|
| **STR** | |
| door | 문 |
| window | 창문 |
| wall | 벽 |
| **SPA** | |
| multipurpose | 다목적실 |
| utility | 다용도실 |
| living_room | 거실 |
| bedroom | 침실 |
| kitchen | 주방 |
| bathroom | 욕실 |
| balcony | 발코니 |
| dressroom | 드레스룸 |
| entrance | 현관 |
| stairs | 계단 |
| elevator | 엘리베이터 |
| elevator_hall | 엘리베이터홀 |
| other | 기타 |

> `multipurpose`(다목적실) vs `utility`(다용도실)는 의도적 분리 — 통계·UI 클래스 구분 보존.

### Validation IoU 평가 CLI

```bash
cd ai

# 단일 sample (raw, 비파괴 — IoU만 출력)
uv run python -m ml.serve.verify_polygons single \
    --sample APT_FP_STR_013947302 --out ml/serve/outputs

# 단일 sample (refined + artifact 저장)
uv run python -m ml.serve.verify_polygons single \
    --sample APT_FP_STR_013947302 --out ml/serve/outputs \
    --refine --write-artifacts

# Validation set 자동 발견 + Markdown 리포트
uv run python -m ml.serve.verify_polygons set \
    --samples-glob --out ml/serve/outputs \
    --refine --threshold 0.8 \
    --report ml/serve/outputs/iou_report.md
```

> 기존 `--sample <stem> --out <dir>` 호출도 그대로 동작 (자동으로 `single` 서브커맨드로 라우팅).

### threshold 게이트 정책

- `threshold_pass` = `(overall_mean_iou >= threshold)` **AND** `(모든 critical class >= threshold)`
- **핵심 클래스 default**: `STR.wall`, `STR.door`, `STR.window` (도면 구조 + 배치 추천 정확도 직결)
- 핵심 클래스 임계 미달 시 `critical_failures`에 표시 + 게이트 차단 (`[FAIL]`)
- 비핵심 클래스 임계 미달은 `below_threshold_classes` 경고만 (게이트 통과 가능)
- `critical_classes=frozenset()` 명시 시 게이트 비활성 — overall만 확인 가능
- 부재 클래스(NaN)는 critical 체크에서도 자동 제외 (희소 클래스 과한 fail 방지)
- **`set` 서브커맨드 exit code**: PASS=0, FAIL=1 — CI/품질 게이트에서 활용 가능
- **출력 인코딩**: ASCII 전용 (`[PASS]` / `[FAIL]` / `FAIL:` / `WARN:`) — Windows 기본 콘솔(cp949) 호환

### refinement 적용 범위 (실 샘플 회귀 보호)

`refine_polygons`는 default `skip_classes={"wall"}` — **STR.wall은 refinement 미적용** (raw pass-through).

근거: 5-1 `extract_polygons`에서 wall만 `RETR_CCOMP` + holes로 처리되는 복잡 구조 — DP/grid 단순화가 외곽+inner contour를 손상시켜 IoU 회귀 발생. 실측 `APT_FP_STR_013947302`에서 wall IoU `0.9610 → 0.6471` 하락 확인 후 default skip 적용.

door / window / SPA 13 클래스는 refinement 적용. 외부 override 가능:
```python
refine_polygons(polygons, h, w, skip_classes=frozenset())   # 모두 refine
refine_polygons(polygons, h, w, skip_classes={"wall", "stairs"})   # 추가 skip
```

### Validation set 측정 (TBD — 데이터 압축 해제 후 별도 evidence)

briefing §10에 명시된 `~/Downloads/239.건축 도면 데이터/01-1.정식개방데이터/Validation/01.원천데이터/` 압축 해제 후, 10건+ 도면에 대해:

```bash
cd ai

# 각 도면별 segmentation + polygon 추출 (반복)
uv run python -m ml.serve.floorplan_converter --image "<path>" --out-dir ml/serve/outputs

# 일괄 IoU 평가 + Markdown 리포트
uv run python -m ml.serve.verify_polygons set \
    --samples-glob --out ml/serve/outputs \
    --refine --report ml/serve/outputs/iou_report.md
```

> 결과는 별도 commit에서 evidence로 첨부 예정 — **본 5-2 commit에는 미포함**.

## 5-4.1 (S14P31A206-346) — 도면 메타데이터 OCR 파이프라인

5-4 polygon E2E 이후 도면 내 텍스트 메타데이터(단지·평형·세대·면적·도면명)를
OCR로 추출해 BE 저장·추천·분석을 위한 입력 단위를 구조화.

### 산출물 (B2 — 본 task)

- `metadata_schema.py` — Pydantic v2 schema (필수/선택 포함 12개 필드 + source enum)
- `ocr_paddleocr.py` — PaddleOCR lazy-load wrapper (한글 OCR + 한글 path)
- `metadata_extractor.py` — OCR raw → schema 변환 + 필드별 패턴 + 파일명 fallback
- `extract_metadata.py` — CLI (`python -m ml.serve.extract_metadata --image ...`)

### 의존성 (optional `ocr` extra)

PaddleOCR/paddlepaddle은 무거우므로 **optional dependency**로 분리. 기본 dev/test 환경엔 미포함.

```bash
cd ai
uv sync --extra ocr            # 또는 pip install -e ".[ocr]"
```

> 첫 OCR 호출 시 PaddleOCR이 모델 weight 자동 다운로드 (~수십 MB, `~/.paddleocr/` 캐시).
> 미설치 환경에서 `PaddleOCRWrapper.ocr` 접근 시 친절한 ImportError + 위 설치 안내.

### metadata schema (필수/선택 포함 12개 필드 + source enum)

| 분류 | 필드 | 타입 | 필수 |
|---|---|---|---|
| 식별 | `complex_name` | str | ✅ |
| 식별 | `drawing_title` | str | ✅ |
| 식별 | `building_type` (APT/DEH 등) | str | ✅ |
| 식별 | `unit_type` (84A 등) | str | ✅ |
| 식별 | `area_sqm` | float? | 선택 |
| 식별 | `pyeong` | float? | 선택 |
| 식별 | `household_or_unit_id` | str? | 선택 |
| Confidence | `field_confidence` | dict[str, float] | 자동 |
| Confidence | `overall_confidence` | float (0~1) | 자동 |
| 메타 | `needs_review` | bool | 자동 |
| 메타 | `source` | enum: `ocr`/`ocr_llm`/`manual` | 자동 |
| 메타 | `raw_ocr_text` | list[OCRRawEntry] | 자동 |

### overall_confidence 계산 정책

```
overall_confidence = mean(field_confidence.get(k, 0.0) for k in REQUIRED_FIELDS)
REQUIRED_FIELDS = (complex_name, drawing_title, building_type, unit_type)
```

- 필수 4 필드의 동일 가중 평균
- 누락 또는 추출 실패(`UNKNOWN_PLACEHOLDER`) 필드는 0.0으로 간주
- 선택 필드(area_sqm/pyeong/...)는 overall에 미포함 (있으면 field_confidence엔 기록)

### needs_review 트리거 (3 조건 OR)

1. `overall_confidence < 0.7` (기본 임계)
2. REQUIRED_FIELDS 중 어느 하나라도 `UNKNOWN_PLACEHOLDER`
3. REQUIRED_FIELDS 중 어느 하나의 `field_confidence < 0.5`

→ BE는 `needs_review=True` 도면을 사용자 검토 큐로 분기.

### 파일명 fallback (`building_type`)

파일명 prefix 매칭으로 `building_type` 자동 추출 (OCR 실패 보완):

| Prefix | building_type | confidence |
|---|---|---|
| `APT_FP_STR_*` | `APT` | 0.95 |
| `DEH_FP_STR_*` | `DEH` | 0.95 |
| `OFC_FP_STR_*` / `VIL_FP_STR_*` | 동일 | 0.95 |
| 미매칭 | `UNKNOWN_PLACEHOLDER` + needs_review | — |

### CLI

```bash
cd ai

# 단일 도면 → metadata JSON
uv run python -m ml.serve.extract_metadata \
    --image "<path>/APT_FP_STR_007564746.PNG" \
    --out outputs/floorplan_metadata.json
```

표준 출력 — 핵심 필드 요약 (complex_name/drawing_title/building_type/unit_type +
overall_confidence + needs_review + ocr_box_count). 전체 schema는 `--out` JSON.

### Scope 외 / 후속

- **5-4.2 (B2.1) — LLM normalization 보조**: `tentative backlog`. OCR 결과 정규화·구조화에 LLM
  도입. **이미지 직접 판독 X** (비용·재현성·개인정보/라이선스). source 필드 `ocr` → `ocr_llm`
  으로 갱신. LLM 응답은 redacted/summary/hash 중 하나로만 보존(원문 X).
- 학습형 metadata 분류 — 실 데이터 부재로 본 task scope 외.
- 원본 도면 / OCR weight / 라이선스 리스크 evidence는 repo commit X
  (수치/텍스트 evidence 또는 MR body 첨부).

## 5-2.1 (S14P31A206-316) — IoU 회귀 게이트 자동화

5-2 fix 사례(wall refined 0.6471 vs raw 0.9610)가 합성 입력 pytest로 잡히지 않은 이력 → 실 샘플 회귀 자동 감지 도입.

### 구성

- **`iou_baseline.json`** — sample × class refined IoU 골든값 + tolerance 정책
- **`tests/ai/ml/serve/test_iou_regression.py`** — pytest 통합 (모델 weight + sample 도면 모두 보유 시 실행, 미보유 시 auto-skip)

### tolerance 정책

| 분류 | tolerance_abs | 대상 |
|---|---|---|
| **critical** | 0.03 | `STR.wall`, `STR.door`, `STR.window` (구조 + 배치 추천 직결) |
| **default** | 0.05 | 그 외 모든 SPA 클래스 |

**판정**: `actual >= baseline - tolerance` → PASS, 아니면 회귀로 fail.

### baseline 갱신 정책

모델 weight 변경 / 5-2 후처리 파라미터 변경 / sample 추가 시:
1. 본인 환경에서 `evaluate_sample(stem, out, refine=True)` 결과 측정
2. `iou_baseline.json`의 해당 sample 수치 갱신 (PR 단위 변경, git blame으로 변경 사유 추적)
3. tolerance 조정 시 `tolerance` 섹션 + 본 README 표 동시 갱신

### 자동화 효과 증명

`test_regression_detection_catches_wall_corruption` — `skip_classes=frozenset()`로 5-2 fix 이전 wall 동작 재현 → wall IoU가 baseline tolerance 초과해야 PASS. 즉 이번 회귀 사례가 **앞으로 자동으로 잡힘**을 검증.

```bash
cd ai
uv run pytest ../tests/ai/ml/serve/test_iou_regression.py -v
```

> weight + sample 미보유 환경(CI·팀원)에선 auto-skip — 진입 장벽 X.

## 5-3 (S14P31A206-268) — GPU 서버 배포 환경

70.12.130.101 device 7 (V100 32GB)에서 STR+SPA segmentation 추론 검증 + CPU 대비 성능 비교.

### 산출물

- **`ai/Dockerfile.gpu`** — `pytorch/pytorch:2.5.1-cuda12.1-cudnn9-runtime` base + uv + jupyterlab
- **`ai/.dockerignore`** — 빌드 컨텍스트 축소
- **`ai/ml/serve/benchmark.py`** — `run_full_benchmark` / `run_inference_benchmark` / `format_benchmark_report` (CPU/GPU 비교, latency/throughput/VRAM)
- **`ai/notebooks/m4_gpu_validation.ipynb`** — 인터랙티브 검증 (DoD)
- **`ai/notebooks/README.md`** — GPU 서버 실행 절차 (SSH, 모델 weight 배치, docker build/run, 트러블슈팅)

### CLI

```bash
# 컨테이너 빌드 (repo 루트)
docker build -t hereo-ai:gpu -f ai/Dockerfile.gpu .

# Jupyter Lab (인터랙티브)
docker run --gpus '"device=7"' \
    -v /data/models:/data/models:ro \
    -v /data/samples:/data/samples:ro \
    -v $(pwd)/ai/notebooks:/app/notebooks \
    -p 8888:8888 \
    hereo-ai:gpu

# Headless 벤치마크
docker run --gpus '"device=7"' \
    -v /data/models:/data/models:ro \
    -v /data/samples:/data/samples:ro \
    hereo-ai:gpu \
    python -m ml.serve.benchmark \
        --image /data/samples/APT_FP_STR_013947302.PNG \
        --runs 10 --report /tmp/result.json
```

### 환경 변수

| 변수 | 기본값 (Dockerfile) | 용도 |
|---|---|---|
| `HEREO_STR_MODEL_PATH` | `/data/models/STR_FP_test_model.pth` | STR weight 경로 |
| `HEREO_SPA_MODEL_PATH` | `/data/models/SPA_FP_test_model.pth` | SPA weight 경로 |
| `HEREO_SAMPLE_DIR` | `/data/samples` | 샘플 도면 디렉토리 |

### 측정 지표

- **latency**: mean / median / p95 / stdev / min / max (ms)
- **throughput**: samples/sec
- **GPU VRAM peak** (cuda 시): `torch.cuda.max_memory_allocated`
- **speedup**: GPU mean / CPU mean
- **IoU 정합성**: 5-2.1 baseline 대비 회귀 검증 (refined 모드)

> 실측 evidence는 본인 GPU 서버 실행 후 별도 commit으로 첨부 — **본 5-3 commit엔 코드만 포함**.

## 5-4 (S14P31A206-270) — Floorplan 처리 파이프라인 E2E

5-1(segmentation) + 5-2(refinement) + 5-2.1(IoU baseline) + 5-3(GPU 환경)이 **다중 도면에서 깨지지 않는다**의 신뢰도 증거.

### Scope

본 task는 **pipeline-level E2E** 한정:
- ✅ 다중 도면 (4건+) 반복 추론 + schema 안정성
- ✅ polygon JSON BE-ready contract 검증
- ✅ refinement 다중 sample 안정성 + 추가 key (`class_name_ko`) 비파괴
- ✅ 다중 sample IoU 리포트 (overall + critical regression)
- ✅ 실패 케이스 (잘못된 경로 / 손상 PNG / 모델 weight 누락) 예외 타입 + 메시지

**Scope 제외 (후속 task):**
- HTTP endpoint E2E (도면 업로드 API + 비동기 콜백) — **4-1 (FastAPI 추론 라우터)** 머지 후 별도 task `5-4.1` 또는 4-x에서 진행. 본 5-4는 BE 연동 직전까지의 **inference pipeline 안정성**만 검증.

### 산출물

- `tests/ai/ml/serve/test_e2e_pipeline.py` — 5-4 E2E 5개 테스트 (multi-sample / BE-contract / refinement / IoU report / failure cases)
- `tests/ai/ml/serve/conftest.py` 보강 — `available_samples` fixture (env var override)

### 환경변수

| 변수 | 기본값 | 용도 |
|---|---|---|
| `HEREO_FP_SAMPLE_DIR` | `C:/Users/SSAFY/Downloads/.../sample` | sample PNG 디렉토리 |
| `HEREO_FP_MAX_E2E_SAMPLES` | `10` | 다중 sample 테스트 최대 처리 개수 |

`HEREO_FP_SAMPLE_DIR` 안에 `APT_FP_STR_*.PNG` 4건 미만이면 E2E 테스트 auto-skip.

### CLI 실행

```bash
cd ai

# 기본 실행 (sample dir 4건+ 보유 시)
uv run pytest ../tests/ai/ml/serve/test_e2e_pipeline.py -v

# sample dir override
HEREO_FP_SAMPLE_DIR=/path/to/floorplans uv run pytest ../tests/ai/ml/serve/test_e2e_pipeline.py -v

# Validation set 일부만 (빠른 회귀 점검)
HEREO_FP_MAX_E2E_SAMPLES=5 uv run pytest ../tests/ai/ml/serve/test_e2e_pipeline.py -v
```

### Evidence (본인 환경 실측 후 별도 commit)

본 5-4 commit엔 **테스트 코드만** 포함. 다중 sample 실측 evidence는 본인이:

1. `HEREO_FP_SAMPLE_DIR`에 4건+ (가능하면 10건+) 도면 배치
2. `pytest -v` 실행 → 5/5 PASS 확인
3. test #4 출력 markdown 리포트 캡처 (`/tmp/.../e2e_iou_report.md`)
4. (선택) 대표 sample 1-2장의 `_overlay.png` 캡처 — 시각화 evidence

→ 본인이 결과 공유 시 Claude가 `ai/notebooks/evidence/2026-XX-XX-e2e-multi-sample.{md,json,png}` 별도 commit으로 정리.

## 5-4.3 (S14P31A206-348) — Preview Split / Multi-unit Grouping

한 PNG에 여러 세대 평면도(2~4 단위)가 존재하는 경우 BE 저장 단위를 정의하기 위한 **region 분할 + region별 metadata 재배정** 파이프라인.

### Scope

- ✅ **A 알고리즘 (anchor-based)**: SPA polygon에서 거실/주방/현관/욕실 anchor를 카운트 → priority 첫 번째 ≥ 2건 클래스로 deterministic clustering (numpy.argmin nearest, KMeans 미사용)
- ✅ **internal whitespace post-refinement (4번째 region 보충)**: anchor cluster 후 region bbox 내부에 큰 gap이 있고 양쪽 polygon density·면적 임계 통과 시 추가 분할. DEH multi-floor 케이스(2층 + 옥탑이 한 cluster에 묶임) 해소 — 3중 guard(density 5% / sub-bbox area 5% / max_depth=1)로 over-split 방지.
- ✅ **merge overlapping bboxes**: anchor cluster 중복 또는 over-split 잔존 보호 — IoU ≥ 0.30 인 bbox 쌍 union으로 merge.
- ✅ **C 알고리즘 (whitespace fallback)**: A 실패 시 STR+SPA fillPoly mask projection profile에서 ≥ 5% gap 탐지 → horizontal 우선 vertical fallback
- ✅ **single-region fallback**: A·C 모두 실패 시 전체 이미지 1개 region (013947302 회귀 보호)
- ✅ **2-pass bbox**: anchor cluster bbox는 SPA만으로 작아질 수 있어, polygon 배정 후 STR+SPA 전체 points 기준 재계산 + 2% padding + 이미지 경계 clamp
- ✅ **region_id deterministic 정렬**: y bin (max(20px, 10% image_h)) → x → reading order (top-to-bottom, left-to-right)
- ✅ **OCR/polygon centroid → region 배정**: bbox 내부면 그 region, 아니면 nearest center
- ✅ **region별 metadata 재생성**: 전체 이미지 metadata 복사 X — region 배정 OCR로 5-4.1 `extract_metadata` 재호출
- ✅ **Pydantic wrapper**: `FloorplanPreviewResult` (multi region 포함, regions ≥ 1 강제), `FloorplanRegionResult` (region_id / bbox / metadata / polygons)
- ✅ **diagnostic CLI**: 실 sample에서 internal split이 reject된 사유(gap/density/area) 수치 진단 — 추측 튜닝 대신 데이터 기반 임계 조정용 (`ml.serve.diagnose_preview_split`)

**Scope 제외 (후속 task):**
- region별 crop 재추론 (M1 segmentation 재실행) — 1차 scope 외
- multi-unit 기준 IoU baseline 재해석 — 5-4.3 머지 후 별도 task
- 평형/면적 값(70A㎡, 84A㎡, 2층, 옥탑층 등) 텍스트 정규화 — 5-4.1 OCR + 5-4.2 LLM normalization 영역
- LLM 기반 metadata 정규화 — 5-4.2 backlog

### 산출물

- `ml/serve/preview_schema.py` — `FloorplanPreviewResult` / `FloorplanRegionResult` (Pydantic v2, `extra="forbid"`)
- `ml/serve/preview_split.py` — `split_by_anchor`, `split_by_whitespace`, `split_single_region`, `refine_region_by_internal_whitespace`, `merge_overlapping_bboxes`, `sort_bboxes_reading_order`, `diagnose_internal_whitespace`, `ANCHOR_PRIORITY`
- `ml/serve/preview_assigner.py` — `assign_polygons_to_regions`, `assign_ocr_to_regions`, `recompute_bbox_from_assigned`
- `ml/serve/preview_pipeline.py` — `run_preview_pipeline` (E2E), `detect_split_bboxes` (A → C → single)
- `ml/serve/extract_preview_metadata.py` — CLI + `--debug-overlay` flag (region bbox PNG 시각화)
- `ml/serve/diagnose_preview_split.py` — developer/debug CLI (실 sample reject 사유 진단)
- `tests/ai/ml/serve/test_preview_schema.py` — Pydantic schema 검증 (validation, JSON roundtrip, extra=forbid)
- `tests/ai/ml/serve/test_preview_split.py` — anchor / whitespace / refine / merge 합성 테스트 (max_depth/density/area guard 단위 검증)
- `tests/ai/ml/serve/test_preview_assigner.py` — region 배정 + 2-pass bbox clamp
- `tests/ai/ml/serve/test_preview_pipeline.py` — pipeline E2E (single-unit 회귀 + 4 sample strict region count + bbox overlap < 0.30)

### 임계값 (실 sample 진단 기반 결정)

| 파라미터 | 값 | 근거 |
|---|---|---|
| `INTERNAL_REFINE_GAP_RATIO` | 0.05 | bbox dim의 5% 이상 빈 공간만 gap 후보 |
| `INTERNAL_REFINE_DENSITY_RATIO` | 0.05 | gap 양쪽 polygon pixel density ≥ 5% (DEH 옥탑 12% 통과) |
| `INTERNAL_REFINE_MIN_SUBBBOX_RATIO` | 0.05 | sub-bbox 면적 ≥ bbox의 5% (DEH 옥탑 8.4% 통과). diagnostic으로 측정 후 결정 |
| `INTERNAL_REFINE_MAX_DEPTH` | 1 | 1단계 분할만 — over-split 1차 guard |
| `MERGE_BBOX_IOU_THRESHOLD` | 0.30 | IoU ≥ 0.30 시 union merge — over-split 2차 guard |

### 4 sample 실측 결과 (2026-04-29)

| sample | algorithm | regions | 의미 영역 검증 |
|---|---|---|---|
| `APT_FP_STR_007564746` | anchor_living_room | **4** | 4 unit 평면도 정확 분리 |
| `APT_FP_STR_013947302` | single_region | **1** | single-unit 회귀 보호 |
| `APT_FP_STR_014442174` | anchor_living_room | **2** | 2 unit 정확 분리 |
| `DEH_FP_STR_189546632` | anchor_living_room | **4** | 1층 / 2층 / 1층 변형 / 지붕·옥탑 분리 (이전 묶임 해소, internal split이 보충) |

### CLI 실행

```bash
cd ai

# 단위 테스트 (합성 + 실 sample auto-skip)
uv run pytest ../tests/ai/ml/serve/test_preview_schema.py \
              ../tests/ai/ml/serve/test_preview_split.py \
              ../tests/ai/ml/serve/test_preview_assigner.py \
              ../tests/ai/ml/serve/test_preview_pipeline.py -v

# 단일 sample preview metadata 추출 + region overlay PNG
# 주의: --debug-overlay는 store_true flag (경로 인자 받지 않음).
#       overlay 위치는 --out 옆에 자동 생성 (<stem>_overlay.png).
# 주의: APT는 .PNG (대문자), DEH는 .png (소문자) — 본 sample 저장 컨벤션.
uv run python -m ml.serve.extract_preview_metadata \
    --image /path/to/APT_FP_STR_007564746.PNG \
    --out /tmp/preview.json \
    --debug-overlay \
    --no-ocr

# Diagnostic CLI — internal split이 reject된 사유 수치 진단 (튜닝 전용)
uv run python -m ml.serve.diagnose_preview_split \
    --image /path/to/DEH_FP_STR_189546632.png \
    --out /tmp/deh_diagnostic.json
# 출력: 각 region bbox에 대해 gap 후보별 density / sub-bbox area / decision (PASS/REJECT_BY_*)
```

### BE contract (초안)

```json
{
  "source_image": "/path/to/APT_FP_STR_007564746.PNG",
  "original_shape": [H, W, 3],
  "is_multi_unit": true,
  "split_algorithm": "anchor_living_room",
  "regions": [
    {
      "region_id": "region_0",
      "bbox": [x_min, y_min, x_max, y_max],
      "metadata": { "complex_name": "...", "unit_type": "84A", ... },
      "polygons": { "STR": [...], "SPA": [...] },
      "needs_review": false,
      "crop_path": null,
      "crop_info": null
    }
  ]
}
```

`crop_path` / `crop_info`는 후속 task에서 region 단위 재추론 시 채움.

### Evidence (4 sample 실측, 2026-04-29)

- 4 sample 모두 region count + 의미 단위 overlay 시각 검증 통과
- DEH multi-floor 케이스 (이전 anchor만으로는 2층+옥탑 묶임)는 `diagnose_preview_split`으로 reject 사유 측정 → `min_subbbox_area_ratio` 0.20 → 0.05로 데이터 기반 조정 → 4 region 분리 성공
- pytest E2E (auto-skip 패턴): `test_pipeline_sample_region_count_matches_expected`, `test_pipeline_sample_regions_no_significant_overlap` — 환경에 sample 4건 모두 있을 때 strict assert
- overlay PNG는 `temp/preview_split_refine_evidence_auto/` (gitignored) — MR body 첨부용

## 자료 출처 / 라이선스

- **모델**: AI Hub 건축 도면 데이터 (dataSetSn=71465) — 한국정보화진흥원(NIA) 약관 준수, 연구·개발 비상업 용도
- **참고 자료** (S14P31A206-231 cancelled scope archive — OCR 후보 비교 결과):
  - 원격 브랜치: `feat/ai/m4-floorplan-ocr-candidates-S14P31A206-231`
  - PaddleOCR best (avg 1초, conf 0.89) — 5-2 라벨 매칭 fallback 후보
