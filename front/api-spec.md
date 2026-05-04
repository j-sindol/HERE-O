# HERE:O — FE ↔ BE API 명세

이 문서는 **FE 브라우저 ↔ EC2 Spring Boot 서버** 사이의 REST API 및 WebSocket(STOMP) 명세를 정의합니다.
RPi ↔ Server 통신은 `docs/device-server-spec.md` 참조.

---

## [0] 공통 규약

### 0.1 기본 규칙

- **Base URL**: `https://{domain}/api/v1`
- **Content-Type**: `application/json; charset=utf-8`
- **시간**: 모든 timestamp는 **ISO 8601 UTC** (`2026-04-22T15:30:00.123Z`). 밀리초 포함.
- **JSON 필드명**: **`camelCase`**
- **인증**: **MVP 미적용**

### 0.2 식별자 체계

| 엔티티       | 식별자             | 타입    | 생성 방식            | 비고                                           |
| ------------ | ------------------ | ------- | -------------------- | ---------------------------------------------- |
| 건물         | `buildingId`       | integer | 서버 자동 (PK)       |                                                |
| 건물 코드    | `buildingCode`     | string  | 사용자 입력          | 예: `"A304"`                                   |
| 세대         | `homeId`           | string  | **서버 자동 생성**   | 형식: `HOME-{buildingCode}-{floor02d}{seq02d}` |
| ESP 노드     | `nodeId`           | string  | 사용자 입력          | 예: `"esp-1201-1"`                             |
| RPi 디바이스 | `rpiDeviceId`      | string  | 사용자 입력 (시리얼) | 예: `"RPI-A304-MAC-AA:BB:CC:DD:EE:FF"`         |
| 화재경보기   | `fireSensorSerial` | string  | 사용자 입력 (시리얼) | 예: `"FS-A304-7F12-9933"`                      |
| 이벤트       | `incidentId`       | integer | 서버 자동 (PK)       |                                                |
| 도면         | `floorPlanId`      | integer | 서버 자동 (PK)       |                                                |

**`homeId` 생성 규칙**

- 건물 등록 시 `buildingCode`("A304") + 층별 호실 수만 받으면, 서버가 자동으로 home 레코드를 전부 생성
- 예: `buildingCode="A304"`, 12층에 `homeCount=4` → `HOME-A304-1201`, `HOME-A304-1202`, `HOME-A304-1203`, `HOME-A304-1204`
- `homeNumber` UI 라벨("1203호")도 서버가 동시 생성

### 0.3 에러 포맷

```json
{
  "error": {
    "code": "BUILDING_NOT_FOUND",
    "message": "해당 건물이 존재하지 않습니다.",
    "details": {}
  }
}
```

### 0.4 페이지네이션

```
GET /some-resource?page=0&size=20
```

```json
{
  "items": [ ... ],
  "page": 0,
  "size": 20,
  "totalElements": 47,
  "totalPages": 3
}
```

---

## [1] 실시간 UX 원칙

### 1.1 통신 패턴 — 경우별 3가지

본 서비스의 실시간 UX는 **상황에 따라 3가지 통신 패턴**을 사용한다. 화면마다 어떤 패턴을 쓰는지 명시해야 한다.

| 패턴                              | 언제                                               | 데이터 흐름                                                                  |
| --------------------------------- | -------------------------------------------------- | ---------------------------------------------------------------------------- |
| **A. REST 단독**                  | 정적 조회 (설치 시 건물 상세, 도면/기기 등록 흐름) | FE가 필요 시점에 REST 호출. WS 없음                                          |
| **B. REST 초기 + WS 변경분**      | (추후 서술)                                        |                                                                              |
| **C. REST 초기 + WS 주기 스냅샷** | 이벤트 상황 (관리자 메인, 건물 실시간 감시)        | FE가 REST 1회로 초기 상태 → 이후 WS로 **전체 스냅샷을 주기적으로** 반복 push |

> 📌 **본 MVP에서 사용되는 패턴**: **A**(설치 흐름) 와 **C**(이벤트 감시). 패턴 B 상세는 추후 결정.

### 1.2 주기 스냅샷(패턴 C) 설계 이유

- **이벤트 시 WS는 "ESP가 살아 있는 한 계속" 정보를 흘려 보낸다.** 변경이 없어도 **500ms 간격**으로 현재 상태를 반복 push.
- FE는 "변경 델타"를 누적할 필요 없이 **매 메시지가 독립적 완결 상태**로 받아서 그대로 렌더.
- 재연결 시에도 최신 메시지 1건만 받으면 화면이 복원됨.

### 1.3 화면 ↔ REST ↔ WS 매칭

| 화면                                          | 패턴 | REST 초기                      | WS 토픽                      |
| --------------------------------------------- | ---- | ------------------------------ | ---------------------------- |
| 관리자 메인 (진행 이벤트 리스트)              | C    | `GET /incidents?status=ACTIVE` | `/topic/fire-buildings`      |
| 건물 상세 — **설치 흐름** (도면/RPi/ESP 등록) | A    | `GET /buildings/{id}`          | _(구독 안 함)_               |
| 건물 상세 — **이벤트 감시**                   | C    | `GET /buildings/{id}`          | `/topic/buildings/{id}/live` |

> 💡 **건물 상세 모드 결정**: 같은 `GET /buildings/{id}` 응답이지만 FE가 다음 규칙으로 모드 자동 판단.
>
> - 응답의 `activeIncident !== null` → **이벤트 감시 모드** 자동 진입 → WS 구독
> - `activeIncident === null` → **설치 모드** (WS 구독 없이 정적 조회)
> - 평시 중 화재 발생으로 `activeIncident`가 새로 생기면, 다음 화면 진입 시점부터 감시 모드로 전환 (또는 관리자 메인에서 알림 받고 진입).

---

## [2] 건물 (Building) API

### 2.1 `POST /buildings` — 건물 등록

층수와 각 층의 호실 개수까지 등록. 서버가 **자동으로 모든 home 레코드를 생성**.

**Request**

| 필드                   | 타입            | 필수 | 설명                                           |
| ---------------------- | --------------- | ---- | ---------------------------------------------- |
| `name`                 | string          | ✔    | 건물명                                         |
| `address`              | string          | ✔    | 주소                                           |
| `buildingCode`         | string          | ✔    | 건물 코드 (`homeId` 생성에 사용, 예: `"A304"`) |
| `floors`               | array\<object\> | ✔    | 층별 호실 개수 리스트                          |
| `floors[].floorNumber` | integer         | ✔    | 층 번호                                        |
| `floors[].homeCount`   | integer         | ✔    | 해당 층의 호실 수                              |

```json
{
  "name": "한빛아파트 101동",
  "address": "서울특별시 강남구 ...",
  "buildingCode": "A304",
  "floors": [
    { "floorNumber": 1, "homeCount": 4 },
    { "floorNumber": 2, "homeCount": 4 },
    { "floorNumber": 3, "homeCount": 6 }
  ]
}
```

**Response `201 Created`**

