# planning Strategy Reset (v1)

> ⚠️ **이 문서는 superseded. 현재 공식 기준은 [STRATEGY_RESET_v2.md](../../planning/STRATEGY_RESET_v2.md) (04/13 피벗 반영)**.
> 이 v1은 historical 기록용으로만 보존한다. `Secure Space Twin` 방향은 폐기됨.

<!--
  [문서 정리 이력 — 2026-04-13]
  - 원본 v1 본문은 EUC-KR ↔ UTF-8 인코딩 손상(mojibake)으로 대부분 판독 불가 상태였음.
  - 본문을 원복하는 것은 불가능하므로, 상단 supersede 배너 + v1 당시의 구조·추천 시나리오만
    읽을 수 있었던 단편(본문 139~200행 등)과 [../../progress/decisions.md](../../progress/decisions.md) 
    D10~D20을 바탕으로 요약해 기록함.
  - 이 문서는 '역사 기록용 요약본'이며, 신규 작업은 모두 STRATEGY_RESET_v2.md를 따를 것.
-->

---

## 1. v1 당시 작성 목적

기존 `planning` 문서군은 이전 가정(`"들어가기 전에, 있을 본다"` 톤) 위에서 빠르게 정리된 서비스 기획안이었다. 이 문서는 `RuView` 오픈소스를 활용해 만들 서비스 프로젝트를 `zone 중심 · 벽 너머` 관점에서 다시 정렬하기 위한 상위 기준이었다.

## 2. v1 중간 결론 (폐기)

v1은 본 서비스 프로젝트의 제품 본질을 `WiFi CSI 기반 무카메라 공간 해석 / RF Room Twin`으로 정의하고, 메인 서비스 아이덴티티로 `Secure Space Twin`을 제안했다.

- `벽 너머 카메라`가 아니라 공간의 전파 지문이 평소와 얼마나 달라졌는지를 읽는다는 메시지를 강조
- 핵심 기술 메시지: `room fingerprint + baseline-based anomaly detection`
- MVP 범위: empty-room baseline, runtime residual, zone 단위 점유 감지, STILL/ACTIVE 상태, 환경 로그, event timeline

## 3. v1이 제시한 서비스 아이디어 후보 (참고)

| 우선순위 | 후보 | 상태 |
|---|---|---|
| 1 | Secure Space Twin | **폐기** (v2에서 주거용 재난 대응 플랫폼으로 교체) |
| 2 | Cold Room Guardian | 폐기 |
| 3 | Meeting Room Truth Layer | 폐기 |
| 보조 | Privacy-safe Care | 폐기 |
| 장기 | Blind-Zone Safety Grid / Smoke Scout | 폐기 (소방 시나리오는 v2에서 정식 MVP로 흡수) |

## 4. v1 → v2 전환 배경

v1은 `zone 점유 + 구조 변화 감지` 중심이었고 `전술 침투` 톤이 강했다. 04/13 피벗에서:

- 제품 정체성을 `주거용 재난 대응 플랫폼`으로 재정의 (D10)
- 1차 사용자를 소방관으로 한정 (D11)
- MVP 이벤트를 화재 단일 시나리오로 축소 (D11)
- 메인 출력을 room `clear / not_clear`로 단순화
- `Secure Space Twin`, `Observatory`, `person_id`, `BPM` 등 v1 표현은 전량 제거

자세한 전환 근거는 [../../progress/decisions.md](../../progress/decisions.md) D10~D20을 참조.

## 5. v1에서 계승된 것

다음 원칙은 v2에도 유지됐다.

- 사람 단위 추적이 아니라 `zone 단위 추론`
- N노드 변동형 구조
- `baseline / residual` 사고방식
- 카메라/프라이버시 침범 없는 공간 상태 해석

---

> **이후 작업 기준**: [../../planning/STRATEGY_RESET_v2.md](../../planning/STRATEGY_RESET_v2.md)
> **의사결정 이력**: [../../progress/decisions.md](../../progress/decisions.md)
