# M4 OCR Worker (5-10 / 5-12, S14P31A206-440 / S14P31A206-445)

> BE의 RabbitMQ `ocr.request` 메시지를 GPU 서버에서 consume → S3 GET → M4 pipeline → polygon JSON 메시지로 `ocr.result` publish.
> Epic-5 1차 MVP — 사용자 도면 업로드 → polygon 표시 E2E 흐름.

## 1. 흐름 (5-12 변경 반영)

```
[BE Spring AMQP / Web-STOMP]
   ↓ JSON (snake_case)
   ↓ via Nginx 443 /rabbitmq-ws/ → rabbitmq:15674 (Web-STOMP plugin)
[OcrRequestConsumer] (consumer.py — stomp.py over WSS)
   ↓ OcrRequestMessage (5-11)
[ocr_request_to_floorplan adapter] (5-11)
   ↓ FloorplanRequest
[S3Client.download_temp] (s3_client.py)
   ↓ local PNG/JPG
[M4Pipeline.process] (pipeline.py)
   ↓ run_preview_pipeline (5-1/5-2/5-4.1/5-4.2)
   ↓ polygon dict (FloorplanPreviewResult.model_dump)
[OcrResultProducer.publish] (producer.py — stomp.py over WSS)
   ↓ OcrResultMessage(polygon_json=..., display_overlay_s3_key=..., zone_index_s3_key=..., zone_index_map_s3_key=..., zone_index_map=...)
   ↓ via Nginx 443 /rabbitmq-ws/
ocr.result destination → [BE OcrResultConsumer]
```

## 1-A. 5-10 → 5-12 변경 핵심

| 항목 | 5-10 (이전) | 5-12 (현재) |
|---|---|---|
| Library | `pika` | `stomp.py` + `websocket-client` |
| Protocol | AMQP 0-9-1 (port 5672) | STOMP over WSS (port 443) |
| Endpoint | `host:5672` 직접 | `wss://k14a206.p.ssafy.io/rabbitmq-ws/` |
| 인증 | AMQP credentials | STOMP CONNECT login/passcode |
| polygon 저장 | MongoDB INSERT (mongoDocId 회신) | RMQ 메시지에 `polygon_json` 직접 담음 |
| FE image-mode overlay | 문서 handoff만 존재 | `display_overlay` / `zone_index` / `zone_index_map.json` 메타를 `ocr.result` payload에 포함 |
| MongoWriter | 사용 | DEPRECATED (파일 유지, runner 미사용) |

근거:
- `nginx.conf` line 85: GPU outbound 80/443 제한 → AMQP 5672 직접 연결 불가 → WSS 통합
- BE 와 합의: polygon JSON RMQ 메시지 직접 담기 (Mongo 외부 노출 정책 미정 시 임시)

## 2. 설치

```bash
cd ai
uv sync --extra floorplan-worker
cp .env.example .env
# .env 의 placeholder 값 채우기 (AWS/Mongo credential, RabbitMQ host 등)
```

## 3. 실행 (local)

```bash
# Local docker-compose 인프라 띄움 (BE 모듈 옆)
docker compose up -d mongo rabbitmq

# Worker 시작
cd ai
uv run python -m ml.serve.ocr_worker.runner
```

## 4. 실행 (GPU 서버 V100 device 7, 5-3 환경)

```bash
# 5-3 Dockerfile.gpu 환경 활용 — 옵션 A: systemd
# /etc/systemd/system/hereo-ocr-worker.service
[Service]
ExecStart=/path/to/uv run python -m ml.serve.ocr_worker.runner
EnvironmentFile=/path/to/ai/.env
Restart=on-failure
RestartSec=5
WorkingDirectory=/path/to/ai

# 옵션 B: nohup
nohup uv run python -m ml.serve.ocr_worker.runner > worker.log 2>&1 &
```

## 5. 모듈 구조

| 파일 | 역할 | 의존성 |
|---|---|---|
| `config.py` | env 로드 (RabbitMQ + S3 + Mongo + Worker 옵션) | python-dotenv |
| `s3_client.py` | boto3 S3 GetObject + tempfile context | boto3 (lazy) |
| `mongo_writer.py` | pymongo INSERT + snake → camel 자동 변환 | pymongo (lazy) |
| `pipeline.py` | M4 모델 lazy load + `run_preview_pipeline` 호출 | torch / segmentation_models_pytorch (lazy) |
| `consumer.py` | RabbitMQ ocr.request listen + Pydantic 검증 + ack 정책 | pika (lazy) |
| `producer.py` | RabbitMQ ocr.result publish + helper 2개 | pika (lazy) |
| `runner.py` | 5개 모듈 facade + signal handler + entry `main()` | — |

## 6. 에러 분류 (worker → BE)

OCR 실패 시 `OcrResultMessage(status=FAILED, error_code, error_message)` publish.

| `error_code` | 발생 |
|---|---|
| `S3_DOWNLOAD_FAILED` | boto3 GetObject 실패 (key 미존재 / 권한 / network) |
| `PIPELINE_INIT_FAILED` | M4 모델 weight 로드 실패 (GPU 환경 부재 등) |
| `MODEL_INFERENCE_FAILED` | M4 inference 자체 실패 |
| `MONGO_INSERT_FAILED` | pymongo OperationFailure |
| `INTERNAL_ERROR` | 예상치 못한 예외 |

`error_message` 는 500 자 truncate (BE 로그 폭주 방지).

## 7. ack 정책

모든 메시지 (성공·실패·parse 실패) 항상 ack.
- 실패 처리는 **worker 내부 retry 후 FAILED publish** 로 BE 통보
- RabbitMQ requeue 사용 시 동일 문제로 무한 retry 위험
- DLQ (`ocr.request.dlq`, `ocr.result.dlq`) 는 `definitions.json` 정의되어 있으나
  worker 가 직접 DLQ 송신 X — handler 가 결과 publish 로 대체

## 8. 테스트

```bash
cd ai
uv run pytest ml/serve/ocr_worker/tests/ -v   # 31 unit tests (실 I/O 0)
uv run ruff check ml/serve/ocr_worker/
```

실 인프라 통합 검증 (E2E)은 별도 manual:
1. `docker compose up mongo rabbitmq`
2. BE 시작 (`./gradlew bootRun`)
3. Worker 시작 (위 §3)
4. FE 도면 업로드 또는 `curl POST /floor-plans/presigned-url ... → PUT S3 → POST /commit`
5. Mongo 에 polygon 저장됨 확인 + FE polygon 표시

## 9. BE 정합 contract

| 항목 | 값 | 출처 |
|---|---|---|
| Exchange | `hereo.direct` (Direct) | BE `RabbitMqConfiguration.kt` |
| Request queue | `ocr.request` | BE `RK_OCR_REQUEST` |
| Result queue | `ocr.result` (routing key) | BE `RK_OCR_RESULT` |
| Serialization | JSON + `Jackson2JsonMessageConverter` + SNAKE_CASE | BE `RabbitMqConfiguration.kt` |
| MongoDB collection | `floor_plans` (camelCase 키) | BE `FloorPlanMongoRepository` + `mongoObjectMapper` |
| Status enum | `SUCCESS`, `FAILED` | BE `OcrResultMessage.Status` |

## 10. 후속 (Sprint 5+ 검토)

- `definitions.json` 의 `hereo.ocr.request` (prefix 있음) vs BE 실 publish target `ocr.request` 정합 정정
- DLQ 활용 — 영구 실패 메시지 별도 저장 + 알람
- 부하 테스트 — prefetch_count 조정 + GPU 메모리 vs throughput
- ECS Fargate 컨테이너 배포 (운영 단계)
