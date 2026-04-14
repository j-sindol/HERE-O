# API 명세서

> **상태**: 확정 (2026-04-13, D13/D14/D17 반영)
> **상위 문서**: [../01-기획/PRD.md](../01-기획/PRD.md) · [../01-기획/STRATEGY_RESET.md](../01-기획/STRATEGY_RESET.md) · [../decisions.md](../decisions.md)

---

## 1. v1에서 제거된 필드

| v1 필드 | 제거 이유 |
|---|---|
| `persons[].breathing.bpm` | MVP 비목표 (도전 목표로만 내부 표현) |
| `persons[].breathing.confidence` | 동일 |
| `persons[].triage` | 의료 triage는 우리 영역 아님 (N11) |
| `persons[].id` | 개인 식별 비목표 (D12) |

---

## 2. 전체 구조

두 종류의 인터페이스:
- **REST**: 상태 조회, 제어, 설정
- **WebSocket**: 실시간 스트림 (평시 heartbeat, 재난 200ms)

모든 접근은 D17 P3 원칙에 따라 **권한 토큰** 필요. 평시 토큰 = 주민 앱 한정. 재난 토큰 = 소방관 QR 스캔 발급.

---

## 3. REST API

### 3-1. 시스템 상태

| Method | Path | 용도 |
|---|---|---|
| GET | `/api/v2/system/status` | 게이트웨이·모듈·baseline 상태 종합 |
| GET | `/api/v2/system/modules` | 모듈별 alive, RSSI, 배터리 |
| GET | `/api/v2/system/modules/{id}` | 개별 모듈 상세 |

### 3-2. Baseline·학습 관리

| Method | Path | 용도 |
|---|---|---|
| GET | `/api/v2/baseline/status` | 학습 상태 (`calibrating/learned/drift_detected`), 진행률 |
| POST | `/api/v2/baseline/recalibrate` | 재학습 시작 (관리자만) |
| POST | `/api/v2/baseline/reset` | baseline 초기화 (가구 재배치 등) |

### 3-3. 재난 모드 제어

| Method | Path | 용도 |
|---|---|---|
| POST | `/api/v2/disaster/trigger` | 외부 시스템(화재경보기·수동)이 재난 모드 발동 |
| POST | `/api/v2/disaster/ack` | 소방관이 상황 인지 알림 |
| POST | `/api/v2/disaster/end` | 이벤트 종료 (주민·관리자) |
| GET | `/api/v2/disaster/current` | 현재 재난 이벤트 메타 정보 |

### 3-4. 접근 토큰 (P3)

| Method | Path | 용도 | 인증 |
|---|---|---|---|
| POST | `/api/v2/auth/badge-login` | 소방관 배지 로그인 (평시) — Firefighter 계정 활성화 | **anonymous accessible** (배지 payload + 소방청 사전 등록 키로 검증) |
| POST | `/api/v2/auth/qr-redeem` | **Fallback**: 중앙 서버 장애 시 현관 QR → 로컬 AP 접속 시 토큰 발급 (2시간) | **anonymous accessible** (QR payload의 서명된 nonce로 검증, D21) |
| POST | `/api/v2/auth/revoke` | 주민/관리자 원격 토큰 취소 | Resident/Admin |
| GET | `/api/v2/auth/active` | 현재 활성 토큰 목록 (P6 감사용) | Resident/Admin |

> **인증 부트스트랩 원칙 (D21)**: `badge-login`과 `qr-redeem`은 토큰을 **발급하는** 엔드포인트이므로 **Bearer 토큰 요구 대상에서 면제**된다. 대신 각 엔드포인트는 자체 검증 payload(배지 서명, QR nonce)를 갖는다. 이 외 모든 엔드포인트는 §6 인증 헤더 규칙을 따른다.

### 3-5. Disaster-Scoped Session (DSS, D21)

재난 세션 생명주기 동안에만 중앙 관제 서버가 유지하는 세션 관련 엔드포인트. 평시 게이트웨이 ↔ 중앙 서버 간 통신은 keepalive만 존재한다.

| Method | Path | 용도 | 호출 주체 |
|---|---|---|---|
| POST | `/api/v2/dss/heartbeat` | 평시 TLS keepalive (3~5분 주기, payload 없음) | 가정 게이트웨이 → 중앙 서버 |
| POST | `/api/v2/dss/register` | 재난 트리거 시 Disaster Session 생성 + 관할 소방관 알림 | 가정 게이트웨이 → 중앙 서버 |
| POST | `/api/v2/dss/disconnect` | 재난 종료 시 세션 완전 삭제 + 토큰 폐기 | 가정 게이트웨이 또는 중앙 서버 자동 |
| GET | `/api/v2/dss/current` | 현재 활성 세션의 reverse tunnel URL 조회 | Firefighter 태블릿 (notification 수신 후) |

#### DSS register 요청 포맷

```json
{
  "gateway_id": "gw_hash_abc123",
  "trigger_source": "fire_alarm | manual | gas_sensor",
  "trigger_timestamp": 1712567890000,
  "room_count": 3,
  "jurisdiction_hash": "jh_xyz789"
}
```

#### DSS register 응답 포맷

```json
{
  "session_id": "dss_sess_abc",
  "reverse_tunnel_url": "wss://relay.region-a.see-through.io/tunnel/dss_sess_abc",
  "dispatched_firefighter_count": 4,
  "expires_at": 1712575090000
}
```

