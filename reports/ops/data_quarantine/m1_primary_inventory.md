# M1 Primary Inventory — `frames_all.jsonl` 제외 증명

> **Generated**: 2026-05-07
> **Branch**: `chore/ai/ops-dryrun-quarantine-S14P31A206-493`
> **HEAD**: `04cc70c`
> **Scope**: M1 vacant/occupied 학습 데이터 인벤토리 — `frames_all.jsonl` 제외 입증
> **Companion**: `manifest.md` / `manifest.json` / `evidence/grep_m1_frames_all.txt`

---

## 0. 결론

`frames_all.jsonl` 은 M1 primary 학습/모델/추론/registry/serve **어느 디렉토리에서도 참조되지 않는다**. 이미 inventory 외 상태이며, 본 manifest 는 그 사실을 정책 + 재진입 가드로 고정한다.

---

## 1. 검증 범위

다음 디렉토리에서 `frames_all` 키워드 검색:

| 경로 | 의미 | 결과 |
|---|---|---|
| `ai/ml/models/m1_baseline/` | M1 모델 정의 | **0건** |
| `ai/ml/models/m3_location/` | M3 모델 정의 | **0건** |
| `ai/ml/models/m2_breathing/` | M2 모델 정의 | (검색 X — M2 lane은 본 manifest 격리 대상 아님) |
| `ai/ml/features/` | 신호 전처리 / 특징 추출 | **0건** |
| `ai/ml/registry/` | Model Registry / archive_policy / cleanup | **0건** |
| `ai/ml/serve/` | 추론 서빙 | **0건** |
| `ai/ml/train/` | 학습 진입점 | **1건 (M2 lane)** |

Evidence 원본: `evidence/grep_m1_frames_all.txt`

### 1.1 유일한 train 디렉토리 참조 — `compare_m2.py:141`

```python
# ai/ml/train/compare_m2.py:141
link_frames = load_real_data(
    jsonl_path=real_data_dir / "frames_all.jsonl",
    baseline_path=real_data_dir / "baseline.json",
)
```

→ M2 호흡 모델 비교 학습의 FFT Rule eval 단계. **M2 lane 한정**, M1/M3 lane 미사용.

### 1.2 데이터 수집 lane (`ai/tools/`)

`ai/tools/collect_m2.py` 가 default 저장 경로로 `ai/data/raw/real/<TS>/frames_all.jsonl` 사용. **수집 도구이며 학습 입력 정의가 아님**.

---

## 2. M1 학습 코드 인벤토리 (실제 입력 데이터 소스)

| 위치 | 입력 데이터 정의 |
|---|---|
| `ai/ml/models/m1_baseline/protocol.py` | M1 입력/출력 contract |
| `ai/ml/models/m1_baseline/candidates/` | 후보 모델 구현 |
| `ai/ml/models/m1_baseline/adapters/` | 어댑터 |
| `ai/ml/models/m1_baseline/tests/` | 단위 테스트 |
| `ai/ml/features/extract.py` | 특징 추출 |
| `ai/ml/features/preprocess.py` | 전처리 |
| `ai/ml/features/safe_links.py` | safe link 선택 |

→ 본 디렉토리들에서 사용하는 입력은 **CSI segment** (vacant/occupied 라벨 포함). `frames_all.jsonl` 형식은 M2 호흡 lane 의 frame-level 포맷이며 M1 입력 contract 와 다름.

---

## 3. 학습 재개 조건 (M1)

`reassignment_2026-05-06.md §학습 재개 조건` 발췌:

> M1은 전용 vacant/occupied CSI segment 가 validator 를 통과한 뒤 `3-6` 을 재개한다.

### 3.1 충족 조건

1. **전용 vacant/occupied CSI segment** 데이터 입수
   - `vacant=0` / `occupied=1` 명시
   - `label_source` (human / auto) 명시
   - transition window 제외
2. **validator 통과**
   - JSONL loader (스키마 검증)
   - label sanity (값 도메인 / NaN 금지)
   - segment 검증 (길이 / sampling rate)
3. **1-5 MLflow 운영 정책 운영**
4. **Origin/Planner 명시적 release 승인**

### 3.2 현재 상태

- **데이터**: 부재 (본 worktree 기준 `ai/data/raw/real/` 미존재)
- **validator**: scaffold lane (`S14P31A206_epic3_train_m1`) 에서 준비 중
- **MLflow 운영 정책 (1-5)**: 별도 lane (`Epic1-Infra`) 에서 진행 중
- **release 승인**: 미승인

→ 현재 시점 M1 학습 재개 **불가**. `3-6` 은 "학습 준비 완료가 목표" 로 재정의됨.

---

## 4. 재진입 가드 (Recurrence Guard)

향후 누군가 `frames_all.jsonl` 을 M1 학습에 사용하려 할 때 다음 가드가 트리거됨:

| Guard | 위치 | 동작 |
|---|---|---|
| 본 manifest | `reports/ops/data_quarantine/manifest.md` | forbidden_use 표 명시 |
| dry-run check | `ai/ml/registry/dry_run_check.py` (예정) | M1 promote 호출 시 SystemExit |
| Origin/Planner 컨벤션 | `docs/handoff/reassignment_2026-05-06.md` | 재할당 SoT |
| Jira | S14P31A206-493 description | depends_on 1-5 명시 |

---

## 5. M3 동일 정책

`reassignment_2026-05-06.md §학습 재개 조건`:

> M3는 3x3 block 라벨 CSI segment 가 validator 를 통과한 뒤 `3-10` 을 재개한다.

`frames_all.jsonl` 은 3x3 block 라벨이 아니므로 **M3 입력에서도 제외**. `ai/ml/models/m3_location/` 코드 인벤토리에서 0건 참조 확인됨 (§1).

---

## 6. 다음 단계

| 단계 | 산출물 |
|---|---|
| 본 inventory + manifest 완료 | ✅ |
| Registry dry-run check 작성 | `ai/ml/registry/dry_run_check.py` (S4) |
| serving 인계 | `reports/ops/serving_dryrun_state.md` (S5) |
| pytest + dry-run 실행 | evidence 캡처 (S6) |
| commit / push / MR | (S7) |
