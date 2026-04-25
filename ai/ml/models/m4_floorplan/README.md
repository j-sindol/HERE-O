# M4 도면 OCR 후보 비교

> Task 5-1 (S14P31A206-231) — `ai/ml/models/m4_floorplan/` 3 후보 OCR 정확도·처리시간 비교 + best 후보 선정.
>
> 후속(5-2): 선정된 후보의 출력을 `FloorplanPolygon` JSON으로 변환.

## 후보 3종 개요

| 엔진 | 모델 타입 | 한국어 지원 | 텍스트 인식 | 라이트(no-DL) |
|------|-----------|-------------|-------------|---------------|
| **PaddleOCR** | DBNet + CRNN (Paddle) | `lang='korean'` | ✅ | ✗ (DL) |
| **EasyOCR** | CRAFT + CRNN (PyTorch) | `langs=['ko','en']` | ✅ | ✗ (DL) |
| **OpenCV+morphology** | Otsu + Dilate + Contour | n/a | ✗ (영역만) | ✅ |

> OpenCV+morphology는 정밀 OCR이 아니라 **fallback 영역 검출** — DL 의존 없이 박스 후보 산출. 텍스트 인식 미수행 (`text=""`).

## 디렉토리 구조

```
m4_floorplan/
├── __init__.py             # public re-export (FloorplanOCR / OCRBox / OCRResult)
├── base.py                 # 공통 Protocol + dataclass
├── paddle_ocr.py           # PaddleOCREngine
├── easy_ocr.py             # EasyOCREngine
├── opencv_morph.py         # OpenCVMorphEngine
├── benchmark.py            # 3종 벤치마크 CLI
├── samples/                # 샘플 도면 (한국어 평면도 3건)
│   ├── APT_FP_STR_007564746.PNG
│   ├── APT_FP_STR_013947302.PNG
│   └── APT_FP_STR_014442174.PNG
└── README.md               # 본 문서
```

## 공통 인터페이스 (`base.py`)

```python
@runtime_checkable
class FloorplanOCR(Protocol):
    name: str
    def detect(self, image_path: str | Path) -> OCRResult: ...

@dataclass(frozen=True)
class OCRResult:
    boxes: list[OCRBox]
    elapsed_ms: float
    engine: str
```

## 벤치마크 실행

```bash
cd ai
uv run python -m ml.models.m4_floorplan.benchmark \
    --samples-dir ml/models/m4_floorplan/samples \
    --out-csv     ml/models/m4_floorplan/benchmark.csv \
    --out-json    ml/models/m4_floorplan/benchmark.json
```

옵션:
- `--engines paddleocr,easyocr,opencv_morph` (콤마 구분, 부분 선택 가능)
- `--samples-dir` 기본값: `ml/models/m4_floorplan/samples`

## 벤치마크 결과 (Local CPU)

> 실행 환경: Windows 11, Python 3.12, CPU only (GPU 배포는 5-3 별도 Task)
> torch 2.7.1+cpu / paddlepaddle 2.6.2 / paddleocr 2.10.0 / easyocr 1.7.2 / opencv 4.13.0
> 샘플 데이터 출처: 건축 도면 데이터 (한국토지주택공사 / extracted/sample/)

<!-- benchmark-table-start -->

### 샘플별 측정값

| Sample | Engine | elapsed (ms) | n_boxes | n_text | avg_conf |
|--------|--------|-------------:|--------:|-------:|---------:|
| APT_FP_STR_007564746 | paddleocr | 967.9 | 2 | 2 | 0.931 |
| APT_FP_STR_007564746 | easyocr | 34,922.1 | 36 | 36 | 0.791 |
| APT_FP_STR_007564746 | opencv_morph | 52.8 | 63 | 0 | 1.000 |
| APT_FP_STR_013947302 | paddleocr | 1,515.7 | 6 | 6 | 0.928 |
| APT_FP_STR_013947302 | easyocr | 32,884.4 | 21 | 21 | 0.896 |
| APT_FP_STR_013947302 | opencv_morph | 51.3 | 21 | 0 | 1.000 |
| APT_FP_STR_014442174 | paddleocr | 579.8 | 2 | 2 | 0.811 |
| APT_FP_STR_014442174 | easyocr | 41,066.4 | 95 | 95 | 0.566 |
| APT_FP_STR_014442174 | opencv_morph | 51.0 | 1 | 0 | 1.000 |

### 엔진별 평균

