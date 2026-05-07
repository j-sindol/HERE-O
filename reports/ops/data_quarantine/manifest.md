# Data Quarantine Manifest — `frames_all.jsonl`

> **Generated**: 2026-05-07
> **Branch**: `chore/ai/ops-dryrun-quarantine-S14P31A206-493`
> **HEAD**: `04cc70c` (origin/dev, BE-486 포함)
> **Jira**: [S14P31A206-493](https://ssafy.atlassian.net/browse/S14P31A206-493)
> **Source handoff**: `docs/handoff/reassignment_2026-05-06.md`, `docs/handoff/ops.md`
> **Machine-readable**: `manifest.json` (이 파일과 함께 SoT)

---

## 0. 핵심 결정 (한 줄 요약)

`frames_all.jsonl` 은 라벨 의미 확인 전까지 **M1 primary vacant/occupied 학습 데이터에서 제외** 된다. 현재 분류는 **`unknown-label` 또는 `M2-candidate`** 로만 한정한다. **M1/M3 Registry promotion 은 금지** 된다.

---

## 1. 정책

| 항목 | 결정 |
|---|---|
| M1 primary vacant/occupied 학습 입력 | **제외** |
| 분류 | `unknown-label`, `M2-candidate` |
| M1/M3 Registry promotion | **금지** |
| Shared MLflow KPI run 생성 입력 | **금지** |
| Best 선정 / Model Card | **금지** |
| Smoke (loader/validator/split/metric/contract) | **허용** (KPI 주장 X) |
| M2 호흡 lane | 잠정 허용 — 라벨 의미 확인 후 재분류 |

---

## 2. 현재 worktree 상태

| 항목 | 값 |
|---|---|
| `frames_all.jsonl` 발견 | **0건** (`find . -name frames_all.jsonl` 결과 없음) |
| `ai/data/` | `.gitignore` 만 존재 (`raw/`, `*.dat`, `*.csv`, `*.h5`, `mlruns/` ignore) |
| `ai/data/raw/` | 디렉토리 **부재** |
| `ai/data/raw/real/` | 디렉토리 **부재** |

→ 본 manifest 는 **부재 상태에서 정책만 선언**. 데이터가 들어오면 `current_state_in_worktree` 만 갱신.

Evidence: `reports/ops/data_quarantine/evidence/ai_data_real_listing.txt`

---

## 3. 코드 인벤토리 — `frames_all.jsonl` 참조 위치

### 3.1 학습/모델/추론 lane (M1 primary 후보)

| 디렉토리 | 참조 |
|---|---|
| `ai/ml/models/` | **0건** |
| `ai/ml/features/` | **0건** |
| `ai/ml/registry/` | **0건** |
| `ai/ml/serve/` | **0건** |
| `ai/ml/train/` | 1건 — `compare_m2.py:141` (M2 lane) |

→ M1 primary 학습 코드에서 `frames_all.jsonl` 를 참조하는 위치 **0건**. 이미 inventory 외.

Evidence: `reports/ops/data_quarantine/evidence/grep_m1_frames_all.txt`

### 3.2 데이터 수집 lane (M2)

| 위치 | 의미 |
|---|---|
| `ai/tools/collect_m2.py:15` | docstring — 저장 경로 명시 (`ai/data/raw/real/YYYYMMDD_HHMMSS/frames_all.jsonl`) |
| `ai/tools/collect_m2.py:32` | docstring 사용 예시 |
| `ai/tools/collect_m2.py:640` | argparse default — 입력 경로 |
| `ai/tools/collect_m2.py:676` | 출력 경로 결정 |
| `ai/ml/train/compare_m2.py:141` | FFT Rule 모델 real-data eval 입력 (`real_data_dir / "frames_all.jsonl"`) |

→ 모두 **M2 호흡 lane** 한정. M1/M3 lane 영향 없음.

---

## 4. 라벨 의미 확인 게이트

| 항목 | 값 |
|---|---|
| **Owner** | Origin/Planner |
| **Blocker** | 라벨 정의(0/1 의미), `label_source`, segment 정의, transition window 정책 미확인 |

### 4.1 release 조건 — M1 path

- `vacant=0` / `occupied=1` 정의 명시
- `label_source` (human / auto) 명시
- transition window 제외 정책 검증
- validator (JSONL loader + label sanity + segment 검증) 통과 evidence

### 4.2 release 조건 — M2 path

- 호흡 라벨 정의 (1=호흡 / 0=정지 또는 등급 라벨)
- segment 길이 / sampling rate 검증
- validator 통과 evidence

→ release 전까지 본 manifest 의 `forbidden_use` 표 강제.

---

## 5. Registry promotion 게이트

| 모델 | 현재 상태 | 해제 조건 |
|---|---|---|
| **M1** | `FORBIDDEN` | 전용 vacant/occupied CSI segment 가 validator 통과 + 1-5 MLflow 운영 정책 운영 + Origin/Planner 승인 |
| **M3** | `FORBIDDEN` | 3x3 block id 0..8 라벨 segment 가 validator 통과 + 1-5 MLflow 운영 정책 운영 + Origin/Planner 승인 |
| **공통** | `FORBIDDEN` | shared MLflow KPI run / Best 선정 / Model Card 금지 |

### 5.1 학습 task 상태

| Task | 현재 목표 |
|---|---|
| 3-6 (M1 학습) | "학습 준비 완료" — **학습 완료 X** |
| 3-10 (M3 학습) | "학습 준비 완료" — **학습 완료 X** |
| 3-7/3-8 (M2 호흡) | 별도 lane — 본 manifest는 입력 데이터 격리만 다룸 |

---

## 6. 검증 (dry-run check 가 강제)

본 manifest 의 forbidden 항목은 별도 dry-run check 스크립트 (`ai/ml/registry/dry_run_check.py`) 가 실행 시점에 다음을 assertion:

- M1/M3 registry promote 호출 0건
- shared MLflow KPI run 호출 0건
- Best 선정 / Model Card 자동 생성 0건

자세한 내용: `serving_dryrun_state.md` (serving 세션 인계 참조).

---

## 7. Forbidden / Allowed 표

### 7.1 Forbidden

- M1 vacant/occupied 학습 데이터로 사용
- M1 primary inventory 등록
- M1 KPI / Best 선정 근거
- shared MLflow KPI run 생성 입력
- Registry promotion (M1/M3)
- official evidence (라벨 검증 전)

### 7.2 Allowed

- M2 호흡 모델 비교 학습 입력 (잠정 — 라벨 의미 확인 후 재분류)
- loader / validator / split / metric / route contract smoke 검증 (KPI 주장 X)
- format / 계약 회귀 검증

---

## 8. Evidence 파일

```
reports/ops/data_quarantine/
├── manifest.json          ← 기계 읽기용 SoT (스키마 v1.0)
├── manifest.md            ← 사람 읽기용 SoT (이 파일)
└── evidence/
    ├── grep_m1_frames_all.txt    ← M1 lane 0건 grep 증명
    └── ai_data_real_listing.txt  ← worktree 부재 스냅샷
```

---

## 9. 참조

- `docs/handoff/reassignment_2026-05-06.md` (최상위)
- `docs/handoff/ops.md` (본 worktree)
- `ai/data/.gitignore` (`raw/` 무시)
- `.claude/skills/jira/ai_tasks.yaml` 1-6 entry (depends_on 1-5)
- `ai/ml/registry/dry_run_check.py` (예정 — 본 task 산출물)
- `reports/ops/data_quarantine/m1_primary_inventory.md` (예정)
- `reports/ops/serving_dryrun_state.md` (예정)
