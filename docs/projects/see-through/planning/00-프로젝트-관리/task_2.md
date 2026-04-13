# Task 2

## 목표

`RuView` 기반 CSI 수집, 시간 정렬, 메타데이터 수집, baseline 캡처가 반복 가능한 수준으로 안정화된 계측 파이프라인을 구축한다.

## 선행 조건

- [checklist_1.md](checklist_1.md) 통과

## 입력

- Task 1에서 고정된 실험 환경 정의
- RuView 수집 가능 장비 및 노드 구성

## 산출물

- 노드 배치 규격
- CSI 수집 스크립트 또는 실행 절차
- 메타데이터 스키마
- baseline 캡처 프로토콜
- 수집 실패 탐지 규칙

## 범위

### 포함

- CSI 수집 파이프라인
- 시간 정렬
- 환경/도어/mmWave 메타데이터 연동 준비
- baseline 수집 절차

### 제외

- anomaly model 학습
- dashboard UI

## 상세 실행 계획

1. `노드 구성 확정`

   송수신 노드 수, 설치 높이, 구역 분할, 링크 수를 고정한다.

2. `수집 파이프라인 구현`

   CSI raw dump, timestamp, channel, antenna, subcarrier, packet health 정보를 저장한다.

3. `메타데이터 수집 결합`

   아래 항목을 동일 세션 ID로 저장한다.

   - room id
   - node placement id
   - channel profile
   - calibration 여부
   - temperature / humidity
   - door event
   - optional mmWave event

4. `시간 정렬과 무결성 검증`

   노드 간 타임라인을 정렬하고, 누락 프레임과 이상 burst를 감지한다.

5. `baseline 캡처 프로토콜 수립`

   공실 상태에서 캘리브레이션을 반복 실행해 재현성을 확인한다.

6. `재현성 테스트`

   동일 환경에서 동일 절차를 여러 번 반복해 수집 안정성을 확인한다.

## 구현 시 주의점

- 같은 방이라도 채널, 온도, 배치가 바뀌면 분포가 크게 바뀔 수 있으므로 메타데이터 누락을 허용하지 않는다.
- baseline 품질이 낮으면 Task 3 이후 성능이 모두 흔들린다.

## 완료 조건

- [checklist_2.md](checklist_2.md)의 필수 항목을 모두 통과한다.
