# ESP32 PoC 절차

> **상태**: 확정 (2026-04-13, D10~D20 반영)
> **상위 문서**: [환경-설정.md](환경-설정.md) · [../02-설계/아키텍처.md](../02-설계/아키텍처.md)
> **시점**: 부품 도착 후 즉시 착수 (MVP Phase 4 이전 선행 과제)

---

## 1. PoC 목적

`esp-node/` 펌웨어 베이스 코드가 **실제 ESP32-S3 DevKitC 보드**에서 동작하는지, 그리고 v2 동작 모델(D13 Level 2 Duty-cycle · D14 4-Layer Hybrid)의 **기반 전제**(CSI 수집·mesh 트리거·재난 wake)가 확보되는지 빠르게 검증한다.

**본 PoC는 1방 8모듈 구성 중 최초 2~3모듈만 사용한다**. 전체 24모듈 배치 검증은 Phase 4 이후.

---

## 2. 4단계 검증

### Step 1 — 보드 부팅 + Hello World (1~2시간)

```
목표: ESP32-S3 DevKitC-1U 보드 정상 동작 확인
절차:
  1. USB-C 연결 → COM 포트 인식
  2. cd esp-node && idf.py build && idf.py -p COMx flash monitor
  3. 시리얼 출력 "Hello world!" 확인
  4. WiFi STA 모드 접속 테스트 (게이트웨이 로컬 AP)

성공 기준: "Hello world!" 출력 + WiFi 연결 성공
```

### Step 2 — CSI 캡처 검증 (2~4시간)

```
목표: ESP32에서 CSI 데이터 실제 추출 가능 확인
절차:
  1. sdkconfig 확인: CONFIG_ESP_WIFI_CSI_SUPPORT=y
  2. csi 콜백 등록 + promiscuous mode 활성화
  3. AP에 연결한 상태에서 CSI 프레임 시리얼 출력

확인 항목:
  □ 서브캐리어 수: 52 (HT20) 확인
  □ 샘플링 레이트: 실측 Hz 확인 (목표 20Hz · duty-cycle 샘플)
  □ 진폭/위상 데이터 포맷 확인
  □ packet health 정보 동시 출력

성공 기준: CSI 프레임 연속 출력, 52 서브캐리어 확인
```

### Step 3 — 2~3모듈 mesh + UDP 스트리밍 (4~8시간)

```
목표: 노드 간 ESP-NOW 트리거 기반 CSI 수집, 게이트웨이로 UDP 전송
절차:
  1. 노드 A: ESP-NOW 브로드캐스트 송신 (TDMA 슬롯)
  2. 노드 B, C: ESP-NOW 패킷 수신 + CSI 콜백 → UDP로 게이트웨이(노트북) 전송
  3. 게이트웨이에서 Python으로 UDP 수신 + 시각화 (csi/ 개발 환경 활용)

확인 항목:
  □ TDMA 슬롯 전환 정상
  □ 노드 간 ESP-NOW CSI 추출 성공
  □ UDP 게이트웨이 수신 확인
  □ 손 흔들기 테스트로 CSI 진폭 변화 관찰

성공 기준: 게이트웨이에서 CSI 파형이 실시간으로 표시되고, 링크 단위로 구분됨
```

### Step 4 — Duty-cycle · Wake 기초 테스트 (4~8시간)

v2 핵심인 **Level 2 Duty-cycle (D13)** 구조가 ESP32에서 달성 가능한지 초기 검증.

```
목표: sleep → wake → first output 지연이 500ms 이내인지 확인
절차:
  1. 노드 B에 짧은 주기(예: 10초) duty-cycle 로직 적용
     - 1초 sampling + 9초 sleep (테스트용 단축)
  2. GPIO 트리거 입력 라인 구성 (건접점 시뮬레이션 버튼)
  3. sleep 중 GPIO 트리거 → wake → CSI 수집 시작까지 시간 측정
  4. 동일 테스트 5회 반복

확인 항목:
  □ sleep 중 전류 소모 측정
  □ wake 지연 시간 < 500ms (D13 wake 목표)
  □ 트리거 후 첫 CSI 프레임 출력까지 지연
  □ 반복 안정성 (5회 모두 성공)

성공 기준: 평균 wake 지연 < 500ms, 5회 모두 < 600ms
```

---

## 3. 비용·일정 (부품 도착 후)

```
Day 1: Step 1 (부팅) + Step 2 (CSI 캡처)
Day 2: Step 3 (2~3모듈 mesh + UDP)
Day 3: Step 4 (duty-cycle + wake 테스트)

총 3일. 완료 기준:
  - 4 Step 모두 통과
  - PoC 결과를 docs/history.md에 기록 (로컬 하네스 4문서)
  - 실측 지표가 MVP KPI(D15) 목표 범위 내
```

---

## 4. PoC 실패 시 대응

| 실패 단계 | 원인 후보 | 대응 |
|---|---|---|
| Step 1 | USB 드라이버·보드 불량 | 드라이버 재설치, 다른 USB 케이블 |
| Step 2 | CSI SDK 미지원 | ESP-IDF 버전 재확인, 예제 코드 대조 |
| Step 3 | mesh·UDP 충돌 | TDMA 슬롯 재분배, 채널 변경 |
| Step 4 | wake 지연 > 500ms | light sleep 전환, GPIO 인터럽트 구성 재검토 |

Step 4 실패가 길어지면 **Layer B 콜드스타트 250ms 달성도 의심 대상**이므로 팀 회의로 Phase 4 스케줄 조정.

---

## 5. 관련 문서

- [환경-설정.md](환경-설정.md) — ESP-IDF 환경 셋업
- [../02-설계/아키텍처.md](../02-설계/아키텍처.md) §3-1 — mesh TDMA 스케줄
- [../02-설계/기능-명세서.md](../02-설계/기능-명세서.md) F1 — CSI 수집 기능
- [../decisions.md](../decisions.md) D13 — Duty-cycle 동작 모델
- [../04-테스트/테스트-계획서.md](../04-테스트/테스트-계획서.md) §6-1 — 펌웨어 단위 검증 KPI
