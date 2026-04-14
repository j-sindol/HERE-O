# Checklist 2

## 목적

Task 2에서 구축한 계측 파이프라인이 반복 가능한 baseline 학습의 기초가 되는지 검증한다.

## 필수 항목

- [ ] 30분 연속 수집 동안 치명적 중단이 0회다.
- [ ] CSI packet ingest success rate가 95% 이상이다.
- [ ] 누락 프레임 비율이 2% 이하로 관리된다.
- [ ] 노드 간 timestamp drift가 100 ms 이하이거나 후처리로 교정 가능하다.
- [ ] 필수 메타데이터 completeness가 98% 이상이다.
- [ ] 동일 공실 환경 3회 baseline 캡처의 유사도가 기준 이상이다.
- [ ] baseline 캡처 절차를 다른 작업자 1명이 문서만 보고 재현할 수 있다.
- [ ] 수집 실패 조건과 재시도 절차가 문서화되었다.

## 수치 기준

| 항목 | minimum | target |
|---|---:|---:|
| 연속 수집 안정성 | 30분 무중단 | 60분 무중단 |
| ingest success rate | 95% | 98% |
| missing frame rate | 2% 이하 | 1% 이하 |
| timestamp drift | 100 ms 이하 | 30 ms 이하 |
| metadata completeness | 98% | 100% |
| repeated baseline similarity | 0.85 | 0.90 |

## 실패 시 조치

- 수집 실패율이 높으면 하드웨어/채널/배치부터 다시 점검한다.
- baseline 유사도가 낮으면 캡처 절차를 재정의하고 Task 2를 반복한다.
