# HERE:O — DB 스키마 설계

이 문서는 HERE:O 백엔드의 **PostgreSQL + MongoDB 이중 저장소** 구조와 각 테이블/컬렉션의 스키마를 정의합니다.

---

## [0] 저장소 역할 분담

| 저장소 | 책임 | 이유 |
|---|---|---|
| **PostgreSQL** | 구조화 메타·관계형 이력 (건물/층/세대/기기/이벤트/baseline 메타) | 관계 무결성, 트랜잭션, 관계형 조회 |
| **MongoDB** | 대용량·중첩 깊은 JSON (도면 polygon / raw CSI / baseline 값 본체) | 스키마 유연성, 큰 문서 저장 |
| **S3** | 원본 바이너리 (도면 이미지) | 대용량 정적 자산, presigned URL |

### 교차 참조 규칙

- PG 레코드가 MongoDB 문서를 참조할 때: **PG 컬럼에 Mongo `_id` 저장**
- PG 레코드가 S3 오브젝트를 참조할 때: **PG 컬럼에 S3 key 저장**

---

## [1] PostgreSQL ERD (개요)

```
building ──┬── floor ────────── (floor_plan_id FK → floor_plan, category=FLOOR)
           │
           └── home ───────┬── rpi_device (1:1)
                           ├── fire_sensor (1:1)
                           ├── esp_node (1:N)
                           ├── baseline (1:N) ──── (→ MongoDB baseline_values)
                           └── (home_plan_id FK → floor_plan, category=HOME)

building ── floor_plan (1:N) ──── (→ MongoDB floor_plans)

incident ──┬── origin_home_id → home (N:1)
           └── incident_occupancy_snapshot (1:N)
```

### 핵심 관계 해설

- **도면은 건물 단위로 공유**: 하나의 `floor_plan` 레코드가 여러 `floor` 또는 여러 `home`에서 참조됨
- **FLOOR 도면**: `floor.floor_plan_id` 로 특정 층이 참조
- **HOME 도면**: `home.home_plan_id` 로 특정 집이 참조

---

## [2] PostgreSQL 테이블 스키마

### 2.1 `building`

| 컬럼 | 타입 | 제약 | 설명 |
|---|---|---|---|
| `building_id` | BIGSERIAL | PK | 내부 PK |
| `name` | VARCHAR(200) | NOT NULL | 건물명 |
| `address` | VARCHAR(500) | NOT NULL | 주소 |
| `floor_count` | INTEGER | NOT NULL, CHECK (`> 0`) | 총 층 수 |
| `created_at` | TIMESTAMPTZ | NOT NULL, DEFAULT NOW() | |
| `deleted_at` | TIMESTAMPTZ | NULL | 소프트 삭제 |

```sql
CREATE TABLE building (
    building_id     BIGSERIAL PRIMARY KEY,
    name            VARCHAR(200) NOT NULL,
    address         VARCHAR(500) NOT NULL,
    floor_count     INTEGER NOT NULL CHECK (floor_count > 0),
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    deleted_at      TIMESTAMPTZ
);

CREATE INDEX idx_building_name ON building USING gin (name gin_trgm_ops);
CREATE INDEX idx_building_address ON building USING gin (address gin_trgm_ops);
-- trigram 인덱스는 건물 검색(부분 문자열 매칭) 용도. pg_trgm extension 필요.
```

---

### 2.2 `floor`

각 층은 **0 또는 1개의 FLOOR 도면**을 참조.

| 컬럼 | 타입 | 제약 | 설명 |
|---|---|---|---|
| `building_id` | BIGINT | FK → `building`, NOT NULL | PK 일부 |
| `floor_number` | INTEGER | NOT NULL | PK 일부 |
| `floor_plan_id` | BIGINT | FK → `floor_plan`, NULL | 미매핑 시 NULL |
| `created_at` | TIMESTAMPTZ | NOT NULL, DEFAULT NOW() | |

```sql
CREATE TABLE floor (
    building_id     BIGINT NOT NULL REFERENCES building(building_id) ON DELETE CASCADE,
    floor_number    INTEGER NOT NULL,
    floor_plan_id   BIGINT REFERENCES floor_plan(floor_plan_id),
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (building_id, floor_number)
);

CREATE INDEX idx_floor_plan_id ON floor (floor_plan_id);
```

> ⚠️ `floor_plan_id`는 반드시 `category='FLOOR'`인 레코드여야 함. FK 제약으론 강제 불가 → **애플리케이션 레벨 검증** 또는 트리거.

---

### 2.3 `home` (세대)

건물 등록 시 **서버가 자동 생성**.

