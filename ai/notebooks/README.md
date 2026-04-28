# GPU 검증 노트북 — 실행 가이드 (Task 5-3, S14P31A206-268)

본 노트북은 **70.12.130.101 GPU 환경**에서 STR+SPA segmentation 추론을 검증합니다.
실측은 본인 GPU 환경에서, Claude는 코드/노트북 작성·테스트(CPU)만 담당.

> 본 워크트리(`S14P31A206_epic5/`) 환경에서는 `torch.cuda.is_available()=False`라
> GPU 측정이 skip 됩니다. **실측은 SSAFY GPU 환경(JupyterHub 또는 SSH)에서 진행**.

---

## 0. 환경별 실행 경로 분기

| 환경 | 진입 방식 | 가이드 섹션 |
|---|---|---|
| **SSAFY JupyterHub** (`http://70.12.130.101/user/<id>/lab/...`) | 브라우저 → Lab UI → 터미널·노트북 | **§1 (권장)** |
| **SSH + Docker** (서버 직접 접근 가능 시) | `ssh` → `docker build`/`run` | §2 (선택, 향후) |
| **로컬 CUDA 머신** (다른 GPU PC) | 직접 venv + jupyter | §3 |

> **본 프로젝트 기본 환경**: SSAFY JupyterHub (확정). §1이 1차 경로.

---

## 1. SSAFY JupyterHub 실행 절차 (권장)

전제: `http://70.12.130.101/user/k14a206/lab/tree/SSAFY_FINAL` 또는 동등 경로 접근 가능.

### 1-1. JupyterHub 안 터미널 열기

Lab 메뉴: `File → New → Terminal`

### 1-2. 코드 가져오기

```bash
cd ~/SSAFY_FINAL                      # 또는 본인 워크스페이스 위치
git clone https://lab.ssafy.com/s14-final/S14P31A206.git   # 처음 1회
cd S14P31A206
git fetch origin
git checkout env/ai/m4-gpu-deployment-S14P31A206-268
git pull
```

> 이미 clone 되어 있다면 `cd S14P31A206 && git fetch && git checkout ...`만.

### 1-3. Python venv + 의존성 설치

```bash
cd ai

# uv 우선 (이미 SSAFY 환경에 있을 가능성 높음)
which uv || pip install --user uv

uv venv
source .venv/bin/activate
uv pip install -e .
uv pip install jupyterlab ipykernel

# Jupyter 커널 등록 — 노트북에서 본 venv 선택 가능하게
python -m ipykernel install --user --name hereo-ai --display-name "HERE:O AI (5-3)"
```

> uv 미사용 시 `python -m venv .venv && source .venv/bin/activate && pip install -e . jupyterlab ipykernel`도 가능.

### 1-4. 모델 weight + 샘플 도면 업로드

JupyterHub Lab 좌측 파일 트리:

```
~/data/models/STR_FP_test_model.pth   ← Upload (~183MB)
~/data/models/SPA_FP_test_model.pth   ← Upload (~183MB)
~/data/samples/APT_FP_STR_013947302.PNG   ← Upload
```

업로드 절차:
1. 좌측 파일 트리에서 `Home` (또는 `/home/<user>/`) 진입
2. 우클릭 → `New Folder` → `data` 생성, 그 안에 `models`, `samples` 생성
3. 각 폴더에 `Upload Files` 버튼 또는 드래그&드롭
4. 큰 파일(183MB)은 업로드 시간 ~수분 소요 — 완료 표시 확인

또는 터미널에서 직접:
```bash
mkdir -p ~/data/models ~/data/samples
# 파일은 위에서 업로드한 위치에 따라 mv
```

> 노트북 첫 셀에서 **자동으로 `~/data/models/`, `~/data/samples/`를 우선 탐색** — 추가 환경변수 설정 X.

### 1-5. 노트북 실행

1. Lab 좌측 트리에서 `S14P31A206/ai/notebooks/m4_gpu_validation.ipynb` 더블클릭
2. 우상단 커널 선택 → **HERE:O AI (5-3)** (1-3에서 등록한 커널)
3. 메뉴 `Run → Run All Cells`
4. 각 셀 출력 확인:
   - **셀 1**: `CUDA available: True`, `device name: ...` 표시 (False면 GPU 미할당 — 1-6 참조)
   - **셀 2**: `[OK]` 3건 (STR/SPA weight + sample)
   - **셀 3**: 벤치마크 표 (CPU/GPU 행 + speedup)
   - **셀 4**: `[PASS] 회귀 없음` 또는 회귀 항목
   - **셀 5**: `gpu_validation_evidence.json` 저장 경로 출력

### 1-6. CUDA 미가용 시 (`cuda_available=False`)

JupyterHub 세션에 GPU 미할당된 상태. 보통 처음 spawn 시 GPU 옵션 선택해야 함:
- 메뉴 `File → Hub Control Panel → Stop My Server` → `Start My Server` 후 옵션에 GPU 항목 있는지 확인
- 또는 SSAFY 코치/관리자에게 GPU 자원 신청 문의
- GPU 미가용이어도 노트북은 **CPU baseline만 측정 + IoU 검증은 동작** (5-2 commit과 동일하게 critical class IoU PASS)

