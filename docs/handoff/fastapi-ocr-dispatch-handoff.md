# FastAPI OCR Dispatch Handoff

Date: 2026-05-10
Worktree: `S14P31A206_fastapi_integration`

## Goal

Enable the OCR enqueue path to use FastAPI as an adapter in front of the existing MQ/GPU pipeline, while preserving the current working RabbitMQ-based flow.

Target selectable flows:

```text
MQ mode:
BE -> RabbitMQ ocr.request -> GPU worker -> RabbitMQ ocr.result -> BE

FASTAPI mode:
BE -> FastAPI -> RabbitMQ ocr.request -> GPU worker -> RabbitMQ ocr.result -> BE
```

FastAPI is not intended to run inside the GPU server and does not call GPU over HTTP. GPU continues to consume and publish through RabbitMQ/Web-STOMP.

## BE Concerns Addressed

1. Existing BE -> MQ -> GPU flow is already working.
   - Kept as `MQ` mode.
   - `MQ` remains the default dispatch mode.
   - `FASTAPI` mode is opt-in via config/env.

2. GPU server network constraints.
   - Avoided `BE -> FastAPI -> GPU HTTP`.
   - GPU still only needs RabbitMQ/Web-STOMP connectivity.
   - New network dependency is only `BE -> FastAPI`.

3. OCR result is asynchronous.
   - FastAPI response means enqueue accepted/published/routed, not OCR completion.
   - BE still owns `PROCESSING -> DONE/FAILED`.
   - GPU still publishes result to `ocr.result`.
   - BE existing `OcrResultConsumer/OcrResultService` remains the result handler.

## FastAPI Changes

Added OCR shadow/enqueue endpoints:

```text
POST /api/v1/floorplan/ocr/request
POST /api/v1/floorplan/ocr/result/validate
```

Request endpoint accepts both BE-style camelCase and AI/MQ-style snake_case:

```json
{
  "floorPlanId": 4001,
  "buildingId": 1,
  "s3ImageKey": "floor_plans/smoke/floorplan-test.png",
  "s3ImageUrl": "s3://bucket/floor_plans/smoke/floorplan-test.png",
  "requestedAt": "2026-05-10T10:00:00Z"
}
```

Response:

```json
{
  "accepted": true,
  "published": true,
  "routed": true,
  "status": "ACCEPTED",
  "publisher": "rabbitmq_management"
}
```

FastAPI RabbitMQ publish is controlled by:

```text
HEREO_OCR_MQ_SHADOW_ENABLED=true
HEREO_RABBITMQ_MANAGEMENT_URL=http://localhost:15672
HEREO_RABBITMQ_USER=hereo
HEREO_RABBITMQ_PASSWORD=hereo
HEREO_RABBITMQ_VHOST=/
```

Default is disabled, so FastAPI will not publish to MQ unless explicitly enabled.

Key files:

```text
ai/backend/api/v1/floorplan.py
ai/backend/schemas/floorplan.py
ai/backend/services/ocr_shadow_publisher.py
tests/ai/backend/test_floorplan_ocr_shadow.py
tests/ai/backend/test_ocr_shadow_publisher.py
tests/ai/backend/test_openapi_contract.py
```

## BE Changes

Added selectable OCR dispatch path:

```text
OCR_DISPATCH_MODE=MQ
OCR_DISPATCH_MODE=FASTAPI
```

New config:

```yaml
ocr:
  dispatch:
    mode: ${OCR_DISPATCH_MODE:MQ}
    fastapi-base-url: ${OCR_FASTAPI_BASE_URL:http://localhost:8010}
    fastapi-timeout-millis: ${OCR_FASTAPI_TIMEOUT_MILLIS:3000}
    fallback-to-mq: ${OCR_FASTAPI_FALLBACK_TO_MQ:true}
```

Behavior:

```text
mode=MQ:
  OcrRequestProducer.publish(message)

mode=FASTAPI:
  OcrFastApiClient.enqueue(message)
  if FastAPI call fails and fallbackToMq=true:
    OcrRequestProducer.publish(message)
  if FastAPI call fails and fallbackToMq=false:
    dispatch failure propagates
```

`FloorPlanService.commit()` still sets `ocrStatus=PROCESSING` and dispatches only after transaction commit. Only the afterCommit dispatch target changed from direct producer to dispatcher.

Key files:

```text
backend/src/main/kotlin/com/hereo/backend/config/OcrDispatchProperties.kt
backend/src/main/kotlin/com/hereo/backend/config/OcrDispatchConfiguration.kt
backend/src/main/kotlin/com/hereo/backend/floorplan/messaging/OcrFastApiClient.kt
backend/src/main/kotlin/com/hereo/backend/floorplan/messaging/OcrRequestDispatcher.kt
backend/src/main/kotlin/com/hereo/backend/floorplan/service/FloorPlanService.kt
backend/src/main/resources/application-local.yml
backend/src/test/kotlin/com/hereo/backend/floorplan/messaging/OcrRequestDispatcherTest.kt
```

## Local Docker/MQ Changes

Updated local RabbitMQ for GPU Web-STOMP testing:

