# Checklist 4

## 목적

설명 가능한 경보와 멀티센서 융합이 실제로 품질을 개선하는지 검증한다.

## 필수 항목

- [ ] alert taxonomy가 고정되었다.
- [ ] 전체 alert의 90% 이상에 cause tag와 supporting evidence가 포함된다.
- [ ] drift-induced false alert가 `CSI only` 대비 유의미하게 감소한다.
- [ ] alert precision이 기준 이상이다.
- [ ] operator explanation score가 기준 이상이다.
- [ ] auxiliary sensor 미연결 시 graceful degradation이 동작한다.

## 수치 기준

| 항목 | minimum | target |
|---|---:|---:|
| alert precision | 0.85 | 0.88 |
| drift-induced false alert reduction | 20% | 30% |
| operator explanation score | 4.0 / 5 | 4.3 / 5 |
| explanation coverage | 90% | 95% |
| missing aux sensor fallback success | 100% | 100% |

## 실패 시 조치

- explanation score가 낮으면 cause tag 체계를 단순화한다.
- precision이 낮으면 fusion weight와 threshold를 재조정한다.
