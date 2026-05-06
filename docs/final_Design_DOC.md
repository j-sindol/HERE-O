# final_Design_DOC.md - Epic 4 / FastAPI inference server

> Worktree: `S14P31A206_epic4`  
> Epic: AI-4 - `[AI 모델 서빙] FastAPI 추론 API 및 Cold/Warm 시나리오 전환`  
> Scope: 4-1 first, then 4-2 ~ 4-5 in the same worktree  
> Last updated: 2026-05-06  
> Status: final implementation design for 4-1, with follow-up constraints for 4-2 ~ 4-5  
> Basis: `Design_DOC.md` rev2 + `examine_Design_DOC.md` + `need_add_Design_DOC.md` + current code

---

## 0. Summary

HERE:O AI 모듈의 HTTP 추론 입구를 만든다. 4-1에서는 학습 weight와 Model Registry가 아직 완전히 준비되지 않은 상태를 전제로, FastAPI 라우터와 predictor interface를 mock predictor로 먼저 고정한다. 후속 4-2에서 real weight와 Cold/Warm phase switcher로 교체하되, route contract와 dependency signature는 유지한다.

핵심 결정:
- 4-1 endpoint는 `/api/v1/predict/{occupancy,breath,location}` + `/api/v1/floorplan/process`.
- `/api/v1/floorplan/process`는 운영 OCR endpoint가 아니라 smoke/contract validation endpoint다. 실제 OCR은 기존 RabbitMQ STOMP-WSS worker가 담당한다.
- AI HTTP JSON 계약은 snake_case다. BE Spring Boot client는 AI 호출 시 SNAKE_CASE 직렬화를 적용해야 한다.
- `InferenceError`는 Pydantic DTO이며 직접 raise하지 않는다. 실제 예외는 `InferenceException(Exception)`으로 감싼다.
- 4-1 latency 측정은 개별 endpoint smoke일 뿐, p99 <= 200ms hard constraint 검증은 4-5에서 BE 실제 호출 패턴 기준으로 수행한다.

---

## 1. Current State

### 1.1 FastAPI backend

현재 `ai/backend/main.py`는 health check만 제공한다.

```python
from fastapi import FastAPI

app = FastAPI(title="HERE:O AI Module", version="0.1.0")


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}
```

라우터, predictor service, DI, domain exception handler가 없다. BE(Spring Boot)가 AI 모듈을 호출할 HTTP contract가 아직 없다.

### 1.2 Existing assets

| Area | Status | Location |
|---|---|---|
| Request DTO | ready | `ai/ml/datasets/schema_input.py` |
| Response DTO | ready | `ai/ml/datasets/schema_output.py` |
| M1 weight | in progress | `_epic3_train_m1` |
| M2 weight | reported partial ready | Team-M2, reported F1=0.974. 4-2 전 artifact/eval evidence 확인 필요 |
| M3 weight | in progress | `_epic3_train_m3` |
| M4 OCR worker | operational | `ai/ml/serve/ocr_worker/{consumer,producer}.py` |
| Model Registry, 3-12 | not ready | weight availability 이후 진행 |

M2 성능 수치는 현재 final design에서 공식 KPI claim이 아니다. MLflow run id, evaluation report, model card 또는 artifact signature 확인 전까지 MR 성과로 쓰지 않는다.

### 1.3 Hard constraint

- Integrated inference latency p99 <= 200ms.
- 4-1에서는 개별 mock endpoint smoke latency만 확인한다.
- 4-5에서 BE 실제 호출 패턴을 기준으로 p99를 검증한다.
- BE가 세 endpoint를 순차 호출할지, 병렬 fan-out할지, AI가 `/api/v1/predict/bundle`을 제공할지 4-5 진입 전 합의해야 한다.

### 1.4 Packaging fact

`ai/pyproject.toml`:

```toml
[tool.hatch.build.targets.wheel]
packages = ["backend", "ml"]
```

결정:
- `ai/`는 Python package가 아니라 workspace root다.
- `ai/__init__.py`를 추가하지 않는다.
- backend code import는 `from ml.datasets ...` 형식을 사용한다.
- `from ai.ml...`는 금지한다.
- 실행 진입점은 `cd ai && uv run uvicorn backend.main:app ...`다.

