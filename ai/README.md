<div align="center">

# 🧠 HERE:O — AI

**CSI 기반 재실·호흡·위치 추정 + 도면 OCR·Layout 추천**

추론 입구는 FastAPI(`backend/`), 모델·학습·서빙 로직은 `ml/`, 도면 OCR은 RabbitMQ Web-STOMP(WSS) 워커로 동작합니다.

<br/>

![Python](https://img.shields.io/badge/Python-3.11+-3776AB?style=flat-square&logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-009688?style=flat-square&logo=fastapi&logoColor=white)
![PyTorch](https://img.shields.io/badge/PyTorch-2.5~2.7-EE4C2C?style=flat-square&logo=pytorch&logoColor=white)
![scikit-learn](https://img.shields.io/badge/scikit--learn-F7931E?style=flat-square&logo=scikitlearn&logoColor=white)
![MLflow](https://img.shields.io/badge/MLflow-0194E2?style=flat-square&logo=mlflow&logoColor=white)
![uv](https://img.shields.io/badge/uv-managed-DE5FE9?style=flat-square&logo=uv&logoColor=white)

</div>

---

## 🧰 Tech Stack

| 구분 | 내용 |
|------|------|
| 언어 | Python 3.11+ |
| 패키지 관리 | **uv** (`uv.lock`, `pyproject.toml`) |
| 서빙 | FastAPI 0.115+, uvicorn 0.32+, Pydantic 2.9+ |
| 신호처리 | numpy, scipy, csiread |
| ML | scikit-learn, LightGBM, Optuna, PyTorch 2.5~2.7, segmentation-models-pytorch |
| 추적 | MLflow |
| OCR (옵션) | PaddleOCR / PaddlePaddle (`--extra ocr`) |
| 연동 | stomp.py (RabbitMQ Web-STOMP/WSS), boto3 (S3) |

> ⚠️ `torch`는 Windows shm.dll 로드 실패(WinError 127) 이슈로 2.5~2.7 채널을 강제합니다.

---

## 📂 Directory Structure

```text
ai/
├── backend/             # FastAPI 추론 서버
│   ├── main.py          # FastAPI app (entrypoint)
│   ├── api/v1/          # predict / floorplan 라우터
│   ├── schemas/         # HTTP 요청·응답 스키마
│   ├── services/        # predictor 구현 (mock / real)
│   ├── deps.py          # DI (predictor 팩토리)
│   └── errors.py        # InferenceException / 예외 핸들러
├── ml/                  # 모델·학습·서빙 (상세: ml/README.md)
│   ├── configs/         # 하이퍼파라미터 yaml
│   ├── datasets/        # 입출력 DTO, Mock 생성기, 라벨 CLI
│   ├── features/        # CSI 전처리·feature 추출
│   ├── models/          # M1·M2·M3·M4·M6 모델 (Protocol 통일)
│   ├── train/           # 학습 스크립트 (MLflow 연동)
│   ├── tune/            # Optuna 튜닝
│   ├── serve/           # Cold/Warm phase switcher, Polygon 변환
│   ├── registry/        # Model Card, manifest, load 인터페이스
│   └── tools/           # 유틸 (MATLAB 검증, 데이터 다운로드)
├── serve/               # 호흡 엔진 / M2 서빙 모듈
├── pyproject.toml
├── uv.lock
└── Dockerfile.gpu       # GPU 워커 이미지
```

> **패키징 주의** — `ai/`는 패키지가 아니라 워크스페이스 루트입니다. `backend` 코드의 ml import는 `from ml.datasets ...` 형식을 사용하고 `from ai.ml...`은 금지합니다. 실행 진입점은 `cd ai && uv run uvicorn backend.main:app`.

---

## 🚀 Getting Started

```bash
cd ai
uv sync --group dev                 # 기본 + 개발 의존성
uv sync --extra ocr                 # PaddleOCR 포함 (도면 OCR)
uv sync --extra floorplan-worker    # OCR 워커 (stomp.py, boto3)

# FastAPI 추론 서버
uv run uvicorn backend.main:app --host 127.0.0.1 --port 8000 --reload
# → http://127.0.0.1:8000/docs , GET /health
```

### Endpoints

| 메서드 | 경로 | 설명 |
|--------|------|------|
| POST | `/api/v1/predict/occupancy` | 재실 추정 |
| POST | `/api/v1/predict/breath` | 호흡 추정 |
| POST | `/api/v1/predict/location` | 위치 추정 |
| POST | `/api/v1/floorplan/process` | 도면 처리 (smoke/contract 검증용) |
| GET | `/health` | 헬스체크 |

> - AI HTTP JSON 계약은 **snake_case**입니다. BE는 AI 호출 시 SNAKE_CASE 직렬화를 적용해야 합니다.
> - 운영 도면 OCR은 이 HTTP 엔드포인트가 아니라 RabbitMQ STOMP-WSS 워커가 담당합니다.

---

## 🧪 Test & Lint

```bash
cd ai
uv run pytest ../tests/ai/backend -v          # 라우터/유닛 테스트
uv run ruff check backend ../tests/ai/backend # 린트
```

> 테스트 경로는 `pyproject.toml`의 `[tool.pytest.ini_options].testpaths` 참고.

---

## 🔗 Links

- [ml/README.md](./ml/README.md) — ML 모듈 상세
- [../docs/design/](../docs/design) — AI 추론 서버 설계 문서
- [../docs/protocols/device-server-spec.md](../docs/protocols/device-server-spec.md) — 서버 ↔ GPU(AI) 통신 계약
- [../exec/build-and-deploy.md](../exec/build-and-deploy.md) — 빌드/배포 (§1.3)
