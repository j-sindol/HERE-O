# Checklist 1

## 목적

Task 1이 끝났을 때 프로젝트 방향과 평가 기준이 흔들리지 않도록 고정한다.

## 통과 규칙

- 필수 항목이 모두 `완료`여야 통과다.
- 수치 기준이 비어 있으면 통과가 아니다.

## 필수 항목

- [ ] 주력 서비스가 1개로 고정되었다.
- [ ] 시연용 보조 시나리오가 주력 서비스와 분리되었다.
- [ ] 비목표가 최소 5개 이상 문서화되었다.
- [ ] KPI 표에 모든 핵심 지표의 `minimum`과 `target` 값이 들어갔다.
- [ ] 실험 환경 매트릭스가 최소 3개 상황군, 8개 이상 세부 시나리오를 포함한다.
- [ ] 데이터 수집 스펙에 필수 메타데이터 항목이 100% 정의되었다.
- [ ] P1 수준의 미해결 의사결정 이슈가 0개다.
- [ ] Task 2~6의 의존성이 문서로 정리되었다.

## 권장 수치 기준

| 항목 | minimum | target |
|---|---:|---:|
| event detection F1 | 0.85 | 0.90 |
| zone hit rate | 0.75 | 0.80 |
| empty-room false positive/day | 2 이하 | 1 이하 |
| event latency | 3초 이하 | 1.5초 이하 |
| operator explanation score | 4.0/5 | 4.3/5 |
| drift-induced false alert reduction | 20% | 30% |
| demo repeat success rate | 80% | 90% |
| prior repeatability | 0.65 | 0.70 |

## 실패 시 조치

- 주력 서비스가 2개 이상이면 Task 1을 재수행한다.
- KPI 수치가 비어 있거나 너무 낙관적이면 재산정한다.
- 시연 시나리오가 제품 포지셔닝을 왜곡하면 문구를 다시 정리한다.