---

## 2. Scope

### 2.1 4-1 In Scope

1. FastAPI route 4종:
   - `POST /api/v1/predict/occupancy`
   - `POST /api/v1/predict/breath`
   - `POST /api/v1/predict/location`
   - `POST /api/v1/floorplan/process`
2. Predictor Protocol 3종과 mock predictor 3종.
3. Deterministic mock output.
4. Backend-only schema for floorplan smoke ack.
5. `InferenceException` wrapper and `InferenceError` JSON serialization.
6. Route-level wrapping of unexpected predictor exceptions.
7. `/health` 유지.
8. `tests/ai/backend/**` unit and route tests.
9. `ai/pyproject.toml` testpaths update.
10. Local verification with `uv run`.

### 2.2 Follow-up Tasks

| Task | Scope | Trigger |
|---|---|---|
| 4-2 | Cold/Warm phase switcher + real weight swap | 4-1 done + weight/model artifact available |
| 4-3 | FastAPI lifespan warm-up | 4-1 done |
| 4-4 | Mock/real integrated inference E2E | 4-2 + 4-3 done |
| 4-5 | p99 latency benchmark | 4-1 done + BE actual call pattern agreed |

### 2.3 Out of Scope

- `ai/ml/datasets/schema_input.py` and `schema_output.py` DTO definition changes.
- `ai/ml/**` model, training, registry implementation except future 4-2 integration touchpoints.
- BE Spring Boot client implementation.
- MLflow operation automation.
- AGENTS, `.gitlab/**`, shared planning files, unless Origin/Planner handles them.

---

## 3. System Context

```text
ESP32 node
  -> Spring Boot BE
  -> REST snake_case JSON
  -> FastAPI ai/backend
       - POST /api/v1/predict/occupancy
       - POST /api/v1/predict/breath
       - POST /api/v1/predict/location
       - POST /api/v1/floorplan/process
       - GET  /health

Production OCR path, unchanged:
BE -> RabbitMQ hereo.ocr.request -> GPU OCR worker -> hereo.ocr.result -> BE
```

### 3.1 DTO Contract

Request DTO import source:
- `InferenceRequest`
- `OcrRequestMessage`
- `ocr_request_to_floorplan`

Response DTO import source:
- `OccupancyResult`
- `BreathingResult`
- `LocationResult`
- `InferenceError`
- `InferenceBundle` for follow-up bundle path, not mandatory in 4-1

Important DTO facts:
- All top-level existing DTOs include `schema_version` default `"1.0.0"`.
- Most existing DTOs use `extra="forbid"`.
- `InferenceRequest.frames` requires at least 1 frame.
- `InferenceError` requires `request_id`, `timestamp_ms`, `error_code`, `error_message`.
- `LocationResult` has no `evidence` field.
- `LocationResult.room_probabilities` validates value range and predicted key membership, not sum equals 1.0.

### 3.2 JSON Naming

AI HTTP contract is snake_case.

| Side | Rule |
|---|---|
| FastAPI | Keep native Pydantic snake_case. No alias generator in 4-1. |
| Spring Boot AI client | Must serialize AI requests with Jackson SNAKE_CASE. |
| If BE sends camelCase | 422 is expected for predict endpoints. |
| Exception | `/floorplan/process` accepts extra fields and ignores `s3_image_url`/`s3ImageUrl` for smoke compatibility. |

BE-facing note:
- FE <-> BE public API can remain camelCase.
- BE <-> AI internal HTTP must be snake_case.
- This must be communicated before 4-1 MR merge.

---

## 4. Endpoint Specification

### 4.1 `POST /api/v1/predict/occupancy`

| Item | Value |
|---|---|
| Request | `InferenceRequest` |
| Response 200 | `OccupancyResult` |
| Error | 422 FastAPI default, 500 `InferenceError` |
| Predictor | `OccupancyPredictor` |
| Mock | deterministic based on `sha256(request_id)` |

