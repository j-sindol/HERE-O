# HERE:O — Device ↔ Server 통신 명세

관련 운영 문서:

- [ESP 플래시 및 테스트 가이드](./esp-flash-test-guide.md)
- [Docs Index](./README.md)

이 문서는 **RPi(게이트웨이) ↔ EC2 서버** 및 **EC2 ↔ GPU 서버** 사이의 모든 통신 계약을 정의합니다.
FE ↔ Server API는 별도 문서(`docs/api-spec.md`)에서 다룹니다.

---

## [0] 공통 원칙

### 0.1 기본 규칙

- **포맷**: 모든 JSON payload는 UTF-8, JSON은 필드명 `snake_case`로 통일.
- **시간**: 모든 timestamp는 **ISO 8601 UTC** (`2026-04-22T15:30:00.123Z`). 밀리초 포함.
- **식별자**: MQTT 토픽·WebSocket 경로에 `{home_id}`를 포함하여 세대별로 분리.

### 0.2 운영 규칙

- **Leader-Follower**: 모든 ESP 노드는 RPi의 제어 명령에만 의존하여 동작 *(임베디드 영역 / BE 외 소관 — `SWITCH_ROLE` 등 ESP↔RPi 내부 프로토콜은 본 문서에서 다루지 않음)*.
- **데이터 정렬**: raw CSI의 I/Q는 항상 `[I, Q, I, Q, ...]` 순서, 길이 = `n_antennas × n_subcarriers × 2`.
- **시간 동기화(NTP)**: RPi는 인터넷 연결 시 NTP로 표준 시간 유지.
- **예외 처리**: RPi는 `alive_node` 리스트 기반으로 응답 없는 노드를 스위칭 시퀀스에서 제외.

### 0.3 프로토콜 매트릭스

| 방향 | 프로토콜 | 브로커 | 쓰임 |
|---|---|---|---|
| RPi → EC2 | MQTT | Mosquitto | 상태·관측 (healthcheck / occupancy) |
| 화재경보기 → EC2 | MQTT | Mosquitto | 화재 1회성 이벤트 (firealarm) |
| EC2 → RPi | MQTT | Mosquitto | 제어 (control/system, control/baseline, control/layout) |
| EC2 → 디바이스(RPi/화재경보기) | MQTT | Mosquitto | 시리얼 → home_id 매핑 (home-assignment) |
| RPi → EC2 | WebSocket | Spring Boot | Baseline 학습용 raw CSI **업로드 전용** (세션형) |
| EC2 ↔ GPU | RabbitMQ | RabbitMQ | 작업 큐 (baseline 계산 / 도면 OCR) |

> **참고**:
> - **Firealarm 발신자는 화재경보기 (자체 MQTT 통신)**. RPi가 발신하지 않음. 상세는 [1.4] 참조.
> - **Baseline 값 회신 경로**: WebSocket이 아닌 **MQTT `control/baseline` (QoS 1 + retained)**. 상세는 [1.6] 참조.
> - **디바이스 시리얼 → home_id 매핑**: RPi와 화재경보기 모두 부팅 후 자기 시리얼 토픽 구독으로 home_id 수신. 상세는 [1.8] 참조.

---

# [1] MQTT 명세

## 1.1 토픽 구조 요약

| 토픽 | 발신자 → 수신자 | QoS | 메시지 성격 | Retained | LWT |
|---|---|---|---|---|---|
| `hereo/{home_id}/status/healthcheck` | RPi → EC2 | 1 | 주기 상태 (30초) | No | 권장 |
| `hereo/{home_id}/event/occupancy` | RPi → EC2 | 0 | 고빈도 스트림 (500ms) | No | No |
| `hereo/{home_id}/event/firealarm` | **화재경보기** → EC2 | 1 | 1회성 이벤트 | No | No |
| `hereo/{home_id}/control/system` | EC2 → RPi | 1 | 모드 제어 명령 | No | No |
| `hereo/{home_id}/control/baseline` | EC2 → RPi | 1 | Baseline 최종 값 | **Yes** | No |
| `hereo/{home_id}/control/layout` | EC2 → RPi | 1 | 도면 + ESP 좌표 (Sprint 6: HOME 정규화 0~1, polygon 비어있음). 현재 RPi 미사용 — §1.7 노트 | **Yes** | No |
| `hereo/{home_id}/control/esp/on` | EC2 → RPi | 1 | ESP 하드웨어 전원 켜기 명령 | No | No |
| `hereo/device/{serial}/home-assignment` | EC2 → 디바이스 | 1 | 시리얼 → home_id 매핑 | **Yes** | No |

### QoS 정책 근거

- **QoS 0 (occupancy)**: 500ms 주기 연속 스트림. 한두 개 드롭돼도 다음 패킷이 즉시 덮어씀. ACK 없어 대량 세대 확장에도 유리. FE에서 상태 전이 필드는 N-프레임 디바운싱으로 플리커 방지.
- **QoS 1 (healthcheck, firealarm, control)**: "적어도 1회" 배달 보장. 유실되면 운영에 치명적인 상태 전이 이벤트들.

### LWT (Last Will & Testament) 권장

- healthcheck: RPi 비정상 종료 시 `{status: OFFLINE}`을 브로커가 대신 발행 → 서버가 즉시 인지.

---

## 1.2 [Up] Healthcheck

게이트웨이의 생존 신고.

- **Topic**: `hereo/{home_id}/status/healthcheck`
- **QoS**: 1
- **주기**: **30초**

### Payload

| 필드 | 타입 | 필수 | 설명 | 예시 |
|---|---|---|---|---|
| `home_id` | string | ✔ | 세대 고유 ID | `"HOME-101-1201"` |
| `timestamp` | string (ISO 8601) | ✔ | NTP 동기화된 UTC 타임스탬프 | `"2026-04-22T15:30:00.000Z"` |

> 💡 **MVP 범위**: `home_id` + `timestamp` **최소 2개 필드만** 유지. HW 리소스(CPU/메모리), `alive_node_count` 등은 확장 시 추가.

### 예시
```json
{
  "home_id": "HOME-101-1201",
  "timestamp": "2026-04-22T15:30:00.000Z"
}
```

---

## 1.3 [Up] Occupancy

재실·위치·생존 상태 고빈도 스트림.

- **Topic**: `hereo/{home_id}/event/occupancy`
- **QoS**: 0
- **주기**: **500ms** (FE WS 스냅샷 push 주기와 동일)
- **활성 조건**: `mode ∈ {FIRE, RESCUE}` 일 때만 송신 (평시 IDLE에는 송신 X)

### Payload

| 필드 | 타입 | 필수 | 설명 | 예시 |
|---|---|---|---|---|
| `home_id` | string | ✔ | 세대 고유 ID | `"HOME-101-1201"` |
| `person_count` | integer | ✔ | 감지된 추정 인원수 | `2` |
| `status` | string enum | ✔ | 생존 징후 상태 | `"STABLE"` / `"WEAK"` / `"NONE"` / `"UNKNOWN"` |
| `location_zone` | array\<object> | ✔ | 사람 위치의 **도면 절대 좌표** 리스트 | 아래 참조 |
| `alive_node` | array\<integer> | ✔ | 현재 살아있는 ESP ID | `[1, 3, 4]` |
| `timestamp` | string (ISO 8601) | ✔ | UTC 타임스탬프 | `"2026-04-22T15:30:00.123Z"` |

### `location_zone` 항목 구조

```json
{
  "x": 4.6,
  "y": 2.3
}
```

- `x`, `y`: 사람의 위치 좌표 — **Sprint 6 이전**: 도면 절대 좌표(미터). **Sprint 6 이후 (RPi/EMB 호환성 검토 후 적용)**: HOME 도면 컨테이너 기준 정규화 0~1
- RPi는 [1.7] `control/layout` 토픽으로 받은 **ESP 좌표·도면 정보**를 사용해 사람 위치를 산출 후 송신

> 💡 **방 단위 enum 변환(`zoneId`, `label`)은 서버 책임**. 서버가 도면 polygon 포함 판정으로 좌표를 어느 방인지 매핑하여 FE에 전달. Sprint 6 이후 HOME polygon 이 사라지면 본 enum 변환의 의미가 약해지므로 별도 정책 필요.

