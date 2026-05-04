# m3_location — M3 위치 추정 후보 (방 안 9 block, R14 M14-C)

Sprint 2 Training Kickoff (3-9, S14P31A206-441) — smoke 범위, **KPI 주장 X**.

학습·KPI 측정·best 선정은 Sprint 3 (3-10) 에서 데이터 게이트
(Epic1 1-5 MLflow 자물쇠 + Epic5 5-8 G1-G2 공개 CSI) 통과 후.

---

## 후보

| 후보 | 클래스 | regime | 의존 |
|---|---|---|---|
| LightGBM 9-class | `LightGBM9ClassCandidate` | `supervised_multiclass` | lightgbm |
| kNN 9-class | `KNN9ClassCandidate` | `supervised_knn` | sklearn |
| RuView + MLP head | `RuViewMLPHeadCandidate` | `head_fine_tune` | torch + RuViewAdapter (reuse) |
| RuView + kNN head | `RuViewKNNHeadCandidate` | `ruview_knn_head` | torch + sklearn + RuViewAdapter (reuse) |
| Widar + LoRA (Stretch) | `WidarLoRACandidate` | `widar_lora_finetune` | torch + WidarAdapter (신규) |

5+1 후보. mock weight 기준 fit/predict/save/load smoke 검증만 수행.

---

## Protocol 정합

자매 worktree epic3 (3-5 M1 baseline, S14P31A206-439 머지본) 의 통합 Protocol
`m1_baseline.protocol.M3Candidate` (alias of `M1Candidate`) 를 그대로 reuse.

```python
from ml.models.m3_location import M3Candidate, M3Prediction
from ml.models.m1_baseline.protocol import M1Candidate  # M3Candidate is M1Candidate
```

`M3Prediction(label, confidence, model_version, evidence)` —
`evidence["block_heatmap"]` 에 9-class 확률 분포(`shape=(9,)`, `sum≈1.0`, `dtype=float64`) 부착.

---

## R14 / decisions/01 정합

- 9-class block 출력 (R14 M14-C, 방 안 3×3)
- `block_heatmap.shape == (9,)` + `sum ≈ 1.0` + `dtype == float64`
- `predicted_block_id ∈ [0, 8]`
- L3 subblock 18 zone 이상은 **Adv-Loc backlog** (본 task 범위 외)
- 시간 가속 OK — M3 block 분류는 시간 의존도 낮음 (decisions/01 D9)
- KPI 자동 탈락 (block Top-1 ≥ 0.50 / Top-2 ≥ 0.70) 은 3-10 학습 시점에 적용

---

## 사전학습 어댑터 (D11-b)

`ai/ml/feature_store/build_features()` 단일 entry 로 들어온 feature 를
어댑터 레이어에서만 사전학습 모델별 input dim 으로 변환.

| 어댑터 | src 차원 | tgt 차원 | 출처 |
|---|---|---|---|
| `RuViewAdapter` (reuse) | `to_array(fv)` 길이 | 128 (RuView contrastive) | m1_baseline.adapters |
| `WidarAdapter` (신규) | `to_array(fv)` 길이 | 64 (latent) — Widar 90 sub 경유 | m3_location.adapters.widar_adapter |

본 task 에서는 두 어댑터 모두 deterministic random init mock.
실 weight 가용 환경에서는 각 클래스의 `from_pretrained(path, input_dim)` 로 교체.

---

## 사용

```python
from ml.features.store import build_features
from ml.models.m3_location import LightGBM9ClassCandidate

X = [build_features(amp_i, phase_i, fs=10.0) for ...]  # list[FeatureVector]
y = np.asarray([...])                                    # ∈ [0, 8]

model = LightGBM9ClassCandidate(n_estimators=100).fit(X, y)
pred = model.predict(X[0])
# pred.label ∈ [0, 8], pred.evidence["block_heatmap"]: (9,) sum=1.0
```

---

## 테스트

```bash
uv run pytest ml/models/m3_location/tests/ -q
```

각 후보별 4 invariant + save/load round-trip + Protocol 정합 검증.
경계 / 에러 케이스 (y 범위 / fit 미호출 predict / dim mismatch / pretrained file) 포함.

---

## 본 task 범위 외

- 실 학습 (Sprint 3 3-10)
- KPI 측정 / best 선정 (Sprint 3 3-10)
- MLflow run 등록 (3-10 학습 후)
- Registry manifest (3-12)
- L3 subblock (18 zone) — Adv-Loc backlog
