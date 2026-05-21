# HERE:O 트러블슈팅 모음

> git 커밋 이력(fix/hotfix/perf 총 179건)에서 발표에 쓸 만한 트러블슈팅을 선별·정리한 문서.

---

## 📌 트러블슈팅 한눈에 보기

| # | 영역 | 제목 | 핵심 수치 |
|---|---|---|---|
| 1 | BE | MQTT maxInflight 한계 — 화재 알림 대량 발행 실패 | 10→200 (1줄 수정) |
| 2 | BE | MQTT 500ms 폭풍 쿼리 — P50 응답 2025ms, 에러율 25% | P50 2025ms → 169ms (-92%), 에러율 0% |
| 3 | BE | MongoDB 인덱스 충돌로 서버 기동 불가 | 부팅 시 drop→재생성으로 해결 |
| 4 | BE/Infra | S3 presigned URL 만료로 도면 이미지 깨짐 | 600초 → 604800초(7일) |
| 5 | Embedded | ESP TX/RX 역할 전환 경쟁 조건 — CSI 수집 중단 | 39개 파일 4207줄 리팩토링 |
| 6 | Embedded | RPi-ESP UDP 재접속 실패 & 타임스탬프 비동기 | hotfix 2건 연속 투입 |
| 7 | AI | OCR Worker STOMP ACK 서명 불일치 — Bad transaction | keyword 인자로 변경 |
| 8 | AI | STOMP 연결 stale로 OCR 결과 publish 누락 | 재시도 로직 추가 |
| 9 | AI/FE | GPU OCR 폴리곤 형식이 FE 기대 형식과 불일치 | normalizePolygonJson() 추가 |
| 10 | AI/FE | 3D 렌더링 화면이 비는 문제 — 픽셀 좌표 vs 미터 단위 | width=20m 기준 정규화 |
| 11 | Embedded | IDLE CSI가 FIRE 추론을 오염 | 모드별 파이프라인 격리 |
| 12 | Embedded | ESP-IDF v6.0 업그레이드 빌드 에러 | CMakeLists + ds18b20 재작성 |
| 13 | Infra | Nginx 기본 연결 수 한계 + S3 업로드 스레드 고갈 | worker_connections 1024→4096 / pool 4→16 |

---

## 상세 트러블슈팅

---

### 1. MQTT maxInflight 한계 — 화재 알림이 대형 빌딩에서 일부 누락

**커밋**: `ad09ab5` `fix/BE: MQTT maxInflight 10→200 - 대형 빌딩 firealarm START_SCAN 일괄 발행 실패 수정`

#### 상황
화재 이벤트 발생 시 서버는 해당 건물의 모든 세대(수십~수백 개)에 `START_SCAN` 명령을 MQTT로 일괄 발행해야 한다. 테스트 환경(소규모)에서는 정상이었으나, 빌딩 단위 부하 테스트에서 일부 세대에 명령이 전달되지 않는 문제가 발생했다.

#### 원인
Spring MQTT 클라이언트의 `maxInflight` 기본값이 **10**으로 설정되어 있었음.  
`maxInflight`는 ACK 없이 동시에 전송할 수 있는 메시지 수 상한인데, 수십 세대에 동시 발행 시 이를 초과 → 초과분 메시지 드롭.

#### 해결
`MosquittoConfiguration.kt`에 `maxInflight(200)` 1줄 추가.

```kotlin
// Before
factory.setMaxInflight(10) // 기본값 - 수정 전 명시 없었음

// After
factory.setMaxInflight(200)
```

#### 교훈
> 기본값은 소규모 환경에서 숨어있다가 실제 서비스 규모가 되면 터진다.  
> MQTT처럼 대량 발행이 예상되는 경우 maxInflight를 반드시 시나리오 기준으로 설정해야 한다.

---

### 2. MQTT 500ms 폭풍 쿼리 — 서버 응답 2초, 에러율 25%

**커밋**: `bb3c614` `6e0f830` `d844942` (Phase 1 성능 최적화 시리즈)

#### 상황
ESP 노드들이 재실 상태를 500ms마다 MQTT로 전송한다. 서버는 수신할 때마다 DB에서 ESP 노드 정보를 조회했다. 빌딩 202개, 홈 11,496개 규모 부하 테스트에서 **P50 응답 2025ms, 에러율 25%** 발생.

#### 원인 분석

```
[문제 흐름]
MQTT 수신 (500ms마다)
  → OccupancyHandler
  → espNodeRepository.findByHomeId()   ← DB 쿼리 발생
  → homeRepository.findAll()           ← 브로드캐스터도 매번 조회
  → buildingRepository.findById()

수신량: 초당 수백 건 × DB 쿼리 = 초당 수천 DB I/O
```

