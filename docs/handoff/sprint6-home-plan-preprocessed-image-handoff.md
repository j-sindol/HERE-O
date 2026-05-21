# Sprint 6 — HOME 도면 전처리 이미지 산출 (AI 팀 핸드오프)

> **목표**: HOME 카테고리 도면을 polygon JSON 대신 **전처리된 도면 이미지(PNG/JPG)** 로 산출하여 FE가 직접 렌더링한다.
>
> 본 문서는 AI 팀이 OCR 워커 출력을 변경할 때 참고할 인터페이스 명세이다. BE/FE 변경 사항은 별도 진행 ([Sprint 6 계획](../front/sprint6-plan.md) 참조).

- 작성일: 2026-05-13
- 작성자: fnfnfn258 (FE 주도, BE 협업)
- 관련 티켓: [S14P31A206-590 (BE)](https://ssafy.atlassian.net/browse/S14P31A206-590), [S14P31A206-591/592 (FE)](https://ssafy.atlassian.net/browse/S14P31A206-591)
- 관련 문서: [fastapi-ocr-dispatch-handoff.md](./fastapi-ocr-dispatch-handoff.md), [device-server-spec.md §3.3](./device-server-spec.md)

---

## 1. 변경 배경

| 항목 | 현재 (Sprint 5까지) | 변경 후 (Sprint 6+) |
|---|---|---|
| HOME 도면 OCR 결과 | polygon JSON (zone 좌표) | **전처리된 도면 이미지 (PNG/JPG)** |
| FE 렌더링 | SVG path 합성 | `<img>` 태그로 표시 |
| FLOOR 도면 OCR | polygon JSON (zone 클릭 매핑 필요) | **변경 없음** (이번 sprint에서 보류) |

### 변경 이유

- polygon 결과의 정확도/유지보수 부담이 높음
- FE 측 zone 클릭 매핑은 운영팀이 직접 좌표를 수정하기 어려움
- 전처리 이미지를 그대로 보여주면 UI/UX 모두 단순화

---

## 2. 현재 OCR 흐름 (참고)

```
BE ──OcrRequestMessage──▶ RabbitMQ (queue: hereo.ocr.request)
                               │
                               ▼
                         AI OCR Worker (GPU)
                               │ S3 GET (원본 이미지)
                               │ ↓ OCR 처리
                               │ ↓ polygon 추출
                               ▼
BE ◀──OcrResultMessage── RabbitMQ (queue: hereo.ocr.result)
       (status, polygonJson)
```

### OcrRequestMessage (BE → AI, 변경 없음)

```kotlin
data class OcrRequestMessage(
    val floorPlanId: Long,
    val buildingId: Long,
    val category: String,        // "FLOOR" | "HOME" ← 핵심 분기 키
    val s3ImageKey: String,
    val s3ImageUrl: String,      // presigned GET URL
    val requestedAt: OffsetDateTime,
)
```

### OcrResultMessage (AI → BE, 현재 스키마)

```kotlin
data class OcrResultMessage(
    val floorPlanId: Long,
    val status: Status,                    // SUCCESS | FAILED
    val polygonJson: Any? = null,          // 기존 결과
    val errorCode: String? = null,
    val errorMessage: String? = null,
    val computedAt: OffsetDateTime? = null,
)
```

---

## 3. 변경 명세 (AI 작업 범위)

### 3.1 카테고리별 동작 분기

요청 메시지의 `category` 필드를 기준으로 다르게 처리:

| `category` | AI 워커 동작 | 결과물 |
|---|---|---|
| `"FLOOR"` | 기존 동작 유지 | polygon JSON |
| `"HOME"` | **신규: 전처리 이미지 산출** | S3에 전처리 이미지 업로드 + S3 key 반환 |

> FLOOR는 이번 sprint에 변경 없음. 추후 공간 분할 방식 확정 시 별도 sprint에서 재논의.

### 3.2 전처리 이미지 요구사항

HOME 도면 OCR 워커의 출력 이미지는 다음 조건을 만족:

| 항목 | 요구사항 |
|---|---|
| 포맷 | `image/png` 권장 (PNG-24, 무손실). JPG도 허용 (품질 ≥ 85) |
| 색상 모드 | 흑백 또는 컬러 모두 가능. 알파 채널 가능 (PNG일 때) |
| 해상도 | 원본 이미지의 최대 변(긴 쪽)이 1024px 이상이면 1024px로 다운스케일, 미만이면 원본 유지. 비율 보존 필수 |
| 회전 | OCR 단계에서 도면이 정렬(수평/수직)되어 있어야 함 — 텍스트가 90도 기울어진 채 산출되지 않도록 |
| 여백 | 도면 영역 외 흰 여백은 트리밍 권장 (필수 아님) |
| 파일 크기 | 5MB 이하 권장 (S3 비용/네트워크) |

### 3.3 S3 업로드 규칙

전처리 이미지를 다음 키 패턴으로 S3에 업로드:

```
floor_plans/{floorPlanId}/processed.{ext}
```

예: `floor_plans/4001/processed.png`

- 같은 버킷 사용 (BE의 `aws.s3.bucket` 설정값과 동일)
- 동일 `floorPlanId`로 재처리되면 기존 파일을 **덮어쓰기** (idempotent)
- ACL은 private (FE는 BE가 발급하는 presigned URL로 접근)

### 3.4 변경된 OcrResultMessage 스키마

기존 `polygonJson` 필드를 유지하면서 **HOME 케이스에서만 새 필드 `processedImageKey` 를 채워서 전송**:

```kotlin
data class OcrResultMessage(
    val floorPlanId: Long,
    val status: Status,                          // SUCCESS | FAILED
    val polygonJson: Any? = null,                // FLOOR: 값 있음, HOME: null
    val processedImageKey: String? = null,       // HOME: 값 있음, FLOOR: null (NEW)
    val errorCode: String? = null,
    val errorMessage: String? = null,
    val computedAt: OffsetDateTime? = null,
)
```

JSON 페이로드 예시 (HOME 성공):

```json
{
  "floorPlanId": 4001,
  "status": "SUCCESS",
  "processedImageKey": "floor_plans/4001/processed.png",
  "computedAt": "2026-05-13T10:00:00Z"
}
```

JSON 페이로드 예시 (FLOOR 성공, 기존과 동일):

```json
{
  "floorPlanId": 4001,
  "status": "SUCCESS",
  "polygonJson": { "width": 600, "height": 400, "zones": [...] },
  "computedAt": "2026-05-13T10:00:00Z"
}
```

JSON 페이로드 예시 (실패, 카테고리 무관):

```json
{
  "floorPlanId": 4001,
  "status": "FAILED",
  "errorCode": "PREPROCESS_FAILED",
  "errorMessage": "Failed to deskew image",
  "computedAt": "2026-05-13T10:00:00Z"
}
```

---

## 4. 하위 호환성 (Backward Compatibility)

| 시나리오 | 동작 |
|---|---|
| AI 워커는 신 스키마 사용, BE가 구버전 | BE Jackson `@JsonIgnoreProperties(ignoreUnknown = true)`로 `processedImageKey` 무시. FLOOR는 정상, HOME은 polygon 없어서 FE 표시 깨질 수 있음 |
| AI 워커는 구 스키마 사용, BE가 신버전 | BE는 `processedImageKey=null`로 인식. HOME plan은 polygon 그대로 사용 (구 동작) |

**권장 머지 순서:**
1. BE [S14P31A206-590] 먼저 머지 — `processedImageKey` 필드 추가, 신/구 양쪽 메시지 모두 처리 가능하도록
2. AI 워커 변경 머지 — HOME 케이스에서 새 필드 채움
3. FE [S14P31A206-591/592] 머지 — `processedImageKey` 가 있으면 그 URL을 렌더

---

## 5. 에러 처리 정책

| 상황 | AI 워커 동작 |
|---|---|
| 전처리 도중 실패 (deskew 실패, 이미지 손상 등) | `status: FAILED`, `errorCode: "PREPROCESS_FAILED"` |
| S3 업로드 실패 | `status: FAILED`, `errorCode: "S3_UPLOAD_FAILED"`, retry 3회 후 포기 |
| 원본 이미지 다운로드 실패 | `status: FAILED`, `errorCode: "DOWNLOAD_FAILED"` |
| HOME 카테고리지만 polygon 추출도 시도하려는 경우 | **스킵** — HOME은 전처리 이미지만 산출. polygon 시도 불필요 |

성공 메시지는 반드시 `processedImageKey` 가 채워진 상태로만 발행.

---

## 6. 테스트 시나리오 (AI 측 검증)

1. **HOME 카테고리 정상 처리**
   - 요청 메시지에 `category: "HOME"` 입력
   - 처리 완료 시 S3에 `floor_plans/{id}/processed.png` 존재 확인
   - `OcrResultMessage`에 `processedImageKey` 채워져 있는지 확인
   - `polygonJson` 은 `null` 또는 미포함
2. **FLOOR 카테고리는 기존 동작 유지**
   - `category: "FLOOR"` 요청 시 polygon JSON 그대로 반환
   - `processedImageKey` 는 `null` 또는 미포함
3. **재처리 (같은 floorPlanId 재요청)**
   - S3 파일 덮어쓰기 동작 확인
   - BE 측 ocrStatus 가 `PROCESSING` → `DONE` 으로 전이
4. **회전된 도면 입력**
   - 90도 회전된 입력 이미지 → 결과 이미지에서 정렬되어 있는지 확인
5. **대용량 입력 (예: 5000×5000px)**
   - 1024px 다운스케일 후 산출, 파일 크기 5MB 이하

---

## 7. 인터페이스 안정성 / 변경 정책

- 본 메시지 스키마는 BE-AI 간 계약. 필드 추가/제거 시 [docs/device-server-spec.md §3.3](./device-server-spec.md) 도 함께 갱신.
- AI 워커가 새 필드를 추가하려면: BE Jackson 설정상 unknown 필드는 무시되므로 안전. 단, 의미 있는 필드라면 BE/FE도 알아야 하므로 문서화 필수.
- breaking change (필드명 변경, 의미 변경) 는 사전 협의 후 BE와 동시 머지.

---

## 8. AI 측 작업 체크리스트

- [ ] OCR 워커 코드에서 `category` 필드 분기 추가 (HOME → 전처리 / FLOOR → 기존)
- [ ] 전처리 파이프라인 구현 (deskew, 트리밍, 다운스케일)
- [ ] S3 업로드 클라이언트 (BE와 동일 버킷 / region 사용. 자격증명은 AI 측 환경변수로 별도 관리)
- [ ] `processedImageKey` 필드를 포함한 `OcrResultMessage` 발행
- [ ] FLOOR 카테고리는 기존 polygon 흐름 유지 확인 (회귀 X)
- [ ] FastAPI shadow endpoint(`/api/v1/floorplan/ocr/result/validate`) 가 새 필드를 받아도 통과하는지 확인 ([fastapi-ocr-dispatch-handoff.md](./fastapi-ocr-dispatch-handoff.md))
- [ ] 단위/통합 테스트 추가

---

## 9. 미정 / 협의 필요 항목

| 항목 | 누가 결정 |
|---|---|
| 다운스케일 기준 (1024px가 적정한지) | AI + FE 협의 — 디스플레이 해상도 vs 네트워크 트래픽 |
| PNG vs JPG 기본값 | AI 측 결정 (도면 텍스트 가독성 우선이면 PNG) |
| OCR 워커가 BE의 `imageUrl` 만으로 충분한지 vs S3 GET 자격증명 직접 필요한지 | AI + BE 협의 — 현재는 presigned URL 전달 중 |
| 전처리 실패 시 fallback (원본 이미지 그대로 키 반환?) | AI 측 결정 |

---

## 10. 참고 링크

- Sprint 6 계획서: [front/sprint6-plan.md](../front/sprint6-plan.md)
- Sprint 6 구현 상세: [front/sprint6-impl-plan.md](../front/sprint6-impl-plan.md)
- 디바이스/서버 메시지 스펙: [device-server-spec.md](./device-server-spec.md)
- FastAPI Dispatch handoff (선행 문서): [fastapi-ocr-dispatch-handoff.md](./fastapi-ocr-dispatch-handoff.md)
