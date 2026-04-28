# M2 호흡 감지 모델 개발 기록

> Component: `AI` | Epic: `[AI] M2 호흡 감지 모델 개발`

---

## 브랜치 정보

```
feat/ai/m2-breathing-detection-S14P31A206-XXX
```

---

## 개요

WiFi CSI 신호에서 호흡 여부를 감지하는 모델.

- **입력**: CSIFrame (amplitude 64개 + phase 64개, 30초 윈도우 = 300프레임)
- **출력**: 호흡 감지 여부 (0/1) + 추정 BPM
- **위치**: `ai/ml/models/m2_breathing/`

---

## 파일 구조

```
ai/ml/
├── datasets/
│   └── mock_breathing.py       # 목업 데이터 생성기
├── features/
│   └── breathing.py            # 전처리 파이프라인
├── models/
│   └── m2_breathing/
│       ├── __init__.py
│       └── fft_rule.py         # FFT 룰 베이스라인
├── configs/
│   └── m2_breathing.yaml       # 하이퍼파라미터
└── train/
    └── train_m2.py             # MLflow 학습 스크립트
```

---

## 알고리즘 설계

### 신호 특성 (논문 기반)
```
정상 호흡: 0.2~0.4 Hz (12~24 BPM)
위상 변화: 사인파 형태
진폭보다 위상이 호흡에 더 민감
샘플링: ESP32-S3 기준 10 Hz
```

### 전처리 파이프라인 (`features/breathing.py`)
```
1. DC 제거 (remove_dc)
2. 위상 언랩핑 (unwrap_phase)
3. 버터워스 밴드패스 필터 (0.15~0.45 Hz)
4. 민감 서브캐리어 선택 (분산 기준 상위 10개)
```

### 감지 로직 (`models/m2_breathing/fft_rule.py`)
```
호흡 있음: FFT에서 호흡 대역 내 명확한 단일 피크 → 첨두율(peak/mean) 높음
호흡 없음: 넓게 분산된 노이즈 → 첨두율 낮음

fit(): label=0/1 데이터로 threshold 자동 결정
predict(): spectral_peak_ratio >= threshold → 호흡 감지
```

---

## 데이터셋 현황

### 목업 데이터 (`datasets/mock_breathing.py`)
- `generate_no_breathing()`: 핑크 노이즈 기반 (label=0)
- `generate_breathing()`: 사인파 + 핑크 노이즈 (label=1)
- `generate_dataset(n_sessions_per_class=50)`: 학습용 세션 생성

### 실제 데이터 수집 현황
| 파일 | 하드웨어 | 서브캐리어 | 길이 | 내용 |
|------|----------|-----------|------|------|
| `3breaths.dat` | Intel IWL5300 | 30개 | 14.8초 | 3회 호흡 + 정적 구간 |

#### `3breaths.dat` 구간 분석
```
0.0 ~ 5.5초:   정적 구간 → label=0 (호흡없음)
5.5 ~ 8.0초:   호흡 구간 → label=1
8.0 ~ 13.0초:  정적 구간 → label=0
13.0 ~ 14.8초: 호흡 구간 → label=1
```

### 데이터 부족 현황 및 계획
```
현재: Intel IWL5300 샘플 1개 (14.8초) — 학습에 부족
필요:
  - ESP32-S3 기반 호흡 데이터 (label=1): 5분 x 3세션 이상
  - ESP32-S3 기반 정적 데이터 (label=0): 5분 x 3세션 이상
수집 방법: 기존 ESP32 수집 코드 활용 (data.csv 방식)
```

#### 데이터셋 탐색 결과
| 데이터셋 | 상태 | 비고 |
|---------|------|------|
| IEEE DataPort Sleep Disturbances | ❌ 유료 구독 필요 | ESP32 기반, 호흡 벨트 GT 포함 |
| CSI-Bench (NeurIPS 2025) | ❌ Kaggle 리뷰어 전용 | BreathingDetection 태스크 포함 |
| NIST BreatheSmart | ⚠️ 마네킹 데이터 | 무료, I/Q 형식 |
| Gi-z/CSI-Data | ✅ 무료 | Intel IWL5300, 30 서브캐리어 |

---

## 하드웨어 차이 처리

Intel IWL5300 (30 서브캐리어) → ESP32-S3 (64 서브캐리어) 변환:

```python
from scipy.interpolate import interp1d
import numpy as np

def interpolate_subcarriers(data_30: np.ndarray, target: int = 64) -> np.ndarray:
    """30 서브캐리어 → 64 서브캐리어 선형 보간.
    
    Args:
        data_30: (n_frames, 30) 또는 (30,)
    Returns:
        (n_frames, 64) 또는 (64,)
    """
    x_30 = np.linspace(0, 1, 30)
    x_64 = np.linspace(0, 1, target)
    
    if data_30.ndim == 1:
        f = interp1d(x_30, data_30, kind='linear')
        return f(x_64)
    
    result = np.zeros((data_30.shape[0], target))
    for i in range(data_30.shape[0]):
        f = interp1d(x_30, data_30[i], kind='linear')
        result[i] = f(x_64)
    return result
```

---

## 실행 방법

### 환경 설정
```bash
cd ai
uv sync
# 또는
pip install -r requirements.txt
pip install CSIKit csiread
```

### 목업 데이터로 학습
```bash
cd ai
python -m ml.train.train_m2
```

### MLflow UI 확인
```bash
mlflow ui --host 0.0.0.0 --port 5000
# http://localhost:5000
```

### Intel .dat 파일 파싱
```python
import csiread
import numpy as np

csidata = csiread.Intel('3breaths.dat', nrxnum=3, ntxnum=2, pl_size=0)
csidata.read()

amp = np.abs(csidata.get_scaled_csi())  # (n_frames, 30, 3, 2)
phase = np.angle(csidata.get_scaled_csi())
ts = (csidata.timestamp_low - csidata.timestamp_low[0]) / 1e6  # 초
```

---

## TODO

- [ ] Intel .dat → CSIFrame 변환 + 30→64 보간 코드 작성
- [ ] 3breaths.dat 구간 분리 → label=0/1 세션 생성
- [ ] ESP32-S3 호흡 데이터 추가 수집 (팀원 협조)
- [ ] FFT 룰 목업 정확도 개선
- [ ] LSTM 모델 구현 (`models/m2_breathing/lstm.py`)
- [ ] Optuna 튜닝 (`tune/tune_m2.py`)
- [ ] 실제 데이터로 재학습 및 성능 평가

---

## 참고 자료

- [ESP32 CSI Tool](https://github.com/espressif/esp-csi)
- [CSIKit (파싱 도구)](https://github.com/Gi-z/CSIKit)
- [csiread (파싱 도구)](https://github.com/citysu/csiread)
- [Gi-z/CSI-Data (데이터셋)](https://github.com/Gi-z/CSI-Data)
- [NIST BreatheSmart 데이터](https://data.nist.gov/od/ds/ark:/88434/mds2-2963/BreatheSmartv2.zip)
- [CSI-Bench 논문](https://arxiv.org/abs/2505.21866)
