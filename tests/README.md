# HERE:O 부하 테스트

Before/After 비교로 인프라 개선 효과를 수치로 증명하기 위한 테스트 모음.

## 디렉터리 구조

```
tests/
  k6/
    config.js               # 공통 설정 (BASE_URL 등)
    01_rest_api.js          # REST API 처리량 측정
    02_websocket_stomp.js   # STOMP 동시 연결 측정
    03_mixed_load.js        # 혼합 부하 (REST + WebSocket)
  locust/
    mqtt_burst.py           # MQTT 버스트 (Locust)
  scripts/
    collect_metrics.sh      # EC2 서버 메트릭 수집
  results/
    before/                 # 현재 구조 측정 결과
    after_phase1/           # 코드 최적화 후 측정 결과
    after_phase4/           # ECS+ALB 이전 후 측정 결과
```

## 사전 준비

### k6 설치

```bash
# Windows (Chocolatey)
choco install k6

# macOS
brew install k6

# Docker (설치 없이)
docker pull grafana/k6
```

### config.js 설정 확인

`tests/k6/config.js`에서 `BUILDING_ID`를 실제 서버에 존재하는 값으로 변경.

```bash
# 서버에서 빌딩 ID 확인
curl https://k14a206.p.ssafy.io/api/v1/buildings?page=0&size=5
```

---

## 실행 방법

### Phase 0: Before 측정 (현재 서버 상태)

**터미널 1 — 서버 메트릭 수집 (테스트 전 EC2에서 시작)**
```bash
ssh -i ~/Documents/K14A206T.pem ubuntu@k14a206.p.ssafy.io \
  "bash -s -- /tmp/before_metrics.log" < tests/scripts/collect_metrics.sh &
```

**터미널 2 — k6 테스트 순서대로 실행**
```bash
cd tests/k6

# 1. REST API
k6 run --env BASE_URL=https://k14a206.p.ssafy.io \
       --env BUILDING_ID=1 \
       01_rest_api.js

# 2. WebSocket STOMP
k6 run --env BASE_URL=https://k14a206.p.ssafy.io \
       02_websocket_stomp.js

# 3. 혼합 부하
k6 run --env BASE_URL=https://k14a206.p.ssafy.io \
       --env BUILDING_ID=1 \
       03_mixed_load.js
```

**터미널 3 — MQTT 버스트 (Locust)**
```bash
cd tests/locust
pip install locust paho-mqtt

locust -f mqtt_burst.py \
  --headless -u 50 -r 5 --run-time 5m \
  --host wss://k14a206.p.ssafy.io
```

---

## 측정 항목 및 결과 기록표

| 측정 항목 | Before | After Phase1 | After Phase4 |
|---------|--------|-------------|-------------|
| REST P50 응답시간 (ms) | **166** | | |
| REST P95 응답시간 (ms) | **451** | | |
| REST P99 응답시간 (ms) | **634** | | |
| REST Max 응답시간 (ms) | **5,074** (빌딩 상세 스파이크) | | |
| REST 에러율 (200명) | **~0%** (1/138,222) | | |
| REST 총 요청 수 | **138,222건** (10분) | | |
| STOMP 연결 성공률 | 미측정 | | |
| STOMP 연결 한계 (에러 시작점) | 미측정 | | |
| MQTT 처리량 (msg/s) | 미측정 | | |
| Backend CPU 최대 (%) | **<1%** (0.69~0.91%) | | |
| Backend 메모리 최대 (MB) | **506 MB** | | |
| HikariCP 최대 사용 연결 수 | 미측정 (actuator 미노출) | | |
| HikariCP 대기(pending) 최대 | 미측정 | | |
| Nginx 활성 연결 수 최대 | 미측정 | | |

> **1차 측정 (데이터 없음)**: 서버 CPU <1%, 응답시간 빠름 → DB에 데이터가 없어서 의미 없는 측정

---

## Before 측정 v2 — 목 데이터 삽입 후 (유효한 Before)

> 빌딩 51개 / 세대 1,126개 / ESP 3,380개 / 인시던트 216개 / 스냅샷 9,725개

| 측정 항목 | Before (v2) | After Phase1 | After Phase4 |
|---------|------------|-------------|-------------|
| REST P50 응답시간 (ms) | **211** | | |
| REST P95 응답시간 (ms) | **650** | | |
| REST P99 응답시간 (ms) | **905** | | |
| REST Max 응답시간 (ms) | **6,836** (빌딩 상세 JOIN 스파이크) | | |
| 빌딩 상세 P99 (ms) | **1,240** | | |
| REST 에러율 | **0%** | | |
| REST 총 요청 수 | **124,842건** (10분) | | |
| Backend CPU 피크 | **118%** (4vCPU 기준 ~30%) | | |
| Backend 메모리 | **506 MB** | | |

> **측정 조건**: 2026-05-10, 로컬 PC → k14a206.p.ssafy.io (서울), 200 VU, 10분, 목 데이터 있음
> **주목**: 빌딩 상세 조회 P99 1,240ms — home+esp JOIN 쿼리가 병목. 데이터 없을 때 대비 P99 34% 악화.
> **다음 측정 포인트**: Phase 1 코드 최적화(HikariCP, 캐싱) 적용 후 동일 조건 재측정

---

## 결과 파일 위치

각 k6 스크립트는 자동으로 `results/{단계}/` 폴더에 JSON 요약을 저장합니다.

```bash
# 결과 확인
cat tests/results/before/01_rest_api_summary.json | python3 -m json.tool
```

---

## 주의사항

- STOMP 테스트 시 `02_websocket_stomp.js`는 SockJS raw WebSocket 엔드포인트(`/websocket`)를 사용합니다.
  서버 SockJS 설정에 따라 URL이 다를 수 있으므로 `WS_URL` 환경변수로 조정하세요.
- MQTT 테스트 시 `HOME_IDS`를 실제 서버에 등록된 homeId로 교체해야 정확한 측정이 됩니다.
- 테스트는 실제 서버에 부하를 주므로 팀원들에게 미리 공유 후 실행하세요.