### 예시 (Sprint 6 이후, 정규화 좌표)

```json
{
  "home_id": "HOME-101-1201",
  "person_count": 2,
  "status": "STABLE",
  "location_zone": [
    { "x": 0.4, "y": 0.55 },
    { "x": 0.65, "y": 0.3 }
  ],
  "alive_node": [1, 3, 4],
  "timestamp": "2026-04-22T15:30:00.123Z"
}
```

### `status` enum 의미

| 값 | 의미 |
|---|---|
| `STABLE` | 감지된 사람들이 모두 안정적 생체 징후 |
| `WEAK` | 약한 생체 징후 (의식 저하 가능성) |
| `NONE` | 재실은 감지되나 생체 징후 없음 (위험 신호) |
| `UNKNOWN` | 신호 부족 · 측정 불가 |

### FE 디바운싱 권고

- `status`가 상태 전이(예: `STABLE → WEAK`, `WEAK → NONE`) 할 때, **연속 N프레임(예: 3) 이상 같은 값이 확정**되어야 UI 반영.
- `person_count`도 동일. QoS 0 드롭 시 한 프레임 플리커 방지.

---

## 1.4 [Up] Firealarm

화재경보기 자체 MQTT 통신으로 발신.

- **Topic**: `hereo/{home_id}/event/firealarm`
- **QoS**: 1
- **발신자**: **화재경보기** (RPi 아님)
- **빈도**: **자기 감지기가 trigger되면 1회 송신**

### 화재경보기 동작 규칙

- 부팅 후 시리얼 토픽(`hereo/device/{serial}/home-assignment`, [1.8])으로 자기 `home_id`를 받음
- `home_id`를 받은 상태에서만 firealarm 발신 가능
- 자체 감지기 trigger 시 단 1회 발신 (자체 발신 후 동일 trigger에 대해 추가 발신 X)
- RPi의 mode와 무관하게 동작 (화재경보기는 독립 디바이스)

### 서버 측 중복 처리

- **이론상 incident 당 1건**: 한 건물 내 발화점은 보통 1세대(처음 불이 난 곳)만 발신
- **화재 번짐 시나리오**: 불이 B세대로 번져 B의 화재경보기가 울리면 B도 firealarm 발신 가능 → 서버는 이미 ACTIVE FIRE incident이면 **무시** (발화점은 최초 1세대로 고정, `origin_home_id`는 안 바뀜)

> 💡 **결과**: incident당 `origin_home_id`는 **최초 firealarm 발신 세대 1개로 확정**.

### Payload

| 필드 | 타입 | 필수 | 설명 | 예시 |
|---|---|---|---|---|
| `home_id` | string | ✔ | 발화점 세대 ID | `"HOME-101-1201"` |
| `serial_number` | string | ✔ | 발신 화재경보기 시리얼 (추적·디버깅용) | `"FS-7F12-9933"` |
| `timestamp` | string (ISO 8601) | ✔ | UTC 타임스탬프 | `"2026-04-22T15:30:00.000Z"` |

### 예시

```json
{
  "home_id": "HOME-101-1201",
  "serial_number": "FS-7F12-9933",
  "timestamp": "2026-04-22T15:30:00.000Z"
}
```

### 서버 처리 흐름

1. `home_id`로 건물 식별
2. 해당 건물에 ACTIVE incident 존재 여부 조회:
   - **없음**: 신규 `incident` 생성 (`mode=FIRE`, `origin_home_id = home_id`)
   - **있음**: 화재 번짐으로 다른 세대 화재경보기가 발신한 경우. **무시** (로그만 남김, `origin_home_id`는 최초 발신 세대로 고정 유지)
3. 신규 incident 생성 시에만 해당 건물의 **모든 RPi**에 `control/system {command: START_SCAN, mode: FIRE}` 방송
4. FE `/topic/fire-buildings` 다음 스냅샷에 반영

---

## 1.5 [Down] Control — System

서버 → RPi 제어 명령.

- **Topic**: `hereo/{home_id}/control/system`
- **QoS**: 1

### Payload

| 필드 | 타입 | 필수 | 설명 | 예시 값 |
|---|---|---|---|---|
| `home_id` | string | ✔ | 대상 세대 ID | `"HOME-101-1201"` |
| `command` | string enum | ✔ | 실행 명령 | `"START_SCAN"`, `"STOP_SCAN"` |
| `mode` | string enum | ✔ | 탐지 모드 | `"FIRE"`, `"RESCUE"`, `"BASELINE_LEARNING"`, `"IDLE"` |
| `timestamp` | string | ✔ | UTC 타임스탬프 | `"2026-04-22T15:30:00.000Z"` |

### 명령 조합 (이 4가지만 유효)

| command | mode | 의미 |
|---|---|---|
| `START_SCAN` | `FIRE` | 화재 모드 진입 → `event/occupancy` 스트림 송신 시작 |
| `START_SCAN` | `RESCUE` | 구조 모드 진입 → `event/occupancy` 스트림 송신 시작 |
| `START_SCAN` | `BASELINE_LEARNING` | Baseline 수집 시작 → WebSocket 세션 개시 |
| `STOP_SCAN` | `IDLE` | 모든 탐지 중단 → `healthcheck`만 유지 |

> ⚠️ 위 외 조합(예: `STOP_SCAN` + `FIRE`)은 **invalid**. 서버는 전송하지 않음. RPi는 수신 시 무시.

### 예시

```json
{
  "home_id": "HOME-101-1201",
  "command": "START_SCAN",
  "mode": "FIRE",
  "timestamp": "2026-04-22T15:30:00.000Z"
}
```

---

## 1.6 [Down] Control — Baseline

GPU 서버가 계산 완료한 **baseline 최종 값**을 RPi에 배포.

- **Topic**: `hereo/{home_id}/control/baseline`
- **QoS**: 1
- **Retained**: **Yes**

### Retained를 쓰는 이유

- Baseline은 세대당 **최신 1개 값만 유효**. 브로커에 retained 저장 → RPi가 재부팅·재연결해도 구독 즉시 최신 baseline을 자동 재수신.
- 서버는 별도 "baseline 재배포 API"를 둘 필요 없음. 새 값만 PUBLISH(retain=true)하면 브로커가 알아서 이전 retained 값을 덮어씀.

### Payload

RuView 프로젝트의 `FieldNormalMode`(`ADR-030`, `field_model.rs`) 구조를 직접 참고.

| 필드 | 타입 | 필수 | 설명 |
|---|---|---|---|
| `home_id` | string | ✔ | 세대 ID |
| `baseline_version` | integer | ✔ | 서버 측 버전 번호 (단조증가) |
| `session_id` | string (UUID) | ✔ | 원본 WebSocket 세션 ID (디버깅·추적용. RPi는 저장만 해두면 됨) |
| `calibrated_at` | string (ISO 8601) | ✔ | 계산 완료 UTC 타임스탬프 |
| `n_links` | integer | ✔ | 링크 수 (노드 조합 수) |
| `n_subcarriers` | integer | ✔ | 서브캐리어 수 |
| `n_modes` | integer | ✔ | 보존된 환경 모드 수 (K) |
| `mean_amplitude` | array\<array\<number>> | ✔ | 링크별 베이스라인 평균: `[n_links][n_subcarriers]` (float64) |
| `environmental_modes` | array\<array\<number>> | ✔ | 환경 모드 고유벡터: `[n_modes][n_subcarriers]` (float64) |
| `mode_energies` | array\<number> | ✔ | 모드 에너지(고윳값, 내림차순): 길이 `n_modes` |
| `variance_explained` | number | ✔ | 보존 모드의 분산 설명률 (0~1) |
| `baseline_eigenvalue_count` | integer | ✔ | Marcenko-Pastur 임계 초과 고윳값 개수 |

### RPi 처리

1. 토픽 구독 유지 (재연결 시 자동 재수신)
2. 수신 즉시 로컬 저장 (파일 또는 SQLite), `baseline_version`이 이전보다 크거나 같으면 반영
3. 이벤트 시 inference에 사용:
   ```
   residual = observed_amplitude − mean_amplitude
   body_perturbation = residual − projection(residual, environmental_modes)
   ```

