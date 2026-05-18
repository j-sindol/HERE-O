# Real CSI MLflow Model Comparison

- Server MLflow tracking UI: `https://k14a206.p.ssafy.io/mlflow`
- MLflow experiment: `hereo-real-csi-baseline`
- Runs uploaded to server: 8

| task | model | server_run_id | balanced_accuracy | f1_macro |
|---|---|---|---:|---:|
| m1 | dummy_most_frequent | 5810229dc8a343da9e6075497a5c8b88 | 0.5000 | 0.2487 |
| m1 | lightgbm_balanced | c633ae0d9d7845f5916fa2fd449f3d63 | 0.8773 | 0.8423 |
| m1 | logreg_balanced | 95269c5adfd7410fbe6356847cae78d6 | 0.7364 | 0.7077 |
| m1 | rule_threshold | ac7078bb46234704b6e935589fc8e2a2 | 0.5091 | 0.3881 |
| m3 | dummy_most_frequent | 99a1e144404d40489f28b56533970ee3 | 0.5000 | 0.3311 |
| m3 | lightgbm_balanced | f8c1d9ba86204f1abd808f4753257a18 | 0.7791 | 0.7745 |
| m3 | logreg_balanced | 08f0735b8f794dabaf91f03e68174e5f | 0.6933 | 0.6869 |
| m3 | rule_threshold | cb42ba91b537467c90546044f3037fd1 | 0.4723 | 0.4320 |

M1 `false_vacant_rate` is the conservative safety metric: true occupied but predicted empty.