| 컬럼 | 타입 | 제약 | 설명 |
|---|---|---|---|
| `home_id` | VARCHAR(50) | PK | `"HOME-101-1201"` 형식 (`HOME-{buildingId}-{floor02d}{seq02d}`) |
| `building_id` | BIGINT | FK → `building`, NOT NULL | |
| `floor_number` | INTEGER | NOT NULL | |
| `home_seq` | INTEGER | NOT NULL | 층 내 순번 (1, 2, 3, ...) |
| `home_number` | VARCHAR(20) | NOT NULL | UI 라벨 (`"1201호"`) |
| `home_plan_id` | BIGINT | FK → `floor_plan`, NULL | HOME 도면 매핑 (미매핑 시 NULL) |
| `floor_plan_zone_id` | VARCHAR(50) | NULL | 소속 층 FLOOR 도면 내 polygon zone 식별자 (미매핑 시 NULL) |
| `created_at` | TIMESTAMPTZ | NOT NULL, DEFAULT NOW() | |
| `deleted_at` | TIMESTAMPTZ | NULL | 소프트 삭제 |

```sql
CREATE TABLE home (
    home_id             VARCHAR(50) PRIMARY KEY,
    building_id         BIGINT NOT NULL REFERENCES building(building_id),
    floor_number        INTEGER NOT NULL,
    home_seq            INTEGER NOT NULL,
    home_number         VARCHAR(20) NOT NULL,
    home_plan_id        BIGINT REFERENCES floor_plan(floor_plan_id),
    floor_plan_zone_id  VARCHAR(50),
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    deleted_at          TIMESTAMPTZ,
    CONSTRAINT fk_home_floor FOREIGN KEY (building_id, floor_number)
        REFERENCES floor(building_id, floor_number),
    CONSTRAINT uq_home_building_floor_seq UNIQUE (building_id, floor_number, home_seq)
);

CREATE INDEX idx_home_building ON home (building_id);
CREATE INDEX idx_home_building_floor ON home (building_id, floor_number);
CREATE INDEX idx_home_plan_id ON home (home_plan_id);
```

> 💡 `floor_plan_zone_id`는 **관리자 수동 매핑** 결과. `PATCH /homes/{homeId}/plan`의 `zoneId` 필드로 설정.
> 해당 호실이 소속 층의 FLOOR 도면(floor.floor_plan_id) 내 어떤 polygon zone에 해당하는지를 지정.

> 💡 `home_id`를 string PK로 쓴 이유: 디바이스 MQTT 토픽 `{home_id}`와 동일 값.
> ⚠️ `home_plan_id`는 반드시 `category='HOME'`인 레코드여야 함 (앱 레벨 검증).

**`home_id` 자동 생성 규칙** (건물 등록 시 서버 수행)
- 형식: `HOME-{buildingId}-{floor02d}{seq02d}`
- 예: building_id=101, 12층 3호 → `HOME-101-1203`
- `home_number` 기본값: `{floor}{seq02d}호` (예: `"1203호"`)

---

### 2.4 `rpi_device`

| 컬럼 | 타입 | 제약 | 설명 |
|---|---|---|---|
| `rpi_device_id` | VARCHAR(100) | PK | `"RPI-MAC-..."` |
| `home_id` | VARCHAR(50) | FK → `home`, UNIQUE, NOT NULL | 세대당 1대 |
| `registered_at` | TIMESTAMPTZ | NOT NULL, DEFAULT NOW() | |
| `last_seen_at` | TIMESTAMPTZ | NULL | healthcheck 최종 수신 시각 |

```sql
CREATE TABLE rpi_device (
    rpi_device_id   VARCHAR(100) PRIMARY KEY,
    home_id         VARCHAR(50) NOT NULL UNIQUE REFERENCES home(home_id),
    registered_at   TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    last_seen_at    TIMESTAMPTZ
);
```

---

### 2.5 `fire_sensor`

화재경보기. 자체 MQTT 통신 디바이스. 세대당 1개.

| 컬럼 | 타입 | 제약 | 설명 |
|---|---|---|---|
| `serial_number` | VARCHAR(100) | PK | `"FS-7F12-9933"` 형식 |
| `home_id` | VARCHAR(50) | FK → `home`, UNIQUE, NOT NULL | 세대당 1대 |
| `registered_at` | TIMESTAMPTZ | NOT NULL, DEFAULT NOW() | |
| `last_seen_at` | TIMESTAMPTZ | NULL | (옵션) 최근 통신 기록 |

```sql
CREATE TABLE fire_sensor (
    serial_number   VARCHAR(100) PRIMARY KEY,
    home_id         VARCHAR(50) NOT NULL UNIQUE REFERENCES home(home_id),
    registered_at   TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    last_seen_at    TIMESTAMPTZ
);
```

