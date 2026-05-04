# Sprint 5 — 실서버 회귀 테스트 결과

> **Sprint**: S14P31A206 1 스프린트 5  
> **Jira**: [412](https://ssafy.atlassian.net/browse/S14P31A206-412) / [413](https://ssafy.atlassian.net/browse/S14P31A206-413) / [414](https://ssafy.atlassian.net/browse/S14P31A206-414)  
> **테스트 환경**: `VITE_USE_MOCK=false`, staging (`https://k14a206.p.ssafy.io`)  
> **작성일**: 2026-05-04  
> **기준 브랜치**: `dev` (MR !104 MR-α, MR !105 MR-β 포함)

---

## 범례

| 기호 | 의미                                        |
| ---- | ------------------------------------------- |
| ✅   | PASS — 정상 동작 확인                       |
| ❌   | FAIL — 버그/오류 발견 → 별도 티켓 등록 필요 |
| ⬜   | PENDING — 실서버 연결 후 검증 필요          |
| ⚠️   | PARTIAL — 부분 동작 / 주의 필요             |

> **원칙**: 발견된 버그는 본 PR에 포함하지 않고 **별도 Jira 티켓**으로 분리한다.

---

## 사전 체크리스트

```
[ ] BE staging 서버 가동 중 (k14a206.p.ssafy.io)
[ ] RabbitMQ 정상
[ ] MongoDB 정상
[ ] STOMP broker 정상 (wss://k14a206.p.ssafy.io/ws)
[ ] 최소 시드 데이터 확인 (건물 1개 이상, incident 이력 1건 이상)
[ ] .env.local → VITE_USE_MOCK=false, VITE_API_BASE_URL/VITE_WS_URL 설정 완료
[ ] 브라우저 콘솔 + 네트워크 탭 열어둠
```

---

## [412] 평시 대시보드 + 건물 상세 (감시 모드)

### 환경 설정

```bash
VITE_USE_MOCK=false
VITE_API_BASE_URL=https://k14a206.p.ssafy.io/api/v1
VITE_WS_URL=wss://k14a206.p.ssafy.io/ws
npm run dev
```

### 시나리오 412-A: 평시 대시보드

| #   | 단계                                          | 기대 결과                                                                | 결과 | 비고 |
| --- | --------------------------------------------- | ------------------------------------------------------------------------ | ---- | ---- |
| 1   | `http://localhost:5173/` 접속                 | Layout 헤더 렌더, 콘솔 에러 없음                                         | ⬜   |      |
| 2   | Network 탭 — `GET /api/v1/incidents` 확인     | 200 응답, `items[]` 배열 수신                                            | ⬜   |      |
| 3   | STOMP 연결 확인 (DevTools Network → WS 탭)    | `101 Switching Protocols` 핸드셰이크 성공                                | ⬜   |      |
| 4   | `/topic/fire-buildings` 구독 메시지 수신 확인 | WS 탭에서 STOMP SUBSCRIBE 프레임 확인                                    | ⬜   |      |
| 5   | 활성 incident 없을 때                         | "현재 진행 중인 화재 이벤트가 없습니다" 문구 또는 빈 상태 UI             | ⬜   |      |
| 6   | 활성 incident 있을 때                         | 카드 목록 렌더, `buildingName`·`mode`·`startedAt`·`activeHomeCount` 표시 | ⬜   |      |
| 7   | STOMP 수신 후 카드 실시간 갱신                | STOMP push 수신 시 카드 추가/갱신 (polling 없이)                         | ⬜   |      |
| 8   | Layout 상단 — "실시간 연결 끊김" 배지 없음    | wsConnected=true, 배지 미표시                                            | ⬜   |      |

### 시나리오 412-B: 건물 상세 (감시 모드)

**전제**: 활성 incident가 있는 건물 존재

| #   | 단계                                        | 기대 결과                                                          | 결과 | 비고       |
| --- | ------------------------------------------- | ------------------------------------------------------------------ | ---- | ---------- |
| 1   | 활성 incident 카드 클릭                     | `/buildings/:id` 라우트 이동                                       | ⬜   |            |
| 2   | `GET /api/v1/buildings/:id` 요청            | 200 응답, buildingDetail 수신                                      | ⬜   |            |
| 3   | 감시 모드 UI 표시                           | 헤더에 "화재 감시 중" 또는 "구조 감시 중" 배지                     | ⬜   |            |
| 4   | `/topic/buildings/:id/live` 구독            | WS 탭에서 SUBSCRIBE 프레임 확인                                    | ⬜   |            |
| 5   | LiveHomeCard 렌더                           | 각 세대 카드에 `personCount`, `status` 표시 (`tmp` 필드 없음 확인) | ⬜   | MR-α [406] |
| 6   | FloorPlanCanvas — 도면 위 PersonMarker 렌더 | 좌표 기반 마커 표시 (zoneId null이어도 x/y로 렌더)                 | ⬜   |            |
| 7   | FloorPlan3D — zone 색상 live status 반영    | STABLE=초록, WEAK=주황 등                                          | ⬜   |            |
| 8   | 콘솔 에러                                   | 0건                                                                | ⬜   |            |

### 412 요약

| 항목               | 결과 |
| ------------------ | ---- |
| 콘솔 에러          | ⬜   |
| REST API 정상      | ⬜   |
| STOMP 구독 정상    | ⬜   |
| 실시간 데이터 갱신 | ⬜   |
| 발견 버그 수       | —    |

---

## [413] 건물 설치 흐름 (도면 업로드 → ESP 등록 → baseline)

### 시나리오 413-A: 건물 등록 및 설치 모드 진입

| #   | 단계                                           | 기대 결과                                        | 결과 | 비고 |
| --- | ---------------------------------------------- | ------------------------------------------------ | ---- | ---- |
| 1   | `/buildings/new` 접속, 건물 정보 입력 후 등록  | `POST /api/v1/buildings` 201, 건물 목록으로 이동 | ⬜   |      |
| 2   | 건물 목록 `/buildings` — 방금 등록한 건물 검색 | 검색 결과 카드 표시                              | ⬜   |      |
| 3   | 건물 카드 클릭 → 상세                          | 설치 모드 UI (activeIncident 없음)               | ⬜   |      |

### 시나리오 413-B: FLOOR 도면 업로드 + OCR

| #   | 단계                                               | 기대 결과                                          | 결과 | 비고                           |
| --- | -------------------------------------------------- | -------------------------------------------------- | ---- | ------------------------------ |
| 1   | "도면 관리" 탭 → FLOOR 도면 파일 선택 후 업로드    | `PUT` presigned URL로 S3 업로드 성공               | ⬜   |                                |
| 2   | `POST /api/v1/buildings/:id/floors/:n/plan` commit | 204 응답                                           | ⬜   |                                |
| 3   | OCR 처리 대기 (폴링 또는 STOMP push)               | ocrStatus: `PROCESSING` → `DONE` 전환 확인         | ⬜   | 현재 폴링, MR-δ 이후 push 전환 |
| 4   | OCR 완료 후 Zone canvas 렌더                       | 도면 위 zone 폴리곤 표시                           | ⬜   |                                |
| 5   | Zone 클릭 → ZoneMappingPanel 오픈                  | 패널에서 호실 선택 가능                            | ⬜   |                                |
| 6   | 호실 선택 후 저장                                  | `PATCH /api/v1/homes/:homeId` 성공, 녹색 zone 표시 | ⬜   |                                |
| 7   | **도면 매핑 해제 버튼** 표시                       | 매핑된 호실에 "도면 매핑 해제" 버튼 활성화         | ⬜   | MR-α [410]                     |
| 8   | 활성 incident 없을 때 해제 버튼 클릭 → 확인        | `DELETE /api/v1/homes/:homeId/plan` 204, 매핑 해제 | ⬜   | MR-α [410]                     |

### 시나리오 413-C: HOME 도면 + ESP 등록

| #   | 단계                                    | 기대 결과                                                                                               | 결과 | 비고       |
| --- | --------------------------------------- | ------------------------------------------------------------------------------------------------------- | ---- | ---------- |
| 1   | HOME 탭으로 전환, HOME 도면 파일 업로드 | S3 업로드 + commit 성공                                                                                 | ⬜   |            |
| 2   | 호실 카드 클릭 → HomeInstallPanel 오픈  | RPi, 경보기, ESP 섹션 표시                                                                              | ⬜   |            |
| 3   | RPi 시리얼 입력 후 등록                 | `POST /api/v1/homes/:homeId/rpi` 성공 토스트                                                            | ⬜   |            |
| 4   | 화재경보기 등록                         | `POST /api/v1/homes/:homeId/fire-sensor` 성공                                                           | ⬜   |            |
| 5   | "배치 시작" 클릭 → EspPlacementPanel    | HOME 도면 3D canvas 표시                                                                                | ⬜   |            |
| 6   | 도면 클릭으로 ESP 추가 (파란 점)        | DraftNode 생성, 목록에 추가                                                                             | ⬜   |            |
| 7   | "일괄 등록"                             | `POST /api/v1/homes/:homeId/esp-nodes` 성공                                                             | ⬜   |            |
| 8   | 기존 ESP 드래그로 좌표 수정             | `PATCH /api/v1/homes/:homeId/esp-nodes/:espNum` 성공<br>`layoutPublished: false` 시 warning 토스트 확인 | ⬜   | MR-α [407] |
| 9   | ESP 삭제                                | `DELETE /api/v1/homes/:homeId/esp-nodes/:espNum` 성공                                                   | ⬜   |            |
| 10  | 화재경보기 해제                         | `DELETE /api/v1/homes/:homeId/fire-sensor` 성공                                                         | ⬜   |            |

### 시나리오 413-D: Baseline 트리거

| #   | 단계                                              | 기대 결과                                                 | 결과 | 비고          |
| --- | ------------------------------------------------- | --------------------------------------------------------- | ---- | ------------- |
| 1   | HomeInstallPanel → BaselineSection 확인           | `GET /api/v1/homes/:homeId/baseline` — null 또는 FAILED   | ⬜   |               |
| 2   | "baseline 학습 시작" 클릭                         | `POST /api/v1/homes/:homeId/baseline` 202                 | ⬜   |               |
| 3   | RPi가 CSI 데이터 전송 (또는 시뮬레이터)           | —                                                         | ⬜   | EMB 협조 필요 |
| 4   | GPU 처리 후 결과 수신                             | baseline 상태 `ACTIVE` 갱신 확인                          | ⬜   |               |
| 5   | BaselineSection — 상태 표시                       | `ACTIVE`(초록) / `FAILED`(빨강) / `SUPERSEDED`(주황) 색상 | ⬜   | MR-α [405]    |
| 6   | `calibratedAt`, `varianceExplained` nullable 처리 | null일 때 "-" 표시, NaN 미출력                            | ⬜   | MR-α [405]    |

### 413 요약

| 항목                            | 결과 |
| ------------------------------- | ---- |
| 콘솔 에러                       | ⬜   |
| 도면 업로드/OCR                 | ⬜   |
| 매핑 (FLOOR/HOME)               | ⬜   |
| 기기 등록/삭제 (RPi/ESP/경보기) | ⬜   |
| Baseline 트리거                 | ⬜   |
| 발견 버그 수                    | —    |

---

## [414] 이벤트 이력 + RESCUE 시작/종료

### 시나리오 414-A: 이벤트 이력 리스트

| #   | 단계                        | 기대 결과                                       | 결과 | 비고 |
| --- | --------------------------- | ----------------------------------------------- | ---- | ---- |
| 1   | `/incidents` 접속           | `GET /api/v1/incidents` 200, 이력 리스트        | ⬜   |      |
| 2   | 상태 필터 (ACTIVE / CLOSED) | 필터 적용 후 목록 재조회                        | ⬜   |      |
| 3   | 페이지네이션                | 다음 페이지 이동 정상                           | ⬜   |      |
| 4   | `lastUpdatedAt` 표시        | `startedAt`과 다른 시각 표시 (MR #96 실값 전환) | ⬜   |      |
| 5   | `activeHomeCount` 표시      | 0이 아닌 실값 표시                              | ⬜   |      |

### 시나리오 414-B: 이벤트 상세 + 스냅샷 타임라인

| #   | 단계                                  | 기대 결과                                                | 결과 | 비고       |
| --- | ------------------------------------- | -------------------------------------------------------- | ---- | ---------- |
| 1   | 이벤트 카드 클릭 → 상세               | `GET /api/v1/incidents/:id` 200, snapshots[] 수신        | ⬜   |            |
| 2   | 스냅샷 타임라인 렌더                  | 10초 주기 스냅샷 목록 표시 (BE BaselineScheduler MR #94) | ⬜   |            |
| 3   | 스냅샷 클릭 → 도면 위 person 위치     | `personPositions[].x/y`로 마커 렌더 (zoneId null 허용)   | ⬜   |            |
| 4   | `IncidentSnapshot.tmp` 필드 없음 확인 | undefined/NaN 미출력, 콘솔 에러 없음                     | ⬜   | MR-α [406] |

### 시나리오 414-C: RESCUE 시작

| #   | 단계                                          | 기대 결과                                                    | 결과 | 비고                    |
| --- | --------------------------------------------- | ------------------------------------------------------------ | ---- | ----------------------- |
| 1   | 설치 모드 세대 카드 → "RESCUE 시작" 버튼 클릭 | `POST /api/v1/homes/:homeId/rescue/start` 202                | ⬜   |                         |
| 2   | 건물 상세 자동 refetch                        | activeIncident 생성 → 감시 모드 전환                         | ⬜   |                         |
| 3   | 감시 모드 헤더                                | "구조 감시 중" 배지 표시                                     | ⬜   |                         |
| 4   | RESCUE 모드 홈 카드                           | originHome만 정상 표시, 나머지 `opacity-40` + "대상 외" 라벨 | ⬜   | MR-α [422] already impl |
| 5   | LiveHomeCard STOMP null 처리                  | origin 외 home의 `liveState=null` → "데이터 없음" 표시       | ⬜   |                         |

### 시나리오 414-D: RESCUE 종료

| #   | 단계                                           | 기대 결과                                                    | 결과 | 비고       |
| --- | ---------------------------------------------- | ------------------------------------------------------------ | ---- | ---------- |
| 1   | "상황 종료" 버튼 → 확인                        | `POST /api/v1/incidents/:id/close` 200                       | ⬜   |            |
| 2   | 종료 응답 `CloseIncidentResponse` 타입         | `{incidentId, status: "CLOSED", endedAt}` 수신               | ⬜   | MR-α [409] |
| 3   | 즉시 incidentsStore에서 제거                   | 대시보드로 이동 시 해당 카드 즉시 사라짐 (refetch 대기 없음) | ⬜   | MR-α [409] |
| 4   | 이벤트 이력 `/incidents` 에서 CLOSED 상태 확인 | status=CLOSED, endedAt 표시                                  | ⬜   |            |
| 5   | `ACTIVE_INCIDENT_EXISTS` 에러 코드             | 중복 생성 시도 → "이미 진행 중인 이벤트가 있습니다." 토스트  | ⬜   | MR-α [408] |

### 414 요약

| 항목                                 | 결과 |
| ------------------------------------ | ---- |
| 콘솔 에러                            | ⬜   |
| 이벤트 이력 리스트/필터/페이지네이션 | ⬜   |
| 스냅샷 타임라인                      | ⬜   |
| RESCUE 시작/종료 플로우              | ⬜   |
| 발견 버그 수                         | —    |

---

## STOMP 재연결 시나리오 (공통 — MR-β [415])

| #   | 단계                                          | 기대 결과                                            | 결과 |
| --- | --------------------------------------------- | ---------------------------------------------------- | ---- |
| 1   | 대시보드 열린 상태에서 BE 서버 재시작         | Layout 상단 "실시간 연결 끊김" 배지 표시             | ⬜   |
| 2   | BE 서버 재시작 완료 후 대기 (5~7초)           | 배지 사라짐, STOMP 자동 재연결                       | ⬜   |
| 3   | 재연결 후 `/topic/fire-buildings` 데이터 수신 | 자동 재구독으로 데이터 재개                          | ⬜   |
| 4   | 건물 상세 열린 상태 + 재연결                  | `/topic/buildings/:id/live` 재구독, 카드 데이터 재개 | ⬜   |

---

## 발견된 버그 목록

> 실서버 테스트 실행 후 이 섹션을 채운다. 티켓은 Sprint 5 백로그 또는 Sprint 6으로 분리.

| #   | 현상     | 재현 경로 | 심각도 | Jira 티켓 |
| --- | -------- | --------- | ------ | --------- |
| —   | (미실행) | —         | —      | —         |

---

## 전체 요약

| 시나리오                  | PASS | FAIL | PENDING | 비고          |
| ------------------------- | ---- | ---- | ------- | ------------- |
| 412-A 평시 대시보드       | —    | —    | 8       |               |
| 412-B 건물 상세 감시 모드 | —    | —    | 8       |               |
| 413-A 건물 등록           | —    | —    | 3       |               |
| 413-B FLOOR 도면/OCR      | —    | —    | 8       |               |
| 413-C HOME 도면/ESP       | —    | —    | 10      |               |
| 413-D Baseline            | —    | —    | 6       | EMB 협조 필요 |
| 414-A 이벤트 이력         | —    | —    | 5       |               |
| 414-B 스냅샷 타임라인     | —    | —    | 4       |               |
| 414-C RESCUE 시작         | —    | —    | 5       |               |
| 414-D RESCUE 종료         | —    | —    | 5       |               |
| STOMP 재연결              | —    | —    | 4       |               |
| **합계**                  | —    | —    | **66**  |               |

---

## 테스트 실행 메모

> 실행 후 아래에 날짜·담당자·특이사항 기록

| 날짜 | 담당자 | 환경 | 특이사항 |
| ---- | ------ | ---- | -------- |
|      |        |      |          |
