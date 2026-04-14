# Checklist — 현재 Phase DoD

> **현재 Phase**: Phase 1 — 스캐폴딩 검증
> **출처**: [plan.md](plan.md) Phase 1 · [task.md](task.md)
> **선행 완료**: Phase 0 (2026-04-13)

---

## Phase 1 DoD — 스캐폴딩 검증

### 빌드 검증

- [ ] `api/` Gradle 빌드 성공 (`./gradlew build`)
- [ ] `csi/` Python 환경 + 의존성 설치 성공 (`uv pip install -e .[dev]`)
- [ ] `esp-node/` CMake 빌드 성공 (`cmake .. && make`)

### 기동 검증

- [ ] `api/` Spring Boot 기동 (8080 포트, health 라우트 200)
- [ ] `csi/` FastAPI 기동 (8000 포트, `/docs` Swagger UI 로드)

### 통신 PoC

- [ ] api → csi REST 호출 1건 성공 (응답 코드 + 로그 캡처)

### 환경 점검

- [ ] Java 21 / Python 3.12 / ESP-IDF v5.x / Node 20+ 모두 설치 확인
- [ ] 팀 디렉토리명 합의 (api/csi/esp-node/dashboard) 확인

### 문서화

- [ ] Phase 1 결과를 [03-개발/환경-설정.md](03-개발/환경-설정.md)에 사람이 직접 동기화
- [ ] 발견 이슈를 [history.md](history.md)에 기록

---

## 완료 이력

| Phase | 완료일 | 상태 |
|---|---|---|
| Phase 0 (하네스 적용) | 2026-04-13 | ✅ PASS |

---

## 이후 Phase 체크리스트 미리보기

> 상세는 [plan.md](plan.md) 각 Phase 섹션 참조. Phase 전환 시 본 파일을 해당 Phase DoD로 교체.

| Phase | 핵심 DoD (요약) | 원본 체크리스트 아카이브 |
|---|---|---|
| 2 | Vite+PWA+Three.js 최소 Scene, WebSocket PoC | — |
| 3 | v2 KPI 표 · 비목표 · 주력 서비스 정의 문서화 | `archive/projects-see-through-v1/planning/00-프로젝트-관리/checklist_1.md` |
| 4 | CSI 수집 반복성, baseline 캡처 프로토콜 | `.../checklist_2.md` |
| 5 | room verdict 반복 재현, offline F1 baseline | `.../checklist_3.md` |
| 6 | Layer A/B/E 설명 완결, fusion 비교 리포트 | `.../checklist_4.md` |
| 7 | 화재 시나리오 E2E 성공률, 복구 시간 | `.../checklist_5.md` |
| 8 | RF Structural Prior 통합 여부 결정서 | `.../checklist_6.md` |

---

*Last updated: 2026-04-14 (문서 v2 재구조화 후, Phase 1 DoD 유지)*
