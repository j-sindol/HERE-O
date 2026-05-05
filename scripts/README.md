# scripts — MLflow 운영 자동화

> Task 1-5 (S14P31A206-442) 산출물. SoT: `docs/decisions/07-mlflow-operations.md` (M7-A~M7-H, v1 잠금).
> 본 README 는 운영 절차 1page. 정책/근거는 decisions/07 참조.

## 1. 구성요소

| 파일 | 역할 |
|---|---|
| `scripts/mlflow_cleanup.py` | S3 artifact cleanup CLI (cron entrypoint) |
| `ai/ml/registry/cleanup.py` | cleanup core (idempotent) |
| `ai/ml/registry/run_naming.py` | Run 명명 builder/validator |
| `ai/ml/registry/tags.py` | MLflow 표준 태그 4종 enum + standardize |
| `ai/ml/registry/archive_policy.py` | Active→Archive 자동 + Model Card + 회귀 거부 |
| `ai/ml/registry/manifest.py` | manifest.json 직렬화 |
| `ai/ml/registry/alerts.py` | Slack/email webhook (env noop fallback) |
| `ai/ml/configs/mlflow_operations.yaml` | 운영 임계치/cron/alert 설정 |

## 2. 정기 실행 (cron)

| 작업 | 일정 | 명령 | 정책 |
|---|---|---|---|
| S3 cleanup | 매주 일요일 03:00 KST | `python scripts/mlflow_cleanup.py --execute` | 50GB 임계 → oldest 30% Glacier |
| SQLite 점검 | 매월 1일 03:00 KST | (별도 인프라 task) | 1GB 임계 → export+truncate |

EC2 crontab 등록 예 (추후 인프라 task 에서 적용):

```cron
# m h dom mon dow command
0 3 * * 0 cd /opt/hereo && /opt/hereo/ai/.venv/bin/python scripts/mlflow_cleanup.py --execute >> /var/log/mlflow_cleanup.log 2>&1
```

## 3. 즉시 운영 명령

### 3-1 S3 cleanup 수동 실행

```bash
# dry-run (의도만 보고)
python scripts/mlflow_cleanup.py --dry-run

# 실 archive 수행
python scripts/mlflow_cleanup.py --execute

# 다른 bucket/prefix 점검
python scripts/mlflow_cleanup.py --bucket other-bucket --prefix mlflow/ --dry-run

# 임계 임시 변경 (50GB → 10GB 로 점검)
python scripts/mlflow_cleanup.py --threshold-gb 10 --dry-run

# alert 발송 차단 (반복 점검 시)
python scripts/mlflow_cleanup.py --dry-run --no-alert
```

출력은 JSON `CleanupReport` — bucket/prefix/total_size_gb/threshold_breached/selected_count/actions[].

### 3-2 alert 임계 도달 대응 절차

1. Slack/email 알림 수신 → 메시지의 bucket/prefix/size 확인
2. `python scripts/mlflow_cleanup.py --dry-run` 으로 archive 대상 확인
3. 검토 후 `--execute` 로 실 적용
4. 적용 후 다시 `--dry-run` → `threshold_breached: false` 확인 (idempotent)

### 3-3 Model Registry 운영

```python
from pathlib import Path
from ml.registry.manifest import Manifest
from ml.registry.archive_policy import promote_to_active, RegressionDetected, write_model_card

manifest_path = Path("ai/ml/registry/M1.manifest.json")
m = Manifest.load_or_create(manifest_path, "M1")

try:
    result = promote_to_active(
        m,
        new_version="v2",
        new_metrics={"f1": 0.91, "recall": 0.93},
        run_id="<mlflow_run_id>",
        note="LightGBM tuning round 2",
    )
except RegressionDetected as exc:
    # 회귀 검출 시 promote 거부 — manifest 변경 X
    print(f"REJECTED: {exc}")
else:
    m.save(manifest_path)
    write_model_card(m, Path("ai/ml/registry"), latest=result)
```

회귀 우회가 필요하면 `enforce_regression_check=False`. 사유는 manifest entry note 에 기록.

### 3-4 Run 명명 검증

```python
from ml.registry.run_naming import RunName, is_valid

# build
rn = RunName.build(model="M1", family="lightgbm", regime="from-scratch", data="mock", trial=1)
# 'M1_2026-05-04_lightgbm_from-scratch_mock_v1'

# parse + validate
RunName.parse("M1_2026-05-08_lightgbm_from-scratch_mock_v1")  # OK
is_valid("test_run")  # False
```

### 3-5 표준 태그 적용

```python
from mlflow.tracking import MlflowClient
from ml.registry.tags import apply_to_run

client = MlflowClient()
apply_to_run(client, run_id, {
    "model_family": "lightgbm",
    "training_regime": "from_scratch",  # smoke 는 mock/시뮬레이션 전용
    "data_regime": "mock_only",
    "pretrained_source": "none",
})
```

## 4. 환경변수 (.env)

| 변수 | 용도 | 기본값 |
|---|---|---|
| `SLACK_WEBHOOK_URL` | Slack alert webhook | (미설정 시 alert skip) |
| `ALERT_EMAIL_TO` | 콤마 구분 수신처 | (미설정 시 alert skip) |
| `ALERT_EMAIL_FROM` | 발신 주소 | `mlflow-alerts@hereo.local` |
| `SMTP_HOST` / `SMTP_PORT` / `SMTP_USER` / `SMTP_PASS` | SMTP 자격 | port=587 |
| `AWS_REGION` / `AWS_ACCESS_KEY_ID` / `AWS_SECRET_ACCESS_KEY` | boto3 S3 자격 | (IAM role 사용 시 불요) |

webhook/SMTP 미설정 시 cleanup 은 정상 동작하고 alert 만 skip + warn 로그.

## 5. 알려진 한계

- **AI 전용 S3 IAM 미발급** (decisions/07 §10 O2, BE 담당) — 현재 `.env` 의 `AWS_ACCESS_KEY` 는 OCR-only 권한 (GetObject/PutObject). `s3:ListBucket` 미허용 상태에서 실 dry-run 시 `AccessDenied` 발생. AI 단독 Write 정책 IAM 발급 후 정상 동작
- boto3 는 `floorplan-worker` optional 그룹 — cron 환경에 `uv sync --extra floorplan-worker` 필요
- `archive_policy: glacier` 는 동일 키에 storage class 만 변경 (재다운로드 시 restore 필요)
- 회귀 판정은 `_LARGER_IS_BETTER` 화이트리스트 — 신규 metric 추가 시 `archive_policy.py` 보강
- alert webhook 실 채널 (Slack workspace, email server) 는 별도 인프라 task 발급 (decisions/07 §10 O3)
- SQLite export+truncate cron 은 별도 인프라 task (1-5 범위 외)

## 6. 테스트

```bash
# 전체 (58 케이스)
python -m pytest ai/ml/registry/tests/

# 모듈별
python -m pytest ai/ml/registry/tests/test_cleanup.py -v
python -m pytest ai/ml/registry/tests/test_archive_policy.py -v

# ruff
python -m ruff check ai/ml/registry/ scripts/mlflow_cleanup.py
```

## 7. 참조

- `docs/decisions/07-mlflow-operations.md` (v1 잠금) — 정책 SoT
- `docs/decisions/01-csi-data-strategy.md` D11 — 태그 4종 정합
- `docs/03-개발/AI-실행계획.md` §Epic-1 — Task 1-5 위치