단일 MQTT 콜백 스레드에서 동기 처리 → 처리 지연 누적 → 큐 쌓임 → 타임아웃.

#### 해결 (3단계)

**Step 1 — Caffeine 인메모리 캐시 도입**
```kotlin
// EspNodeCacheService.kt
@Cacheable("espNodes", key = "#homeId")  // TTL 5분
fun getByHomeId(homeId: String): List<EspNode>

// HomeCacheService.kt
@Cacheable("homesByBuilding", key = "#buildingId")  // TTL 30초

// BuildingCacheService.kt
@Cacheable("buildingsById", key = "#buildingId")  // TTL 60초
```
→ 500ms마다 발생하던 DB 쿼리 → TTL 주기로 1회

**Step 2 — MQTT 콜백 전용 스레드풀 병렬화**
```kotlin
// MqttSubscriber.kt
// Before: 단일 콜백 스레드에서 순차 처리
// After: 수신만 콜백 스레드, 처리는 executor에 위임
mqttHandlerExecutor.execute {
    val payloadCopy = payload.copyOf()  // 스레드 안전 복사
    handler.handle(payloadCopy)
}
```

**Step 3 — HikariCP / Scheduler 스레드풀 조정**
- HikariCP `maximum-pool-size` 10 → 30
- Broadcaster 전용 스케줄러 스레드풀 분리 (poolSize=4)

#### 결과

| 지표 | Before | After | 개선 |
|---|---|---|---|
| P50 응답시간 | 2,025ms | 169ms | -92% |
| 에러율 | 25% | 0% | - |
| 처리량 | 27,884건 | 133,688건 | +379% |

#### 교훈
> IoT처럼 고빈도 메시지를 처리하는 시스템에서는 "매번 DB 조회"가 치명적이다.  
> 캐시 TTL을 데이터 변경 주기에 맞게 설계하면 DB 부하를 90% 이상 줄일 수 있다.

---

### 3. MongoDB 인덱스 충돌로 서버 기동 불가

**커밋**: `e05c823` `fix: MongoDB 인덱스 이름 충돌로 BE 기동 실패 방지`

#### 상황
개발 중 MongoDB 인덱스 필드명을 변경했더니, 다음 서버 기동 시 `IndexKeySpecsConflict` 예외가 발생하며 Spring Boot가 아예 뜨지 않았다.

#### 원인
MongoDB는 인덱스 이름이 같더라도 키 스펙이 다르면 `ensureIndex` 시 충돌 에러를 던진다.  
구버전 인덱스가 컬렉션에 남아 있는 상태에서 필드명이 바뀐 새 인덱스를 생성하려고 하면 충돌.

```
기존 인덱스: name="floor_plan_id_1", key={floor_plan_id: 1}
변경 후 시도: name="floor_plan_id_1", key={floorPlanId: 1}  ← 같은 이름, 다른 스펙 → CONFLICT
```

#### 해결
`MongoIndexConfiguration.kt`에 부팅 시 구버전 인덱스를 먼저 drop하는 마이그레이션 추가.

```kotlin
fun migrateStaleIndexes() {
    // 이름이 일치하지만 스펙이 다른 인덱스를 먼저 제거
    collection.dropIndex("stale_index_name")
    // 이후 ensureIndex 정상 실행
}
```

#### 교훈
> MongoDB 스키마리스의 함정: 인덱스는 스키마 변경의 영향을 받는다.  
> 필드명 변경 시 기존 인덱스 명시적 drop을 부팅 로직에 포함시켜야 한다.

---

### 4. S3 presigned URL 만료로 도면 이미지가 갑자기 깨짐

**커밋**: `0ba865c` `fix: S3 presigned GET URL 만료 시간을 7일로 연장`

#### 상황
건물 상세 페이지를 열어두고 있으면 도면 이미지가 갑자기 `403 Forbidden`으로 깨지는 민원이 발생. 처음에는 간헐적이라 재현이 어려웠다.

#### 원인
S3 presigned GET URL 만료 시간이 **600초(10분)**으로 설정되어 있었다.  
페이지 진입 시 URL 발급 → 10분 후 URL 만료 → 이미지 요청 시 403.

#### 해결
AWS SigV4 presigned URL 최대 유효 기간인 **604800초(7일)**로 상향.  
PUT(업로드)용 URL은 보안상 기존 300초 유지.

