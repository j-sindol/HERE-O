# Phase 3-6: 데이터 설계 ERD v2

> **상태**: v2 확정 (04/13) — D13~D19 기반
> **이전 버전**: `phase3-6-데이터설계.md` (v1, 04/08 — supersede됨)
> **상위 문서**: `../planning/STRATEGY_RESET_v2.md` / `../planning/01-기획/PRD_v2.md`

---

## 1. v1에서 제거·변경된 컬럼

| v1 엔티티·컬럼 | 처리 |
|---|---|
| `DETECTION_EVENT.breathing_bpm` | 제거 (MVP 비목표) |
| `DETECTION_EVENT.breathing_confidence` | 제거 |
| `DETECTION_EVENT.triage` | 제거 (의료 triage 아님) |
| `DETECTION_EVENT.person_id` | 제거 (개인 식별 비목표) |
| `CSI_LOG` | 수정: 순환 10초 ring buffer로 제한 (P5 Data Minimization) |

---

## 2. 전체 ERD

```mermaid
erDiagram
    SESSION ||--o{ MODULE_STATUS : has
    SESSION ||--o{ BASELINE_FRAME : has
    SESSION ||--o{ RESIDUAL_METRIC : has
    SESSION ||--o{ FINGERPRINT_SNAPSHOT : has
    SESSION ||--o{ DISASTER_EVENT : has
    SESSION ||--o{ ACCESS_LOG : has
    DISASTER_EVENT ||--o{ LAYER_A_SNAPSHOT : captures
    DISASTER_EVENT ||--o{ LAYER_B_FRAME : produces
    DISASTER_EVENT ||--o{ LAYER_E_MOVEMENT : logs
    DISASTER_EVENT ||--o{ ALERT : generates

    SESSION {
        int id PK
        string household_id
        datetime started_at
        datetime ended_at_nullable
        string status
        int module_count
        string mode
    }

    MODULE_STATUS {
        int id PK
        int session_id FK
        int module_id
        string room_id
        string mac_address
        float rssi_dbm
        int battery_pct_nullable
        string connection_state
        bool alive
        datetime updated_at
    }

    BASELINE_FRAME {
        int id PK
        int session_id FK
        string room_id
        blob feature_vector
        int frame_count
        datetime created_at
    }

    RESIDUAL_METRIC {
        int id PK
        int session_id FK
        string room_id
        float residual_score
        float fingerprint_distance
        string state
        float confidence
        datetime measured_at
    }

    FINGERPRINT_SNAPSHOT {
        int id PK
        int session_id FK
        string room_id
        blob fingerprint_vector
        datetime captured_at
        string reason
    }

    DISASTER_EVENT {
        int id PK
        int session_id FK
        string trigger_source
        datetime triggered_at
        datetime ended_at_nullable
        string status
        int surviving_modules_at_180s
        int surviving_modules_at_300s
    }

    LAYER_A_SNAPSHOT {
        int id PK
        int disaster_event_id FK
        string room_id
        string state
        int estimated_persons
        int seconds_before_trigger
        float confidence
        datetime captured_at
    }

    LAYER_B_FRAME {
        int id PK
        int disaster_event_id FK
        string room_id
        bool motion_detected
        bool static_signature
        float likelihood
        float confidence
        blob blocks_json
        datetime measured_at
    }

    LAYER_E_MOVEMENT {
        int id PK
        int disaster_event_id FK
        string from_room
        string to_room
        datetime observed_at
        float confidence
    }

    ALERT {
        int id PK
        int disaster_event_id FK
        string alert_type
        string room_id
        string message
        float confidence
        datetime raised_at
    }

    ACCESS_LOG {
        int id PK
        int session_id FK
        string token_type
        string actor
        string action
        string resource
        datetime accessed_at
    }
```

---

## 3. 주요 엔티티 해설

### SESSION
하나의 설치 라이프사이클. `mode` = `initial_learning | normal | disaster | ended`.