Mock output:
- `request_id = req.request_id`
- `building_id = req.building_id`
- `household_id = req.household_id`
- `timestamp_ms = req.window_end_ms`
- `verdict` in `present`, `absent`, `unknown`
- `confidence` in `[0.5, 0.95]`
- `motion_state = "still"`
- `motion_confidence` valid if set
- `estimated_count_bucket` default allowed
- `model_version = "mock-0.1.0"`
- `inference_latency_ms` measured by `time.perf_counter()`
- `evidence = {"source": "mock", "deterministic_seed_int": ...}`

### 4.2 `POST /api/v1/predict/breath`

| Item | Value |
|---|---|
| Request | `InferenceRequest` |
| Response 200 | `BreathingResult` |
| Error | 422 FastAPI default, 500 `InferenceError` |
| Predictor | `BreathPredictor` |

Mock output:
- Common metadata copied from request.
- `breathing_detected = True`
- `estimated_bpm = 15.0`
- `spectral_peak_hz = 0.25`
- `confidence = 0.85`
- `model_version = "mock-0.1.0"`
- `inference_latency_ms` measured by `time.perf_counter()`
- `evidence = {"source": "mock", "deterministic_seed_int": ...}`

### 4.3 `POST /api/v1/predict/location`

| Item | Value |
|---|---|
| Request | `InferenceRequest` |
| Response 200 | `LocationResult` |
| Error | 422 FastAPI default, 500 `InferenceError` |
| Predictor | `LocationPredictor` |

Mock output:
- Common metadata copied from request.
- `predicted_room_id = "room_1"`
- `room_probabilities = {"room_1": 0.6, "room_2": 0.3, "room_3": 0.1}`
- `granularity_level = "room"`
- `confidence = 0.6`
- `model_version = "mock-0.1.0"`
- `inference_latency_ms` measured by `time.perf_counter()`
- Do not add `evidence`. `LocationResult` forbids extra fields.

### 4.4 `POST /api/v1/floorplan/process`

This is a smoke/contract validation endpoint, not a production OCR endpoint.

| Item | Value |
|---|---|
| Request | `FloorplanProcessRequest` |
| Response | 202 `FloorplanAcceptedResponse` |
| Production OCR | Existing RabbitMQ STOMP-WSS worker |
| RMQ publish in 4-1 | No |

Request fields:
- `floor_plan_id: int >= 1`
- `building_id: int >= 1`
- `s3_image_key: str`
- `requested_at: datetime`
- `extra="ignore"` to accept and ignore `s3_image_url` / `s3ImageUrl`

Response fields:
- `accepted = True`
- `floor_plan_id = req.floor_plan_id`
- `request_id = str(req.floor_plan_id)`
- `note = "smoke endpoint - no real OCR enqueue. Production OCR uses STOMP-WSS worker."`

Forbidden wording in MR and docs:
- Do not say "OCR queued" for this endpoint.
- Do not imply real enqueue or GPU processing.

### 4.5 `GET /health`

Keep current response:

```json
{"status": "ok"}
```

Readiness/model-loaded status is 4-3 scope.

---

## 5. Architecture

### 5.1 Directory Layout

```text
ai/backend/
├── __init__.py
├── main.py
├── api/
│   ├── __init__.py
│   └── v1/
│       ├── __init__.py
│       ├── predict.py
│       └── floorplan.py
├── schemas/
│   ├── __init__.py
│   └── floorplan.py
├── services/
│   ├── __init__.py
│   └── predictors/
│       ├── __init__.py
│       ├── base.py
│       ├── _seed.py
│       ├── mock_occupancy.py
│       ├── mock_breath.py
│       └── mock_location.py
├── deps.py
└── errors.py

tests/ai/backend/
├── __init__.py
├── conftest.py
├── fixtures/
│   ├── inference_request_sample.json
│   └── floorplan_process_sample.json
├── test_predict_occupancy.py
├── test_predict_breath.py
├── test_predict_location.py
├── test_floorplan_process.py
├── test_errors.py
├── test_health.py
├── test_openapi_contract.py
└── test_seed.py
```

### 5.2 Predictor Protocol

