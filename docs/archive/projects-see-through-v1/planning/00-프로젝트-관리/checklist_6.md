# Checklist 6

## 목적

RF Structural Prior가 실제로 유의미한 보조 가치가 있는지 검증하고, 무리한 제품 통합을 막는다.

## 필수 항목

- [ ] same-room 반복 측정에서 prior repeatability가 기준 이상이다.
- [ ] opening candidate 또는 obstruction candidate 성능이 기준 이상이다.
- [ ] `prior + residual`이 `residual only` 대비 false positive를 줄인다.
- [ ] recall 저하가 허용 범위 내이다.
- [ ] cross-room 또는 cross-layout 성능 저하가 측정되었다.
- [ ] `core MVP 포함` 또는 `연구 브랜치 유지` 결정이 문서화되었다.

## 수치 기준

| 항목 | minimum | target |
|---|---:|---:|
| same-room prior repeatability | 0.65 | 0.70 |
| opening candidate top-k hit rate | 0.60 | 0.70 |
| obstruction candidate zone-F1 | 0.60 | 0.70 |
| false positive reduction vs residual only | 10% | 15% |
| recall drop after fusion | 5%p 이하 | 2%p 이하 |
| cross-room degradation | 30%p 이하 | 20%p 이하 |

## 통과 해석

- 수치 기준을 만족하고 운영 설명력이 좋아지면 `core MVP 포함` 후보로 간다.
- 수치 기준을 만족하지 못하면 `연구 브랜치 유지`로 결론내고 메인 제품에서 분리한다.

## 실패 시 조치

- repeatability가 낮으면 데이터 수집 조건과 intermediate representation을 다시 점검한다.
- cross-room 저하가 크면 domain adaptation 없이는 제품 통합하지 않는다.