### 크기 참고

- `mean_amplitude`: 6 × 56 × 8B ≈ 2.7KB
- `environmental_modes`: 3 × 56 × 8B ≈ 1.3KB
- 총 JSON ~5–10KB (Mosquitto 기본 제한 대비 여유)

### 예시 (축약)

```json
{
  "home_id": "HOME-101-1201",
  "baseline_version": 3,
  "session_id": "a3f2c1d8-...",
  "calibrated_at": "2026-04-22T20:05:17.000Z",
  "n_links": 6,
  "n_subcarriers": 56,
  "n_modes": 3,
  "mean_amplitude": [[12.3, 15.1, ...], [11.8, ...], ...],
  "environmental_modes": [[0.14, 0.22, ...], [...], [...]],
  "mode_energies": [0.452, 0.231, 0.178],
  "variance_explained": 0.861,
  "baseline_eigenvalue_count": 7   
}
```

---

## 1.7 [Down] Control — Layout

서버가 **도면 + ESP 노드 좌표**를 RPi에 배포. RPi는 이 정보로 사람 위치를 산출하여 occupancy 발신에 사용.

- **Topic**: `hereo/{home_id}/control/layout`
- **QoS**: 1
- **Retained**: **Yes**
- **발신 시점**: **ESP 일괄 등록 완료 시 1회**
    - FE의 `POST /homes/{homeId}/esp-nodes` (다건) 성공 시 서버가 자동 발신
    - **HOME 도면 매핑이 선행되어 있어야 함** — 없으면 ESP 일괄 등록 자체가 `409 Conflict` (layout 발신 안 됨)

### Retained 사용 이유

- 일회성 발신이지만 RPi가 재부팅·재연결해도 즉시 layout을 자동 수신해야 함
- 새 ESP 일괄 등록이 발생하면 retained 값을 덮어씀

### Payload

| 필드 | 타입 | 필수 | 설명 |
|---|---|---|---|
| `home_id` | string | ✔ | 세대 ID |
| `floor_plan` | object | ✔ | 도면 polygon 정보. **Sprint 6 이후 HOME 카테고리는 OCR 우회로 polygon 산출이 없어, 본 필드는 빈 객체(`{}`) 로 발신됨** |
| `floor_plan.polygon_json` | object | ✔ | OCR 결과 polygon JSON (STR/SPA). Sprint 6 이후 HOME plan 에서는 빈 객체 |
| `esp_nodes` | array\<object> | ✔ | ESP 노드 정보 배열 |
| `esp_nodes[].esp_num` | integer | ✔ | ESP 노드 번호 (occupancy의 `alive_node`와 동일 ID 체계) |
| `esp_nodes[].x` | number | ✔ | HOME 도면 컨테이너 기준 정규화 x (0~1, **Sprint 6**) |
| `esp_nodes[].y` | number | ✔ | HOME 도면 컨테이너 기준 정규화 y (0~1, **Sprint 6**) |
| `updated_at` | string (ISO 8601) | ✔ | 발신 시각 |

> ℹ️ **Sprint 6 호환성 노트**
>
> Sprint 6 이전: `polygon_json` 채워짐, ESP `x/y` 는 도면 절대 좌표(미터).
> Sprint 6 이후: `polygon_json` 빈 객체, ESP `x/y` 는 정규화 0~1.
>
> 현재 RPi 펌웨어는 본 토픽의 좌표/도면 정보를 사람 위치 산출에 사용하지 않으므로 **운영 영향은 없는 것으로 확인됨** (2026-05-18, EMB 측 확인 기준). 메시지 자체는 호환성을 위해 retained 발신을 유지함.
>
> 향후 RPi 측에서 본 좌표를 다시 활용하게 된다면, 정규화 0~1 의미로 동작하도록 EMB 와 사전 협의 필요.

### RPi 처리 (이전 동작 — Sprint 6 호환성 검토 대상)

1. 토픽 구독 유지 (재연결 시 자동 재수신)
2. 수신 즉시 로컬 저장 (파일 또는 SQLite)
3. 이벤트 시 분석에 사용:
    - 도면 polygon으로 사람 위치 산출 시 절대좌표계 활용
    - ESP 절대좌표를 신호 분석 기준점으로 사용
    - 결과 사람 위치도 절대좌표로 산출 → occupancy `location_zone`에 절대좌표 그대로 송신

### 예시

```json
{
  "home_id": "HOME-101-1201",
  "floor_plan": {
    "polygon_json": {}
  },
  "esp_nodes": [
    { "esp_num": 1, "x": 0.25, "y": 0.2 },
    { "esp_num": 2, "x": 0.75, "y": 0.3 },
    { "esp_num": 3, "x": 0.4, "y": 0.75 }
  ],
  "updated_at": "2026-04-22T11:00:00.000Z"
}
```

---

## 1.8 [Down] Control — ESP Power On

관리자가 FE에서 "ESP 켜기" 버튼을 누르면 서버가 RPi에 ESP 하드웨어 전원을 켜라고 명령.

- **Topic**: `hereo/{home_id}/control/esp/on`
- **QoS**: 1
- **Retained**: **No** (1회성 명령)
- **발신 시점**: 관리자가 `POST /homes/{homeId}/esp-nodes/power-on` 호출 시

### Payload

| 필드 | 타입 | 필수 | 설명 |
|---|---|---|---|
| `home_id` | string | ✔ | 세대 ID |
| `command` | string | ✔ | 항상 `"ESP_ON"` |
| `timestamp` | string (ISO 8601) | ✔ | 발신 시각 |

```json
{
  "home_id": "HOME-101-1201",
  "command": "ESP_ON",
  "timestamp": "2026-05-08T10:00:00.000Z"
}
```

### RPi 처리

1. 메시지 수신 시 연결된 ESP 노드 전체에 하드웨어 전원 켜기 신호 전달
2. 별도 응답 없음 (fire-and-forget)

---

## 1.9 [Down] Device home-assignment (시리얼 → home_id 매핑)

디바이스(RPi 및 화재경보기)가 부팅 후 자기 시리얼 토픽을 구독하여 자기 `home_id`를 받음. RPi는 이 정보가 있어야 `hereo/{home_id}/...` 토픽에 발신·구독할 수 있고, 화재경보기는 firealarm 발신 토픽을 구성할 수 있음.

- **Topic**: `hereo/device/{serial}/home-assignment`
    - `{serial}`은 디바이스의 고유 시리얼 (RPi 또는 화재경보기)
- **QoS**: 1
- **Retained**: **Yes** (재부팅 시 자동 재수신)
- **발신 시점**:
    - RPi 등록 완료 시 (`POST /homes/{homeId}/rpi`)
    - 화재경보기 등록 완료 시 (`POST /homes/{homeId}/fire-sensor`)

### Retained 사용 이유

- 디바이스가 재부팅하거나 네트워크 일시 단절 후 재연결해도, 토픽 구독 즉시 자기 `home_id`를 자동 재수신
- 별도 "home_id 재요청 API" 불필요

### Payload

| 필드 | 타입 | 필수 | 설명 |
|---|---|---|---|
| `serial_number` | string | ✔ | 디바이스 시리얼 (토픽 경로의 `{serial}`과 동일) |
| `home_id` | string | ✔ | 매핑된 세대 ID |
| `device_type` | string enum | ✔ | `"RPI"` / `"FIRE_SENSOR"` |
| `assigned_at` | string (ISO 8601) | ✔ | 매핑 시각 |

### 디바이스 처리

1. 부팅 후 자기 시리얼로 토픽 구독: `hereo/device/{my_serial}/home-assignment`
2. retained 메시지 수신 → 자기 `home_id` 저장
3. 이후 `home_id` 기반 토픽 발신·구독 활성화 (RPi: healthcheck/occupancy/control 구독, 화재경보기: firealarm 발신 가능)

### 예시 (RPi)

```json
{
  "serial_number": "RPI-MAC-AA:BB:CC:DD:EE:FF",
  "home_id": "HOME-101-1201",
  "device_type": "RPI",
  "assigned_at": "2026-04-22T10:05:00.000Z"
}
```