Use `@runtime_checkable` only if runtime `isinstance` tests are kept.

```python
from typing import Protocol, runtime_checkable

from ml.datasets.schema_input import InferenceRequest
from ml.datasets.schema_output import BreathingResult, LocationResult, OccupancyResult


@runtime_checkable
class OccupancyPredictor(Protocol):
    async def predict(self, req: InferenceRequest) -> OccupancyResult: ...


@runtime_checkable
class BreathPredictor(Protocol):
    async def predict(self, req: InferenceRequest) -> BreathingResult: ...


@runtime_checkable
class LocationPredictor(Protocol):
    async def predict(self, req: InferenceRequest) -> LocationResult: ...
```

If `@runtime_checkable` is removed, do not use `isinstance(obj, ProtocolClass)` in tests.

### 5.3 Deterministic Seed

```python
import hashlib
import random


def deterministic_int(request_id: str) -> int:
    digest = hashlib.sha256(request_id.encode("utf-8")).digest()
    return int.from_bytes(digest[:4], "big", signed=False)


def seeded_rng(request_id: str) -> random.Random:
    return random.Random(deterministic_int(request_id))
```

Rules:
- Never use Python built-in `hash()` for deterministic mock output.
- Deterministic tests must exclude `inference_latency_ms`.

### 5.4 Dependency Injection

```python
from functools import lru_cache

from backend.services.predictors.base import BreathPredictor, LocationPredictor, OccupancyPredictor
from backend.services.predictors.mock_breath import MockBreathPredictor
from backend.services.predictors.mock_location import MockLocationPredictor
from backend.services.predictors.mock_occupancy import MockOccupancyPredictor


@lru_cache(maxsize=1)
def get_occupancy_predictor() -> OccupancyPredictor:
    return MockOccupancyPredictor()


@lru_cache(maxsize=1)
def get_breath_predictor() -> BreathPredictor:
    return MockBreathPredictor()


@lru_cache(maxsize=1)
def get_location_predictor() -> LocationPredictor:
    return MockLocationPredictor()
```

Testing rule:
- Clear all `get_*_predictor.cache_clear()` between tests.
- Clear `app.dependency_overrides` before and after tests.

### 5.5 Mock Predictor Rules

Common response metadata:
- `request_id = req.request_id`
- `building_id = req.building_id`
- `household_id = req.household_id`
- `timestamp_ms = req.window_end_ms`
- `model_version = "mock-0.1.0"`
- `inference_latency_ms = perf_counter elapsed milliseconds`

Allowed evidence:
- `OccupancyResult`: allowed.
- `BreathingResult`: allowed.
- `LocationResult`: forbidden. The DTO has no `evidence` field.

Return rule:
- Construct Pydantic DTO objects directly, not raw dicts.
- This forces schema validation in service code before FastAPI serializes response.

Latency simulation:
- `await asyncio.sleep(rng.uniform(0.005, 0.030))`
- The sleep duration may be deterministic.
- Measured latency is not deterministic and must not be snapshot-compared.

### 5.6 Error Handling

`InferenceError` is a DTO. Do not raise it directly.

```python
from fastapi import FastAPI
from fastapi.responses import JSONResponse
from ml.datasets.schema_output import InferenceError


class InferenceException(Exception):
    def __init__(self, error: InferenceError):
        self.error = error
        super().__init__(error.error_message)


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(InferenceException)
    async def _inference_exception_handler(_request, exc: InferenceException):
        return JSONResponse(
            status_code=500,
            content=exc.error.model_dump(mode="json"),
        )
```

Route-level wrapping is required because generic exception handlers cannot reliably reconstruct `request_id` and `timestamp_ms` after body validation.

```python
async def predict_occupancy(req: InferenceRequest, predictor: OccupancyPredictor):
    try:
        return await predictor.predict(req)
    except InferenceException:
        raise
    except Exception as exc:
        raise InferenceException(
            InferenceError(
                request_id=req.request_id,
                timestamp_ms=req.window_end_ms,
                error_code="MODEL_INFERENCE_FAILED",
                error_message=str(exc),
            )
        ) from exc
```