```json
{
  "buildingId": 101,
  "name": "한빛아파트 101동",
  "address": "서울특별시 강남구 ...",
  "buildingCode": "A304",
  "floorCount": 3,
  "totalHomeCount": 14,
  "createdAt": "2026-04-22T15:30:00.000Z"
}
```

> 서버는 이 시점에 `home` 레코드 14개 전부 생성 (예: `HOME-A304-0101` … `HOME-A304-0306`).

---

### 2.2 `DELETE /buildings/{buildingId}` — 건물 삭제

Response `204 No Content`

> 연쇄 삭제 vs 소프트 삭제는 [11] 미정 사항 참조.

---

### 2.3 `GET /buildings?query=...&page=0&size=20` — 건물 검색

`name` 또는 `address`에 `query` 포함된 건물 리스트.

**Response**

```json
{
  "items": [
    {
      "buildingId": 101,
      "name": "한빛아파트 101동",
      "address": "서울특별시 강남구 ...",
      "buildingCode": "A304",
      "floorCount": 15,
      "hasActiveIncident": false
    }
  ],
  "page": 0,
  "size": 20,
  "totalElements": 1,
  "totalPages": 1
}
```

---

### 2.4 `GET /buildings/{buildingId}` — 건물 상세 (초기 스냅샷 / 설치 겸용)

> 📌 **용도 2가지**
>
> - **설치 흐름**(패턴 A): 도면/RPi/ESP 등록 UI에서 현재 등록 상태 확인
> - **이벤트 감시**(패턴 C): 건물 상세 화면 진입 시 1회 호출 → 이후 `/topic/buildings/{id}/live` 구독

### 응답 구조 (정규화)

- 각 층·집은 **도면 참조(`floorPlanRef`, `homePlanRef`)만** 들고 있음
- 실제 polygon 데이터는 **응답 하단의 `floorPlans` / `homePlans` 맵**에 한 번만 포함 (중복 제거)
- 미등록 필드는 **`null`**

**Response**

```json
{
  "buildingId": 101,
  "name": "한빛아파트 101동",
  "address": "서울특별시 강남구 ...",
  "buildingCode": "A304",
  "floorCount": 15,
  "activeIncident": {
    "incidentId": 7001,
    "mode": "FIRE",
    "startedAt": "2026-04-23T14:19:12.000Z",
    "ignitionHomeId": "HOME-A304-1201"
  },
  "floors": [
    {
      "floorNumber": 12,
      "floorPlanRef": "FP-101-B",
      "homes": [
        {
          "homeId": "HOME-A304-1201",
          "homeNumber": "1201호",
          "homePlanRef": "HP-101-A",
          "floorPlanZoneId": "zone-3",
          "rpi": { "rpiDeviceId": "RPI-A304-MAC-AA:BB:CC:DD:EE:FF" },
          "espNodes": [
            { "nodeId": "esp-1201-1", "espNum": 1, "x": 1.2, "y": 0.8 },
            { "nodeId": "esp-1201-2", "espNum": 2, "x": 4.5, "y": 1.4 }
          ],
          "liveState": {
            "personCount": 2,
            "status": "STABLE",
            "personPositions": [
              { "zoneId": "living-room", "label": "거실", "x": 1.6, "y": 2.1, "confidence": 0.91 }
            ],
            "aliveEspNodes": [
              {
                "nodeId": "esp-1201-1",
                "x": 1.2,
                "y": 0.8,
                "lastSeenAt": "2026-04-23T14:25:07.000Z"
              }
            ],
            "lastSignalAt": "2026-04-23T14:25:08.000Z"
          }
        },
        {
          "homeId": "HOME-A304-1202",
          "homeNumber": "1202호",
          "homePlanRef": null,
          "floorPlanZoneId": null,
          "rpi": null,
          "espNodes": [],
          "liveState": null
        }
      ]
    }
  ],
  "floorPlans": {
    "FP-101-B": {
      "floorPlanId": 401,
      "category": "FLOOR",
      "typeCode": "B",
      "polygonJson": {
        /* OCR STR/SPA 결과 */
      }
    }
  },
  "homePlans": {
    "HP-101-A": {
      "floorPlanId": 501,
      "category": "HOME",
      "typeCode": "A",
      "polygonJson": {
        /* OCR STR/SPA 결과 */
      }
    }
  }
}
```

### 미등록 표현 규약

| 필드                      | 미등록 시 값                               |
| ------------------------- | ------------------------------------------ |
| `floors[].floorPlanRef`   | `null`                                     |
| `homes[].homePlanRef`     | `null`                                     |
| `homes[].floorPlanZoneId` | `null`                                     |
| `homes[].rpi`             | `null`                                     |
| `homes[].espNodes`        | `[]` (빈 배열)                             |
| `homes[].liveState`       | `null` (이벤트 없거나 아직 데이터 없을 때) |
| `activeIncident`          | `null`                                     |

---

## [3] 도면 (Floor Plan) API

### 3.0 도면 개념

- **도면 카테고리 2종**: `FLOOR`(층 도면) / `HOME`(집 도면)
- **타입별 공유 모델**: 건물 내에서 필요한 만큼 하위 타입(`typeCode`)을 만들고, 같은 타입을 **여러 층·집이 공유**. 모양이 다르면 타입을 분리.
  - 예: 건물 101의 복도가 A형·B형 2가지 → `FP-101-A`, `FP-101-B` (각 타입을 여러 층에서 공유 가능)
  - 예: 집 평면 3가지 → `HP-101-A`, `HP-101-B`, `HP-101-C` (각 타입을 여러 집에서 공유 가능)
- **`planRef` 식별자 형식**: `FP-{buildingId}-{typeCode}` (FLOOR) / `HP-{buildingId}-{typeCode}` (HOME)
- **도면에는 도면 모양만** 들어감 — ESP/RPi 좌표는 별도 저장

### 3.1 `POST /floor-plans/presigned-url` — 업로드 URL 발급

**Request**

| 필드          | 타입        | 필수 | 설명                                        |
| ------------- | ----------- | ---- | ------------------------------------------- |
| `buildingId`  | integer     | ✔    | 건물 ID                                     |
| `category`    | string enum | ✔    | `FLOOR` / `HOME`                            |
| `typeCode`    | string      | ✔    | 건물 내 타입 코드 (예: `"A"`, `"B"`, `"1"`) |
| `fileName`    | string      | ✔    | 업로드할 이미지 파일명                      |
| `contentType` | string      | ✔    | MIME (예: `image/png`)                      |

```json
{
  "buildingId": 101,
  "category": "FLOOR",
  "typeCode": "B",
  "fileName": "tower-a-floor3.png",
  "contentType": "image/png"
}
```

**Response**

```json
{
  "floorPlanId": 401,
  "planRef": "FP-101-B",
  "presignedUrl": "https://s3.../floor_plans/401?X-Amz-...",
  "s3Key": "floor_plans/401/plan.png",
  "expiresIn": 300
}
```