```yaml
# application-prod.yml
s3:
  presigned-get-expiry-seconds: 604800   # 7일 (AWS 최대치)
  presigned-put-expiry-seconds: 300      # 업로드용은 짧게 유지
```

#### 교훈
> presigned URL 만료 시간은 "그 리소스가 얼마나 오래 화면에 머무는가"를 기준으로 설정해야 한다.  
> 도면처럼 장시간 표시되는 정적 자산은 긴 만료 시간이 적합하다.

---

### 5. ESP TX/RX 역할 전환 경쟁 조건 — CSI 수집 중단

**커밋**: `6c5419e` `fix(emb): stabilize ESP role switching + CSI on router AP`  
(39개 파일, 4207줄 추가/수정)

#### 상황
WiFi CSI 측정은 ESP32-S3 노드가 TX(신호 송신)와 RX(CSI 수신) 역할을 나눠 수행한다. TX 노드가 오프라인이 되면 RX 노드 중 하나가 TX로 승격해야 한다.  
실제 환경에서 TX 노드가 빠지거나 재부팅되면 CSI 수집이 멈추는 문제가 반복 발생.

#### 원인 (복합적)

**문제 1**: WiFi HELLO 복구와 CSI 재접속이 동시에 발생할 때 중복 `wifi_connect()` 호출 → ESP watchdog 타임아웃

**문제 2**: TX 탈락 감지 후 승격 후보 노드에게 역할 전환을 요청했지만 READY 확인 없이 바로 진행 → 후보가 준비 안 된 상태에서 TX 역할 수행 → CSI 누락

**문제 3**: Router AP 환경에서 BSSID가 바뀌면 CSI 측정 대상을 잃어버림

#### 해결

```
[역할 전환 흐름 개선]
Before:
  TX 탈락 감지 → 다음 RX에게 TX 승격 명령 → (확인 없이) CSI 시작

After:
  TX 탈락 감지
    → READY quorum 대기 (후보 노드 준비 확인)
    → TX 승격 명령 발송
    → 승격 완료 ACK 수신
    → CSI 수집 재개
```

```c
// role_control.c — wifi connect 중복 방지
if (is_connecting) return;  // 이미 연결 중이면 skip
is_connecting = true;
wifi_connect(...);
```

#### 교훈
> 분산 하드웨어 시스템에서 역할 전환은 "명령 발송"으로 끝나지 않는다.  
> READY quorum 같은 확인 메커니즘 없이는 경쟁 조건이 반드시 발생한다.

---

### 6. RPi-ESP UDP 재접속 실패 & 타임스탬프 비동기

**커밋**: `2f6fb87` `hotfix: rpi-esp udp 신호 끊김 시 재접속 실패 수정`  
**커밋**: `c64c1e0` `hotfix: synchronize RPI and ESP collection timestamps`

#### 상황 A — UDP 재접속
WiFi 환경 변화로 ESP→RPi UDP 스트림이 끊겼을 때, 재접속 로직이 동작하지 않아 CSI 데이터 수신이 영구 중단.

#### 원인 A
재접속 처리 코드에 불필요하게 복잡한 상태 관리가 있었고, 엣지 케이스에서 재접속 트리거가 누락됨.

#### 해결 A
재접속 로직을 단순화(82줄 → 8줄). 불필요한 상태 플래그 제거.

#### 상황 B — 타임스탬프 비동기
수집된 CSI 데이터를 분석하면 ESP(수신 노드)의 타임스탬프와 RPi(게이트웨이)의 타임스탬프가 최대 수백ms 어긋나 있었다. ML 모델의 시계열 입력이 오염되는 문제.

#### 원인 B
ESP의 로컬 타이머 카운터와 RPi의 시스템 시계가 기준이 달랐다. NTP 동기화 이후에도 ESP가 자체 카운터로 타임스탬프를 찍고 있었다.

#### 해결 B
RPi에서 수집 세션 시작 시 ESP에 기준 타임스탬프를 전파, 이후 ESP는 이 기준에 오프셋으로 타임스탬프 계산.

#### 교훈
> 다른 하드웨어 간 시계 동기화는 가정이 아니라 코드로 강제해야 한다.  
> 타임스탬프 비동기는 데이터가 쌓인 후에야 발견되므로 초기에 검증 루틴을 심어두어야 한다.

---

### 7. OCR Worker STOMP ACK 서명 불일치 — Bad transaction 에러

**커밋**: `a29277b` `fix(ai): OCR worker consumer ACK signature mismatch 해소`

#### 상황
GPU OCR Worker가 RabbitMQ에서 메시지를 소비한 뒤 ACK를 보낼 때, 간헐적으로 `Bad transaction` 에러가 발생하며 메시지가 재큐잉됨. 동일한 OCR 작업이 중복 처리되는 현상 관찰.