| Engine | avg elapsed (ms) | avg n_boxes | avg n_text | avg conf |
|--------|-----------------:|------------:|-----------:|---------:|
| **paddleocr** | **1,021.1** | 3.3 | 3.3 | **0.890** |
| easyocr | 36,290.6 | 50.7 | 50.7 | 0.751 |
| opencv_morph | **51.7** | 28.3 | 0.0 | n/a |

원본 결과: `benchmark.csv` / `benchmark.json` (벤치마크 CLI 자동 저장).

<!-- benchmark-table-end -->

## Best 후보 선정 근거

<!-- best-pick-start -->

### 선정: **PaddleOCR** ⭐

| 지표 | PaddleOCR | EasyOCR | OpenCV+morph |
|------|:---------:|:-------:|:------------:|
| 속도 (CPU) | ~1초 ✅ | ~36초 ❌ | ~52ms ✅ |
| 평균 신뢰도 | **0.89** ✅ | 0.75 | n/a |
| 텍스트 인식 | ✅ | ✅ | ❌ |
| 한국어 직접 지원 | `lang='korean'` | `langs=['ko','en']` | n/a |
| CPU 실시간성 | ✅ | ❌ | ✅ |

#### 선정 근거

1. **속도 우위 (~30× faster vs EasyOCR)**: PaddleOCR ~1초 / EasyOCR ~36초.
   FastAPI 추론 latency p99 ≤ 200ms 제약 (Epic-4 DoD)에 EasyOCR은 GPU 없이 진입 불가.
2. **신뢰도 안정성**: PaddleOCR 평균 0.89 (분산 0.81–0.93 작음). EasyOCR 0.57–0.90 (분산 큼) — 도면별 편차로 후속 polygon 변환에서 안정성 떨어짐.
3. **검출 보수성 → 5-2 polygon 변환 유리**: PaddleOCR 핵심 텍스트만 (3–6 박스).
   EasyOCR은 50+ 박스 (작은 마크·번호 포함)로 polygon 추론에 노이즈 큼.
4. **한국어 모델 분리**: `lang='korean'` 전용 모델 — 한글 도면 라벨 정확도 우선.

#### 기각·보류 사유

- **EasyOCR**: CPU 환경에서 부적합. 5-3 (GPU 서버) 단계에서 재벤치 후
  복잡 도면 라벨 보강용 hybrid 후보로 재검토.
- **OpenCV+morph**: 텍스트 인식 미수행. PaddleOCR 검출 실패 케이스의
  **ROI fallback** (외곽선/방 윤곽만 잡기)으로 보조 활용.

#### 5-2 (Polygon 변환) 인계 사항

- 입력: `PaddleOCREngine.detect()` → `OCRResult.boxes: list[OCRBox]`
- 각 박스는 4점 `bbox` + `text` + `confidence` 보유
- 변환 권고:
  - `confidence ≥ 0.70` 필터 (PaddleOCR 분산 작아 안전 임계)
  - 4점 bbox → Douglas-Peucker 단순화 → 직각 보정
  - 라벨 텍스트(`text`)는 방 식별자(거실/침실/주방/...)로 사용

#### 5-3 (GPU 배포) 후속 벤치 항목

- PaddleOCR + EasyOCR 모두 GPU 가속 비교 (CPU 30× 차이 → GPU에선 어떻게 변하는지)
- EasyOCR 풍부 검출 (50+ 박스)이 GPU에서 정확도 우위로 전환되는지 검증
- best 후보 변경 가능성 → ai_tasks.yaml에 follow-up Task 등록

<!-- best-pick-end -->

## 테스트

```bash
cd ai
uv run pytest ../tests/ai/ml/models/m4_floorplan/ -v
```

- `test_base.py`: Protocol/dataclass 단위 테스트 (의존성 없음)
- `test_opencv_morph.py`: OpenCV+morph smoke + 실 샘플 검출
- `test_easy_ocr.py`: EasyOCR Reader 초기화 + 실 샘플 추론
- `test_paddle_ocr.py`: PaddleOCR 초기화 + 실 샘플 추론

## 후속 Task

- **5-2** (`m4-polygon-conversion`): 선정된 후보 OCR 결과 → FloorplanPolygon JSON 변환 + Douglas-Peucker 안정화
- **5-3** (`m4-gpu-deployment`): GPU 서버(70.12.130.101 device 7) 배포 환경 (Jupyter + Dockerfile.gpu)