Error policy:

| Situation | HTTP | Body |
|---|---|---|
| Request validation failure | 422 | FastAPI default `detail` |
| Domain failure | 500 | `InferenceError.model_dump(mode="json")` |
| Unexpected predictor exception | 500 | route-wrapped `InferenceError` |

### 5.7 Backend-only Floorplan Schemas

```python
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class FloorplanProcessRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")

    floor_plan_id: int = Field(ge=1)
    building_id: int = Field(ge=1)
    s3_image_key: str = Field(min_length=1)
    requested_at: datetime


class FloorplanAcceptedResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    accepted: bool = True
    floor_plan_id: int
    request_id: str
    note: str = (
        "smoke endpoint - no real OCR enqueue. "
        "Production OCR uses STOMP-WSS worker."
    )
```

Route rule:

```python
return FloorplanAcceptedResponse(
    accepted=True,
    floor_plan_id=req.floor_plan_id,
    request_id=str(req.floor_plan_id),
)
```

### 5.8 FastAPI App

```python
from contextlib import asynccontextmanager

from fastapi import FastAPI

from backend.api.v1 import floorplan, predict
from backend.errors import register_exception_handlers


@asynccontextmanager
async def lifespan(app: FastAPI):
    # 4-3 will add registry load and dummy forward warm-up.
    yield


app = FastAPI(title="HERE:O AI Module", version="0.2.0", lifespan=lifespan)
register_exception_handlers(app)
app.include_router(predict.router)
app.include_router(floorplan.router)


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}
```

Router prefixes:
- `predict.py`: `APIRouter(prefix="/api/v1/predict", tags=["predict"])`
- `floorplan.py`: `APIRouter(prefix="/api/v1/floorplan", tags=["floorplan"])`
- Do not add another `/api/v1` prefix in `main.py`.

---

## 6. Test Strategy

### 6.1 `pyproject.toml`

```toml
[tool.pytest.ini_options]
testpaths = [
    "ml",
    "../tests/ai/ml/serve",
    "../tests/ai/backend",
]
```

### 6.2 Unit Tests

Required:
- `deterministic_int()` returns same value for same request id.
- Two new predictor instances produce same deterministic fields for same request id.
- `inference_latency_ms` is excluded from equality comparison.
- Common metadata is copied from request.
- `timestamp_ms == req.window_end_ms`.
- `LocationResult` has no `evidence` field.
- Protocol runtime check passes if `@runtime_checkable` is used.

### 6.3 Route Tests

Required:
- `/api/v1/predict/occupancy` returns 200 and valid `OccupancyResult`.
- `/api/v1/predict/breath` returns 200 and valid `BreathingResult`.
- `/api/v1/predict/location` returns 200 and valid `LocationResult`.
- `/api/v1/floorplan/process` returns 202 and valid `FloorplanAcceptedResponse`.
- `/health` returns 200.
- `frames=[]` returns 422.
- invalid `mode` returns 422.
- missing floorplan required field returns 422.
- `s3_image_url` and `s3ImageUrl` extra fields in floorplan request are ignored and still return 202.
- `request_id == str(floor_plan_id)` for floorplan response.
- Stub predictor raising `InferenceException` returns 500 `InferenceError`.
- Stub predictor raising `RuntimeError` is route-wrapped into 500 `InferenceError`.

### 6.4 Test Isolation

`tests/ai/backend/conftest.py` should include cleanup similar to:

```python
import pytest

from backend.deps import get_breath_predictor, get_location_predictor, get_occupancy_predictor
from backend.main import app


@pytest.fixture(autouse=True)
def clear_fastapi_state():
    get_occupancy_predictor.cache_clear()
    get_breath_predictor.cache_clear()
    get_location_predictor.cache_clear()
    app.dependency_overrides.clear()
    yield
    app.dependency_overrides.clear()
    get_occupancy_predictor.cache_clear()
    get_breath_predictor.cache_clear()
    get_location_predictor.cache_clear()
```

### 6.5 OpenAPI Contract Test

