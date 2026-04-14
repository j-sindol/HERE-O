# see-through archive

> **목적**: 현재 공식 기준에서 제외된 superseded 문서를 보존한다.

---

## 현재 공식 기준 문서

- [planning/STRATEGY_RESET_v2.md](../planning/STRATEGY_RESET_v2.md)
- [planning/01-기획/PRD_v2.md](../planning/01-기획/PRD_v2.md)
- [progress/decisions.md](../progress/decisions.md)
- [progress/phase3-4-화면설계-v2.md](../progress/phase3-4-화면설계-v2.md)
- [progress/phase3-5-API명세-v2.md](../progress/phase3-5-API명세-v2.md)
- [progress/phase3-6-데이터설계-v2.md](../progress/phase3-6-데이터설계-v2.md)

---

## archive 대상

- `planning/STRATEGY_RESET.md` -> `archive/planning/STRATEGY_RESET.md`
- `planning/01-기획/PRD.md` -> `archive/planning/01-기획/PRD.md`
- `planning/02-설계/화면-설계서.md` -> `archive/planning/02-설계/화면-설계서.md`
- `planning/02-설계/API-명세서.md` -> `archive/planning/02-설계/API-명세서.md`
- `planning/02-설계/ERD.md` -> `archive/planning/02-설계/ERD.md`
- `progress/phase3-4-화면설계.md` -> `archive/progress/phase3-4-화면설계.md`
- `progress/phase3-5-API명세.md` -> `archive/progress/phase3-5-API명세.md`
- `progress/phase3-6-데이터설계.md` -> `archive/progress/phase3-6-데이터설계.md`

---

## 원칙

- archive 문서는 역사 보존용이다.
- 현재 작업과 검토는 상단의 공식 기준 문서를 우선 follow 한다.
- 아직 v2 대체본이 없는 문서는 archive로 옮기지 않고 별도 유지한다.

---

## 인코딩 정리 메모 (2026-04-13)

v1 원본 중 `planning/STRATEGY_RESET.md`, `planning/01-기획/PRD.md` 두 파일은 EUC-KR↔UTF-8 인코딩 손상(mojibake)으로 본문 대부분이 판독 불가 상태였다. 원복이 불가능하므로 supersede 배너 + v1 당시의 제품 정의·전환 배경만 요약해 재작성했고, 해당 파일 상단에 `[문서 정리 이력]` 주석을 남겼다. 그 외 archive 파일(`02-설계/*`, `progress/phase3-4~6-*`)은 원본 인코딩이 정상이라 그대로 둔다.