```text
docker-compose.local.yml
```

Added:

```yaml
- "15674:15674"
volumes:
  - ./rabbitmq/enabled_plugins:/etc/rabbitmq/enabled_plugins:ro
```

Verified enabled plugins:

```text
rabbitmq_management
rabbitmq_stomp
rabbitmq_web_stomp
```

## GPU Dockerfile Change

Updated `ai/Dockerfile.gpu` so worker dependencies can be installed at build time.

Default:

```text
HEREO_AI_EXTRAS=floorplan-worker
```

Full OCR build option:

```text
docker build --build-arg HEREO_AI_EXTRAS=ocr,floorplan-worker -t hereo-ai:gpu -f ai/Dockerfile.gpu .
```

## End-to-End Smoke Result

Actual verified path:

```text
FastAPI local
-> RabbitMQ local ocr.request
-> GPU worker Docker with NVIDIA runtime
-> S3 image download
-> STR/SPA model inference
-> RabbitMQ local ocr.result
```

Successful result observed in `ocr.result`:

```text
floor_plan_id = 4001
status        = SUCCESS
polygon_json  = set
error_code    = null
error_message = null
```

Worker success log:

```text
ocr.result publish ok: floor_plan_id=4001 status=SUCCESS (polygon_json=set, mongo_doc_id=none)
ocr handle SUCCESS: floor_plan_id=4001 (polygon_json embedded)
```

Test image used:

```text
Source local dataset: ../239.건축 도면 데이터
Temporary local copy: .tmp/floorplan-test.png
S3 key: floor_plans/smoke/floorplan-test.png
```

Cleanup already done by user:

```text
S3 test object deleted
.tmp/floorplan-test.png deleted
```

Potential remaining local cleanup:

```powershell
docker rm -f hereo-ocr-worker-smoke
```

RabbitMQ local test messages may remain because reads used `ack_requeue_true`. If needed, purge:

```text
RabbitMQ UI -> Queues and Streams -> ocr.request -> Purge
RabbitMQ UI -> Queues and Streams -> ocr.result -> Purge
```

## Verification Commands Run

FastAPI backend tests:

```text
uv run pytest ../tests/ai/backend -q
Result: 67 passed
```

FastAPI lint:

```text
uv run ruff check backend ../tests/ai/backend
Result: All checks passed
```

BE compile/package:

```text
docker build -t hereo-backend:ocr-dispatch-smoke -f backend/Dockerfile backend
Result: BUILD SUCCESSFUL, bootJar built
```

BE dispatcher unit test:

```text
docker run --rm -v "${PWD}\backend:/app" -w /app eclipse-temurin:21-jdk-alpine ./gradlew test --tests com.hereo.backend.floorplan.messaging.OcrRequestDispatcherTest --no-daemon
Result: BUILD SUCCESSFUL
```

Note: local `gradlew test` on Windows failed because `JAVA_HOME`/`java` was not available in the shell. Docker JDK test/build was used instead.

## How To Enable FASTAPI Mode Locally

FastAPI:

```powershell
cd ai
$env:HEREO_OCR_MQ_SHADOW_ENABLED="true"
$env:HEREO_RABBITMQ_MANAGEMENT_URL="http://localhost:15672"
$env:HEREO_RABBITMQ_USER="hereo"
$env:HEREO_RABBITMQ_PASSWORD="hereo"
$env:HEREO_RABBITMQ_VHOST="/"
uv run uvicorn backend.main:app --host 127.0.0.1 --port 8010
```

BE:

```powershell
$env:OCR_DISPATCH_MODE="FASTAPI"
$env:OCR_FASTAPI_BASE_URL="http://localhost:8010"
$env:OCR_FASTAPI_FALLBACK_TO_MQ="true"
```

Strict FastAPI-only mode:

```powershell
$env:OCR_FASTAPI_FALLBACK_TO_MQ="false"
```

## Suggested Jira Summary

Title:

```text
FastAPI OCR enqueue adapter and BE MQ/FASTAPI dispatch mode
```

Description:

```text
Implemented FastAPI OCR enqueue contract compatible with current BE/GPU MQ payloads.
Added flagged RabbitMQ publish path in FastAPI and validated full local E2E path through actual GPU worker, S3, model inference, and ocr.result SUCCESS payload.
Added BE dispatch abstraction so OCR enqueue can be selected via config: MQ direct mode or FASTAPI mode, with optional MQ fallback.
```

Acceptance evidence:

```text
- FastAPI endpoint accepts BE camelCase and MQ snake_case payloads.
- FastAPI publishes to RabbitMQ ocr.request when enabled.
- GPU worker consumes ocr.request and publishes SUCCESS polygon_json to ocr.result.
- BE now supports OCR_DISPATCH_MODE=MQ|FASTAPI.
- Tests/lint/build passed as listed above.
```

Risk/Follow-up:

```text
- Run a full Spring BE local integration test with Postgres/Mongo/RabbitMQ and OCR_DISPATCH_MODE=FASTAPI.
- Decide default mode for dev environment.
- Decide whether fallback should be enabled in dev/production.
- Purge local RabbitMQ smoke messages before shared testing.
```