Required:
- OpenAPI paths include all 4 new endpoints and `/health`.
- Predict request schema exposes snake_case properties such as `request_id`, `building_id`, `window_start_ms`.
- `/api/v1/floorplan/process` includes `202` response.

### 6.6 Manual Verification

Use `uv run` to avoid accidentally using global Python tools.

```bash
cd ai
uv sync --group dev
uv run pytest ../tests/ai/backend -v
uv run ruff check backend ../tests/ai/backend
uv run uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

In another shell:

```bash
curl -X POST http://127.0.0.1:8000/api/v1/predict/occupancy \
  -H "Content-Type: application/json" \
  -d @../tests/ai/backend/fixtures/inference_request_sample.json

curl -X POST http://127.0.0.1:8000/api/v1/predict/breath \
  -H "Content-Type: application/json" \
  -d @../tests/ai/backend/fixtures/inference_request_sample.json

curl -X POST http://127.0.0.1:8000/api/v1/predict/location \
  -H "Content-Type: application/json" \
  -d @../tests/ai/backend/fixtures/inference_request_sample.json

curl -X POST http://127.0.0.1:8000/api/v1/floorplan/process \
  -H "Content-Type: application/json" \
  -d @../tests/ai/backend/fixtures/floorplan_process_sample.json

curl http://127.0.0.1:8000/health
curl http://127.0.0.1:8000/docs
```

### 6.7 Optional 4-1 Latency Smoke

`ab` is optional because it may not exist on Windows. Do not make it a blocking DoD.

If available:

```bash
ab -n 100 -c 4 -p ../tests/ai/backend/fixtures/inference_request_sample.json \
  -T application/json \
  http://127.0.0.1:8000/api/v1/predict/occupancy
```

Alternative:
- Add a small pytest/httpx latency smoke with a loose threshold.
- Do not call this p99 hard constraint validation.

---

## 7. 4-2 Integration Direction

4-2 should preserve route and dependency signatures.

```python
class PhaseSwitcher:
    def __init__(self, cold, warm):
        self.cold = cold
        self.warm = warm

    async def predict(self, req):
        phase = self._decide_phase(req.gas_readings, req.window_start_ms, req.window_end_ms)
        predictor = self.cold if phase == "cold" else self.warm
        return await predictor.predict(req)
```

`deps.py` is the primary swap point:

```python
@lru_cache(maxsize=1)
def get_occupancy_predictor() -> OccupancyPredictor:
    cold = RealColdOccupancyPredictor.from_registry()
    warm = RealWarmOccupancyPredictor.from_registry()
    return PhaseSwitcher(cold=cold, warm=warm)