### 예시 (화재경보기)

```json
{
  "serial_number": "FS-7F12-9933",
  "home_id": "HOME-101-1201",
  "device_type": "FIRE_SENSOR",
  "assigned_at": "2026-04-22T10:08:00.000Z"
}
```

---

# [2] WebSocket 명세 — Baseline 업로드 세션

**Raw CSI 데이터 스트리밍 업로드 전용** 세션 (업로드 구간 중 소형 제어 메시지만 양방향).
MQTT가 아닌 WebSocket을 쓰는 이유: (1) 프레임 **순서 보장** 필요, (2) "10분치 하나의 학습 세션"이라는 **세션 수명 개념**을 커넥션에 매핑, (3) raw CSI는 대용량 연속 스트림이라 MQTT 브로커 부하 회피.

> **Baseline 계산 결과는 본 WebSocket으로 회신하지 않음**. WebSocket은 업로드 완료 시점에 정상 종료되고, 이후 GPU 계산이 끝나면 서버가 **MQTT `control/baseline` (QoS 1 + retained)** 로 배포함 ([1.6] 참조).

## 2.1 엔드포인트

```
wss://{server}/ws/baseline/{home_id}
```

- **Subprotocol**: `hereo.baseline.v1` (권장)
- **인증**: **없음 (MVP)**. v2+ 도입 시 `Authorization: Bearer <token>` 헤더 사용 예정
- **연결 트리거**: 서버가 MQTT로 `control/system {mode: BASELINE_LEARNING}` 하달 → RPi가 WebSocket 연결 개시

### 핸드셰이크 예시

**Client (RPi) → Server**

```http
GET /ws/baseline/HOME-101-1201 HTTP/1.1
Host: device.hereo.example.com
Upgrade: websocket
Connection: Upgrade
Sec-WebSocket-Key: dGhlIHNhbXBsZSBub25jZQ==
Sec-WebSocket-Version: 13
Sec-WebSocket-Protocol: hereo.baseline.v1
```

**Server → Client (성공)**

```http
HTTP/1.1 101 Switching Protocols
Upgrade: websocket
Connection: Upgrade
Sec-WebSocket-Accept: s3pPLMBiTxaQ9kYGzzhZRbK+xOo=
Sec-WebSocket-Protocol: hereo.baseline.v1
```

### 연결 실패 응답 코드

| HTTP Status | 의미 | RPi 동작 |
|---|---|---|
| `101 Switching Protocols` | 핸드셰이크 성공 (정상) | WS 세션 시작 |
| `404 Not Found` | `home_id`가 DB에 미존재 | **재시도 X**, 등록 상태 확인 필요 (운영 알림) |
| `409 Conflict` | 동일 `home_id`로 이미 활성 WS 세션 존재 | 지수 백오프 후 재시도 |
| `426 Upgrade Required` | 서버가 `hereo.baseline.v1` subprotocol 미지원 | **재시도 X**, 펌웨어 버전 확인 |
| `503 Service Unavailable` | 서버 일시 과부하·점검 | 지수 백오프 재시도 ([2.5] 정책) |

> 💡 `409 Conflict`의 일반적 원인은 **이전 세션이 비정상 종료되어 서버 측 정리 전**인 경우. 서버는 idle timeout (예: 마지막 csi_frame 수신 후 60초 무응답) 시 세션을 강제 종료한 뒤 다음 연결을 수락.

## 2.2 세션 라이프사이클

```
  [RPi]                                 [Server]
    │                                       │
    │  ◀── MQTT control/system ──────────── │  (mode=BASELINE_LEARNING 하달)
    │                                       │
    │  ── WS CONNECT /ws/baseline/{home_id} ─▶
    │                                       │
    │  ── session_start ───────────────────▶ │  (세션 파라미터 선언)
    │  ◀── session_ack ───────────────────── │  (session_id 발급)
    │                                       │
    │  ── csi_frame ───────────────────────▶ │  (N회 반복, 20 Hz × 연속)
    │  ── csi_frame ───────────────────────▶ │  버퍼 5 MB 초과 시 S3 Part 비동기 업로드
    │     ...                                │
    │  ◀── progress ────────────────────── ─ │  (주기적, 선택)
    │                                       │
    │  ── session_end ─────────────────────▶ │
    │  ◀── session_closed ────────────────── │  (서버 정상 종료 통지)
    │  ── WS CLOSE ────────────────────────▶ │
    │     (RPi: mode=IDLE 자동 복귀)          │
    │     (healthcheck만 유지, STOP_SCAN 불필요)
    │                                       │
    │                                       │  (EC2: S3 Multipart Complete → RabbitMQ)
    │                                       │  (GPU: S3에서 raw CSI 다운로드 후 계산)
    │                                       │  (수 초 ~ 수 분)
    │                                       │
    │  ◀── MQTT control/baseline (retained) ─ │  (최종 baseline 값)
    │     (RPi: 로컬 저장, 이벤트 대기)       │
```

> 📌 **WS 세션 종료 후 RPi 상태**: `session_closed` 수신과 동시에 RPi는 자체적으로 `mode=IDLE`로 복귀. 별도 `STOP_SCAN` 하달 불필요.

## 2.3 [Upstream] RPi → Server

### 2.3.1 `session_start`

세션 파라미터 선언. 프레임 시작 전 1회.

| 필드 | 타입 | 필수 | 설명 | 예시 |
|---|---|---|---|---|
| `type` | string | ✔ | 메시지 타입 | `"session_start"` |
| `home_id` | string | ✔ | 세대 ID | `"HOME-101-1201"` |
| `trigger` | string enum | ✔ | 요청 출처 | `"INSTALL"`, `"MANUAL"` |
| `n_nodes` | integer | ✔ | 참여 ESP 노드 수 | `4` |
| `n_antennas` | integer | ✔ | 노드당 안테나 수 | `1` |
| `n_subcarriers` | integer | ✔ | 노드당 서브캐리어 수 | `56` |
| `expected_frames` | integer | ✔ | 송신 예정 프레임 총수 | `12000` |
| `sampling_rate_hz` | number | ✔ | 프레임 샘플링 레이트 | `20.0` |
| `started_at` | string | ✔ | 수집 시작 시각 | `"2026-04-22T19:30:00.000Z"` |

#### 예시

```json
{
  "type": "session_start",
  "home_id": "HOME-101-1201",
  "trigger": "INSTALL",
  "n_nodes": 4,
  "n_antennas": 1,
  "n_subcarriers": 56,
  "expected_frames": 12000,
  "sampling_rate_hz": 20.0,
  "started_at": "2026-04-22T19:30:00.000Z"
}
```

### 2.3.2 `csi_frame`

개별 CSI 프레임. 12,000회 내외 반복.

| 필드 | 타입 | 필수 | 설명 | 예시 |
|---|---|---|---|---|
| `type` | string | ✔ | `"csi_frame"` | |
| `home_id` | string | ✔ | 세대 ID | `"HOME-101-1201"` |
| `esp_num` | integer | ✔ | ESP 노드 번호 (occupancy `alive_node`와 동일 ID 체계) | `1` |
| `sequence` | integer | ✔ | 송신측 단조증가 시퀀스 | `10234` |
| `freq_mhz` | integer | ✔ | 측정 WiFi 주파수 | `2412` |
| `rssi` | integer | ✔ | 실제 받은 신호 세기 (dBm, 음수) | `-45` |
| `noise_floor` | integer | ✔ | 주변 잡음 바닥 (dBm, 음수) — baseline 학습에 활용 | `-95` |
| `iq` | array\<integer> | ✔ | I/Q 페어 배열, 길이 = `n_antennas × n_subcarriers × 2` | `[12, -4, 15, 8, ...]` |
| `timestamp` | string | ✔ | 프레임 측정 시각 | `"2026-04-22T19:30:00.153Z"` |

> **Note**: 각 I/Q 값은 `int8` 범위. JSON 사이즈가 부담되면 **후속 버전에서 binary subprotocol(ArrayBuffer)** 고려 가능 — 현재는 JSON 기준.

#### 예시