- `planRef`는 `(buildingId, category, typeCode)` 조합으로 서버가 생성하는 참조 키. 건물 상세 응답의 `floorPlanRef`/`homePlanRef`와 매칭.
- FE는 이 URL로 **직접 S3에 PUT** → 업로드 완료 후 `3.2 commit` 호출.

---

### 3.2 `POST /floor-plans/{floorPlanId}/commit` — 업로드 완료 통지 (OCR 트리거)

**Request**

| 필드       | 타입   | 필수 | 설명                                                               |
| ---------- | ------ | ---- | ------------------------------------------------------------------ |
| `imageUrl` | string | ✔    | 업로드된 S3 오브젝트의 URL (FE가 PUT 완료한 최종 URL, 서버 확인용) |

```json
{
  "imageUrl": "https://s3.../floor_plans/401/plan.png"
}
```

**Response `202 Accepted`**

```json
{
  "floorPlanId": 401,
  "planRef": "FP-101-B",
  "ocrStatus": "PROCESSING"
}
```

서버 동작: RabbitMQ `hereo.ocr.request` 큐에 enqueue → GPU OCR → MongoDB에 polygon JSON 저장 → PG `floorPlan.ocrStatus = "DONE"`.

> 💡 `imageUrl`은 **서버가 이미 presigned URL로 key를 알고 있음에도 중복 확인 용도**로 받음 (안전장치).

---

### 3.3 `GET /floor-plans/{floorPlanId}` — 도면 조회

**Response**

```json
{
  "floorPlanId": 401,
  "buildingId": 101,
  "category": "FLOOR",
  "typeCode": "B",
  "planRef": "FP-101-B",
  "ocrStatus": "DONE",
  "s3ImageUrl": "https://s3.../floor_plans/401/plan.png?...",
  "polygonJson": {
    /* OCR STR/SPA 결과 */
  },
  "createdAt": "2026-04-22T10:00:00.000Z",
  "updatedAt": "2026-04-22T10:02:15.000Z"
}
```

- `ocrStatus`: `PENDING_UPLOAD` / `PROCESSING` / `DONE` / `FAILED`
- `ocrStatus != "DONE"`이면 `polygonJson = null`

---

### 3.4 `POST /buildings/{buildingId}/floors/{floorNumber}/plan` — 층에 FLOOR 도면 매핑

특정 층이 어떤 FLOOR 도면을 쓰는지 지정.

**Request**

```json
{ "floorPlanId": 401 }
```

**Response `200 OK`**

---

### 3.5 `PATCH /homes/{homeId}/plan` — 집의 도면 설정 (HOME 도면 타입 + 층 내 위치)

해당 집의 **HOME 도면 타입**과 **층 도면 내 위치** 를 한 번에 지정. 두 필드 모두 optional이므로 부분 업데이트 가능.

> 📌 **UX 흐름**
>
> 1. 관리자가 건물 상세에서 층 선택 → 해당 층의 FLOOR 도면 표시
> 2. 도면 위의 polygon 중 하나 클릭 → "어느 호실인지" 지정 + 그 집의 HOME 도면 타입 선택
> 3. 본 API 1회 호출로 둘 다 저장
> 4. 층당 호실 수만큼 반복

**Request**

| 필드          | 타입    | 필수 | 설명                                                                          |
| ------------- | ------- | ---- | ----------------------------------------------------------------------------- |
| `floorPlanId` | integer | —    | HOME 카테고리 도면의 ID (집 평면 타입 지정). 미지정 시 기존 값 유지           |
| `zoneId`      | string  | —    | 층 FLOOR 도면의 polygon zone 식별자 (층 내 위치 지정). 미지정 시 기존 값 유지 |

```json
{
  "floorPlanId": 501,
  "zoneId": "zone-3"
}
```

**Response `200 OK`**

```json
{
  "homeId": "HOME-A304-1201",
  "homePlanRef": "HP-101-A",
  "floorPlanZoneId": "zone-3"
}
```

> ⚠️ `zoneId` 형식은 OCR 결과 polygon의 인덱스/ID 체계에 의존. GPU팀 OCR 응답 스펙 확정 후 구체화 필요.
> 💡 `floorPlanId`는 반드시 `category = HOME`인 도면이어야 함. 서버가 검증.

---

## [4] 기기 (Device) API

### 4.1 `POST /homes/{homeId}/rpi` — RPi 매핑 등록

> 📌 등록 성공 시 서버가 **MQTT `hereo/device/{rpiDeviceId}/home-assignment` (retained)** 로 home_id를 발신 (자세한 흐름은 `device-server-spec.md` §5.2.1).

**Request**

```json
{ "rpiDeviceId": "RPI-A304-MAC-AA:BB:CC:DD:EE:FF" }
```

**Response `201 Created`**

```json
{
  "homeId": "HOME-A304-1201",
  "rpi": {
    "rpiDeviceId": "RPI-A304-MAC-AA:BB:CC:DD:EE:FF"
  },
  "registeredAt": "2026-04-22T10:05:00.000Z",
  "homeAssignmentPublished": true
}
```

- `homeAssignmentPublished`: 서버가 `hereo/device/{serial}/home-assignment` 토픽 발신 성공 여부

---

### 4.2 `POST /homes/{homeId}/esp-nodes` — ESP 노드 일괄 등록 (다건)

> 📌 **여러 ESP를 한 번에 등록.** 도면 위에 ESP들을 다 찍고 한 번 호출.
> 등록 성공 시 서버가 **MQTT `control/layout` (retained)** 로 도면 + 모든 ESP 좌표를 RPi에 발신 (자세한 흐름은 `device-server-spec.md` §5.2.3).

**전제 조건**: 해당 세대에 HOME 도면이 매핑되어 있어야 함 (`PATCH /homes/{homeId}/plan` 선행). 도면 미매핑 시 `409 Conflict`.

**Request** — 배열로 받음

| 필드             | 타입           | 필수 | 설명                                                             |
| ---------------- | -------------- | ---- | ---------------------------------------------------------------- |
| `nodes`          | array\<object> | ✔    | ESP 노드 정보 배열 (1개 이상)                                    |
| `nodes[].nodeId` | string         | ✔    | `"esp-1201-1"`                                                   |
| `nodes[].espNum` | integer        | ✔    | 디바이스 MQTT `alive_node` / `csi_frame.esp_num` 과 동일 정수 ID |
| `nodes[].x`      | number         | ✔    | 집 도면 로컬 x 좌표 (미터)                                       |
| `nodes[].y`      | number         | ✔    | 집 도면 로컬 y 좌표 (미터)                                       |

```json
{
  "nodes": [
    { "nodeId": "esp-1201-1", "espNum": 1, "x": 1.2, "y": 0.8 },
    { "nodeId": "esp-1201-2", "espNum": 2, "x": 4.5, "y": 1.4 },
    { "nodeId": "esp-1201-3", "espNum": 3, "x": 0.8, "y": 4.1 }
  ]
}
```

**트랜잭션 정책**: **모두 성공 or 모두 롤백**. 1개라도 검증 실패(중복 `espNum`, 중복 `nodeId` 등) 시 4xx 반환하고 전체 롤백.

