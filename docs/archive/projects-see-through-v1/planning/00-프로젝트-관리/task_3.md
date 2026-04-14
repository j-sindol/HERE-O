# Task 3

## 목표

`baseline -> residual -> zone/event/anomaly` 흐름을 갖는 핵심 탐지 엔진을 구현한다.

## 선행 조건

- [checklist_2.md](checklist_2.md) 통과

## 산출물

- CSI 전처리 모듈
- baseline 생성 모듈
- residual 계산 모듈
- zone occupancy / activity score
- anomaly score
- offline evaluation 리포트

## 범위

### 포함

- amplitude/phase 전처리
- phase sanitization 또는 안정화
- feature extraction
- zone/event scoring
- calibration 및 재calibration 로직

### 제외

- 멀티센서 고급 융합
- 설명 UI
- structural prior 학습

## 상세 실행 계획

1. `전처리 파이프라인 구현`

   노이즈 제거, outlier 처리, amplitude normalization, phase 관련 안정화 절차를 구현한다.

2. `baseline 생성`

   공실 상태에서 안정 구간을 추출해 baseline 벡터 또는 분포 모델을 만든다.

3. `residual 생성`

   현재 CSI와 baseline의 차이를 정량화하고, 시간축 특징을 만든다.

4. `zone mapping`

   링크 패턴을 zone 단위로 묶어 구역별 점유 및 활동 점수를 계산한다.

5. `event and anomaly scoring`

   아래 항목을 최소 수준으로 분리한다.

   - empty
   - occupied
   - still
   - active
   - structural change candidate

6. `offline evaluation`

   미리 정한 validation set에서 F1, zone hit, latency, false positive/day를 측정한다.

## 구현 시 주의점

- 초기 목표는 `설명 가능한 안정성`이지 복잡한 모델의 wow가 아니다.
- 성능이 흔들리면 먼저 feature와 baseline 품질을 의심한다.

## 완료 조건

- [checklist_3.md](checklist_3.md)의 필수 항목을 모두 통과한다.