```json
{
  "type": "csi_frame",
  "home_id": "HOME-101-1201",
  "esp_num": 1,
  "sequence": 10234,
  "freq_mhz": 2412,
  "rssi": -45,
  "noise_floor": -95,
  "iq": [12, -4, 15, 8, -2, 10, 5, -7],
  "timestamp": "2026-04-22T19:30:00.153Z"
}
```

### 2.3.3 `session_end`

RPi 측 수집 종료 통지.

| 필드 | 타입 | 필수 | 설명 | 예시 |
|---|---|---|---|---|
| `type` | string | ✔ | `"session_end"` | |
| `home_id` | string | ✔ | 세대 ID | `"HOME-101-1201"` |
| `total_frames_sent` | integer | ✔ | 실제 송신 프레임 수 | `12000` |
| `ended_at` | string | ✔ | UTC 타임스탬프 | `"2026-04-22T19:40:00.000Z"` |

#### 예시

```json
{
  "type": "session_end",
  "home_id": "HOME-101-1201",
  "total_frames_sent": 12000,
  "ended_at": "2026-04-22T19:40:00.000Z"
}
```

## 2.4 [Downstream] Server → RPi

### 2.4.1 `session_ack`

세션 수락.

| 필드 | 타입 | 설명 |
|---|---|---|
| `type` | string | `"session_ack"` |
| `session_id` | string (UUID) | 서버 발급 세션 ID |
| `home_id` | string | 세대 ID |
| `accepted_at` | string | UTC 타임스탬프 |

#### 예시

```json
{
  "type": "session_ack",
  "session_id": "a3f2c1d8-9b5e-4f23-8c11-7e6a9d4f5b21",
  "home_id": "HOME-101-1201",
  "accepted_at": "2026-04-22T19:30:00.500Z"
}
```

### 2.4.2 `progress` (선택, 주기적)

수집 진행 상황 피드백.

| 필드 | 타입 | 설명 |
|---|---|---|
| `type` | string | `"progress"` |
| `session_id` | string | 세션 ID |
| `home_id` | string | 세대 ID |
| `received_frames` | integer | 현재까지 수신한 프레임 수 |
| `expected_frames` | integer | 예정 프레임 총수 |
| `timestamp` | string | UTC 타임스탬프 |

#### 예시

```json
{
  "type": "progress",
  "session_id": "a3f2c1d8-9b5e-4f23-8c11-7e6a9d4f5b21",
  "home_id": "HOME-101-1201",
  "received_frames": 6000,
  "expected_frames": 12000,
  "timestamp": "2026-04-22T19:35:00.000Z"
}
```

### 2.4.3 `session_closed`

서버가 업로드 세션을 정상 종료 처리했음을 통지. 이 메시지 수신 후 RPi는 WS 연결을 닫고, 이후 MQTT `control/baseline` 토픽에서 결과 수신 대기.

| 필드 | 타입 | 설명 |
|---|---|---|
| `type` | string | `"session_closed"` |
| `session_id` | string | 세션 ID |
| `received_frames` | integer | 서버가 실제 수신한 프레임 수 |
| `closed_at` | string | UTC 타임스탬프 |

> **Baseline 최종 값은 본 WebSocket으로 회신하지 않음**. [1.6 MQTT control/baseline] 참조.

#### 예시

```json
{
  "type": "session_closed",
  "session_id": "a3f2c1d8-9b5e-4f23-8c11-7e6a9d4f5b21",
  "received_frames": 11997,
  "closed_at": "2026-04-22T19:40:01.200Z"
}
```

### 2.4.4 `error`

| 필드 | 타입 | 설명 |
|---|---|---|
| `type` | string | `"error"` |
| `session_id` | string | (있을 때) 세션 ID |
| `code` | string | `"INVALID_FRAME"`, `"INSUFFICIENT_DATA"`, `"CALIBRATION_FAILED"` 등 (인증 도입 시 `"AUTH_FAILED"` 추가 — v2+) |
| `message` | string | 사람이 읽을 설명 |
| `timestamp` | string | UTC 타임스탬프 |

#### 예시

```json
{
  "type": "error",
  "session_id": "a3f2c1d8-9b5e-4f23-8c11-7e6a9d4f5b21",
  "code": "INVALID_FRAME",
  "message": "iq array length mismatch: expected 112, got 56",
  "timestamp": "2026-04-22T19:32:15.000Z"
}
```

## 2.5 에러·재시도 정책

- WebSocket 연결 끊김 시 RPi는 **지수 백오프(1s → 2s → 4s → ... max 30s)** 로 재연결.
- **v1: 재연결 = 새 세션** (중간 재개 미지원). 세션 재개(`trigger: "RESUME"`)는 **v2+ 추후 기능**.
- `CALIBRATION_FAILED` 수신 시 RPi는 재수집 트리거를 기다림 (자동 재시도 X — 관리자 판단 필요).

---

# [3] RabbitMQ 명세 — 서버 내부 작업 큐

서버(EC2)와 GPU 서버 사이의 비동기 작업 큐. 두 개의 주요 큐를 운용.

## 3.1 큐 목록

| 큐 이름 | Publisher | Consumer | 용도 |
|---|---|---|---|
| `hereo.baseline.compute` | EC2 | GPU | Baseline 계산 요청 |
| `hereo.baseline.result` | GPU | EC2 | Baseline 계산 결과 회신 |
| `hereo.ocr.request` | EC2 | GPU | 도면 OCR 요청 |
| `hereo.ocr.result` | GPU | EC2 | OCR 결과 회신 |

> **공통**: Exchange는 `direct` 타입 권장, Dead-Letter Queue(DLQ) 부착 권장.

## 3.2 Baseline 계산 큐

### 3.2.1 `hereo.baseline.compute` — 요청

EC2가 WebSocket 세션 종료 시 발행. Raw CSI는 **S3 (`baseline/{homeId}/{sessionId}/raw_csi.jsonl`)** 에 JSONL 형식으로 저장되어 있으며, GPU는 S3 key로 직접 다운로드한다.

> **변경 이력 (5-13)**: 기존 `raw_csi_mongo_doc_id` (MongoDB 직접 참조) → `s3_raw_csi_key` (S3 key) 로 변경.  
> 근거: GPU 서버 아웃바운드가 80/443 포트만 허용되어 MongoDB(27017) 직접 접속 불가. S3는 HTTPS(443)로 접근 가능.

| 필드 | 타입 | 설명 |
|---|---|---|
| `session_id` | string | WebSocket 세션 ID |
| `home_id` | string | 세대 ID |
| `s3_raw_csi_key` | string | S3 오브젝트 키 (`baseline/{homeId}/{sessionId}/raw_csi.jsonl`) |
| `s3_raw_csi_url` | string | S3 pre-signed GET URL (유효 1시간) — GPU 가 이 URL 로 JSONL 다운로드 |
| `n_frames` | integer | 총 수신 프레임 수 |
| `n_nodes` | integer | ESP 노드 수 |
| `n_subcarriers` | integer | 서브캐리어 수 |
| `requested_at` | string | UTC 타임스탬프 |

> **GPU → S3 접근**: `s3_raw_csi_url` 은 서명된 임시 URL 이므로 GPU 서버에 AWS 자격증명이 없어도 HTTP GET 으로 JSONL 파일을 내려받을 수 있다. MQ 메시지 수신 즉시 다운로드한다고 가정하므로 1시간 유효.

#### S3 파일 형식 (JSONL)

프레임 1개 = JSON 1줄. GPU는 전체 파일을 S3에서 다운로드 후 줄 단위로 파싱.

```jsonl
{"esp_num":1,"sequence":1,"freq_mhz":2412,"rssi":-26,"noise_floor":-90,"iq":[...],"timestamp":"2026-05-08T10:00:00.000Z"}
{"esp_num":2,"sequence":1,"freq_mhz":2412,"rssi":-30,"noise_floor":-90,"iq":[...],"timestamp":"2026-05-08T10:00:00.050Z"}
```

#### 예시