### 1-7. evidence 파일 추출

노트북 5번 셀 출력에 `evidence_path = ~/SSAFY_FINAL/.../gpu_validation_evidence.json` 표시. 이 파일을:
- 좌측 트리에서 우클릭 → `Download`로 본인 PC 다운로드
- 내용을 MR !XX 코멘트에 붙여넣기

---

## 2. SSH + Docker 실행 (현재 미사용 — 향후 자산)

본 프로젝트 SSAFY 환경은 JupyterHub 단독이라 §2는 즉시 사용 X. 향후 다른 GPU 서버(자체 인프라, AWS/GCP, 학교 클러스터 등) 활용 시 참고용으로 보존.

### 2-1. 사전 준비

```bash
ssh user@<gpu-server>
cd <repo-clone>
git checkout env/ai/m4-gpu-deployment-S14P31A206-268

# 모델 weight·샘플 배치 (예: /data/models, /data/samples)
mkdir -p /data/models /data/samples
scp <local-files> user@<server>:/data/models/    # 본인 로컬에서
```

### 2-2. NVIDIA Container Toolkit 확인

```bash
docker info | grep -i runtime    # nvidia 표시
nvidia-smi                       # GPU 활성 확인
```

### 2-3. 이미지 빌드 + 실행

```bash
# repo 루트에서
docker build -t hereo-ai:gpu -f ai/Dockerfile.gpu .

# Jupyter Lab
docker run --rm -it --gpus '"device=7"' \
    -v /data/models:/data/models:ro \
    -v /data/samples:/data/samples:ro \
    -v $(pwd)/ai/notebooks:/app/notebooks \
    -p 8888:8888 hereo-ai:gpu

# Headless 벤치마크
docker run --rm --gpus '"device=7"' \
    -v /data/models:/data/models:ro \
    -v /data/samples:/data/samples:ro \
    hereo-ai:gpu \
    python -m ml.serve.benchmark \
        --image /data/samples/APT_FP_STR_013947302.PNG \
        --runs 10 --report /tmp/bench.json
```

---

## 3. 로컬 CUDA 머신 (개인 GPU PC)

본인 PC에 RTX/GTX 등 CUDA GPU 있다면 §1-3 ~ 1-7 동일 절차로 로컬 venv + Jupyter 실행. 환경변수만 본인 경로로 명시:

```bash
export HEREO_STR_MODEL_PATH=~/Downloads/.../STR_FP_test_model.pth
export HEREO_SPA_MODEL_PATH=~/Downloads/.../SPA_FP_test_model.pth
export HEREO_SAMPLE_DIR=~/Downloads/.../sample
jupyter lab
```

---

## 4. 트러블슈팅

| 증상 | 원인 | 해결 |
|---|---|---|
| 셀 1: `CUDA available: False` | JupyterHub 세션 CPU-only spawn | §1-6 — GPU 옵션 재spawn |
| 셀 2: weight `MISSING` | 업로드 경로 다름 | `ls ~/data/models/` 확인, 또는 환경변수 명시 (`%env HEREO_STR_MODEL_PATH=...`) |
| 셀 4: `[FAIL] 회귀` | refined IoU 임계 미달 | 5-2 fix가 정상 적용됐는지 (커밋 a2ac252 dev 머지 확인) |
| `ModuleNotFoundError: ml.serve.benchmark` | 커널이 venv를 안 보고 있음 | 우상단 커널 → HERE:O AI (5-3) 재선택 또는 §1-3 재실행 |
| `pip install -e .` 시 prophet 빌드 에러 | gcc 부재 (드뭄) | `apt-get install build-essential` 또는 `pip install --no-build-isolation prophet` |
| Jupyter 커널 등록 후 안 보임 | display-name 캐시 | Lab 새로고침 (Ctrl+R) |

---

## 5. evidence 공유 (본인 → Claude/MR)

본인이 §1 또는 §3 실행 후 다음 공유:

1. **CUDA 환경**: 셀 1 출력 (torch ver / GPU name / cuDNN ver)
2. **벤치마크 표**: 셀 3 stdout (Markdown 그대로)
3. **IoU 검증**: 셀 4 출력 ([PASS]/[FAIL] + 회귀 항목)
4. **`gpu_validation_evidence.json`** — 셀 5 저장 파일 (download)
5. **이슈** (있으면) — 빌드/마운트/CUDA 등

→ Claude가 받으면 별도 commit으로 evidence 정리 (`docs/05-배포-운영/` 등) + MR 코멘트 초안 도와드립니다.

---

## 6. Claude가 GPU 미보유 환경에서 검증한 사항

본 워크트리(SSAFY local Windows)에서 사전 검증 완료:
- `pytest`: 201/201 PASS (5건 신규 benchmark 테스트 포함, GPU 테스트는 cuda_available 분기 처리)
- `ruff check .`: clean
- `benchmark.run_full_benchmark` CPU 단독 동작 — GPU 결과는 None 반환 정합

→ JupyterHub에서 동일 코드가 **CUDA 가용 시 GPU 결과까지 채워지는 구조**.

---

*Last updated: Task 5-3 (S14P31A206-268) — JupyterHub 환경 1차, SSH+Docker 향후 자산.*
