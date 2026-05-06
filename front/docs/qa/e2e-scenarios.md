# Sprint 5 — 통합 E2E 시나리오 결과

> **Sprint**: S14P31A206 1 스프린트 5  
> **Jira**: [423](https://ssafy.atlassian.net/browse/S14P31A206-423) / [424](https://ssafy.atlassian.net/browse/S14P31A206-424)  
> **테스트 환경**: `VITE_USE_MOCK=false`, staging (`https://k14a206.p.ssafy.io`)  
> **작성일**: 2026-05-06  
> **기준 브랜치**: `dev` (MR !104~!111 포함)

---

## 범례

| 기호 | 의미                  |
| ---- | --------------------- |
| ✅   | PASS                  |
| ❌   | FAIL → 별도 티켓 등록 |
| ⬜   | PENDING               |
| ⚠️   | PARTIAL / 주의        |

> **원칙**: 발견된 버그는 본 PR에 포함하지 않고 별도 Jira 티켓으로 분리한다.

---

## 사전 체크리스트

```
[ ] BE staging 서버 가동 (k14a206.p.ssafy.io)
[ ] MQTT broker 가동 (mosquitto)
[ ] RabbitMQ + MongoDB 정상
[ ] .env.local: VITE_USE_MOCK=false
[ ] mosquitto_pub 명령어 사용 가능 (또는 BE 제공 시뮬레이터)
[ ] 시드 데이터: 건물 1개 + home 최소 4개 준비
```

---

## [423] 화재 발생 → 진압 → 종료 시나리오

### 선행 조건

- 활성 incident 없는 상태
- 테스트 대상 `homeId` 확인 (예: `HOME-A304-1201`)

### 시나리오 단계

| #   | 단계                  | 방법                                                      | 기대 결과                                                        | 결과 | 비고         |
| --- | --------------------- | --------------------------------------------------------- | ---------------------------------------------------------------- | ---- | ------------ |
| 1   | 평시 대시보드 확인    | `/` 접속                                                  | 활성 카드 없음, 콘솔 에러 0                                      | ⬜   |              |
| 2   | firealarm MQTT 발행   | `mosquitto_pub -t hereo/{homeId}/event/firealarm -m '{}'` | —                                                                | ⬜   | BE 협조 필요 |
| 3   | BE incident 생성 확인 | Network 탭 또는 STOMP WS 탭                               | `/topic/fire-buildings` push 수신                                | ⬜   |              |
| 4   | 대시보드 카드 등장    | —                                                         | 3초 이내 화재 카드 표시                                          | ⬜   |              |
| 5   | 카드 내용 검증        | —                                                         | buildingName, mode=FIRE, activeHomeCount > 0, lastUpdatedAt 표시 | ⬜   | MR-α [421]   |
| 6   | 카드 클릭             | —                                                         | `/buildings/:id` 이동, "화재 감시 중" 배지                       | ⬜   |              |
| 7   | 감시 모드 STOMP       | Network WS 탭                                             | `/topic/buildings/:id/live` SUBSCRIBE                            | ⬜   |              |
| 8   | LiveHomeCard 렌더     | —                                                         | 세대별 personCount·status 표시, tmp 없음                         | ⬜   | MR-α [406]   |
| 9   | "상황 종료" 버튼      | —                                                         | 확인 다이얼로그 표시                                             | ⬜   |              |
| 10  | 종료 확인             | —                                                         | `POST /incidents/:id/close` 200, 대시보드 이동                   | ⬜   |              |
| 11  | 카드 즉시 사라짐      | —                                                         | refetch 없이 incidentsStore에서 제거                             | ⬜   | MR-α [409]   |
| 12  | 이벤트 이력 확인      | `/incidents?status=CLOSED`                                | 방금 종료된 incident CLOSED 상태                                 | ⬜   |              |

### 423 요약

| 항목                             | 결과 |
| -------------------------------- | ---- |
| 화재 발생 → 카드 등장 (3초 이내) | ⬜   |
| 감시 모드 진입 + STOMP           | ⬜   |
| 종료 → 즉시 카드 제거            | ⬜   |
| 콘솔 에러                        | ⬜   |
| 발견 버그 수                     | —    |

---

## [424] 신규 건물 설치 → ESP 등록 → baseline 트리거

### 선행 조건

- RPi 시뮬레이터 또는 실제 RPi (CSI 데이터 송신 가능)
- GPU 서버 가동 (baseline compute)

### 시나리오 단계

| #   | 단계                          | 방법                        | 기대 결과                                                                        | 결과 | 비고       |
| --- | ----------------------------- | --------------------------- | -------------------------------------------------------------------------------- | ---- | ---------- |
| 1   | 건물 등록                     | `/buildings/new` 폼 작성    | 201, 건물 목록 이동                                                              | ⬜   |            |
| 2   | FLOOR 도면 업로드             | FLOOR 탭 → 파일 선택        | S3 업로드 성공                                                                   | ⬜   |            |
| 3   | OCR 완료 push                 | —                           | 1.5s 이내 OcrStatusBadge DONE                                                    | ⬜   | MR-δ [418] |
| 4   | Zone 클릭 → 호실 매핑         | FloorPlanCanvas             | 녹색 zone 표시                                                                   | ⬜   |            |
| 5   | HOME 도면 업로드              | HOME 탭 → 파일 선택         | S3 + commit + OCR push                                                           | ⬜   |            |
| 6   | 호실 카드 클릭 → Install 패널 | —                           | RPi, 경보기, ESP 섹션 표시                                                       | ⬜   |            |
| 7   | RPi 시리얼 등록               | 시리얼 입력 → 등록          | `POST /homes/:homeId/rpi` 성공                                                   | ⬜   |            |
| 8   | 화재경보기 등록               | 시리얼 입력 → 등록          | 성공 토스트                                                                      | ⬜   |            |
| 9   | ESP 배치                      | 배치 시작 → 3D canvas 클릭  | DraftNode 추가                                                                   | ⬜   |            |
| 10  | ESP 일괄 등록                 | "일괄 등록"                 | `POST .../esp-nodes` 성공                                                        | ⬜   |            |
| 11  | ESP 좌표 수정                 | 기존 노드 드래그            | `PATCH .../esp-nodes/:num` 성공<br>`layoutPublished` false → warning 토스트 확인 | ⬜   | MR-α [407] |
| 12  | baseline 트리거               | "baseline 학습 시작"        | `POST .../baseline` 202                                                          | ⬜   |            |
| 13  | RPi CSI 데이터 송신           | RPi 시뮬레이터 또는 실 장비 | BaselineWebSocketHandler 연결                                                    | ⬜   | EMB 협조   |
| 14  | GPU 처리 완료                 | —                           | baseline status ACTIVE 갱신                                                      | ⬜   |            |
| 15  | UI 확인                       | BaselineSection             | status=ACTIVE(초록), calibratedAt, varianceExplained 표시                        | ⬜   | MR-α [405] |

> ⚠️ RPi 시뮬레이터 미확보 시: BE에서 직접 baseline 레코드 INSERT 후 14~15 단계만 검증

### 424 요약

| 항목                    | 결과 |
| ----------------------- | ---- |
| 건물 등록 → 설치 모드   | ⬜   |
| 도면 OCR push 즉시 반영 | ⬜   |
| ESP 등록/수정           | ⬜   |
| Baseline 학습 완료      | ⬜   |
| 발견 버그 수            | —    |

---

## [425] 에러 UX 검증 시나리오

> [425] 코드 변경은 `src/lib/apiClient.ts` + `src/lib/handleApiError.ts`에 이미 적용됨.

| #   | 단계                                    | 기대 결과                                                     | 결과 |
| --- | --------------------------------------- | ------------------------------------------------------------- | ---- |
| 1   | BE 서버 종료 상태에서 `/buildings` 접속 | "네트워크 연결을 확인해 주세요" 토스트 (무한 로딩 X)          | ⬜   |
| 2   | BE 500 응답 시뮬레이션                  | "서버 오류가 발생했습니다. 잠시 후 다시 시도해 주세요" 토스트 | ⬜   |
| 3   | STOMP broker 재시작                     | Layout 헤더 "실시간 연결 끊김" 배지 표시                      | ⬜   |
| 4   | STOMP 재연결 후                         | 배지 사라짐 + 토픽 자동 재구독                                | ⬜   |
| 5   | WiFi 끊기 → 켜기                        | 자동 복구 + 배지 정상화                                       | ⬜   |

---

## 발견된 버그 목록

| #   | 현상     | 재현 경로 | 심각도 | Jira 티켓 |
| --- | -------- | --------- | ------ | --------- |
| —   | (미실행) | —         | —      | —         |

---

## 전체 요약

| 시나리오                 | PASS | FAIL | PENDING |
| ------------------------ | ---- | ---- | ------- |
| 423 화재 발생 → 종료     | —    | —    | 12      |
| 424 건물 설치 → baseline | —    | —    | 15      |
| 425 에러 UX 확인         | —    | —    | 5       |
| **합계**                 | —    | —    | **32**  |
