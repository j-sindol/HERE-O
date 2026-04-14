# Task 5

## 목표

핵심 엔진과 설명 체계를 실제 시연 및 운영 플로우로 묶어, 반복 가능한 end-to-end POC를 완성한다.

## 선행 조건

- [checklist_4.md](checklist_4.md) 통과

## 산출물

- 설치 및 캘리브레이션 runbook
- end-to-end demo script
- 운영자용 timeline / alert view
- failure recovery 절차
- 성능 및 안정성 검증 리포트

## 범위

### 포함

- 설치부터 캘리브레이션까지의 절차
- 반복 가능한 시연 시나리오
- 데모 중 장애 대응
- 메시지와 포지셔닝 정리

### 제외

- structural prior를 핵심 데모에 의존하는 구성
- 장기 파일럿 운영

## 상세 실행 계획

1. `대표 시연 시나리오 고정`

   주력 시연은 `Restricted Room Integrity Monitoring`으로 둔다.  
   보조 시연은 `저시야 구조 지원` 톤으로만 제한한다.

2. `운영 흐름 구현`

   설치 -> 캘리브레이션 -> 대기 -> 이벤트 감지 -> 설명 -> 재캘리브레이션의 전체 흐름을 정리한다.

3. `데모 UI 또는 출력 형식 정리`

   zone 상태, event timeline, explanation summary, confidence를 보여준다.

4. `복구 절차 구현`

   센서 누락, baseline 훼손, 캘리브레이션 실패 시의 fallback 절차를 정의한다.

5. `반복 시연 검증`

   동일 시나리오를 연속 실행해 성공률, 설정 시간, 재복구 시간을 측정한다.

## 구현 시 주의점

- 시연 메시지는 제품 메시지를 넘어서지 않아야 한다.
- wow보다 재현성과 안정성이 우선이다.

## 완료 조건

- [checklist_5.md](checklist_5.md)의 필수 항목을 모두 통과한다.
