# Checklist 3

## 목적

핵심 탐지 엔진이 실제 서비스 메인 축으로 사용할 수 있을 정도의 기본 성능을 확보했는지 검증한다.

## 필수 항목

- [ ] calibration 시간이 60초 이하이다.
- [ ] empty-room false positive/day가 기준 이하이다.
- [ ] event detection F1이 기준 이상이다.
- [ ] zone hit rate가 기준 이상이다.
- [ ] event latency가 기준 이하이다.
- [ ] blind spot과 failure mode가 문서화되었다.
- [ ] 최소 1개의 hold-out 세트에서 성능을 재현했다.

## 수치 기준

| 항목 | minimum | target |
|---|---:|---:|
| calibration time | 60초 이하 | 30초 이하 |
| event detection F1 | 0.85 | 0.90 |
| zone hit rate | 0.75 | 0.80 |
| empty-room false positive/day | 2 이하 | 1 이하 |
| event latency | 3초 이하 | 1.5초 이하 |
| hold-out 성능 저하 | 10%p 이하 | 5%p 이하 |

## 실패 시 조치

- F1이 낮으면 feature, zone mapping, baseline 정책을 먼저 수정한다.
- false positive가 높으면 drift 보정과 threshold 정책을 다시 설계한다.