> 💡 **등록 시 흐름**: `POST /homes/{homeId}/fire-sensor` → DB INSERT → MQTT `hereo/device/{serial}/home-assignment` retained 발신 → 화재경보기가 자기 home_id 수신.

---

### 2.6 `esp_node`

| 컬럼 | 타입 | 제약 | 설명 |
|---|---|---|---|
| `home_id` | VARCHAR(50) | PK 일부, FK → `home`, NOT NULL | |
| `esp_num` | INTEGER | PK 일부, NOT NULL | 디바이스가 MQTT로 보내는 숫자 ID. 세대 내 고유 |
| `x` | NUMERIC(10, 4) | NOT NULL | HOME 도면 컨테이너 기준 정규화 x (0~1, Sprint 6) |
| `y` | NUMERIC(10, 4) | NOT NULL | HOME 도면 컨테이너 기준 정규화 y (0~1, Sprint 6) |
| `registered_at` | TIMESTAMPTZ | NOT NULL, DEFAULT NOW() | |
| `updated_at` | TIMESTAMPTZ | NOT NULL, DEFAULT NOW() | 좌표 수정 시 갱신 |
| `last_seen_at` | TIMESTAMPTZ | NULL | occupancy `alive_node` 최종 포함 시각 |

```sql
CREATE TABLE esp_node (
    home_id         VARCHAR(50) NOT NULL REFERENCES home(home_id),
    esp_num         INTEGER NOT NULL,
    x               NUMERIC(10, 4) NOT NULL,
    y               NUMERIC(10, 4) NOT NULL,
    registered_at   TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    last_seen_at    TIMESTAMPTZ,
    PRIMARY KEY (home_id, esp_num)
);

CREATE INDEX idx_esp_node_home ON esp_node (home_id);
```

> 💡 **핵심**: 디바이스는 `alive_node: [1, 3, 4]` (정수) 로 송신, FE는 `(home_id, espNum)` 조합으로 식별. 서버는 PK 조회로 좌표·last_seen 등 enrichment.

---

### 2.7 `floor_plan`

**건물 단위로 공유**되는 도면 레코드. FLOOR / HOME 카테고리 구분.

| 컬럼 | 타입 | 제약 | 설명 |
|---|---|---|---|
| `floor_plan_id` | BIGSERIAL | PK | |
| `building_id` | BIGINT | FK → `building`, NOT NULL | |
| `category` | VARCHAR(10) | NOT NULL, CHECK (`FLOOR`/`HOME`) | |
| `type_code` | VARCHAR(20) | NOT NULL | 하위 타입 코드 (`"A"`, `"B"` ...) |
| `s3_image_key` | VARCHAR(500) | NOT NULL | S3 원본 이미지 키 |
| `mongo_doc_id` | VARCHAR(100) | NULL | MongoDB `floor_plans._id` |
| `ocr_status` | VARCHAR(30) | NOT NULL, CHECK | `PENDING_UPLOAD`/`PROCESSING`/`DONE`/`FAILED` |
| `created_at` | TIMESTAMPTZ | NOT NULL, DEFAULT NOW() | |
| `updated_at` | TIMESTAMPTZ | NOT NULL, DEFAULT NOW() | |

```sql
CREATE TABLE floor_plan (
    floor_plan_id   BIGSERIAL PRIMARY KEY,
    building_id     BIGINT NOT NULL REFERENCES building(building_id),
    category        VARCHAR(10) NOT NULL CHECK (category IN ('FLOOR', 'HOME')),
    type_code       VARCHAR(20) NOT NULL,
    s3_image_key    VARCHAR(500) NOT NULL,
    mongo_doc_id    VARCHAR(100),
    ocr_status      VARCHAR(30) NOT NULL
                      CHECK (ocr_status IN ('PENDING_UPLOAD', 'PROCESSING', 'DONE', 'FAILED')),
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_floor_plan_building_category_type
        UNIQUE (building_id, category, type_code)
);

CREATE INDEX idx_floor_plan_building ON floor_plan (building_id);
CREATE INDEX idx_floor_plan_category ON floor_plan (building_id, category);
```

### `planRef` 도출 규칙 (애플리케이션 레벨)

```
planRef = (category == 'FLOOR' ? 'FP' : 'HP') + '-' + building_id + '-' + type_code
예) FP-101-A, FP-101-B, HP-101-A, HP-101-B
```

> 💡 `planRef`는 DB에 저장하지 않음. 항상 `building_id + category + type_code`로 계산해서 API 응답에 포함.

---

### 2.8 `baseline`

