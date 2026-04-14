# Phase 5-2: 테스트 케이스 v2 초안

> 대상 공유 문서: `docs/projects/see-through/progress/phase5-2-테스트케이스.md`
> 상위 초안: `docs/see-through-v2-drafts/planning/04-테스트/테스트-케이스.md`

---

## 상태

- v1의 `호흡 BPM`, `FTM`, `정밀 영역 정확도` 비중을 축소
- v2는 `평시 baseline`, `재난 전환`, `접근 제어`, `graceful degradation` 케이스를 중심으로 재구성

---

## 대표 케이스

- 평시 빈 방 안정성
- 화재 트리거 후 첫 출력 지연
- room `clear/not-clear` 판정
- QR 토큰 발급과 revoke
- 모듈 손실 시 fallback
- 4~5분 시연 리허설
