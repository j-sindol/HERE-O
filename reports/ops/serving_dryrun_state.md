# Serving Dry-run State — `_ops` → serving 세션 인계

> **Generated**: 2026-05-07
> **Branch**: `chore/ai/ops-dryrun-quarantine-S14P31A206-493`
> **HEAD**: `04cc70c`
> **Jira**: [S14P31A206-493](https://ssafy.atlassian.net/browse/S14P31A206-493)
> **Audience**: `S14P31A206_epic4/` (serving + M5 cold/warm) 세션
> **Companion**: `data_quarantine/manifest.md`, `data_quarantine/m1_primary_inventory.md`

---

## 0. 한 줄 요약

**M1 / M3 real model weight 부재 + Registry promotion 금지**. serving 세션은 **mock / fallback 경로** 만 활성화하고, **real model 호출 경로는 dry-run 차단** 한 채로 loader / route contract / threshold DTO smoke 만 검증한다.

---

## 1. 적용 정책 (재할당 2026-05-06)

| 영역 | 상태 | 근거 |
|---|---|---|
| M1 real weight | **부재 — fallback 만** | reassignment §학습 재개 조건 — vacant/occupied segment validator 미통과 |
| M3 real weight | **부재 — fallback 만** | 3x3 block 라벨 segment validator 미통과 |
| M1 / M3 Registry promote | **FORBIDDEN** | `dry_run_check.py` 가드 |
| shared MLflow KPI run | **FORBIDDEN** | reassignment §핵심 결정 |
| M2 호흡 | 별도 lane (Team-M2 `3-8`) | 본 인계 범위 외 — `frames_all.jsonl` 잠정 M2-candidate 허용 |
| M4 STR/SPA (`floorplan_converter`) | 5-1 산출물 그대로 사용 | 격리 무관 (라벨 lane 다름) |
| M5 cold/warm | scaffold 진행 중 | 본 인계와 충돌 없음 |
| M6 layout | `_epic5_m6` 진행 중 | 본 인계와 충돌 없음 |

---

## 2. Serving 측에서 사용 가능한 dry-run 가드

### 2.1 `ai.ml.registry.dry_run_check` (신규)

```bash
# CI / 수동 실행 모두 가능 — promote 함수 호출 X (read-only Manifest.load)
uv run python -m ai.ml.registry.dry_run_check
uv run python -m ai.ml.registry.dry_run_check \
    --manifest-dir ai/ml/registry/manifests \
    --output reports/ops/data_quarantine/evidence/dry_run_report.json
```

**Exit codes**:

| code | 의미 |
|---|---|
| 0 | M1/M3 격리 정책 충족 (manifest 부재 또는 active_version=None / Production 0건) |
| 2 | 정책 위반 (active_version 설정 또는 Production history 발견) |

**현재 worktree 실행 결과 (2026-05-07)**: `PASS` — `ai/ml/registry/manifests/` 디렉토리 자체가 부재. 본 evidence: `reports/ops/data_quarantine/evidence/dry_run_report.json` (S6 단계에서 생성).

### 2.2 사용 시점

| 시점 | 권장 동작 |
|---|---|
| serving lifespan startup | 가드 호출 → exit 2 시 startup 중단 또는 mock 강제 |
| Cold/Warm switcher 진입 | 본 가드를 phase transition pre-check 로 추가 |
| CI (PR pre-merge) | `--strict` 동작 (default) — M1/M3 promote PR 막기 |
| 디버그 / 분석 | `--allow-violation` (warn 후 exit 0) |

### 2.3 비-목적 (안 함)

- promote_to_active / archive_policy 호출 (read-only)
- Manifest 저장 / 수정
- Model Card 생성
- MLflow run / artifact 업로드

---

## 3. Loader / Fallback 권장 패턴

### 3.1 M1 baseline (`ai/ml/models/m1_baseline/`)

```python
# 권장 — serving 세션이 채울 때
def load_m1():
    if not _real_weight_available():            # registry manifest 미존재
        return _mock_m1_predictor()             # 항상 0.5 또는 deterministic 출력
    raise NotImplementedError(
        "M1 real weight load — release 전 호출 금지 (reassignment 2026-05-06)"
    )
```

### 3.2 M3 location (`ai/ml/models/m3_location/`)

```python
def load_m3():
    if not _real_weight_available():
        return _mock_m3_predictor()             # uniform-9 분포
    raise NotImplementedError("M3 real weight load — release 전 금지")
```

### 3.3 M2 호흡 / M4 / M6

격리 대상 외. 기존 lane 정상 동작.

---

## 4. Route contract / threshold DTO smoke 권장 절차

| 항목 | 동작 |
|---|---|
| Pydantic input/output schema | mock predictor 로 round-trip 검증 |
| `gas/smoke threshold DTO` | mock 값으로 boundary case 검증 |
| Cold/Warm phase rule | 부재 weight 시 mock fallback 시뮬레이션 |
| pyfunc / bundle interface | 빈 manifest 전제 — `dry_run_check` 가드 통과 |

→ 본 smoke 들은 **KPI 주장 X**. Best 선정 / Model Card 자동 생성 코드 호출 금지 (가드).

---

## 5. 사용 예시 (serving FastAPI lifespan)

```python
# ai/ml/serve/main.py 또는 lifespan 후크 (참고용)
from contextlib import asynccontextmanager
from pathlib import Path

from ai.ml.registry.dry_run_check import run_check, QUARANTINED_MODELS


@asynccontextmanager
async def lifespan(app):
    report = run_check(Path("ai/ml/registry/manifests"))
    if report["overall"] != "PASS":
        # mock 강제 또는 startup 중단
        app.state.force_mock = True
    else:
        app.state.force_mock = False  # release 후 load 시도
    yield
```

→ 위 패턴은 **권장 sketch**. 실제 serving 코드 수정은 `_epic4` 세션 작업 — 본 worktree 에서는 가드 모듈만 제공.

---

## 6. 의존성 / 후속

| 항목 | 위치 |
|---|---|
| 본 인계 가드 | `ai/ml/registry/dry_run_check.py` |
| 단위 테스트 | `ai/ml/registry/tests/test_dry_run_check.py` |
| 격리 정책 SoT | `reports/ops/data_quarantine/manifest.{md,json}` |
| M1 inventory 증명 | `reports/ops/data_quarantine/m1_primary_inventory.md` |
| 후속 release 조건 | `reassignment_2026-05-06.md §학습 재개 조건` |

---

## 7. 본 인계의 비-목적 (안 함)

- serving FastAPI 라우터 코드 수정 (`_epic4` lane)
- M5 cold/warm scaffold (`_epic4` lane)
- M2 호흡 모델 / loader (`Team-M2` lane)
- 실제 model weight 도입 / promote (release 후 별 task)
- monitoring / RabbitMQ binding 정리 (재할당 전 범위, 이번 lane 외)

---

## 8. 보고

본 파일은 `_ops` → `_epic4` 인계 SoT. 후속 serving 작업이 본 가드를 lifespan/CI 에 통합하면 본 task 의 DoD §"serving 세션 인계" 가 충족된다.
