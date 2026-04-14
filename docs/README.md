# see-through 프로젝트 문서

> **프로젝트명**: see-through (SSAFY 코드 `S14P31A206`)
> **구조 개편일**: 2026-04-14 (v2 재구조화)
> **현행 기준**: [decisions.md](decisions.md) Part B (D10~D20)

---

## 문서 충돌 시 우선순위

여러 문서가 같은 항목을 언급할 때, 아래 순서가 높을수록 **권위(authority)** 가 강하다. 하위 문서가 상위 문서와 어긋나면 **상위 문서를 따르고 하위 문서를 수정**한다.

| 순위 | 문서 | 역할 |
|---|---|---|
| 1 | [decisions.md](decisions.md) Part B (D10~D20) | 의사결정 원본 — 모든 논의·변경 사유·supersede 관계의 근거 |
| 2 | [01-기획/STRATEGY_RESET.md](01-기획/STRATEGY_RESET.md) | 상위 전략·정렬 메모 (L1~L4 통합본) |
| 3 | [01-기획/PRD.md](01-기획/PRD.md) | 제품 요구사항 (F1~F10, KPI, 비목표) |
| 4 | [02-설계/*](02-설계/) | 기능 명세·아키텍처·화면·API·데이터 (PRD 구현 기준) |
| 5 | [03-개발/*](03-개발/) · [04-테스트/*](04-테스트/) · [05-배포-운영/*](05-배포-운영/) | 실행 레이어 (설계를 따라 실제 작업) |
| 6 | [plan.md](plan.md) · [task.md](task.md) · [history.md](history.md) · [checklist.md](checklist.md) | 작업 진행 추적 (Claude 세션 + SSAFY task_1~6 병합, **로컬 전용 — git 미추적**) |
| 7 | [archive/](archive/) | 역사 기록 (공식 기준 아님) |

예: `docs/03-개발/환경-설정.md`의 Java 버전이 `02-설계/아키텍처.md`와 어긋나면 아키텍처 문서를 따른다. 아키텍처 문서가 decisions.md D18과 어긋나면 decisions.md를 따른다.

---

## 4문서 체제 (작업 진행 추적, 로컬 전용)

> 아래 4문서는 `.gitignore`에 포함되어 팀 레포에는 올라가지 않는다. Claude 세션·SSAFY task 추적 용도.

| 문서 | 역할 |
|---|---|
| [plan.md](plan.md) | 전체 Phase 0~8 로드맵 |
| [task.md](task.md) | 현재 활성 Phase 상세 실행 계획 |
| [history.md](history.md) | 영구 작업 이력 |
| [checklist.md](checklist.md) | 현재 Phase DoD |

---

## 기획·설계 문서 (01~05 구조, git 추적)

| 폴더 | 내용 |
|---|---|
| [01-기획/](01-기획/) | PRD · 전략 · 사용자 스토리 · 경쟁 분석 · 이슈 · 인터뷰 |
| [02-설계/](02-설계/) | 기능 명세 · 아키텍처 · 화면 · API · 데이터 |
| [03-개발/](03-개발/) | 환경 설정 · 개발 컨벤션 · ESP32 PoC |
| [04-테스트/](04-테스트/) | 테스트 계획서 · 테스트 케이스 |
| [05-배포-운영/](05-배포-운영/) | 배포 가이드 · 운영 매뉴얼 |

---

## 독립 문서

- [decisions.md](decisions.md) — 의사결정 로그 (Part A: D1~D9 폐기 / **Part B: D10~D20 현행**)
- [hardware-purchase-list.md](hardware-purchase-list.md) — 장비 구매 목록

---

## v2 정렬 상태 (2026-04-14 기준)

| 문서 | 상태 | 비고 |
|---|---|---|
| decisions.md | ✅ 완료 | Part A/B 분리 · 독해 가이드 추가 |
| 01-기획/STRATEGY_RESET.md | ✅ 완료 | D10~D20 통합본 |
| 01-기획/PRD.md | ✅ 완료 | F1~F10 v2 |
| 01-기획/BOUNDARY.md | ✅ 완료 | 용어 분리 원칙 |
| 01-기획/ISSUE.md | ✅ 완료 | ISS-V2-001~006 미결 이슈 |
| 01-기획/SERVICE_VALUE_REVIEW.md | ✅ 완료 | 주거용 재난 대응 가치 검토 |
| 01-기획/RF_STRUCTURAL_PRIOR.md | ✅ 완료 | 연구 확장 축 (Phase 8 stretch) |
| 01-기획/경쟁-분석.md | ✅ 완료 | 홈캠 공백 포지셔닝 |
| 01-기획/사용자-스토리.md | ✅ 완료 | 소방관·거주자 페르소나 |
| 01-기획/팀-회의-안건서.md | ✅ 완료 | v2 안건 정렬 |
| 01-기획/소방-인터뷰-질문지.md | ✅ 완료 | 인터뷰 템플릿 |
| 02-설계/README.md | ✅ 완료 | 설계 문서 인덱스 |
| 02-설계/기능-명세서.md | ✅ 완료 | F1~F10 + 도전 목표 S1~S4 |
| 02-설계/아키텍처.md | ✅ 완료 | 24모듈 · api/csi 분리 · 4-Layer Hybrid |
| 02-설계/화면-설계서.md | ✅ 완료 | 평시/재난 UI · Layer drill-down |
| 02-설계/API-명세서.md | ✅ 완료 | REST + WebSocket (normal/disaster/calibration) |
| 02-설계/데이터-설계.md | ✅ 완료 | ERD · 보존 정책 (P5/P6) |
| 02-설계/통신-저장-아키텍처.md | 📝 제안 | edge-first + central summary backup 검토안 |
| 03-개발/개발-컨벤션.md | ✅ 완료 | fe/be/ai/emb/api domain 정렬 |
| 03-개발/환경-설정.md | ✅ 완료 | React 19 / Java 21 / Python 3.12 / ESP-IDF v5.x |
| 03-개발/ESP32-PoC.md | ✅ 완료 | Wake 500ms 목표 Step 4 추가 |
| 04-테스트/테스트-계획서.md | ✅ 완료 | MVP KPI 6종 + 도전 목표 분리 |
| 04-테스트/테스트-케이스.md | ✅ 완료 | TC-N/D/G/A/L/U/R 38건 |
| 05-배포-운영/배포-가이드.md | ✅ 완료 | 24모듈 설치 + 소방관 QR 플로우 |
| 05-배포-운영/운영-매뉴얼.md | ✅ 완료 | 평시 duty-cycle · 재난 플로우 · 장애 대응 |
| archive/projects-see-through-v1/ | ✅ 완료 | v1 스냅샷 보존 (수정 금지) |
| archive/see-through-v2-drafts/ | ✅ 완료 | v2 초안 스냅샷 보존 (diff 대조용) |

---

## 먼저 읽을 순서 (새 독자)

1. [01-기획/BOUNDARY.md](01-기획/BOUNDARY.md) — 용어·레이어 구분 (10분)
2. [decisions.md](decisions.md) Part B (D10~D20) — 현행 의사결정 (20분)
3. [01-기획/STRATEGY_RESET.md](01-기획/STRATEGY_RESET.md) — 전략 통합본 (15분)
4. [01-기획/PRD.md](01-기획/PRD.md) — 제품 요구사항 (20분)
5. [02-설계/아키텍처.md](02-설계/아키텍처.md) — 시스템 구조 (15분)

필요 시점에만:
- [02-설계/{화면-설계서, API-명세서, 데이터-설계}.md](02-설계/) — 구현 기준
- [03-개발/환경-설정.md](03-개발/환경-설정.md) — 개발 환경
- [04-테스트/테스트-케이스.md](04-테스트/테스트-케이스.md) — 검증

---

## archive

- [archive/projects-see-through-v1/](archive/projects-see-through-v1/) — 구조 개편 전 `docs/projects/see-through/` 전체 스냅샷 (v1 + Phase별 원본)
- [archive/see-through-v2-drafts/](archive/see-through-v2-drafts/) — v2 재작성 초안 패키지 (본체 수정 시점 스냅샷, diff 대조용)