**Response `201 Created`**

```json
{
  "homeId": "HOME-A304-1201",
  "nodes": [
    {
      "nodeId": "esp-1201-1",
      "espNum": 1,
      "x": 1.2,
      "y": 0.8,
      "registeredAt": "2026-04-22T10:06:00.000Z"
    },
    {
      "nodeId": "esp-1201-2",
      "espNum": 2,
      "x": 4.5,
      "y": 1.4,
      "registeredAt": "2026-04-22T10:06:00.000Z"
    },
    {
      "nodeId": "esp-1201-3",
      "espNum": 3,
      "x": 0.8,
      "y": 4.1,
      "registeredAt": "2026-04-22T10:06:00.000Z"
    }
  ],
  "layoutPublished": true
}
```

- `layoutPublished`: 서버가 `control/layout` 토픽 발신 성공 여부

---

### 4.3 `PATCH /esp-nodes/{nodeId}` — ESP 좌표 수정 (단건)

**Request**

```json
{ "x": 1.4, "y": 0.9 }
```

**Response `200 OK`**

```json
{
  "nodeId": "esp-1201-1",
  "homeId": "HOME-A304-1201",
  "espNum": 1,
  "x": 1.4,
  "y": 0.9,
  "updatedAt": "2026-04-22T11:30:00.000Z"
}
```

> ⚠️ 좌표 수정 시 RPi에 자동으로 layout 재발신은 **안 함** (MVP 범위).

---

### 4.4 `DELETE /esp-nodes/{nodeId}` — ESP 삭제

Response `204 No Content`

---

### 4.5 `POST /homes/{homeId}/fire-sensor` — 화재경보기 등록

집당 1개만 등록 가능. 화재경보기는 자체 MQTT 통신 디바이스이며, 서버가 등록 후 시리얼 토픽으로 home_id를 알려줌.

**Request**

| 필드           | 타입   | 필수 | 설명                   |
| -------------- | ------ | ---- | ---------------------- |
| `serialNumber` | string | ✔    | 화재경보기 고유 시리얼 |

```json
{ "serialNumber": "FS-A304-7F12-9933" }
```

**Response `201 Created`**

```json
{
  "homeId": "HOME-A304-1201",
  "fireSensor": {
    "serialNumber": "FS-A304-7F12-9933"
  },
  "registeredAt": "2026-04-22T10:08:00.000Z",
  "homeAssignmentPublished": true
}
```

- `homeAssignmentPublished`: 서버가 `hereo/device/{serial}/home-assignment` 토픽 발신 성공 여부

---

### 4.6 `DELETE /homes/{homeId}/fire-sensor` — 화재경보기 등록 해제

Response `204 No Content`

> 💡 retained `home-assignment` 토픽도 함께 삭제 (empty payload retained publish)

---

## [5] Baseline API

### 5.1 `POST /homes/{homeId}/baseline/trigger` — 재수집 트리거

**Request**

```json
{ "reason": "MANUAL_RECALIBRATION" }
```

- `reason`: `INSTALL` / `MANUAL_RECALIBRATION`

**Response `202 Accepted`**

```json
{
  "homeId": "HOME-A304-1201",
  "sessionId": "a3f2c1d8-...",
  "triggeredAt": "2026-04-22T19:30:00.000Z"
}
```

> 💡 `sessionId`는 **서버 로그 대조용 추적 ID**. FE는 별도로 조회에 쓸 필요 없음 (진행 상태 조회 API는 제공하지 않음). 저장해두면 고객 지원·디버깅 시 서버 로그와 매칭하기 편함.

### 5.2 `GET /homes/{homeId}/baseline` — 현재 메타

```json
{
  "homeId": "HOME-A304-1201",
  "baselineVersion": 3,
  "calibratedAt": "2026-04-22T20:05:17.000Z",
  "nLinks": 6,
  "nSubcarriers": 56,
  "nModes": 3,
  "varianceExplained": 0.861,
  "status": "ACTIVE"
}
```

### 5.3 `GET /homes/{homeId}/baseline/history?page=0&size=20` — 이력

```json
{
  "items": [
    {
      "baselineVersion": 3,
      "calibratedAt": "2026-04-22T20:05:17.000Z",
      "varianceExplained": 0.861,
      "status": "ACTIVE",
      "triggerReason": "MANUAL_RECALIBRATION"
    }
  ],
  "page": 0,
  "size": 20,
  "totalElements": 3,
  "totalPages": 1
}
```

---

## [6] 이벤트 (Incident) API

### 6.1 `GET /incidents?status=ACTIVE&page=0&size=20` — 진행 중 이벤트 (초기 스냅샷)

> 관리자 메인 진입 시 호출. `/topic/fire-buildings`와 짝.
> **`status` 필터와 페이지네이션 파라미터는 독립적으로 조합 가능.** 응답 shape은 `6.2`와 동일.

**Response**

```json
{
  "items": [
    {
      "incidentId": 7001,
      "buildingId": 101,
      "buildingName": "한빛아파트 101동",
      "address": "서울특별시 강남구 ...",
      "mode": "FIRE",
      "status": "ACTIVE",
      "startedAt": "2026-04-23T14:19:12.000Z",
      "lastUpdatedAt": "2026-04-23T14:25:10.000Z",
      "ignitionHomeId": "HOME-A304-1201",
      "activeHomeCount": 5,
      "signalLoss": false
    }
  ],
  "page": 0,
  "size": 20,
  "totalElements": 1,
  "totalPages": 1
}
```

### 6.2 `GET /incidents?page=0&size=20` — 이력

필터: `status`, `buildingId`, `mode`, `from`, `to` (ISO 8601 UTC)

**Response**

```json
{
  "items": [
    {
      "incidentId": 7001,
      "buildingId": 101,
      "buildingName": "한빛아파트 101동",
      "address": "서울특별시 강남구 ...",
      "mode": "FIRE",
      "status": "CLOSED",
      "startedAt": "2026-04-23T14:19:12.000Z",
      "endedAt": "2026-04-23T15:02:45.000Z",
      "lastUpdatedAt": "2026-04-23T15:02:45.000Z",
      "ignitionHomeId": "HOME-A304-1201",
      "activeHomeCount": 0,
      "signalLoss": false
    },
    {
      "incidentId": 6998,
      "buildingId": 205,
      "buildingName": "푸른마을 3차 205동",
      "address": "서울특별시 송파구 ...",
      "mode": "RESCUE",
      "status": "CLOSED",
      "startedAt": "2026-04-20T09:12:00.000Z",
      "endedAt": "2026-04-20T09:45:11.000Z",
      "lastUpdatedAt": "2026-04-20T09:45:11.000Z",
      "ignitionHomeId": "HOME-B205-0801",
      "activeHomeCount": 0,
      "signalLoss": false
    }
  ],
  "page": 0,
  "size": 20,
  "totalElements": 47,
  "totalPages": 3
}
```