```

4-2 prerequisites:
- M1/M2/M3 artifact paths known.
- Model input signatures verified against `InferenceRequest`.
- M2 reported F1 has evidence or is not claimed.
- Model Registry 3-12 status checked.

---

## 8. 4-5 Latency Benchmark Requirements

Before implementing 4-5, decide the actual integrated path:
- BE sequential calls to 3 endpoints.
- BE parallel fan-out to 3 endpoints.
- AI `/api/v1/predict/bundle`.

Benchmark must record:
- p50, p95, p99, max latency.
- error rate.
- concurrency.
- payload byte size.
- payload shape: R14 8 ESP32-S3 node sub-mesh, 28 undirected links, effective 52 subcarriers, agreed window size.
- cold start included/excluded split.
- warm-up count.
- uvicorn worker count and server options.
- CPU/GPU, OS, Python version.

Judgement:
- 4-1 mock smoke can be cited only as smoke evidence.
- p99 <= 200ms PASS can be claimed only after 4-5 benchmark on agreed integrated path.

---

## 9. Decision Log

| ID | Decision | Rationale |
|---|---|---|
| D-4-1-01 | Use `/api/v1/predict/{occupancy,breath,location}` instead of YAML `/predict/baseline /breathing /location /bundle` for 4-1 | Matches DTO names and handoff. Bundle is deferred. |
| D-4-1-02 | `/floorplan/process` is smoke only | Production OCR already uses RabbitMQ STOMP-WSS. Avoid duplicate enqueue and GPU/latency risk. |
| D-4-1-03 | 4-1 proceeds with mock despite YAML `depends_on: ["3-12"]` | Route contract can be implemented before weights. 4-2 needs artifacts/registry. |
| D-4-1-04 | Predictor is `typing.Protocol` | Keeps mock/real swap simple. |
| D-4-1-05 | Use `@lru_cache(maxsize=1)` dependencies | Singleton predictor factory and simple future swap point. |
| D-4-1-06 | Router owns prefix | Avoid double prefix in `main.py`. |
| D-4-1-07 | `InferenceError` DTO, `InferenceException` exception | Pydantic DTO cannot be raised. |
| D-4-1-08 | 422 stays FastAPI default | Avoid scope creep and OpenAPI tool surprises. |
| D-4-1-09 | AI HTTP JSON is snake_case | Matches AI DTO and device-server internal spec. |
| D-4-1-10 | Backend imports use `from ml...` | Matches packaging. |
| D-4-1-11 | Backend-only ack schemas allowed | Existing DTOs cannot represent HTTP 202 smoke ack. |
| D-4-1-12 | Floorplan HTTP request uses `extra="ignore"` | Compatible with possible BE `s3ImageUrl` extra field. |
| D-4-1-13 | Mock seed uses `hashlib.sha256` | Python `hash()` is process-salted. |
| D-4-1-14 | Mock timestamp is `req.window_end_ms` | Stable tests. |
| D-4-1-15 | Deterministic tests exclude measured latency | `perf_counter()` is intentionally variable. |
| D-4-1-16 | Generic predictor exceptions are route-wrapped | Preserves `InferenceError` response contract with request context. |
| D-4-1-17 | Floorplan ack `request_id = str(floor_plan_id)` | Stable correlation without adding request field. |
| D-4-1-18 | Use `uv run` for local verification | Avoids global Python/tool mismatch. |

---

## 10. Risks and Mitigations

| Risk | Mitigation |
|---|---|
| BE sends camelCase to AI and receives 422 | Notify BE before merge; BE AI client must use SNAKE_CASE. |
| `/floorplan/process` is mistaken for production OCR | Response note and MR wording must say no real OCR enqueue. |
| `LocationResult` fails because mock adds `evidence` | Explicitly forbid evidence for location and test it. |
| Deterministic tests are flaky due to latency | Exclude `inference_latency_ms` from equality/snapshot. |
| Generic model exceptions bypass `InferenceError` | Route-level exception wrapping. |
| Protocol runtime test raises TypeError | Add `@runtime_checkable` or remove runtime `isinstance` tests. |
| LRU cached predictors leak across tests | Autouse cache clear fixture. |
| `tests/ai/backend` not run in CI | Update `ai/pyproject.toml`; request separate `test-ai` CI job if CI enforcement is required. |
| Jira task YAML conflicts with final design | Ask Origin/Planner to align YAML before Jira/MR creation. |
| M2 F1 number becomes unsupported KPI claim | Treat as reported until artifact/evaluation evidence is linked. |

---

## 11. Implementation DoD for 4-1

```text
[A] Package structure
    [ ] Create ai/backend/api/v1
    [ ] Create ai/backend/schemas
    [ ] Create ai/backend/services/predictors
    [ ] Add __init__.py files

[B] Protocol and seed
    [ ] base.py has 3 Protocols
    [ ] Protocols use @runtime_checkable or runtime isinstance tests are removed
    [ ] _seed.py has deterministic_int and seeded_rng based on hashlib.sha256

[C] Backend-only floorplan schemas
    [ ] FloorplanProcessRequest with extra="ignore"
    [ ] FloorplanAcceptedResponse with extra="forbid"
    [ ] request_id response rule is str(floor_plan_id)

[D] Mock predictors
    [ ] mock_occupancy.py
    [ ] mock_breath.py
    [ ] mock_location.py
    [ ] Common metadata copied from request
    [ ] timestamp_ms = req.window_end_ms
    [ ] model_version = "mock-0.1.0"
    [ ] inference_latency_ms measured and excluded from deterministic comparison
    [ ] LocationResult has no evidence field