```json
{
  "session_id": "a3f2c1d8-9b5e-4f23-8c11-7e6a9d4f5b21",
  "home_id": "HOME-101-1201",
  "s3_raw_csi_key": "baseline/HOME-101-1201/a3f2c1d8-9b5e-4f23-8c11-7e6a9d4f5b21/raw_csi.jsonl",
  "s3_raw_csi_url": "https://hereo-bucket.s3.ap-northeast-2.amazonaws.com/baseline/HOME-101-1201/.../raw_csi.jsonl?X-Amz-Algorithm=...",
  "n_frames": 11997,
  "n_nodes": 4,
  "n_subcarriers": 56,
  "requested_at": "2026-04-22T19:40:02.000Z"
}
```

### 3.2.2 `hereo.baseline.result` — 결과

| 필드 | 타입 | 설명 |
|---|---|---|
| `session_id` | string | 세션 ID |
| `home_id` | string | 세대 ID |
| `status` | string enum | `"SUCCESS"`, `"FAILED"` |
| `baseline` | object | `1.6 control/baseline`의 페이로드 필드 전체 |
| `error_code` | string (failed 시) | 실패 코드 |
| `error_message` | string (failed 시) | 실패 메시지 |
| `computed_at` | string | UTC 타임스탬프 |

#### 예시 (성공)

```json
{
  "session_id": "a3f2c1d8-9b5e-4f23-8c11-7e6a9d4f5b21",
  "home_id": "HOME-101-1201",
  "status": "SUCCESS",
  "baseline": {
    "home_id": "HOME-101-1201",
    "baseline_version": 3,
    "session_id": "a3f2c1d8-9b5e-4f23-8c11-7e6a9d4f5b21",
    "calibrated_at": "2026-04-22T20:05:17.000Z",
    "n_links": 6,
    "n_subcarriers": 56,
    "n_modes": 3,
    "mean_amplitude": [[12.3, 15.1, "..."]],
    "environmental_modes": [[0.14, 0.22, "..."]],
    "mode_energies": [0.452, 0.231, 0.178],
    "variance_explained": 0.861,
    "baseline_eigenvalue_count": 7
  },
  "computed_at": "2026-04-22T20:05:17.000Z"
}
```

#### 예시 (실패)

```json
{
  "session_id": "a3f2c1d8-9b5e-4f23-8c11-7e6a9d4f5b21",
  "home_id": "HOME-101-1201",
  "status": "FAILED",
  "error_code": "CALIBRATION_FAILED",
  "error_message": "Variance explained 0.42 below threshold (0.6)",
  "computed_at": "2026-04-22T20:05:17.000Z"
}
```

EC2는 이 메시지를 받아서 (1) DB에 baseline 레코드 저장, (2) **MQTT `hereo/{home_id}/control/baseline` 토픽으로 PUBLISH (QoS 1, retain=true)**.

## 3.3 도면 OCR 큐

### 3.3.1 `hereo.ocr.request` — 요청

FE가 도면 이미지를 S3에 업로드(presigned URL) → EC2가 메타 저장 후 발행.

| 필드 | 타입 | 설명 |
|---|---|---|
| `floor_plan_id` | integer/UUID | DB의 도면 레코드 ID |
| `building_id` | integer/UUID | 건물 ID |
| `category` | string enum | 도면 종류 — `"FLOOR"` (층 도면) / `"HOME"` (집 도면). **Sprint 6 이후 BE 는 HOME 카테고리에 대해 본 메시지를 발행하지 않음** (OCR 우회). 추후 AI 전처리 이미지 산출이 도입되면 다시 활성화 예정 — [`sprint6-home-plan-preprocessed-image-handoff.md`](./sprint6-home-plan-preprocessed-image-handoff.md) 참고 |
| `s3_image_key` | string | S3 원본 이미지 오브젝트 키 |
| `s3_image_url` | string | S3 pre-signed GET URL (Sprint 6: **유효 7일**) — GPU 가 이 URL 로 이미지 다운로드 |
| `requested_at` | string | UTC 타임스탬프 |

> **GPU → S3 접근**: `s3_image_url` 은 서명된 임시 URL 이므로 GPU 서버에 AWS 자격증명이 없어도 HTTP GET 으로 이미지를 내려받을 수 있다. CORS 는 브라우저 전용 제한이라 서버-to-서버 요청에는 무관.

#### 예시

```json
{
  "floor_plan_id": 142,
  "building_id": 7,
  "category": "FLOOR",
  "s3_image_key": "floor_plans/142/plan.jpg",
  "s3_image_url": "https://hereo-bucket.s3.ap-northeast-2.amazonaws.com/floor_plans/142/plan.jpg?X-Amz-Algorithm=...",
  "requested_at": "2026-04-22T11:00:00.000Z"
}
```

### 3.3.2 `hereo.ocr.result` — 결과

> 💡 **AI 5-12 변경**: GPU 가 polygon JSON 을 **MQ 메시지에 직접 담아** EC2 로 전달. EC2 가 MongoDB `floor_plans` 컬렉션에 저장.
> (이전: GPU 가 MongoDB 직접 저장 → mongo_doc_id 회신. 보안 정책상 GPU → EC2 MongoDB 직접 접속 불가로 방식 변경)

> 💡 **연결 방식**: GPU 는 AMQP(5672) 직접 대신 **STOMP over WSS** (`wss://{ec2}/rabbitmq-ws/`) 로 publish.
> nginx `/rabbitmq-ws/` → rabbitmq:15674 (Web-STOMP) 경유.

| 필드 | 타입 | 설명 |
|---|---|---|
| `floor_plan_id` | integer | 도면 ID |
| `status` | string enum | `"SUCCESS"`, `"FAILED"` |
| `polygon_json` | object (success 시) | OCR 추출 polygon JSON 전체 (BE 가 MongoDB 저장) |
| `display_overlay_s3_key` | string? (Sprint 7) | FLOOR pixel overlay 산출 S3 키 (반투명 zone overlay PNG). 미산출 시 null |
| `zone_index_s3_key` | string? (Sprint 7) | FLOOR hover/click 판정 mask PNG S3 키. 미산출 시 null |
| `zone_index_map` | object? (Sprint 7) | RGB/정수 ID → zoneId 매핑. 미산출 시 null |
| `error_code` | string (failed 시) | 실패 코드 |
| `error_message` | string (failed 시) | 실패 메시지 |
| `computed_at` | string | UTC 타임스탬프 |

> BE 는 RabbitMq ObjectMapper 의 `PropertyNamingStrategies.SNAKE_CASE` 설정으로 snake_case → camelCase 자동 변환 (`displayOverlayS3Key` / `zoneIndexS3Key` / `zoneIndexMap`). 셋 다 채워야 FE 가 image hover/click 모드로 전환됨. 자세한 wiring 명세: [`floor_zone_pixel_overlay_handoff.md`](./floor_zone_pixel_overlay_handoff.md) §"BE 수신 메시지 스키마".

#### 예시 (성공, Sprint 7 pixel overlay 포함)

```json
{
  "floor_plan_id": 142,
  "status": "SUCCESS",
  "polygon_json": { "schemaVersion": "floorplan_polygon_v2", "width": 2868, "height": 1584, "zones": [...] },
  "display_overlay_s3_key": "floor_plans/142/display_overlay.png",
  "zone_index_s3_key": "floor_plans/142/zone_index.png",
  "zone_index_map": { "0,0,1": "zone_00", "0,0,2": "zone_01" },
  "computed_at": "2026-04-22T11:01:23.000Z"
}
```

#### 예시 (성공, pixel overlay 산출 안 한 케이스 — Sprint 7 wiring 활성화 전)

```json
{
  "floor_plan_id": 142,
  "status": "SUCCESS",
  "polygon_json": { ... },
  "computed_at": "2026-04-22T11:01:23.000Z"
}
```

#### 예시 (실패)

```json
{
  "floor_plan_id": 142,
  "status": "FAILED",
  "error_code": "INVALID_IMAGE",
  "error_message": "Image resolution too low (320x240)",
  "computed_at": "2026-04-22T11:01:23.000Z"
}
```

EC2는 이 메시지 수신 후 (1) MongoDB `floor_plans` 에 polygon_json 저장 → `_id` 획득, (2) `floor_plan.ocr_status = DONE`, `mongo_doc_id` 갱신, (3) FE 에 STOMP `/topic/buildings/{buildingId}/floor-plans` 푸시.