| 컬럼 | 타입 | 제약 | 설명 |
|---|---|---|---|
| `baseline_id` | BIGSERIAL | PK | |
| `home_id` | VARCHAR(50) | FK → `home`, NOT NULL | |
| `baseline_version` | INTEGER | NOT NULL | 세대 내 단조증가 |
| `session_id` | UUID | NOT NULL | WebSocket 업로드 세션 ID |
| `trigger_reason` | VARCHAR(30) | NOT NULL, CHECK (`INSTALL`/`MANUAL_RECALIBRATION`) | |
| `status` | VARCHAR(20) | NOT NULL, CHECK (`ACTIVE`/`SUPERSEDED`/`FAILED`) | |
| `n_links` | INTEGER | NOT NULL | |
| `n_subcarriers` | INTEGER | NOT NULL | |
| `n_modes` | INTEGER | NOT NULL | |
| `variance_explained` | NUMERIC(6, 4) | NULL | |
| `baseline_eigenvalue_count` | INTEGER | NULL | |
| `mongo_doc_id` | VARCHAR(100) | NULL | MongoDB `baseline_values._id` |
| `calibrated_at` | TIMESTAMPTZ | NULL | |
| `triggered_at` | TIMESTAMPTZ | NOT NULL, DEFAULT NOW() | |

```sql
CREATE TABLE baseline (
    baseline_id                 BIGSERIAL PRIMARY KEY,
    home_id                     VARCHAR(50) NOT NULL REFERENCES home(home_id),
    baseline_version            INTEGER NOT NULL,
    session_id                  UUID NOT NULL,
    trigger_reason              VARCHAR(30) NOT NULL
                                  CHECK (trigger_reason IN ('INSTALL', 'MANUAL_RECALIBRATION')),
    status                      VARCHAR(20) NOT NULL
                                  CHECK (status IN ('ACTIVE', 'SUPERSEDED', 'FAILED')),
    n_links                     INTEGER NOT NULL,
    n_subcarriers               INTEGER NOT NULL,
    n_modes                     INTEGER NOT NULL,
    variance_explained          NUMERIC(6, 4),
    baseline_eigenvalue_count   INTEGER,
    mongo_doc_id                VARCHAR(100),
    calibrated_at               TIMESTAMPTZ,
    triggered_at                TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_baseline_home_version UNIQUE (home_id, baseline_version)
);
CREATE INDEX idx_baseline_home_status ON baseline (home_id, status);
CREATE UNIQUE INDEX uq_baseline_active_home
    ON baseline (home_id) WHERE status = 'ACTIVE';
```

---

### 2.9 `incident`

| 컬럼 | 타입 | 제약 | 설명 |
|---|---|---|---|
| `incident_id` | BIGSERIAL | PK | |
| `building_id` | BIGINT | FK → `building`, NOT NULL | |
| `origin_home_id` | VARCHAR(50) | FK → `home`, NOT NULL | FIRE: 발화점 / RESCUE: 대상 세대 |
| `mode` | VARCHAR(20) | NOT NULL, CHECK (`FIRE`/`RESCUE`) | |
| `status` | VARCHAR(20) | NOT NULL, CHECK (`ACTIVE`/`CLOSED`) | |
| `started_at` | TIMESTAMPTZ | NOT NULL, DEFAULT NOW() | |
| `ended_at` | TIMESTAMPTZ | NULL | |
| `ended_by` | VARCHAR(100) | NULL | 종료자 (인증 도입 시) |
| `signal_loss` | BOOLEAN | NOT NULL, DEFAULT FALSE | |

```sql
CREATE TABLE incident (
    incident_id     BIGSERIAL PRIMARY KEY,
    building_id     BIGINT NOT NULL REFERENCES building(building_id),
    origin_home_id  VARCHAR(50) NOT NULL REFERENCES home(home_id),
    mode            VARCHAR(20) NOT NULL CHECK (mode IN ('FIRE', 'RESCUE')),
    status          VARCHAR(20) NOT NULL CHECK (status IN ('ACTIVE', 'CLOSED')),
    started_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    ended_at        TIMESTAMPTZ,
    ended_by        VARCHAR(100),
    signal_loss     BOOLEAN NOT NULL DEFAULT FALSE
);

CREATE INDEX idx_incident_building_status ON incident (building_id, status);
CREATE INDEX idx_incident_status_started ON incident (status, started_at DESC);
CREATE INDEX idx_incident_origin_home ON incident (origin_home_id);
-- 건물당 ACTIVE incident 1개 보장 (FIRE/RESCUE 무관)
CREATE UNIQUE INDEX uq_incident_active_per_building
    ON incident (building_id) WHERE status = 'ACTIVE';
```

