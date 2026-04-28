# Mock CSI 현실성 benchmark (Task 2-3.1)

> **결론 (TL;DR)**:
> 본 작업은 Mock CSI를 실제 학습 데이터로 검증하는 것이 아니라, 현재 Mock fixture의 현실성 gap을 공개 CSI 데이터와 비교해 사용 범위를 명확히 하는 검증이다.
> **결론적으로 현 Mock은 파이프라인/DTO/회귀 테스트용으로 사용하고, 모델 학습/성능평가용으로는 사용하지 않는다.**

---

## 1. 비교 대상 데이터셋 (3종 확보)

| # | Dataset | License | 위치 | Sprint 4 사용 |
|---|---|---|---|---|
| 1 | **NIST BreatheSmart v2** (Wi-Fi CSI 호흡) | Public, US Gov work | `ai/data/external/nist_breathesmart/BreatheSmartv2.zip` (213 MB) | ✅ BreathingPattern1/config0001 추출·비교 |
| 2 | **HuggingFace `ilyakolosov/WIFI-CSI-Dataset`** (ESP-IDF CSI_DATA 라인포맷) | MIT | `ai/data/external/hf_wifi_csi/id_person_01_label_00_test_01/` (3 device × ~50KB) | ✅ test_01/dev1 비교 |
| 3 | Zenodo 8021099 (DP/DA × LOS/NLOS) | Zenodo | `ai/data/external/zenodo_8021099/8021099.zip` (15 MB) | 보존만, 본 MR 미사용 |
| 4 | Zenodo 5616432 (RasPi WiFi HAR) | MIT | `ai/data/external/zenodo_5616432/5616432.zip` (254 MB) | 보존만, 본 MR 미사용 |

**다운로드 절차**:
- NIST: https://datapub.nist.gov/od/id/mds2-2978 → BreatheSmartv2.zip
- HF: `https://huggingface.co/datasets/ilyakolosov/WIFI-CSI-Dataset`. `id_person_01/label_00/test_01/test1__devN_*.data` raw URL `https://huggingface.co/datasets/ilyakolosov/WIFI-CSI-Dataset/resolve/main/<path>`로 직접 GET 가능 (LFS 미사용, ~50KB/file)
- Zenodo 8021099 / 5616432: 각각 `https://zenodo.org/records/{id}` (확장 미적용)

> **데이터 정책**: raw 파일은 `ai/data/external/` 하위에 두며 `.gitignore`로 제외. 다운로드·해제 후 재현 가능. raw 데이터 git commit 금지.

---

## 2. 비교 지표 (12 metrics, `ml.datasets.realism.metrics`)

| 카테고리 | 지표 |
|---|---|
| **분포** | amp_mean / amp_std / amp_range (peak-to-peak) |
| **주파수** | fft_dominant_hz / breathing_band_power (0.1~0.5Hz 비율) |
| **시간 구조** | autocorr_lag1 |
| **공간 구조** | subcarrier_corr_mean (active subcarrier 간 off-diag 평균) |
| **packet 안정성** | packet_interval_mean / std / cv (=jitter) |

---

## 3. 비교 결과 — 핵심 gap 4건

산출물: `reports/realism/metrics_table.md` · `mock_vs_real_summary.png` · `time_series_compare.png` · `fft_compare.png` · `subcarrier_corr.png`. 모두 gitignored (`reports/realism/`).

### Gap 1. Amplitude 단위 scale 차이
| Session | amp_mean | amp_std | amp_range |
|---|---|---|---|
| mock_empty | 1.00 | 0.05 | 0.43 |
| mock_motion | 1.00 | 0.16 | 1.33 |
| **nist_breathing_p1** | **47.06** | **73.82** | **330.28** |
| **hf_label00_dev1** | **19.23** | **11.02** | **46.96** |

> **Mock은 정규화된 unit 스케일(≈1.0), real CSI는 raw ADC 정수 단위**. 직접 학습 시 정규화·표준화 단계 없으면 모델이 폭발한다.

### Gap 2. Subcarrier 간 상관 구조 — 가장 큰 차이
| Session | subcarrier_corr_mean |
|---|---|
| mock_empty / breathing / motion / env_noise | ≈ 0.00 (독립) |
| **nist_breathing_p1** | **0.13** |
| **hf_label00_dev1** | **0.57 (강한 상관)** |

