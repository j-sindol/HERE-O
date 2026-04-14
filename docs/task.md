# Task — 현재 작업 상세 계획서

> **현재 Phase**: Phase 1 — 스캐폴딩 검증 (착수 대기)
> **출처**: [plan.md](plan.md) Phase 1
> **선행 완료**: Phase 0 — 하네스 적용 (2026-04-13)
> **DoD**: [checklist.md](checklist.md)

---

## Phase 1 — 스캐폴딩 검증

**목적**: 복사된 베이스 코드 3종(`api/` Spring Boot, `csi/` FastAPI, `esp-node/` ESP-IDF)의 실빌드·기동 및 api ↔ csi 통신 가능성 확인.

---

### 1-A: api/ (Spring Boot)

- [ ] `cd api && ./gradlew build` — 빌드 성공
- [ ] `./gradlew bootRun` — 8080 포트 기동
- [ ] `curl http://localhost:8080/health` 또는 기본 라우트 — 200 응답

### 1-B: csi/ (FastAPI)

- [ ] `cd csi && uv venv && uv pip install -e .[dev]` — 의존성 설치 성공
- [ ] `uvicorn backend.main:app --reload --port 8000` — 기동
- [ ] `http://localhost:8000/docs` — Swagger UI 로드

### 1-C: api ↔ csi 통신 PoC

- [ ] `csi/`에 `/csi-test` 더미 엔드포인트 추가
- [ ] `api/`에서 `csi/`를 호출하는 컨트롤러 1개 작성
- [ ] 양쪽 동시 기동 후 호출 성공 (응답 코드 + 로그 캡처)

### 1-D: esp-node/ (ESP-IDF)

- [ ] `cd esp-node && mkdir build && cd build && cmake ..` — 설정 성공
- [ ] `make` — 빌드 오류 없음
- [ ] `make test` — Unity 테스트 통과 (보드 없이 호스트 테스트)

### 1-E: docker compose 통합 (선택)

- [ ] 루트 `docker-compose.yaml` 작성 (api + csi + MySQL)
- [ ] `docker compose up` — 양 서비스 정상 기동

---

## 검증 스크립트 (요약)

```bash
# 각 스택 build 확인
cd api && ./gradlew build && cd ..
cd csi && uv pip install -e . && python -c "import backend.main" && cd ..
cd esp-node && mkdir -p build && cd build && cmake .. && cd ../..

# 기동 테스트 (별도 터미널)
cd api && ./gradlew bootRun &
cd csi && uvicorn backend.main:app --port 8000 &
```

---

## Phase 1 종료 후 다음 단계

`docs/plan.md` Phase 2 — Dashboard 스캐폴딩 + Three.js 최소 Scene + WebSocket PoC 착수.

---

*Last updated: 2026-04-14 (문서 v2 재구조화 후, Phase 1 착수 대기)*