[E] Routes
    [ ] predict.py with prefix /api/v1/predict
    [ ] floorplan.py with prefix /api/v1/floorplan
    [ ] route-level wrapping for generic predictor exceptions
    [ ] InferenceException re-raised without double wrapping

[F] DI and errors
    [ ] deps.py with 3 @lru_cache factories
    [ ] errors.py with InferenceException and handler

[G] App
    [ ] main.py includes routers
    [ ] main.py registers exception handlers
    [ ] lifespan placeholder added
    [ ] /health preserved

[H] Tests
    [ ] tests/ai/backend fixtures added
    [ ] route success tests for all 4 endpoints
    [ ] 422 tests
    [ ] 500 InferenceException test
    [ ] 500 generic RuntimeError wrapping test
    [ ] deterministic tests excluding inference_latency_ms
    [ ] cache/dependency override cleanup fixture
    [ ] OpenAPI contract smoke test
    [ ] health test

[I] Project config
    [ ] ai/pyproject.toml testpaths includes ../tests/ai/backend

[J] Local verification
    [ ] cd ai && uv sync --group dev
    [ ] cd ai && uv run pytest ../tests/ai/backend -v
    [ ] cd ai && uv run ruff check backend ../tests/ai/backend
    [ ] cd ai && uv run uvicorn backend.main:app --host 127.0.0.1 --port 8000
    [ ] curl 4 endpoints + /health + /docs checked manually

[K] Communication
    [ ] Notify BE: AI HTTP JSON is snake_case
    [ ] Notify BE: /floorplan/process is smoke only, production OCR remains RMQ
    [ ] Ask Origin/Planner to align .claude/skills/jira/ai_tasks.yaml if Jira task creation is used
```

---

## 12. Jira YAML Alignment Required

Current `.claude/skills/jira/ai_tasks.yaml` still describes 4-1 as:
- `depends_on: ["3-12"]`
- `/predict/baseline /breathing /location /bundle`
- `InferenceBundle` response

This conflicts with the final 4-1 design. Code implementation can proceed using this document as the local final design, but Jira/MR creation should not use the stale YAML text without correction.

Origin/Planner request:

```yaml
"4-1":
  depends_on: []
  description: |
    FastAPI 추론 라우터 4종.
    /api/v1/predict/occupancy, /api/v1/predict/breath,
    /api/v1/predict/location, /api/v1/floorplan/process.
    학습 weight 부재 상태에서는 mock predictor로 DTO/route contract를 먼저 검증.
  dod:
    - "ai/backend/api/v1/predict.py - 3 predict endpoints"
    - "ai/backend/api/v1/floorplan.py - smoke endpoint 202"
    - "ai/backend/services/predictors/* mock predictor"
    - "tests/ai/backend/* route/unit tests"
```

---

## 13. BE Agreement Items

| Item | Owner | Blocking |
|---|---|---|
| AI HTTP JSON is snake_case | BE AI client | Non-blocking for 4-1 code, blocking for integration |
| `/api/v1/floorplan/process` is smoke only | BE + AI | Non-blocking |
| Production OCR remains RabbitMQ STOMP-WSS | BE + AI | Non-blocking |
| 422 keeps FastAPI default shape | BE error handling | Non-blocking |
| p99 benchmark path must be selected before 4-5 | BE + AI | Blocking for 4-5 |

---

## 14. References

- `docs/handoff/epic4.md`
- `docs/parallel-work-plan.md`
- `docs/plan.md`
- `.claude/skills/jira/ai_tasks.yaml`
- `ai/pyproject.toml`
- `ai/backend/main.py`
- `ai/ml/datasets/schema_input.py`
- `ai/ml/datasets/schema_output.py`
- `ai/ml/serve/ocr_worker/consumer.py`
- `ai/ml/serve/ocr_worker/producer.py`
- `docs/api-spec.md`
- `docs/device-server-spec.md`

---

## 15. Change History

| Date | Rev | Change |
|---|---|---|
| 2026-05-06 | final | Consolidated rev2 design, mandatory review fixes, and additional implementation-risk fixes into a single final implementation document. |