### 6.3 `GET /incidents/{incidentId}` — 상세

```json
{
  "incidentId": 7001,
  "buildingId": 101,
  "mode": "FIRE",
  "status": "CLOSED",
  "startedAt": "2026-04-23T14:19:12.000Z",
  "lastUpdatedAt": "2026-04-23T15:02:45.000Z",
  "endedAt": "2026-04-23T15:02:45.000Z",
  "endedBy": "adminUserId",
  "ignitionHomeId": "HOME-A304-1201",
  "snapshots": [
    {
      "snapshotAt": "2026-04-23T14:19:20.000Z",
      "homeId": "HOME-A304-1201",
      "personCount": 2,
      "status": "STABLE",
      "personPositions": [
        { "zoneId": "living-room", "label": "거실", "x": 1.6, "y": 2.1, "confidence": 0.91 },
        { "zoneId": "bedroom-1", "label": "침실1", "x": 4.6, "y": 1.4, "confidence": 0.73 }
      ],
      "aliveNodeEspNums": [1, 3, 4]
    }
  ]
}
```

- `snapshots`: 이벤트 진행 중 **10초 주기**로 저장된 occupancy 스냅샷 (사후 리포트·타임라인 재구성용).
- `personPositions`: 서버가 이미 도면 절대좌표로 변환한 값. FE는 그대로 도면에 렌더링 가능.
- `aliveNodeEspNums`: 디바이스 원본 `alive_node` 정수 배열 (사후 분석용).

### 6.4 `POST /incidents/{incidentId}/close` — 이벤트 종료

**Request** — body 없음

**Response `200 OK`**

```json
{
  "incidentId": 7001,
  "status": "CLOSED",
  "endedAt": "2026-04-23T15:02:45.000Z"
}
```

서버 동작:

1. `incident.status = "CLOSED"`, `endedAt` 기록
2. 대상 세대(FIRE면 건물 전체, RESCUE면 대상 홈)에 MQTT `control/system {command: STOP_SCAN, mode: IDLE}` 방송
3. **`/topic/buildings/{buildingId}/live` 채널의 주기 push 중단** (FE는 구독 해제)
4. `/topic/fire-buildings` 다음 주기 스냅샷의 `items`에서 해당 이벤트 제외

### 6.5 `POST /homes/{homeId}/rescue/start` — RESCUE 모드 시작

> ⚠️ **건물당 ACTIVE incident 최대 1개** (FIRE든 RESCUE든). 이미 해당 건물에 진행 중인 이벤트가 있으면 `409 Conflict`.

```json
{ "reason": "MISSING_PERSON" }
```

**Response `202 Accepted`**

```json
{
  "incidentId": 7002,
  "homeId": "HOME-A304-1201",
  "mode": "RESCUE",
  "startedAt": "2026-04-23T16:00:00.000Z"
}
```

RESCUE 종료도 `6.4 POST /incidents/{id}/close` 사용.

---

## [7] WebSocket — 실시간 채널

### 7.1 연결

- **Endpoint**: `wss://{domain}/ws` (SockJS fallback 허용)
- **Subprotocol**: STOMP 1.2
- **인증**: MVP 미적용

### 7.2 토픽 목록

| 토픽                                        | 언제 구독                           | 짝 REST                          | 패턴            |
| ------------------------------------------- | ----------------------------------- | -------------------------------- | --------------- |
| `/topic/fire-buildings`                     | 관리자 메인 진입                    | `GET /incidents?status=ACTIVE`   | C (주기 스냅샷) |
| `/topic/buildings/{buildingId}/live`        | 건물 상세 **이벤트 감시** 모드 진입 | `GET /buildings/{buildingId}`    | C (주기 스냅샷) |
| `/topic/buildings/{buildingId}/floor-plans` | 건물 상세 진입 (설치 모드)          | `GET /floor-plans/{floorPlanId}` | E (이벤트 기반) |

> ⚠️ `/topic/fire-buildings`, `/topic/buildings/{id}/live`는 주기 스냅샷(C). `/topic/buildings/{id}/floor-plans`는 OCR 결과 수신 시 1회 발행(E).

### 7.3 공통 envelope

```json
{
  "type": "EVENT_TYPE",
  "timestamp": "2026-04-23T14:25:10.123Z",
  "data": { ... }
}
```

---

### 7.4 `/topic/fire-buildings` — 현재 활성 이벤트 리스트 (주기 스냅샷)

**설계 원칙**

- WS 메시지는 **매번 "현재 시점의 전체 활성 이벤트 리스트"** 를 담아 push
- 변경 델타가 아닌 **완결된 스냅샷** → FE는 받은 리스트로 화면 전체 교체
- 이벤트가 새로 생기든, 업데이트되든, 종료되든 → 다음 주기에 반영된 리스트가 도착
- **500ms 주기로 계속** push (변경 없어도). `/topic/buildings/{id}/live`와 동일 정책.

**이벤트 타입**

| type                      | 의미                         |
| ------------------------- | ---------------------------- |
| `FIRE_BUILDINGS_SNAPSHOT` | 현재 활성 이벤트 리스트 전체 |

**`data` 구조**

```json
{
  "type": "FIRE_BUILDINGS_SNAPSHOT",
  "timestamp": "2026-04-23T14:25:10.123Z",
  "data": {
    "items": [
      {
        "incidentId": 7001,
        "buildingId": 101,
        "buildingName": "한빛아파트 101동",
        "address": "서울특별시 강남구 ...",
        "mode": "FIRE",
        "status": "ACTIVE",
        "startedAt": "2026-04-23T14:19:12.000Z",
        "lastUpdatedAt": "2026-04-23T14:25:10.000Z",
        "ignitionHomeId": "HOME-A304-1201",
        "activeHomeCount": 5,
        "signalLoss": false
      },
      {
        "incidentId": 7002,
        "buildingId": 205,
        "buildingName": "푸른마을 3차 205동",
        "address": "서울특별시 송파구 ...",
        "mode": "FIRE",
        "status": "ACTIVE",
        "startedAt": "2026-04-23T14:10:01.000Z",
        "lastUpdatedAt": "2026-04-23T14:25:08.000Z",
        "ignitionHomeId": "HOME-B205-0801",
        "activeHomeCount": 2,
        "signalLoss": true
      }
    ]
  }
}
```

> 📌 이벤트가 종료되면 **다음 스냅샷의 `items`에서 빠짐** (별도 `INCIDENT_CLOSED` 이벤트 없음).

---

### 7.5 `/topic/buildings/{buildingId}/live` — 건물 실시간 상태 (주기 스냅샷)

**설계 원칙**

- WS 메시지는 **매번 "이 건물의 전체 세대 live 상태 배열"** 을 담아 push
- 변경 델타가 아닌 **완결된 스냅샷** → FE는 받은 배열로 화면 전체 교체
- **ESP가 살아 있는 한 500ms 주기로 계속** push (변경 없어도)
- 이벤트 모드에 따라 배열 내용이 달라짐

### 이벤트 모드별 동작