### MODULE_STATUS
모듈별 heartbeat. `alive`, `rssi_dbm`, `battery_pct`는 생존 KPI(D18) 측정 근거.

### BASELINE_FRAME
학습된 baseline. `feature_vector` = 공간 전파 지문. 재학습 시 덮어씀(D17 보존 정책).

### RESIDUAL_METRIC
평시 drift 추적. heartbeat(60초) 또는 이벤트 push 시 기록.

### FINGERPRINT_SNAPSHOT
방별 전파 지문 시점 저장. `reason` = `initial | scheduled | drift_detected | pre_disaster`.

### DISASTER_EVENT
재난 이벤트 메타. 생존률 지표는 D18 KPI 검증용.

### LAYER_A/B/E_*
4-layer 엔진 출력 보존 (D14). Layer D는 A·B 기반 파생이라 별도 저장 안 함.

### ALERT
explanation panel에 표시될 문장. `message` = 사람 읽기용 완성문.

### ACCESS_LOG
P6 감사 원칙 구현. 모든 외부 접근 기록.

---

## 4. 저장 계층 전략

| 계층 | 대상 | 보존 |
|---|---|---|
| **메모리 (ring buffer)** | Raw CSI 최근 10초 | 순환 덮어씀 |
| **메모리 (session state)** | 현재 baseline·residual | 세션 수명 |
| **로컬 DB (SQLite)** | MODULE_STATUS, RESIDUAL_METRIC, DISASTER_EVENT, ALERT | 세션 종료 후에도 |
| **로컬 DB (압축 blob)** | BASELINE_FRAME, FINGERPRINT_SNAPSHOT, LAYER_B_FRAME blocks_json | 동일 |
| **Raw CSI 영구 저장** | ❌ 금지 | P2/P5 원칙 |

---

## 5. 데이터 보존 기간 (D17 반영)

| 데이터 | 보존 기간 |
|---|---|
| Raw CSI | 10초 (순환) |
| BASELINE_FRAME | 월간 재학습 덮어씀 |
| RESIDUAL_METRIC | 30일 (평시 drift 추적용) |
| FINGERPRINT_SNAPSHOT | 1년 (재난 전후 비교용) |
| DISASTER_EVENT | **1년** (법적·품질 분석) |
| ACCESS_LOG | **3년** (P6 감사) |

만료된 데이터는 **자동 삭제 스케줄러** 필요.

---

## 6. 외부 노출 원칙

- 주민 앱 (Resident 토큰): `SESSION.status`, `MODULE_STATUS.alive` summary, `BASELINE_FRAME` 진행률만
- 소방관 태블릿 (Firefighter 토큰): 현재 `DISASTER_EVENT` + `LAYER_A/B/D/E` + `ALERT` + `MODULE_STATUS`
- 관리자 (Admin 토큰): 모든 메타, 단 Raw CSI는 노출 불가
- 외부 API (향후 확장): Zone count + 판정만, 개인 식별 가능 필드 일절 없음

---

## 7. 샘플 데이터 볼륨 추산

1 세션 × 1개월 기준:

| 테이블 | 예상 레코드 | 크기 |
|---|---|---|
| MODULE_STATUS | 24 × 86400s/day × 30 × 1Hz heartbeat = 6.2e7 | ~50MB |
| RESIDUAL_METRIC | 3 rooms × 60s heartbeat × 30일 = ~130k | ~5MB |
| BASELINE_FRAME | 3 rooms × 1 per recalibration | ~10MB (blob) |
| DISASTER_EVENT | ~0 (시연 외엔 드뭄) | <1MB |
| ACCESS_LOG | 주민 + 관리자 접근 ~1000/day × 30 | ~10MB |

총 **~75MB/가구/월** 예상. 로컬 SQLite로 충분.

---

## 8. 관련 문서

- `phase3-5-API명세-v2.md` — 위 엔티티를 노출하는 REST·WebSocket
- `phase3-4-화면설계-v2.md` — UI가 소비하는 데이터
- `../planning/01-기획/PRD_v2.md` — F1~F10 기능 → 엔티티 매핑
