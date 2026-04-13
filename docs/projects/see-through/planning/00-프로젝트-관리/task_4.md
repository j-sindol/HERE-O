# Task 4

## 목표

CSI 단독 판단의 한계를 줄이기 위해 설명 가능한 경보 체계와 멀티센서 융합을 완성한다.

## 선행 조건

- [checklist_3.md](checklist_3.md) 통과

## 산출물

- alert taxonomy
- explanation feature set
- door/environment/mmWave fusion logic
- operator-facing explanation format
- 비교 평가 리포트: `CSI only` vs `fusion`

## 범위

### 포함

- drift와 anomaly 분리
- auxiliary sensor 결합
- cause tag 생성
- event timeline 정리

### 제외

- full dashboard polishing
- structural prior 생성

## 상세 실행 계획

1. `alert taxonomy 정의`

   경보를 아래처럼 최소한으로 분류한다.

   - occupancy change
   - unexpected activity
   - structural change candidate
   - environment drift candidate
   - sensor health warning

2. `evidence model 구축`

   각 alert가 어떤 CSI feature, 어떤 auxiliary signal, 어떤 time window에 의해 발생했는지 남긴다.

3. `fusion 로직 구현`

   도어 이벤트, 온습도 변화, optional mmWave를 이용해 drift와 anomaly를 재판정한다.

4. `설명 포맷 설계`

   운영자가 30초 안에 이해할 수 있는 cause tag, zone, confidence, supporting evidence 형식을 만든다.

5. `비교 실험`

   `CSI only`와 `fusion`의 false positive, precision, operator explanation score를 비교한다.

## 구현 시 주의점

- 융합의 목적은 CSI를 대체하는 것이 아니라 `설명력 보강`이다.
- auxiliary sensor가 없더라도 시스템이 깨지지 않아야 한다.

## 완료 조건

- [checklist_4.md](checklist_4.md)의 필수 항목을 모두 통과한다.