#### 원인
Python `stomp.py` 라이브러리의 `ack()` 메서드는 첫 번째 positional 인자를 `transaction`으로 해석한다. 코드에서 `ack(message_id, subscription_id)` 형태로 호출 시 `subscription_id`가 `transaction` 파라미터로 오해석되어 Bad transaction 에러 발생.

```python
# Before (버그)
conn.ack(message_id, subscription_id)
# stomp.py 내부: ack(transaction=subscription_id, ...)  ← 잘못 해석

# After (수정)
conn.ack(message_id, subscription=subscription_id)
# 명시적 keyword 인자로 전달
```

#### 교훈
> 서드파티 라이브러리의 positional 인자는 버전마다 해석이 달라질 수 있다.  
> 메시지 브로커 ACK/NACK처럼 幂等性(멱등성)이 중요한 코드는 반드시 keyword 인자를 명시해야 한다.

---

### 8. STOMP 연결 stale — OCR 결과가 조용히 사라짐

**커밋**: `ca7bf90` `fix(ai): retry OCR result publish on stale STOMP connection`

#### 상황
GPU OCR 처리가 완료되었지만 `ocr.result` 큐에 결과가 도달하지 않는 현상이 간헐적으로 발생. 에러 로그도 없었다.

#### 원인
GPU 서버의 STOMP 연결이 유휴 상태에서 브로커에 의해 끊겼는데(stale connection), 라이브러리가 이를 감지하지 못하고 publish 시도 → 조용한 실패.

#### 해결
Publish 실패 시 연결 재수립 후 재시도하는 retry 래퍼 추가. 재시도 횟수와 백오프 적용.

```python
# producer.py
def publish_with_retry(self, destination, body, max_retries=3):
    for attempt in range(max_retries):
        try:
            self._ensure_connected()
            self.conn.send(destination, body)
            return
        except Exception:
            self._reconnect()
    raise PublishError("max retries exceeded")
```

#### 교훈
> 장시간 실행되는 워커는 메시지 브로커 연결이 언제든 끊길 수 있다고 가정해야 한다.  
> "조용한 실패"는 에러 로그조차 없어 발견이 늦다 — 발행 확인 메커니즘이 필수다.

---

### 9. GPU OCR 폴리곤 형식 ≠ FE 렌더링 형식

**커밋**: `4e86c72` `fix: GPU polygon 형식 → FE 렌더링 형식 변환`

#### 상황
도면 OCR이 성공적으로 완료되어 polygon_json이 저장되었는데, 프론트엔드 도면 화면에 방 구역이 표시되지 않았다.

#### 원인
GPU 워커와 FE가 서로 다른 데이터 구조를 기대하고 있었다.

```json
// GPU OCR 결과 형식
{
  "original_shape": [1289, 916],
  "regions": [
    {
      "polygons": {
        "SPA": [...],
        "STR": [...]
      }
    }
  ]
}

// FE 기대 형식
{
  "width": 1289,
  "height": 916,
  "zones": [
    { "id": "...", "label": "거실", "points": [...] }
  ]
}
```

#### 해결
BE에서 FE로 내려주는 시점에 `normalizePolygonJson()` 변환 함수 적용. GPU 결과 형식은 유지하되 클라이언트 계층에서 변환.

#### 교훈
> 팀 간 인터페이스 계약을 코드로 명시하지 않으면 이런 불일치가 통합 시점에 터진다.  
> 변환 로직은 컨슈머 측에 두는 것이 GPU 워커 독립성 유지에 유리하다.

---

### 10. 3D 렌더링 화면이 텅 빔 — 픽셀 좌표 vs 미터 단위

**커밋**: `4f941cc` `fix: GPU polygon 픽셀 좌표 → 미터 스케일 정규화로 3D 렌더링 복구`

#### 상황
도면 폴리곤이 3D 뷰에서 렌더링되어야 하는데 화면이 완전히 비어 있었다. 데이터는 정상적으로 내려오고 있었다.

#### 원인
Three.js는 미터(m) 단위 좌표계를 기준으로 동작한다.  
GPU OCR이 반환한 폴리곤 좌표는 원본 이미지 픽셀 기준(최대 1289px).  
카메라 기본 frustum 안에 1289px 좌표가 들어오면 완전히 시야 밖 → 빈 화면.

```
픽셀 좌표: points = [(0,0), (1289, 0), (1289, 916), (0, 916)]
Three.js 입장: 1289미터 크기 물체 → 카메라에서 너무 멀어 보이지 않음
```

