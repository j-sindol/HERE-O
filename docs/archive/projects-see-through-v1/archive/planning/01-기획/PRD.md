# PRD (Product Requirements Document, v1)

> ⚠️ **이 문서는 superseded. 현재 공식 PRD는 [PRD_v2.md](../../../planning/01-기획/PRD_v2.md) (04/13 피벗 반영)**.
> 이 v1은 historical 기록용으로만 보존한다. 주거용 재난 대응 플랫폼으로 방향 전환.

> **문서 레이어**: `planning` 안에서 관리되던 서비스 프로젝트 PRD v1
> **관련 문서**: [../STRATEGY_RESET.md](../STRATEGY_RESET.md), [../../../progress/decisions.md](../../../progress/decisions.md)

<!--
  [문서 정리 이력 — 2026-04-13]
  - 원본 v1 본문은 EUC-KR ↔ UTF-8 인코딩 손상(mojibake)으로 12행 이후 대부분 판독 불가.
  - 본문 원복은 불가능하므로, v1 제품 정의와 v2 전환 배경만 요약 기록.
  - 상세 기능·API·화면·KPI는 전량 v2 문서로 대체됨.
-->

---

## 1. v1 제품 정의 (폐기)

v1 PRD는 본 서비스 프로젝트를 `실시간 시사형 화상 모니터`가 아닌 `무카메라 공간 인텔리전스` 플랫폼으로 정의했다.

- 핵심 기술: WiFi CSI 기반 공간 지문(room fingerprint)
- 주요 출력: 공간 상태 변화(STILL / ACTIVE / CHANGED) + zone 단위 점유
- 메인 서비스 아이덴티티: `Secure Space Twin`
- 주장: 10초 calibration은 `방의 완전한 해석`이 아니라 `현재 정상 상태의 기준`을 잡는 것

## 2. v1이 정의한 문제

- 공간이 비어 있는가, 점유 중인가
- 사람이 있는 경우 어느 구역에서 활동 중인가
- 환경 변화인지, 설명이 필요한 이상 변화인지
- 물체 배치·구조 상태가 평소와 어떻게 달라졌는가

## 3. v1 기능 범위 (폐기 — v2에서 재정의됨)

- empty-room baseline 축적
- runtime residual 계산
- zone 단위 점유 감지
- STILL / ACTIVE 정도의 상태 분류
- 환경 로그 수집
- event timeline + confidence + 근거 시각화

## 4. v1 → v2 전환 사유

04/13 피벗으로 아래가 달라졌다.

| 항목 | v1 | v2 |
|---|---|---|
| 제품 정체성 | Secure Space Twin / 무카메라 공간 해석 | 주거용 재난 대응 플랫폼 |
| 1차 사용자 | 설비/보안/공간 운영 담당 | 소방관 |
| MVP 이벤트 | 일반 점유·구조 변화 | 화재 단일 시나리오 |
| 메인 출력 | zone 점유 + STILL/ACTIVE | room `clear / not_clear` |
| 호흡/BPM | 포함 고려 | 제외 (stretch로 분리) |
| person_id | 장기 확장 후보 | 제거 (개체 식별 비목표) |

전환 근거 전체 이력은 [../../../progress/decisions.md](../../../progress/decisions.md) D10~D20.

---

> **이후 작업 기준**: [../../../planning/01-기획/PRD_v2.md](../../../planning/01-기획/PRD_v2.md)
> **전략 문서**: [../../../planning/STRATEGY_RESET_v2.md](../../../planning/STRATEGY_RESET_v2.md)