| 모드     | 배열에 포함되는 homes[]   | 각 home의 liveState                                                       |
| -------- | ------------------------- | ------------------------------------------------------------------------- |
| `FIRE`   | 건물의 **모든 세대** 포함 | 각 세대마다 실제 데이터 채움 (스캔 가동 세대는 데이터, 그 외 null도 가능) |
| `RESCUE` | 건물의 **모든 세대** 포함 | **대상 세대만** 데이터, 나머지는 `liveState = null`                       |

### `data` 구조

```json
{
  "type": "BUILDING_LIVE_SNAPSHOT",
  "timestamp": "2026-04-23T14:25:10.123Z",
  "data": {
    "buildingId": 101,
    "incidentId": 7001,
    "mode": "FIRE",
    "homes": [
      {
        "homeId": "HOME-A304-1201",
        "liveState": {
          "personCount": 2,
          "status": "STABLE",
          "personPositions": [
            { "zoneId": "living-room", "label": "거실", "x": 1.6, "y": 2.1, "confidence": 0.91 }
          ],
          "aliveEspNodes": [
            { "nodeId": "esp-1201-1", "x": 1.2, "y": 0.8, "lastSeenAt": "2026-04-23T14:25:09.000Z" }
          ],
          "lastSignalAt": "2026-04-23T14:25:10.000Z"
        }
      },
      {
        "homeId": "HOME-A304-1202",
        "liveState": null
      },
      {
        "homeId": "HOME-A304-1203",
        "liveState": {
          "personCount": 1,
          "status": "WEAK",
          "personPositions": [
            { "zoneId": "bedroom-1", "label": "침실1", "x": 4.6, "y": 1.4, "confidence": 0.73 }
          ],
          "aliveEspNodes": [],
          "lastSignalAt": "2026-04-23T14:25:09.000Z"
        }
      }
    ]
  }
}
```

### RESCUE 모드 예시

대상 세대(`HOME-A304-1201`)만 데이터, 나머지는 `null`:

```json
{
  "type": "BUILDING_LIVE_SNAPSHOT",
  "timestamp": "2026-04-23T14:25:10.123Z",
  "data": {
    "buildingId": 101,
    "incidentId": 7003,
    "mode": "RESCUE",
    "homes": [
      {
        "homeId": "HOME-A304-1201",
        "liveState": {
          "personCount": 1,
          "status": "WEAK",
          "personPositions": [
            { "zoneId": "bedroom-1", "label": "침실1", "x": 4.6, "y": 1.4, "confidence": 0.73 }
          ],
          "aliveEspNodes": [
            { "nodeId": "esp-1201-1", "x": 1.2, "y": 0.8, "lastSeenAt": "2026-04-23T14:25:09.000Z" }
          ],
          "lastSignalAt": "2026-04-23T14:25:10.000Z"
        }
      },
      { "homeId": "HOME-A304-1202", "liveState": null },
      { "homeId": "HOME-A304-1203", "liveState": null }
    ]
  }
}
```

### `liveState` 필드 정의

| 필드              | 타입            | 설명                                                        |
| ----------------- | --------------- | ----------------------------------------------------------- |
| `personCount`     | integer         | 감지된 추정 인원수                                          |
| `status`          | string enum     | `STABLE` / `WEAK` / `NONE` / `UNKNOWN` (생존 지표)          |
| `personPositions` | array\<object\> | `{zoneId, label, x, y, confidence}` 도면 절대좌표           |
| `aliveEspNodes`   | array\<object\> | `{nodeId, x, y, lastSeenAt}` 살아있는 ESP (서버 enrichment) |
| `lastSignalAt`    | string          | 마지막 occupancy 수신 UTC                                   |

---

### 7.6 `/topic/buildings/{buildingId}/floor-plans` — OCR 처리 결과 push (이벤트 기반)

**설계 원칙**