#### 해결
`original_shape` 기준으로 가로 20m 스케일에 맞춰 비율 유지 정규화.

```typescript
// floorPlan.ts
const scaleX = TARGET_WIDTH_METERS / originalWidth;   // 20m 기준
const scaleY = scaleX;  // 비율 유지
return points.map(([x, y]) => [x * scaleX, y * scaleY]);
```

#### 교훈
> 좌표계는 팀 간 암묵적 합의가 아닌 명시적 계약이 필요하다.  
> AI/GPU 팀은 픽셀, 3D 렌더링 팀은 미터 — 경계에서 반드시 변환 레이어를 정의해야 한다.

---

### 11. IDLE CSI가 FIRE 추론을 오염

**커밋**: `4e7c5c6` `fix: IDLE CSI from polluting fire inference 막음`

#### 상황
화재 발생 후 FIRE 모드로 전환했는데, 위치 추정 정확도가 낮고 재실 판단이 불안정했다.

#### 원인
모드 전환 직후 파이프라인 내에 IDLE 모드에서 수집된 CSI 프레임이 남아 있었다.  
FIRE 모드 추론기가 이 구버전 IDLE 데이터를 입력으로 사용.

```
[버그 흐름]
IDLE 모드 → CSI 버퍼에 IDLE 프레임 쌓임
모드 전환 (IDLE → FIRE)
FIRE 추론 시작 → 버퍼에서 프레임 가져옴 ← IDLE 프레임 유입!
위치 추정 오염
```

#### 해결
모드 전환 시 CSI 수신 파이프라인 버퍼를 플러시하고, 추론기 입력에 모드 태그 검증 추가.

```python
# csi_receiver.py
def on_mode_change(self, new_mode):
    self.frame_buffer.clear()  # 이전 모드 데이터 전량 폐기
    self.current_mode = new_mode
```

#### 교훈
> 상태 머신에서 모드 전환은 이전 상태의 데이터가 새 상태로 유입되는 경로를 모두 차단해야 한다.  
> 특히 ML 파이프라인은 입력 오염에 취약하다 — 모드 태깅과 버퍼 초기화가 필수다.

---

### 12. ESP-IDF v6.0 업그레이드 후 빌드 에러

**커밋**: `a5dcd06` `fix: alarm-player 컴포넌트 ESP-IDF v6.0 빌드 에러 해결`  
**커밋**: `8ee31a2` `refactor: ds18b20 진단 로그 제거하고 원본 동작 복구`

#### 상황
ESP-IDF를 v5.x → v6.0으로 업그레이드 후 `alarm-player` 컴포넌트 빌드 실패.  
ds18b20 온도 센서 드라이버도 진단 로그로 인해 실제 동작이 가려지는 문제.

#### 원인
v6.0에서 변경된 API:
- `CMakeLists.txt`의 컴포넌트 의존성 선언 방식 변경
- ds18b20 드라이버에서 사용하는 일부 내부 API deprecated

#### 해결
- `alarm-player/CMakeLists.txt` 의존성 선언 업데이트
- ds18b20.c 드라이버 재작성 (진단 로그 제거, 원본 동작 복구)
- OpenCV 연동 컴포넌트를 별도 빌드로 분리 (`ac42c9a`)

#### 교훈
> 임베디드 프레임워크 버전 업그레이드는 반드시 변경 로그를 먼저 확인.  
> ESP-IDF v6.0은 컴포넌트 CMakeLists 구조가 이전 버전과 다르다.

---

### 13. Nginx 연결 한계 + S3 업로드 스레드 고갈

**커밋**: `d844942` `perf: Phase 1 나머지 최적화`

#### 상황 A — Nginx
동시 접속자가 늘어날수록 연결 거부가 발생하기 시작.

#### 원인 A
Nginx `worker_connections` 기본값 **1024**. 세대 수 × 폴링 연결 수가 이를 초과.

#### 해결 A
```nginx
# main-nginx.conf
events {
    worker_connections 4096;  # 1024 → 4096
}
```

#### 상황 B — S3 업로드 스레드 고갈
100세대 동시 baseline 수집 시 CSI 데이터 S3 업로드에서 `RejectedExecutionException` 발생.

#### 원인 B
S3 업로드 executor의 기본 스레드풀이 소규모 기준으로 설정되어 있었음.

#### 해결 B
```yaml
# application-prod.yml
s3:
  executor:
    core-pool-size: 16   # 4 → 16
    max-pool-size: 32    # 8 → 32
    queue-capacity: 200  # 64 → 200
```