---

# [4] 미정 사항 / 추후 기능 / 확정 사항

## 4.1 미정 사항

| # | 항목 | 비고 |
|---|---|---|
| 1 | `location_zone` 좌표계 **원점** 상세 (ESP 위치 기준 vs 도면 원점 기준) | 임베디드팀 확정 필요 |

## 4.2 추후 기능 (v2+)

| # | 항목 |
|---|---|
| F1 | WebSocket Baseline 세션 재개(RESUME) 지원 |
| F2 | Fire Event 내 Cold/Warm phase 구분 (MVP는 단일 FIRE 모드로 시작) |

## 4.3 ✅ 확정 사항

| 항목 | 값 |
|---|---|
| WebSocket / MQTT 인증 | **없음 (MVP)** |
| Healthcheck 주기 | **30초** |
| Healthcheck 필드 | **`home_id` + `timestamp` 최소 필드만** (CPU/메모리 제외) |
| Occupancy 송신 주기 | **500ms** (FE WS 스냅샷 주기와 동일) |
| `location_zone` x/y 단위 | **미터 (m)** |
| `location_zone` 방 단위 변환 | **서버 책임** |
| `status` enum 값 | `STABLE` / `WEAK` / `NONE` / `UNKNOWN` (4종) |
| Raw CSI 저장소 | **S3 (`baseline/{homeId}/{sessionId}/raw_csi.jsonl`, JSONL)** + MongoDB `raw_csi_chunks`에 세션 메타(frames 배열 없음) |
| Raw CSI 저장 TTL | **30일** (S3 lifecycle 정책 적용) |
| Raw CSI S3 업로드 방식 | **S3 Multipart Upload** — 5 MB 단위 Part 비동기 업로드, 세션 종료 시 Complete |
| Baseline 저장 위치 | **PG `baseline` 메타 + MongoDB `baseline_values` 본체** (S3 아카이브 안 함) |
| `control/baseline` Retained | **Yes** |
| `control/system` Retained | **No** (RPi 재부팅 시 IDLE로 시작, 이벤트 자동 복원 안 함) |
| `home_id` 형식 | `HOME-{buildingId}-{floor02d}{seq02d}` (예: `HOME-101-1201`) |
| BASELINE_LEARNING 종료 후 RPi 상태 | 자동 `IDLE` 복귀 |
| Incident 동시성 | 건물당 ACTIVE 1개 (FIRE/RESCUE 무관) |
| Fire Event 모드 | **MVP는 단일 모드** (Cold/Warm 미구현) |

---

# [5] 라이프사이클 & 이벤트 흐름

> 📌 이 섹션은 **RPi 관점에서 시간 순으로** 어떤 메시지가 오가는지 정리한다. 펌웨어/서버 담당자가 이 섹션만 읽어도 전체 상호작용을 이해할 수 있도록 작성.

---

## 5.1 RPi 초기 부팅 흐름

```
[전원 인가]
     │
     ▼
① WiFi 연결 (SSID/PW 프로비저닝 완료 전제)
     │
     ▼
② NTP 동기화 → 표준 UTC 시간 획득
     │
     ▼
③ MQTT 브로커 연결 (LWT 등록)
     │
     ▼
④ 자기 시리얼 토픽 구독 (home_id 모르는 상태)
   - hereo/device/{my_serial}/home-assignment
     │
     ▼
⑤ retained home-assignment 수신
   → home_id 획득 후 로컬 저장
   (등록 전이면 retained 없음 → 등록 시점까지 대기)
     │
     ▼
⑥ home_id 기반 토픽 구독
   - hereo/{home_id}/control/system
   - hereo/{home_id}/control/baseline   ← retained 있으면 즉시 수신
   - hereo/{home_id}/control/layout     ← retained 있으면 즉시 수신
     │
     ▼
⑦ retained baseline·layout 수신 시 → 로컬 저장
     │
     ▼
⑧ healthcheck 주기 송신 시작 (30초 간격)
     │
     ▼
⑨ 초기 상태: mode = IDLE
   (탐지 OFF, healthcheck만 유지)
   → control/system 명령 대기
```

> 💡 **화재경보기 부팅 흐름**도 유사: WiFi 연결 → NTP 동기화 → MQTT 연결 → `hereo/device/{my_serial}/home-assignment` 구독 → retained 수신 후 자기 home_id 알게 됨 → 이후 자체 감지기 trigger 시 `hereo/{home_id}/event/firealarm` 발신 가능.

---

## 5.2 디바이스 등록 흐름

### 5.2.1 RPi 등록

```
관리자 (FE)              EC2 서버                MQTT Broker          RPi (대기 중)
     │                       │                       │                    │
     │ POST /homes/          │                       │                    │
     │ {homeId}/rpi          │                       │                    │
     │ { rpiDeviceId }       │                       │                    │
     ├──────────────────────▶│                       │                    │
     │                       │ DB 저장 (rpi_device)  │                    │
     │                       │                       │                    │
     │                       │ MQTT PUBLISH          │                    │
     │                       │ hereo/device/{serial} │                    │
     │                       │  /home-assignment     │                    │
     │                       │ (retained, QoS 1)     │                    │
     │                       ├──────────────────────▶│                    │
     │                       │                       ├───────────────────▶│
     │                       │                       │                    │ home_id 저장
     │                       │                       │                    │ → 이후 home_id 토픽 활성
     │ 201 Created           │                       │                    │
     │◀──────────────────────│                       │                    │
```

### 5.2.2 화재경보기 등록 (RPi와 동일 패턴)

```
관리자 (FE) → EC2 서버: POST /homes/{homeId}/fire-sensor { serialNumber }
EC2 서버: DB 저장 (fire_sensor) → MQTT PUBLISH hereo/device/{serial}/home-assignment (retained)
화재경보기: home_id 수신 → 이후 firealarm 토픽 발신 가능
```

### 5.2.3 ESP 일괄 등록 → layout 토픽 발신

ESP 노드는 자체 통신 안 함. 서버가 도면 + 좌표를 RPi에게 전달.

```
관리자 (FE)              EC2 서버                MQTT Broker          RPi
     │                       │                       │                    │
     │ POST /homes/          │                       │                    │
     │ {homeId}/esp-nodes    │                       │                    │
     │ [ {espNum,            │                       │                    │
     │   x, y}, ... ]        │                       │                    │
     ├──────────────────────▶│                       │                    │
     │                       │ DB 저장 (esp_node)    │                    │
     │                       │ (트랜잭션, 전부 성공  │                    │
     │                       │  or 전체 롤백)        │                    │
     │                       │                       │                    │
     │                       │ ▶ HOME 도면 polygon   │                    │
     │                       │   조회 (MongoDB)      │                    │
     │                       │ ▶ ESP 좌표 조회       │                    │
     │                       │ ▶ payload 조립         │                    │
     │                       │                       │                    │
     │                       │ MQTT PUBLISH          │                    │
     │                       │ hereo/{home_id}/      │                    │
     │                       │  control/layout       │                    │
     │                       │ (retained, QoS 1)     │                    │
     │                       ├──────────────────────▶│                    │
     │                       │                       ├───────────────────▶│
     │                       │                       │                    │ floor_plan + esp_nodes
     │                       │                       │                    │ 로컬 저장
     │ 201 Created [...]     │                       │                    │
     │◀──────────────────────│                       │                    │
```

> ⚠️ **HOME 도면이 매핑되어 있어야 layout 발신 가능**. 도면 없으면 4xx 에러 (또는 layout 발신 보류).
> ⚠️ **ESP 일괄 등록은 1회**. 도면 매핑 → RPi 등록 → 화재경보기 등록 → ESP 등록 순으로 진행.

---

## 5.3 Baseline 수집 흐름