> 💡 **`origin_home_id` 의미**:
> - FIRE: firealarm을 최초로 송신한 세대 (RPi 동작 규칙상 건물당 1개로 고정)
> - RESCUE: 관리자가 대상으로 지정한 세대

---

### 2.10 `incident_occupancy_snapshot`

이벤트 진행 중 **10초 주기**로 세대별 occupancy 저장. 사후 리포트용.

| 컬럼 | 타입 | 제약 | 설명 |
|---|---|---|---|
| `snapshot_id` | BIGSERIAL | PK | |
| `incident_id` | BIGINT | FK → `incident`, NOT NULL | |
| `home_id` | VARCHAR(50) | FK → `home`, NOT NULL | |
| `snapshot_at` | TIMESTAMPTZ | NOT NULL | |
| `person_count` | INTEGER | NOT NULL | |
| `vital_status` | VARCHAR(20) | NOT NULL, CHECK (`STABLE`/`WEAK`/`NONE`/`UNKNOWN`) | |
| `person_positions` | JSONB | NOT NULL | `[{zoneId, label, x, y, confidence}]` — `x`, `y` 는 HOME 도면 컨테이너 기준 정규화 (0~1, Sprint 6) |
| `alive_node_esp_nums` | INTEGER[] | NOT NULL | 디바이스 원본 `alive_node` |

```sql
CREATE TABLE incident_occupancy_snapshot (
    snapshot_id             BIGSERIAL PRIMARY KEY,
    incident_id             BIGINT NOT NULL REFERENCES incident(incident_id) ON DELETE CASCADE,
    home_id                 VARCHAR(50) NOT NULL REFERENCES home(home_id),
    snapshot_at             TIMESTAMPTZ NOT NULL,
    person_count            INTEGER NOT NULL,
    vital_status            VARCHAR(20) NOT NULL
                              CHECK (vital_status IN ('STABLE', 'WEAK', 'NONE', 'UNKNOWN')),
    person_positions        JSONB NOT NULL,
    alive_node_esp_nums     INTEGER[] NOT NULL
);
CREATE INDEX idx_snapshot_incident_home_time
    ON incident_occupancy_snapshot (incident_id, home_id, snapshot_at);
```

---

## [3] MongoDB 컬렉션

### 3.1 `floor_plans`

건물 단위 공유 도면. `(buildingId, category, typeCode)` 유일.

```js
{
  _id: "floor_plans/5f2a1b8c3d0000",
  floorPlanId: 401,               // PG floor_plan.floor_plan_id
  buildingId: 101,
  category: "FLOOR",              // "FLOOR" | "HOME"
  typeCode: "B",
  polygonJson: {
    /* OCR 결과 — STR(구조: door/window/wall) + SPA(공간: living_room/bedroom/...) */
    STR: { polygons: [...] },
    SPA: { polygons: [...] }
  },
  createdAt: ISODate("2026-04-22T10:02:15Z"),
  updatedAt: ISODate("2026-04-22T10:02:15Z")
}
```

**인덱스**
- `{ floorPlanId: 1 }` (unique)
- `{ buildingId: 1, category: 1, typeCode: 1 }` (unique)

---

### 3.2 `baseline_values`

Baseline 값 본체. PG `baseline.mongo_doc_id`가 참조.

```js
{
  _id: ObjectId("65f2..."),
  homeId: "HOME-101-1201",
  baselineVersion: 3,
  sessionId: "a3f2c1d8-...",
  calibratedAt: ISODate("2026-04-22T20:05:17Z"),
  nLinks: 6,
  nSubcarriers: 56,
  nModes: 3,
  meanAmplitude: [
    [12.3, 15.1, 11.8, /* ... */],
    /* ... 6 links */
  ],
  environmentalModes: [
    [0.14, 0.22, 0.08, /* ... */],
    /* ... 3 modes */
  ],
  modeEnergies: [0.452, 0.231, 0.178],
  varianceExplained: 0.861,
  baselineEigenvalueCount: 7
}
```

**인덱스**
- `{ homeId: 1, baselineVersion: -1 }`
- `{ sessionId: 1 }` (unique)

> 💡 크기: 6×56 + 3×56 double ≈ 5KB. 문서당 수 KB.

---

### 3.3 `raw_csi_chunks`

Baseline 학습용 raw CSI 원본.

