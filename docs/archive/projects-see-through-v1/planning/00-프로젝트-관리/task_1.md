# Task 1

## 목표

프로젝트의 1차 제품 목표, 시연 메시지, 비목표, KPI, 실험 계약을 고정한다.

## 선행 조건

- 현재 `planning` 내 전략 문서와 PRD를 모두 읽고 용어 충돌이 없는 상태여야 한다.

## 입력 문서

- [../BOUNDARY.md](../BOUNDARY.md)
- [../STRATEGY_RESET_v2.md](../STRATEGY_RESET_v2.md)
- [../SERVICE_VALUE_REVIEW.md](../SERVICE_VALUE_REVIEW.md)
- [../01-기획/PRD_v2.md](../01-기획/PRD_v2.md)
- [../RF_STRUCTURAL_PRIOR.md](../RF_STRUCTURAL_PRIOR.md)

## 산출물

- 단일 주력 서비스 정의
- 시연용 보조 시나리오 정의
- 비목표 목록
- KPI 표
- 실험 환경 매트릭스
- 데이터 라벨링 정책

## 범위

### 포함

- 주력 서비스 포지셔닝 고정
- 보조 시연 메시지 정의
- 성공/실패 판단 기준 수치화
- 이후 task의 데이터 요구사항 정의

### 제외

- 실제 데이터 수집
- 모델 구현
- UI 구현

## 상세 실행 계획

1. `주력 서비스 확정`

   `Restricted Room Integrity Monitoring`을 1차 제품 목표로 두고, `저시야 구조 지원`은 시연 또는 확장 시나리오로 분리한다.

2. `비목표 명시`

   아래 항목을 명시적으로 비목표로 둔다.

   - through-wall camera
   - person identification
   - 정밀 3D 복원
   - zero-shot 구조 복원
   - 전술 진입 지시 시스템

3. `KPI 체계 확정`

   탐지 성능, zone hit rate, false positive/day, latency, setup time, drift 분리 성능, operator explanation score를 고정한다.

4. `실험 환경 정의`

   최소 세 가지 상황군을 정의한다.

   - empty-room 안정성
   - 정상 출입 및 활동
   - 환경 drift와 구조 변화

5. `데이터 수집 계약 정의`

   어떤 시나리오를 몇 회 반복해서 수집할지, 어떤 메타데이터를 필수로 저장할지 고정한다.

6. `Gate review`

   Task 2~6의 선행 조건이 모두 준비됐는지 검토한다.

## 구현 시 주의점

- 시연 메시지가 제품 본체를 압도하지 않도록 한다.
- 구조 prior는 이 단계에서 `확장 연구축`으로만 정의한다.
- KPI는 과장된 이상값이 아니라 실제 반복 측정 가능한 값으로 고정한다.

## 완료 조건

- [checklist_1.md](checklist_1.md)의 필수 항목을 모두 통과한다.
