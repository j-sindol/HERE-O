# Real CSI MLflow Model Comparison

- MLflow tracking URI: `file:///C:/tmp/S14P31A206_ai_pipeline/ai/reports/real_csi_mlflow_20260518/mlruns`
- MLflow experiment: `hereo-real-csi-baseline`
- Runs: 8

| task | model | balanced_accuracy | f1_macro | false_vacant_rate | false_occupied_rate |
|---|---:|---:|---:|---:|---:|
| m1 | dummy_most_frequent | 0.5000 | 0.2487 | 1.0000 | 0.0000 |
| m1 | rule_threshold | 0.5091 | 0.3881 | 0.8100 | 0.1717 |
| m1 | logreg_balanced | 0.7364 | 0.7077 | 0.3150 | 0.2121 |
| m1 | lightgbm_balanced | 0.8773 | 0.8423 | 0.2050 | 0.0404 |
| m3 | dummy_most_frequent | 0.5000 | 0.3311 |  |  |
| m3 | rule_threshold | 0.4723 | 0.4320 |  |  |
| m3 | logreg_balanced | 0.6933 | 0.6869 |  |  |
| m3 | lightgbm_balanced | 0.7791 | 0.7745 |  |  |

M1 `false_vacant_rate` is the conservative safety metric: true occupied but predicted empty.