```js
{
  _id: ObjectId("65f3..."),
  sessionId: "a3f2c1d8-...",
  homeId: "HOME-101-1201",
  trigger: "INSTALL",
  nNodes: 4,
  nAntennas: 1,
  nSubcarriers: 56,
  samplingRateHz: 20.0,
  expectedFrames: 12000,
  totalFramesReceived: 12000,
  startedAt: ISODate("2026-04-22T19:30:00Z"),
  endedAt: ISODate("2026-04-22T19:40:00Z"),
  frames: [
    {
      espNum: 1,
      sequence: 10234,
      freqMhz: 2412,
      rssi: -45,
      noiseFloor: -90,
      iq: [12, -4, 15, 8, /* ... 112 bytes */],
      timestamp: ISODate("2026-04-22T19:30:00.153Z")
    }
    /* ... 12000 frames */
  ]
}
```

> ⚠️ **16MB 문서 한도 주의**
> 12,000 frames × (~120 bytes I/Q + 메타) ≈ 1.5–3 MB. 단일 문서 수용 가능.
> 서브캐리어/안테나 수 증가 시 한도 초과 → **GridFS** 또는 **프레임별 개별 문서**로 전환.

**TTL 정책**: baseline 계산 완료 후 **30일** 경과 시 자동 삭제

**인덱스**
- `{ sessionId: 1 }` (unique)
- `{ homeId: 1, startedAt: -1 }`
- `{ endedAt: 1 }` (TTL)

---

## [4] 주요 조회 패턴 → 인덱스

| 조회 패턴 | 대상 | 인덱스 |
|---|---|---|
| 건물 검색 (name/address like) | `building` | gin trigram |
| 관리자 메인 (ACTIVE 이벤트) | `incident` | `(status, started_at DESC)` |
| 건물 상세 (층·세대 펼치기) | `home`, `floor` | `(building_id, floor_number)` |
| 도면 조회 (카테고리별) | `floor_plan` | `(building_id, category, type_code)` unique |
| 이벤트 타임라인 | `incident_occupancy_snapshot` | `(incident_id, home_id, snapshot_at)` |
| 세대 baseline 최신 | `baseline` | `(home_id, status)` partial unique on ACTIVE |

---

## [5] 필수 PostgreSQL 확장

```sql
CREATE EXTENSION IF NOT EXISTS pg_trgm;   -- 건물 이름/주소 부분 문자열 검색
CREATE EXTENSION IF NOT EXISTS "uuid-ossp"; -- session_id UUID 생성 (선택)
```

---

## [6] 데이터 라이프사이클

| 데이터 | 생성 | 갱신 | 삭제 |
|---|---|---|---|
| 건물 | 관리자 등록 시 → `floor` × N, `home` × M 자동 생성 | 관리자 수정 시 | 소프트 삭제 (`deleted_at`) |
| 도면 (PG + Mongo) | presigned + commit + OCR 완료 시 | 재업로드는 **v2+ 추후 기능** (MVP 불필요) | 명시적 삭제 (미정) |
| FLOOR/HOME 매핑 | 층/집에 도면 지정 API 호출 시 | 덮어쓰기 | — |
| Baseline (PG + Mongo) | 수집 완료 시 | 신규 ACTIVE 생성 시 기존을 SUPERSEDED | 보존 |
| Raw CSI (Mongo) | WebSocket 세션 종료 시 | — | **TTL 30일** |
| Incident | firealarm / rescue 시작 | 상태 변경 (ACTIVE → CLOSED) | 보존 |
| Occupancy snapshot | 이벤트 진행 중 10초 주기 | — | **TTL 정책 필요** *(미정)* |

---

## [7] 건물 등록 트랜잭션 (참고)

POST /buildings 처리 시 **하나의 트랜잭션**으로 묶어야 하는 작업:

```sql
BEGIN;

-- 1) building 레코드
INSERT INTO building (name, address, floor_count) VALUES (...);
-- building_id 획득 (예: 101)

-- 2) floor 레코드 N개 (floor_plan_id = NULL, 미매핑 상태)
INSERT INTO floor (building_id, floor_number) VALUES (?, 1), (?, 2), ...;

-- 3) home 레코드 M개 (home_plan_id = NULL, 미매핑 상태)
--    home_id = 'HOME-{buildingId}-{floor:02d}{seq:02d}' 형식
INSERT INTO home (home_id, building_id, floor_number, home_seq, home_number)
VALUES
  ('HOME-101-0101', 101, 1, 1, '101호'),
  ('HOME-101-0102', 101, 1, 2, '102호'),
  ...;

COMMIT;
```

---

## [8] 미정 사항 / 추후 기능

### 미정 사항
| # | 항목 | 영향 |
|---|---|---|
| 1 | 건물/세대 삭제: 소프트 vs 하드 | [2.1] [2.3] |
| 2 | Occupancy snapshot 보존 기간 | [2.10] |
| 3 | Baseline 실패 시 PG에 FAILED 레코드 남길지 | [2.7] |
| 4 | `ended_by` 참조 사용자 테이블 설계 (인증 도입 시) | [2.8] |
| 5 | 층 FLOOR 도면 OCR 결과의 `zoneId` 체계 (GPU팀 OCR 응답 스펙 의존) | [2.3] `floor_plan_zone_id` |