#### 중앙 서버 → 소방관 태블릿 Push 포맷

```json
{
  "event": "dispatch",
  "session_id": "dss_sess_abc",
  "address_alias": "관할 A구 화재 #2026-1234",
  "dashboard_url": "https://tablet.see-through.io/sess/dss_sess_abc",
  "firefighter_token": "<JWT 2h>"
}
```

### 3-6. 감사 로그 (P6)

| Method | Path | 용도 |
|---|---|---|
| GET | `/api/v2/audit/access` | 접근 감사 로그 조회 (주민 열람 가능) |
| GET | `/api/v2/audit/disasters` | 과거 재난 이벤트 기록 |

---

## 4. WebSocket 스트림

### 4-1. 채널 목록

| 경로 | 방향 | 데이터 | 주기 |
|---|---|---|---|
| `/ws/v2/normal` | S→C | 평시 heartbeat + 이벤트 push | **60초** heartbeat + push |
| `/ws/v2/disaster` | S→C | 재난 4-layer 스트림 | **200ms** + 이벤트 push |
| `/ws/v2/calibration` | S→C | 초기 학습·재학습 중만 | 1초 |

### 4-2. 평시 메시지 포맷

```json
{
  "mode": "normal",
  "type": "heartbeat | event",
  "timestamp": 1712567890123,
  "session_id": "sess_abc",
  "duty_state": "sampling | sleeping | learning",
  "baseline": {
    "status": "calibrating | learned | drift_detected",
    "progress": 0.82,
    "last_recalibrated_at": 1712500000
  },
  "rooms": [
    {
      "room_id": "bedroom_a",
      "state": "clear | occupied",
      "confidence": 0.85,
      "residual_score": 0.12,
      "fingerprint_distance": 0.08,
      "zones_populated_count": 0
    }
  ],
  "modules": {
    "total": 24,
    "alive": 24,
    "weakest_rssi_dbm": -68
  }
}
```

### 4-3. 재난 메시지 포맷

```json
{
  "mode": "disaster",
  "type": "stream | event",
  "timestamp": 1712567900000,
  "session_id": "sess_abc",
  "disaster_trigger": {
    "source": "fire_alarm | manual | gas_sensor",
    "triggered_at": 1712567890000,
    "elapsed_seconds": 10
  },
  "rooms": [
    {
      "room_id": "bedroom_a",
      "layer_a_snapshot": {
        "state": "occupied",
        "estimated_persons": 2,
        "seconds_before_trigger": 300
      },
      "layer_b_current": {
        "motion_detected": true,
        "static_signature": false,
        "likelihood": 0.78,
        "confidence": 0.55
      },
      "layer_d_verdict": "clear | not_clear | unknown",
      "layer_e_movement_log": [
        { "from": "bedroom_a", "to": "hallway", "at": 1712567895000 }
      ],
      "blocks": [
        { "x": 0, "y": 0, "likelihood": 0.20 },
        { "x": 0, "y": 1, "likelihood": 0.80 }
      ]
    }
  ],
  "modules": {
    "total": 24,
    "alive": 18,
    "projected_alive_in_60s": 14
  }
}
```

### 4-4. 이벤트 push 종류 (`type: "event"`)

- `baseline.status_changed` (평시)
- `drift.detected` (평시)
- `module.alive` / `module.dead` (양 모드)
- `disaster.triggered` / `disaster.ended`
- `room.state_changed`
- `graceful_degradation.level_changed` (재난)

---

## 5. 에러 규약

HTTP 상태 + JSON 에러 본문:

```json
{
  "error": {
    "code": "AUTH_TOKEN_EXPIRED | MODULE_OFFLINE | BASELINE_NOT_LEARNED | ...",
    "message": "인간 읽기용 메시지",
    "detail": { ... }
  }
}
```

---

## 6. 인증·보안 헤더

- **원칙**: 모든 요청은 `Authorization: Bearer <token>`. **예외는 §3-4 인증 부트스트랩 2건 (`badge-login`, `qr-redeem`)에 한함** (D21)
- 토큰 종류:
  - **Resident**: 주민 앱용 (평시 조회 최소 정보)
  - **Firefighter**: 재난 시 중앙 서버 push로 발급 (2시간 유효, 재난 데이터 접근) + fallback QR redeem 경로 (D21)
  - **Admin**: 설치·관리자 (baseline 재학습 등)
- 모든 요청은 **P6 감사 로그**에 기록

---

## 7. 프로토타입용 Mock 규약

실제 센서 연동 전, `mocks/mockWebSocketServer.ts`는 아래 파라미터 지원:

- `?scenario=normal` → 60초 heartbeat
- `?scenario=disaster-3rooms` → 200ms 재난 스트림 (3개 방 혼합)
- `?scenario=degradation` → 모듈 생존률 시간 따라 감소
- `?scenario=drift` → 평시 drift 이벤트 push

---

## 8. 관련 문서

- [데이터-설계.md](데이터-설계.md) — 서버 측 저장 구조
- [화면-설계서.md](화면-설계서.md) — 프론트가 이 API를 어떻게 쓰는지
- [기능-명세서.md](기능-명세서.md) — F1~F10 기능 정의
- [../01-기획/PRD.md](../01-기획/PRD.md) — 제품 관점
- [../decisions.md](../decisions.md) D13/D14/D17 — 관련 결정