> Mock은 subcarrier별 IID Gaussian/사인파라 **subcarrier 간 상관이 거의 0**. 현실 ESP32/WiFi는 채널 multipath 공유로 인접 subcarrier가 강하게 상관됨 (HF는 0.57). M3 위치 추정 등 cross-link/cross-subcarrier 특성을 쓰는 모델은 mock으로 학습하면 **현실 데이터에서 무용**할 가능성 큼.

### Gap 3. Packet interval jitter
| Session | packet_interval_cv |
|---|---|
| mock_* | 0.00 (완벽 주기) |
| nist_breathing_p1 | 0.22 (10Hz 명목 → 실측 ~0.106s ± 0.023s) |
| hf_label00_dev1 | 0.08 |

> Mock은 100% 등간격(`1/sample_rate_hz`). 현실 ESP32 CSI는 OS·queue·NTP 동기 영향으로 **몇십 ms 단위 jitter**. 시계열 정렬·동기 알고리즘은 mock으로 검증 불가.

### Gap 4. 시간축 자기상관 / FFT 구조
| Session | autocorr_lag1 | fft_dominant_hz |
|---|---|---|
| mock_breathing | **0.88** (사인파 → 매우 매끈) | 0.25 (의도) ✓ |
| mock_motion | -0.10 (broadband IID) | 0.43 (random) |
| nist_breathing_p1 (BPM=25 ≈ 0.417Hz) | 0.05 (다양한 노이즈) | 0.55 (호흡 대역 내, ±해상도) |
| hf_label00_dev1 | 0.46 | 1.46 (활동성 주파수) |

> Mock breathing은 **사인파 한 개**라 lag-1 = 0.88로 매우 매끈. 실제 NIST 호흡은 **여러 노이즈 소스 혼재**로 lag-1 = 0.05. M2 호흡 모델이 mock 사인파에 fit하면 현실에서 false negative 폭증.

---

## 4. Mock 사용 범위 명시 (RECOMMENDED)

| 용도 | Mock 사용 여부 | 근거 |
|---|---|---|
| DTO Pydantic 검증 | ✅ OK | CSIFrame 형식만 보장 |
| msgpack roundtrip 회귀 | ✅ OK | 직렬화는 분포 무관 |
| FastAPI 라우터 / 추론 파이프라인 smoke test | ✅ OK | 입력 형식만 |
| MockCSIGenerator 자체 회귀 (golden master) | ✅ OK | 재현성 보장 (Task 2-5) |
| **M1 baseline 학습** | ❌ **금지** | subcarrier corr ≈ 0 → 실 데이터에서 transfer 안 됨 |
| **M2 호흡 분류 학습** | ❌ **금지** | 사인파 단일 패턴 → 호흡 다양성 미반영 |
| **M3 위치 추정 학습** | ❌ **금지** | subcarrier 상관 구조가 핵심인데 mock에 없음 |
| 모델 성능 KPI 평가 | ❌ **금지** | 분포 자체가 다름 |

**향후 실 학습 데이터 정책 (옵션 C 1차→2차→3차)**:
1. 1차 (현재): Mock — 인터페이스 검증만
2. 2차: 공개 CSI 데이터셋 (NIST + HF + Widar 3.0 + Sleep Disturbances) — 모델 후보 비교
3. 3차: 실측 ESP32 CSI (S-E1 공실 72h 누적 + S-O 점유 시나리오) — fine-tune

---

## 5. 재현 절차

```bash
# 1) 데이터 준비
mkdir -p ai/data/external/{nist_breathesmart,hf_wifi_csi}
cp ~/Downloads/BreatheSmartv2.zip ai/data/external/nist_breathesmart/
cd ai/data/external/nist_breathesmart && \
  unzip -q BreatheSmartv2.zip "Figure 11 a/BreathingPattern1.tar.gz" -d extracted_sample/ && \
  cd extracted_sample && tar -xzf "Figure 11 a/BreathingPattern1.tar.gz"

# HF dataset 1 sample (3 device files)
# (스크립트는 compare.py 의존성에 의해 자동, 또는 수동 GET)

# 2) 비교 실행 → reports/realism/* 산출
cd ai && uv run python -m ml.datasets.realism.compare
```

---

## 6. 후속 task 후보 (별도 sprint)

- 2-3.2 (제안): Widar 3.0 / Sleep Disturbances 추가 비교 (M3 위치/M2 호흡 학습 후보 데이터 검증)
- 3-x M2 학습 단계: NIST + HF + Sleep Disturbances 결합 학습 데이터셋
- 시연 단계: ESP32 실측 자체 수집 → 본 README 갱신

---

*Last updated: 2026-04-27 (Task 2-3.1 / S14P31A206-317 / MR 진행 중)*
