# see-through Project Plan

> **문서 레이어**: `see-through` 프로젝트 운영 계획  
> **활용 오픈소스**: `RuView`  
> **목적**: 프로젝트 전체 목표를 추상적 단계로 나누고, 각 단계를 `task -> checklist -> history` 구조로 운영한다.

---

## 1. 프로젝트 전체 목표

본 프로젝트의 1차 목표는 `RuView` 오픈소스를 활용해, 학습된 실내 공간에서 `baseline/residual 기반 방 변화 탐지`를 안정적으로 수행하는 무카메라 공간 상태 해석 서비스를 만드는 것이다.

1차 목표를 달성한 이후의 2차 목표는 `RF Structural Prior` 연구축을 통해 공실 상태에서 구조적 힌트를 추정하고, 이를 현재 residual과 결합해 설명력을 높이는 것이다.

즉, 전체 방향은 아래 두 줄로 요약된다.

1. `제품 메인 축`: 제한된 공간에서의 신뢰 가능한 변화 탐지와 해석
2. `연구 확장 축`: coarse structural prior 추정과 저시야 구조 지원 가능성 검토

---

## 2. 운영 원칙

### 순차 진행 원칙

- 모든 작업은 `task_1 -> task_2 -> ...` 순서대로 진행한다.
- 하나의 `task_[number].md` 작업이 끝나면 반드시 대응하는 `checklist_[number].md`를 모두 통과해야 한다.
- 체크리스트를 통과하지 못하면 다음 task로 넘어가지 않고, 현재 task를 보강한다.
- 이미 완료한 task라도 회귀가 발생하면 `reopened` 상태로 되돌리고 `history.md`에 남긴다.

### 문서 역할

- [plan.md](plan.md): 전체 로드맵과 게이트 규칙
- `task_[number].md`: 해당 단계의 상세 실행 및 구현 계획
- `checklist_[number].md`: 정상 동작 및 성능 게이트
- [history.md](history.md): 진행 이력과 재오픈 이력

### 상태값

- `todo`
- `in_progress`
- `blocked`
- `done`
- `reopened`

---

## 3. 단계 요약

| 단계 | 문서 | 목적 | 통과 조건 |
|---|---|---|---|
| 1 | [task_1.md](task_1.md) | 문제 정의, 성공 기준, 실험 계약 고정 | [checklist_1.md](checklist_1.md) 통과 |
| 2 | [task_2.md](task_2.md) | 계측 환경, CSI 수집, 메타데이터 파이프라인 구축 | [checklist_2.md](checklist_2.md) 통과 |
| 3 | [task_3.md](task_3.md) | baseline/residual 기반 핵심 탐지 엔진 구현 | [checklist_3.md](checklist_3.md) 통과 |
| 4 | [task_4.md](task_4.md) | 설명 가능한 경보와 멀티센서 융합 완성 | [checklist_4.md](checklist_4.md) 통과 |
| 5 | [task_5.md](task_5.md) | 시연, 운영 플로우, 반복 데모 안정화 | [checklist_5.md](checklist_5.md) 통과 |
| 6 | [task_6.md](task_6.md) | RF Structural Prior 연구축 검증 및 통합 판단 | [checklist_6.md](checklist_6.md) 통과 |

---

## 4. 단계별 목표 정의

### Task 1. 문제 정의와 평가 계약 고정

이 단계에서는 `우리가 무엇을 만들고 무엇을 만들지 않는지`를 고정한다.  
핵심은 `주력 서비스`, `시연용 보조 시나리오`, `비목표`, `KPI`, `데이터셋 설계`를 한 번에 정리하는 것이다.

### Task 2. 계측 및 데이터 수집 기반 구축

이 단계에서는 `RuView` 기반 수집 환경이 실제로 안정적으로 동작해야 한다.  
CSI 수집, 시간 정렬, 메타데이터 수집, baseline 캡처 프로토콜이 모두 반복 가능해야 한다.

### Task 3. 핵심 탐지 엔진 구현

이 단계에서는 `baseline -> residual -> zone/event/anomaly`의 핵심 흐름을 구현한다.  
이 프로젝트의 제품 본체는 사실상 이 단계에서 만들어진다.

### Task 4. 설명력과 센서 융합 강화

이 단계에서는 `왜 이 경보가 발생했는지`를 납득 가능하게 만드는 작업을 한다.  
CSI 단독 판단에 도어 센서, 환경 센서, mmWave 같은 보강 신호를 결합해 drift와 anomaly를 분리한다.

### Task 5. 시연 및 운영 안정화

이 단계에서는 기술 데모가 아니라 `반복 가능한 서비스 시연`을 만든다.  
설치, 캘리브레이션, 경보, 복구, 운영자 설명까지 한 세트로 굴러가야 한다.

### Task 6. RF Structural Prior 연구축 검증

이 단계는 메인 제품 축을 흔들기 위한 것이 아니라, `구조 힌트`가 실제로 설명력과 시연 범위를 넓히는지 검증하는 연구 단계다.  
여기서 성공하더라도 제품 메인은 여전히 변화 탐지다.

---

## 5. 프로젝트 완료 기준

프로젝트의 1차 완료 기준은 아래와 같다.

- Task 1~5의 체크리스트를 모두 통과했다.
- 학습된 공간에서 baseline/residual 기반 방 변화 탐지가 반복 가능하다.
- 운영자가 alert의 이유를 설명 가능한 수준으로 이해할 수 있다.
- 데모가 최소한의 재현성과 안정성을 가진다.

프로젝트의 2차 완료 기준은 아래와 같다.

- Task 6의 체크리스트를 통과했다.
- RF Structural Prior가 메인 엔진 대비 명확한 보조 가치를 보여준다.
- 그렇지 않다면 `연구 브랜치 유지` 결정을 명확히 남긴다.

---

## 6. 사용 방법

1. 새로운 task를 시작할 때 [history.md](history.md)에 `in_progress`로 기록한다.
2. 상세 작업 범위와 구현 내용을 해당 `task_[number].md`에서 관리한다.
3. 구현 후 해당 `checklist_[number].md`를 실제 측정값으로 채운다.
4. 모든 필수 항목이 통과되면 `done`으로 기록하고 다음 task로 넘어간다.
5. 성능 저하나 설계 변경으로 재작업이 필요하면 `reopened`로 기록한다.

---

## 7. 현재 기준 권장 순서

현재 기준으로는 아래 순서가 가장 합리적이다.

1. Task 1에서 `Restricted Room Integrity Monitoring`을 주력 서비스로 고정한다.
2. Task 2~5에서 제품 본체를 완성한다.
3. Task 6에서 `RF Structural Prior`를 연구 확장 축으로 검토한다.

이 순서를 지키면 `구조 복원` 연구가 메인 제품 개발을 흔들지 않으면서도, 확장 가능성은 열어둘 수 있다.
