# Task 6

## 목표

`RF Structural Prior` 연구축이 메인 엔진의 설명력과 시연 범위를 실제로 확장할 수 있는지 검증하고, 통합 여부를 결정한다.

## 선행 조건

- [checklist_5.md](checklist_5.md) 통과

## 입력

- [../RF_STRUCTURAL_PRIOR.md](../RF_STRUCTURAL_PRIOR.md)
- Task 2~5에서 확보한 안정적 데이터 및 엔진

## 산출물

- empty-room 기반 구조 prior 데이터셋
- intermediate field 생성 결과
- coarse structure prior 모델
- `prior only`, `residual only`, `prior + residual` 비교 리포트
- 통합 여부 결정서

## 범위

### 포함

- coarse structure prior 추정
- opening / obstruction candidate
- repeatability 측정
- prior + residual 성능 비교

### 제외

- 정밀 floor plan 복원
- 정밀 재질 추정
- 재난 붕괴 구조 정밀 재구성

## 상세 실행 계획

1. `연구용 데이터셋 수집`

   공실 상태에서 반복 측정, 구조가 다른 방, 문 열림/닫힘, 큰 장애물 추가/제거 데이터를 수집한다.

2. `중간 표현 생성`

   아래 중 최소 2개 이상을 생성한다.

   - attenuation-like image
   - link anomaly map
   - temporal stability map
   - delay-like proxy map

3. `coarse prior 모델 학습`

   opening candidate, obstruction candidate, layout class, wall likelihood 같은 coarse label을 예측한다.

4. `prior + residual 융합 평가`

   기존 엔진과 결합했을 때 false positive 감소, explanation 향상, 운영자 해석 개선이 있는지 본다.

5. `통합 여부 결정`

   아래 둘 중 하나를 명확히 결정한다.

   - `core MVP 포함`
   - `연구 브랜치 유지`

## 구현 시 주의점

- 이 task는 메인 제품 방향을 뒤집기 위한 것이 아니다.
- 구조 prior가 실패해도 Task 1~5 성과를 무효로 보지 않는다.

## 완료 조건

- [checklist_6.md](checklist_6.md)의 필수 항목을 모두 통과한다.