- OCR 처리가 완료(DONE 또는 FAILED)되는 순간 **1회** push
- 주기 스냅샷이 아닌 **이벤트 기반** → FE는 push 수신 시 ocrStatus 즉시 갱신
- BE: `OcrResultConsumer`가 RabbitMQ `ocr.result` 큐에서 결과 수신 후 발행 (MR #95)
- FE: 같은 buildingId 화면에 진입한 클라이언트가 구독 → push 수신 시 상태 반영

**이벤트 타입**

| type                     | 의미                                       |
| ------------------------ | ------------------------------------------ |
| `FLOOR_PLAN_OCR_UPDATED` | 특정 도면의 OCR 처리 완료 (DONE or FAILED) |

**`data` 구조**

```json
{
  "type": "FLOOR_PLAN_OCR_UPDATED",
  "timestamp": "2026-04-23T15:01:02.345Z",
  "data": {
    "floorPlanId": 42,
    "buildingId": 101,
    "ocrStatus": "DONE",
    "mongoDocId": "6634f1a2b3c4d5e6f7890abc",
    "errorCode": null,
    "errorMessage": null
  }
}
```

| 필드           | 타입                   | 설명                              |
| -------------- | ---------------------- | --------------------------------- |
| `floorPlanId`  | integer                | 처리 완료된 도면 ID               |
| `buildingId`   | integer                | 해당 건물 ID                      |
| `ocrStatus`    | `"DONE"` \| `"FAILED"` | OCR 최종 상태                     |
| `mongoDocId`   | string \| null         | 성공 시 polygon JSON 저장 문서 ID |
| `errorCode`    | string \| null         | 실패 시 에러 코드                 |
| `errorMessage` | string \| null         | 실패 시 에러 메시지               |

**FE 처리 전략**

- 구독: 건물 상세(`BuildingDetail`) 진입 시 구독, 이탈 시 자동 해제
- 수신: `payload.data.floorPlanId`로 현재 업로드 대기 중인 도면과 매칭
- 60초 내 push 미수신: 사용자에게 "잠시 후 새로고침" 안내 (WebSocket 단절 fallback)
- 단절 후 재진입: `GET /buildings/{id}` 응답의 `ocrStatus` 필드로 최신 상태 동기화

---

## [8] 디바이스 → FE 데이터 변환 규칙

> 📌 디바이스 원본 payload를 서버가 enrichment·변환해서 FE에 전달

| 디바이스 필드                             | FE 필드                                                | 변환 규칙                                                                       |
| ----------------------------------------- | ------------------------------------------------------ | ------------------------------------------------------------------------------- |
| `alive_node: [1, 3, 4]`                   | `aliveEspNodes: [...]`                                 | `esp_node` DB 조인 → `nodeId`·`x`·`y`·`lastSeenAt` enrichment                   |
| `location_zone: [{x, y}]` (도면 절대좌표) | `personPositions: [{zoneId, label, x, y, confidence}]` | 좌표는 그대로(이미 절대좌표). 도면 polygon 포함 판정으로 `zoneId`·`label` 산출. |
| `person_count`                            | `personCount`                                          | 그대로                                                                          |
| `status`                                  | `status`                                               | 그대로 (`STABLE`/`WEAK`/`NONE`/`UNKNOWN`)                                       |
| `timestamp`                               | `lastSignalAt`                                         | 그대로                                                                          |

> 💡 **좌표 변환 책임 변경**: 이제 RPi가 `control/layout` 토픽으로 받은 도면+ESP 절대좌표를 사용해 occupancy의 `location_zone`을 **이미 절대좌표로 산출하여 송신**. 서버는 더 이상 ESP 상대좌표 → 절대좌표 변환을 수행하지 않으며, **도면 polygon 매핑만 수행**.

> ⚠️ `confidence`는 현재 디바이스 스펙에 없음 — 모델팀 확인 필요 ([11] 미정).

---

## [9] API 한눈에 보기

| 분류     | 메서드 | 경로                                  | 용도                                            |
| -------- | ------ | ------------------------------------- | ----------------------------------------------- |
| 건물     | POST   | `/buildings`                          | 건물 등록 (+ 모든 home 자동 생성)               |
| 건물     | DELETE | `/buildings/{id}`                     | 건물 삭제                                       |
| 건물     | GET    | `/buildings`                          | 건물 검색                                       |
| 건물     | GET    | `/buildings/{id}`                     | 건물 상세 (초기 스냅샷, 설치/감시 겸용)         |
| 도면     | POST   | `/floor-plans/presigned-url`          | 업로드 URL 발급 (category + typeCode)           |
| 도면     | POST   | `/floor-plans/{id}/commit`            | OCR 트리거 (imageUrl 포함)                      |
| 도면     | GET    | `/floor-plans/{id}`                   | 도면 조회                                       |
| 도면     | POST   | `/buildings/{id}/floors/{floor}/plan` | 층에 FLOOR 도면 매핑                            |
| 도면     | PATCH  | `/homes/{homeId}/plan`                | 집 도면 설정 (HOME 도면 타입 + 층 내 zone 위치) |
| 기기     | POST   | `/homes/{homeId}/rpi`                 | RPi 매핑 (+ home-assignment 발신)               |
| 기기     | POST   | `/homes/{homeId}/esp-nodes`           | ESP **일괄** 등록 (+ control/layout 발신)       |
| 기기     | PATCH  | `/esp-nodes/{nodeId}`                 | ESP 좌표 수정 (단건)                            |
| 기기     | DELETE | `/esp-nodes/{nodeId}`                 | ESP 삭제                                        |
| 기기     | POST   | `/homes/{homeId}/fire-sensor`         | 화재경보기 등록 (+ home-assignment 발신)        |
| 기기     | DELETE | `/homes/{homeId}/fire-sensor`         | 화재경보기 등록 해제                            |
| Baseline | POST   | `/homes/{homeId}/baseline/trigger`    | 재수집                                          |
| Baseline | GET    | `/homes/{homeId}/baseline`            | 현재 메타                                       |
| Baseline | GET    | `/homes/{homeId}/baseline/history`    | 이력                                            |
| 이벤트   | GET    | `/incidents?status=ACTIVE`            | 진행 이벤트 (초기 스냅샷)                       |
| 이벤트   | GET    | `/incidents`                          | 이력                                            |
| 이벤트   | GET    | `/incidents/{id}`                     | 상세                                            |
| 이벤트   | POST   | `/incidents/{id}/close`               | 종료                                            |
| 이벤트   | POST   | `/homes/{homeId}/rescue/start`        | RESCUE 시작                                     |
| WS       | SUB    | `/topic/fire-buildings`               | 활성 이벤트 리스트 (주기 스냅샷)                |
| WS       | SUB    | `/topic/buildings/{id}/live`          | 건물 세대 live 상태 배열 (주기 스냅샷)          |

---

## [10] 사용자 흐름

이 섹션은 **화면·시나리오별로 어떤 API/WS를 언제 호출하는지** 순서대로 정리한다. 신규 팀원도 이 섹션만 읽으면 전체 그림을 이해할 수 있도록 작성.

---

### 10.1 설치 흐름 — 관리자가 새 건물을 등록하고 운영 준비

```
[관리자 작업]                                    [API 호출]
──────────────────────────────────────────────────────────────────

① 건물 등록
   - 건물명·주소·건물코드·층별 호실 수      ┌▶ POST /buildings
   - 서버가 모든 home 레코드 자동 생성      │
                                            │
② FLOOR 도면 업로드 (층 도면, 타입별 1개씩)
   - presigned URL 발급 → FE가 S3 PUT      ┌▶ POST /floor-plans/presigned-url
   - 업로드 완료 통지 (OCR 자동 트리거)     ├▶ PUT {presignedUrl}  (S3 직접)
                                            └▶ POST /floor-plans/{id}/commit
                                            │
③ 층 → FLOOR 도면 매핑
   - 각 층이 어떤 FLOOR 타입을 쓰는지       ┌▶ POST /buildings/{id}/floors/{f}/plan
                                            │
④ HOME 도면 업로드 (집 평면 타입별 1개씩)    ┌▶ POST /floor-plans/presigned-url
   - 집 평면 A형·B형·C형 등                ├▶ PUT {presignedUrl}
                                            └▶ POST /floor-plans/{id}/commit
                                            │
⑤ 집 → 도면 + 층 내 위치 매핑
   - FLOOR 도면에서 polygon 클릭            ┌▶ PATCH /homes/{homeId}/plan
   - 어느 호실인지 + 어떤 HOME 타입인지      │  { floorPlanId, zoneId }
   - 둘을 한 번에 저장                      │
                                            │
⑥ RPi 매핑 등록                             ┌▶ POST /homes/{homeId}/rpi
   - 세대별 RPi 기기 연결                   │   (서버가 home-assignment 토픽 발신
   - 서버: home-assignment 토픽 retained    │    → RPi가 자기 home_id 수신)
                                            │
⑦ 화재경보기 등록                            ┌▶ POST /homes/{homeId}/fire-sensor
   - 세대당 1개                              │   (서버가 home-assignment 토픽 발신
   - 서버: home-assignment 토픽 retained    │    → 화재경보기가 자기 home_id 수신)
                                            │
⑧ ESP 노드 일괄 등록
   - 집 도면 위에 여러 ESP 좌표 다 찍고      ┌▶ POST /homes/{homeId}/esp-nodes
     엔터 → 한 번에 등록                    │   { nodes: [{nodeId, espNum, x, y}, ...] }
   - 서버: control/layout 토픽 retained     │   (도면 + ESP 절대좌표 → RPi에 발신)
   - RPi: 분석에 사용할 도면·좌표 로컬 저장  │
                                            │
⑨ Baseline 수집 트리거                       ┌▶ POST /homes/{homeId}/baseline/trigger
   - RPi가 raw CSI 10분 업로드              │   (reason: "INSTALL")
   - GPU 계산 → RPi에 baseline 값 배포      │
                                            │
✅ 완료 — 화재 감지 대기 상태
```

> 💡 **설치 순서가 중요**: ⑤ 도면 매핑 → ⑥ RPi 등록 → ⑦ 화재경보기 등록 → ⑧ ESP 일괄 등록 → ⑨ Baseline.
> 특히 ⑧ ESP 등록은 도면이 매핑되어 있어야 하고, 등록 시 서버가 자동으로 RPi에 layout을 발신함.

> 💡 본 흐름은 **패턴 A (REST 단독)**. WS 구독 없음. 중간 상태 확인은 언제든 `GET /buildings/{id}`로 재조회.

---

### 10.2 평시 관리자 흐름 — 대시보드 대기 상태

```
[화면 진입]
  │
  ▼
┌─────────────────────────────────────────┐
│ ① REST 초기 스냅샷                      │
│    GET /incidents?status=ACTIVE         │
│    → 현재 진행 중 이벤트 리스트         │
└─────────────────────────────────────────┘
  │
  ▼
┌─────────────────────────────────────────┐
│ ② WS 구독 시작                           │
│    SUB /topic/fire-buildings            │
│    → 500ms 주기 전체 리스트 스냅샷 수신 │
└─────────────────────────────────────────┘
  │
  ▼
 활성 이벤트 없으면 빈 리스트 반복 수신
 (화재 발생 시 다음 스냅샷에 새 이벤트 포함되어 도착)
```

---

### 10.3 화재 대응 흐름

```
[자동 트리거 (관리자 개입 없음)]                    [관리자 UI]
─────────────────────────────────────────────────────────────────

화재경보기 자체 감지기 trigger (세대 내부)
  │
  ▼
화재경보기 → MQTT event/firealarm (자체 통신, RPi 아님)
  │
  ▼
서버: 신규 incident 생성 + 건물 전 RPi에
      control/system {FIRE} 방송
  │
  ▼
모든 세대 RPi: occupancy 500ms 스트림 시작
  │
  ▼
WS /topic/fire-buildings 다음 스냅샷 → 새 이벤트 포함
                                                  │
                                                  ▼
                                         관리자 대시보드에 새 건물 표시
                                                  │
                                                  ▼
                                         [건물 클릭] → 상세 화면 진입
                                                  │
                                                  ▼
                                         GET /buildings/{id}
                                         → 도면 + 전체 세대 live 상태
                                                  │
                                                  ▼
                                         WS SUB /topic/buildings/{id}/live
                                         → 500ms 주기 전체 세대 스냅샷
                                                  │
                                                  ▼
                                         FE: 3D 도면 위 재실·위치 시각화
                                                  │
                                                  ▼
                                         구조 완료 판단 → [상황 종료] 버튼
                                                  │
                                                  ▼
                                         POST /incidents/{id}/close
                                                  │
                                                  ▼
                                         서버: 건물 전 세대 STOP_SCAN
                                               /live 채널 push 중단
                                                  │
                                                  ▼
                                         FE: /live 구독 해제
                                             /topic/fire-buildings 다음
                                             스냅샷에서 해당 이벤트 제거
```

---

### 10.4 긴급 구조 (RESCUE) 흐름

```
[관리자 수동 트리거]

관리자: 특정 세대에 RESCUE 모드 시작
  │
  ▼
POST /homes/{homeId}/rescue/start
  │
  │  (서버가 해당 건물에 이미 ACTIVE 이벤트 있으면 409 Conflict 반환)
  │
  ▼
서버: 신규 incident (mode=RESCUE) 생성
      + 대상 세대에만 control/system {RESCUE} 방송
  │
  ▼
대상 RPi: occupancy 500ms 스트림 시작
(다른 세대는 scan 안 함)
  │
  ▼
WS /topic/buildings/{id}/live 구독 → 주기 스냅샷 수신
  │
  │  구조: FIRE와 동일하게 모든 세대 엔트리 포함
  │        단, 대상 세대 외는 liveState: null
  │
  ▼
관리자: 실시간 재실·생존 지표 확인
  │
  ▼
[상황 종료] → POST /incidents/{id}/close
  │
  ▼
대상 세대 STOP_SCAN, /live 채널 종료
```

---

### 10.5 Baseline 재수집 흐름 (관리자 수동)

```
관리자: 특정 세대 Baseline 재수집
  │
  ▼
POST /homes/{homeId}/baseline/trigger  (reason: "MANUAL_RECALIBRATION")
  │
  ▼
서버: MQTT control/system {mode: BASELINE_LEARNING} 하달
  │
  ▼
RPi: WebSocket 연결 → 10분간 raw CSI 업로드
  │
  ▼
서버: RabbitMQ로 GPU에게 계산 작업 enqueue
  │
  ▼
GPU: baseline 계산 완료 → RabbitMQ result
  │
  ▼
서버: MQTT control/baseline (retained) publish
  │
  ▼
RPi: baseline 로컬 저장 완료
  │
  ▼
관리자: GET /homes/{homeId}/baseline 으로 새 버전 확인 가능
```

> 💡 이 흐름 동안 FE에는 별도 실시간 WS 없음. 완료 확인은 REST polling 또는 다음 이벤트 발생 시 정상 동작으로 검증.

---

## [11] 미정 사항 (TBD) / 추후 기능

### 미정 사항

| #   | 항목                                                                                                    |
| --- | ------------------------------------------------------------------------------------------------------- |
| 1   | 인증·권한 체계 전반                                                                                     |
| 2   | 건물 삭제: 연쇄 삭제 vs 소프트 삭제                                                                     |
| 3   | 층 FLOOR 도면 OCR 결과의 `zoneId` 체계 (GPU팀 OCR 응답 스펙 의존)                                       |
| 4   | `confidence` 필드 산출 규칙                                                                             |
| 5   | 푸시 알림 채널 (FCM/SMS 등) 도입 여부                                                                   |
| 6   | 도면 OCR 실패 시 FE 알림 방식 (polling vs WS)                                                           |
| 7   | 패턴 B (REST 초기 + WS 변경분)가 필요한 화면 존재 여부 및 상세 설계                                     |
| 8   | `GET /incidents/{id}` 응답의 `snapshots` 페이지네이션 정책 (1시간 이벤트 ≈ 360개/세대 → size 제한 검토) |

### 추후 기능 (MVP 밖)

| #   | 항목                                                                                                  |
| --- | ----------------------------------------------------------------------------------------------------- |
| F1  | **도면 재업로드** — 같은 `(buildingId, category, typeCode)` 조합의 도면을 덮어쓰기/버전 관리하는 기능 |
| F2  | OCR 기반 호실 번호 자동 라벨링 (현재는 관리자 수동 매핑)                                              |

### 확정된 결정

| #   | 항목                     | 값                                                              |
| --- | ------------------------ | --------------------------------------------------------------- |
| ✅  | Raw CSI TTL              | 30일                                                            |
| ✅  | WS 주기 스냅샷 push 주기 | 500ms                                                           |
| ✅  | 호실 위치 매핑 방식      | 관리자 수동 매핑 (`PATCH /homes/{homeId}/plan`의 `zoneId` 필드) |

---

_이 문서는 진화합니다. API 계약이 바뀌면 해당 섹션을 즉시 갱신하세요._