### 추후 기능 (MVP 밖)
| # | 항목 |
|---|---|
| F1 | **도면 재업로드** — 같은 `(buildingId, category, typeCode)` 조합의 도면을 덮어쓰기/버전 관리 |
| F2 | OCR 기반 호실 번호 자동 라벨링 |

### ✅ 확정된 결정
| 항목 | 값 |
|---|---|
| Raw CSI TTL | 30일 |
| WS 주기 스냅샷 push 주기 | 500ms |
| 호실 위치 매핑 방식 | 관리자 수동 매핑 (`home.floor_plan_zone_id` 컬럼 + API) |
| `homeId` 생성 포맷 | `HOME-{buildingId}-{floor02d}{seq02d}` (예: `HOME-101-1201`) |
| Incident 동시성 | 건물당 ACTIVE 1개 (FIRE/RESCUE 무관) |

---

## [9] 전체 DDL (마이그레이션 베이스)

> ⚠️ **생성 순서 중요** (FK 의존 순): **building → floor_plan → floor → home → rpi_device / fire_sensor / esp_node / baseline → incident → incident_occupancy_snapshot**
> `floor_plan`은 `building`을 참조하고, `floor`/`home`은 `floor_plan`을 참조하므로 위 순서를 지킬 것.

```sql
-- Extensions
CREATE EXTENSION IF NOT EXISTS pg_trgm;

-- =========================================
-- building
-- =========================================
CREATE TABLE building (
    building_id     BIGSERIAL PRIMARY KEY,
    name            VARCHAR(200) NOT NULL,
    address         VARCHAR(500) NOT NULL,
    floor_count     INTEGER NOT NULL CHECK (floor_count > 0),
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    deleted_at      TIMESTAMPTZ
);
CREATE INDEX idx_building_name ON building USING gin (name gin_trgm_ops);
CREATE INDEX idx_building_address ON building USING gin (address gin_trgm_ops);

-- =========================================
-- floor_plan
-- =========================================
CREATE TABLE floor_plan (
    floor_plan_id   BIGSERIAL PRIMARY KEY,
    building_id     BIGINT NOT NULL REFERENCES building(building_id),
    category        VARCHAR(10) NOT NULL CHECK (category IN ('FLOOR', 'HOME')),
    type_code       VARCHAR(20) NOT NULL,
    s3_image_key    VARCHAR(500) NOT NULL,
    mongo_doc_id    VARCHAR(100),
    ocr_status      VARCHAR(30) NOT NULL
                      CHECK (ocr_status IN ('PENDING_UPLOAD', 'PROCESSING', 'DONE', 'FAILED')),
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_floor_plan_building_category_type
        UNIQUE (building_id, category, type_code)
);
CREATE INDEX idx_floor_plan_building ON floor_plan (building_id);
CREATE INDEX idx_floor_plan_category ON floor_plan (building_id, category);

-- =========================================
-- floor
-- =========================================
CREATE TABLE floor (
    building_id     BIGINT NOT NULL REFERENCES building(building_id) ON DELETE CASCADE,
    floor_number    INTEGER NOT NULL,
    floor_plan_id   BIGINT REFERENCES floor_plan(floor_plan_id),
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (building_id, floor_number)
);
CREATE INDEX idx_floor_plan_id ON floor (floor_plan_id);

-- =========================================
-- home
-- =========================================
CREATE TABLE home (
    home_id             VARCHAR(50) PRIMARY KEY,
    building_id         BIGINT NOT NULL REFERENCES building(building_id),
    floor_number        INTEGER NOT NULL,
    home_seq            INTEGER NOT NULL,
    home_number         VARCHAR(20) NOT NULL,
    home_plan_id        BIGINT REFERENCES floor_plan(floor_plan_id),
    floor_plan_zone_id  VARCHAR(50),
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    deleted_at          TIMESTAMPTZ,
    CONSTRAINT fk_home_floor FOREIGN KEY (building_id, floor_number)
        REFERENCES floor(building_id, floor_number),
    CONSTRAINT uq_home_building_floor_seq UNIQUE (building_id, floor_number, home_seq)
);
CREATE INDEX idx_home_building ON home (building_id);
CREATE INDEX idx_home_building_floor ON home (building_id, floor_number);
CREATE INDEX idx_home_plan_id ON home (home_plan_id);

-- =========================================
-- rpi_device
-- =========================================
CREATE TABLE rpi_device (
    rpi_device_id   VARCHAR(100) PRIMARY KEY,
    home_id         VARCHAR(50) NOT NULL UNIQUE REFERENCES home(home_id),
    registered_at   TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    last_seen_at    TIMESTAMPTZ
);

-- =========================================
-- fire_sensor
-- =========================================
CREATE TABLE fire_sensor (
    serial_number   VARCHAR(100) PRIMARY KEY,
    home_id         VARCHAR(50) NOT NULL UNIQUE REFERENCES home(home_id),
    registered_at   TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    last_seen_at    TIMESTAMPTZ
);

-- =========================================
-- esp_node
-- =========================================
CREATE TABLE esp_node (
    home_id         VARCHAR(50) NOT NULL REFERENCES home(home_id),
    esp_num         INTEGER NOT NULL,
    x               NUMERIC(10, 4) NOT NULL,
    y               NUMERIC(10, 4) NOT NULL,
    registered_at   TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    last_seen_at    TIMESTAMPTZ,
    PRIMARY KEY (home_id, esp_num)
);
CREATE INDEX idx_esp_node_home ON esp_node (home_id);

-- =========================================
-- baseline
-- =========================================
CREATE TABLE baseline (
    baseline_id                 BIGSERIAL PRIMARY KEY,
    home_id                     VARCHAR(50) NOT NULL REFERENCES home(home_id),
    baseline_version            INTEGER NOT NULL,
    session_id                  UUID NOT NULL,
    trigger_reason              VARCHAR(30) NOT NULL
                                  CHECK (trigger_reason IN ('INSTALL', 'MANUAL_RECALIBRATION')),
    status                      VARCHAR(20) NOT NULL
                                  CHECK (status IN ('ACTIVE', 'SUPERSEDED', 'FAILED')),
    n_links                     INTEGER NOT NULL,
    n_subcarriers               INTEGER NOT NULL,
    n_modes                     INTEGER NOT NULL,
    variance_explained          NUMERIC(6, 4),
    baseline_eigenvalue_count   INTEGER,
    mongo_doc_id                VARCHAR(100),
    calibrated_at               TIMESTAMPTZ,
    triggered_at                TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_baseline_home_version UNIQUE (home_id, baseline_version)
);
CREATE INDEX idx_baseline_home_status ON baseline (home_id, status);
CREATE UNIQUE INDEX uq_baseline_active_home
    ON baseline (home_id) WHERE status = 'ACTIVE';

-- =========================================
-- incident
-- =========================================
CREATE TABLE incident (
    incident_id     BIGSERIAL PRIMARY KEY,
    building_id     BIGINT NOT NULL REFERENCES building(building_id),
    origin_home_id  VARCHAR(50) NOT NULL REFERENCES home(home_id),
    mode            VARCHAR(20) NOT NULL CHECK (mode IN ('FIRE', 'RESCUE')),
    status          VARCHAR(20) NOT NULL CHECK (status IN ('ACTIVE', 'CLOSED')),
    started_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    ended_at        TIMESTAMPTZ,
    ended_by        VARCHAR(100),
    signal_loss     BOOLEAN NOT NULL DEFAULT FALSE
);
CREATE INDEX idx_incident_building_status ON incident (building_id, status);
CREATE INDEX idx_incident_status_started ON incident (status, started_at DESC);
CREATE INDEX idx_incident_origin_home ON incident (origin_home_id);
-- 건물당 ACTIVE incident 1개 보장 (FIRE/RESCUE 무관)
CREATE UNIQUE INDEX uq_incident_active_per_building
    ON incident (building_id) WHERE status = 'ACTIVE';

-- =========================================
-- incident_occupancy_snapshot
-- =========================================
CREATE TABLE incident_occupancy_snapshot (
    snapshot_id             BIGSERIAL PRIMARY KEY,
    incident_id             BIGINT NOT NULL REFERENCES incident(incident_id) ON DELETE CASCADE,
    home_id                 VARCHAR(50) NOT NULL REFERENCES home(home_id),
    snapshot_at             TIMESTAMPTZ NOT NULL,
    person_count            INTEGER NOT NULL,
    vital_status            VARCHAR(20) NOT NULL
                              CHECK (vital_status IN ('STABLE', 'WEAK', 'NONE', 'UNKNOWN')),
    person_positions        JSONB NOT NULL,
    alive_node_esp_nums     INTEGER[] NOT NULL
);
CREATE INDEX idx_snapshot_incident_home_time
    ON incident_occupancy_snapshot (incident_id, home_id, snapshot_at);
```

---

*이 문서는 진화합니다. 스키마가 바뀌면 해당 섹션을 즉시 갱신하고 마이그레이션 파일을 작성하세요.*