```
 FE / 관리자          EC2 서버              RPi                 GPU
      │                   │                   │                  │
      │ POST /baseline/   │                   │                  │
      │ trigger           │                   │                  │
      ├──────────────────▶│                   │                  │
      │                   │ MQTT              │                  │
      │                   │ control/system    │                  │
      │                   │ {mode:            │                  │
      │                   │  BASELINE_        │                  │
      │                   │  LEARNING}        │                  │
      │                   ├──────────────────▶│                  │
      │                   │                   │                  │
      │                   │◀═ WS CONNECT ═════│                  │
      │                   │  /ws/baseline/    │                  │
      │                   │   {home_id}       │                  │
      │                   │                   │                  │
      │                   │◀═ session_start ══│                  │
      │                   │═ session_ack ════▶│                  │
      │                   │                   │                  │
      │                   │◀═ csi_frame ×N ═══│  (20Hz × 10분    │
      │                   │  (~12,000개)      │   = 12,000프레임)│
      │                   │                   │                  │
      │                   │═ progress ═══════▶│  (주기, 선택)    │
      │                   │                   │                  │
      │                   │◀═ session_end ════│                  │
      │                   │═ session_closed ═▶│                  │
      │                   │═ WS CLOSE ═══════▶│                  │
      │                   │                   │ mode=IDLE 복귀   │
      │                   │                   │ (healthcheck만)  │
      │                   │                   │                  │
      │                   │ MongoDB 저장      │                  │
      │                   │                   │                  │
      │                   │ RabbitMQ enqueue  │                  │
      │                   │ baseline.compute  │                  │
      │                   ├───────────────────────────────────────▶│
      │                   │                   │                  │ SVD 계산
      │                   │                   │                  │ (수 초~수 분)
      │                   │ RabbitMQ result   │                  │
      │                   │◀───────────────────────────────────────│
      │                   │ baseline.result   │                  │
      │                   │                   │                  │
      │                   │ MQTT PUBLISH      │                  │
      │                   │ control/baseline  │                  │
      │                   │ (retained, QoS 1) │                  │
      │                   ├──────────────────▶│                  │
      │                   │                   │ 로컬 저장         │
      │                   │                   │ (다음 사용 대기) │
```

**핵심 포인트**
- `session_closed` 수신 즉시 RPi는 **자동으로 IDLE 복귀**. 별도 STOP_SCAN 불필요.
- GPU 계산은 수 분 걸릴 수 있으나 WS는 이미 닫힘. RPi는 `control/baseline` 토픽에서 결과 대기.
- **Retained** 덕분에 계산 중 RPi가 재부팅돼도 복귀 시 최신 baseline 자동 수신.

---

## 5.4 화재 이벤트 흐름

```
[화재경보기 자체 감지기 trigger (세대 A 내부)]
     │
     ▼
화재경보기 (세대 A) — 자체 MQTT 통신
  ├─ 자기 home_id = HOME-A (이전 home-assignment로 받음)
  └─ MQTT PUBLISH (QoS 1, 1회)
     hereo/{home_A}/event/firealarm
     │
     ▼
EC2 서버
  ├─ 건물 조회: 해당 건물에 ACTIVE incident 없음
  ├─ 신규 incident 생성 (mode=FIRE, origin_home_id=A)
  └─ MQTT PUBLISH 건물 전 RPi에 fanout:
     hereo/{home_X}/control/system
     { command: START_SCAN, mode: FIRE }
     │
     ▼
각 세대 RPi (A, B, C, ...)
  ├─ mode = FIRE 전환
  ├─ ESP 노드 스캔 시작 (control/layout으로 받은 도면+ESP 좌표 활용)
  └─ MQTT PUBLISH 500ms 주기 (QoS 0):
     hereo/{home_X}/event/occupancy
     (location_zone은 도면 절대좌표)
     │
     ▼
EC2 서버
  ├─ occupancy 수신 → enrichment
  │   (alive_node ID → (home_id, esp_num) 매핑, 도면 polygon 매핑으로 zone_id/label 산출)
  ├─ (10초마다) incident_occupancy_snapshot 저장
  └─ WS /topic/buildings/{buildingId}/live 500ms push
     /topic/fire-buildings 다음 스냅샷 반영
```

> 📌 **화재 번짐이 있어도 `origin_home_id`는 1개로 고정**
> 불이 B세대로 번져 B의 화재경보기가 trigger되어 firealarm을 발신하더라도, 서버는 이미 ACTIVE FIRE incident가 있는 건물이라 **무시**(로그만 남김). `origin_home_id`는 최초 발화 세대로 유지.

---

## 5.5 긴급 구조 (RESCUE) 흐름

```
[FE 관리자 수동 트리거]
     │
     ▼
FE → EC2: POST /homes/{home_id}/rescue/start
     │
     ▼
EC2
  ├─ 건물 내 ACTIVE incident 있으면 409 Conflict 반환
  ├─ 신규 incident 생성 (mode=RESCUE, origin_home_id=home_id)
  └─ MQTT PUBLISH 대상 세대에만:
     hereo/{home_id}/control/system
     { command: START_SCAN, mode: RESCUE }
     │
     ▼
대상 RPi
  ├─ mode = RESCUE
  └─ MQTT PUBLISH 500ms 주기:
     hereo/{home_id}/event/occupancy
     │
     ▼
EC2: occupancy 수신 → WS 푸시 (FIRE와 동일)
     (단, /live 스냅샷 배열에서 대상 세대 외는 liveState=null)
     │
     ▼
종료는 5.6과 동일
```

---

## 5.6 이벤트 종료 흐름

```
[FE 관리자: 상황 종료 버튼]
     │
     ▼
FE → EC2: POST /incidents/{incident_id}/close
     │
     ▼
EC2
  ├─ incident.status = CLOSED, ended_at 기록
  ├─ MQTT PUBLISH 대상 세대에:
  │  hereo/{home_X}/control/system
  │  { command: STOP_SCAN, mode: IDLE }
  │  (FIRE면 건물 전 세대, RESCUE면 대상 세대만)
  ├─ WS /topic/buildings/{id}/live 채널 주기 push 중단
  └─ WS /topic/fire-buildings 다음 스냅샷에서 해당 이벤트 제거
     │
     ▼
각 RPi
  ├─ mode = IDLE 복귀
  ├─ occupancy 송신 중단
  └─ healthcheck만 유지
```

---

## 5.7 RPi 모드 전이 다이어그램

```
             ┌──────────────┐
   (부팅)    │              │  control/system
 ──────────▶ │    IDLE      │◀─── {STOP_SCAN, IDLE}
             │  healthcheck │
             │   만 유지    │
             └──────────────┘
                    │ control/system
          ┌─────────┼─────────┐
          │         │         │
          ▼         ▼         ▼
   {FIRE}      {RESCUE}  {BASELINE_LEARNING}
          │         │         │
          ▼         ▼         ▼
   ┌──────────┐┌─────────┐┌──────────────┐
   │   FIRE   ││ RESCUE  ││  BASELINE    │
   │          ││         ││  LEARNING    │
   │ occupancy││occupancy││  WS 업로드   │
   │ 500ms    ││ 500ms   ││  ~10분       │
   └──────────┘└─────────┘└──────────────┘
                                │
                                │ session_closed
                                ▼ (자동)
                             IDLE로 복귀
```

---

# [6] 부록 — ESP32 ADR-018 Raw Frame 참고

> RPi 내부에서 ESP ↔ RPi 구간에 흐르는 원시 바이너리 포맷. **BE는 직접 파싱하지 않음**. WebSocket 업스트림에서 JSON화된 값만 다룸. 참고용 기록.

RuView 프로젝트의 `csi_collector.h` 및 `main.rs::parse_esp32_frame`에서 확인:

```
Offset  Size  Field
0       4     Magic: 0xC5110001
4       1     Node ID
5       1     Number of antennas
6       2     Number of subcarriers (LE u16)
8       4     Frequency MHz (LE u32)
12      4     Sequence number (LE u32)
16      1     RSSI (i8)
17      1     Noise floor (i8)
18      2     Reserved
20      N*2   I/Q pairs (n_antennas × n_subcarriers × 2 bytes, int8 each)
```

RuView 기본 파라미터: `n_antennas=1`, `n_subcarriers=56`, 20Hz, ~5KB/s/node.

---

*이 문서는 진화합니다. 통신 계약이 바뀌면 해당 섹션을 즉시 갱신하세요.*
