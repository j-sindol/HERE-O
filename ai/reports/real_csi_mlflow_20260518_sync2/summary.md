# Real CSI MLflow Model Comparison

- Server MLflow tracking UI: `https://k14a206.p.ssafy.io/mlflow`
- MLflow experiment: `hereo-real-csi-baseline`
- Runs uploaded to server: 8

| task | model | server_run_id | balanced_accuracy | f1_macro |
|---|---|---|---:|---:|
| m1 | dummy_most_frequent | 6ab4177aa03b4db3bd7d147dd16eb56c | 0.5000 | 0.3666 |
| m1 | lightgbm_balanced | f0ce3d01154a4281850a578794ed292d | 0.6504 | 0.6516 |
| m1 | logreg_balanced | f989fa14e86b44f89e8c043c96b54d98 | 0.6722 | 0.6743 |
| m1 | rule_threshold | 95b99f135835439fb7ca275bdcf5e807 | 0.5022 | 0.4070 |
| m3 | dummy_most_frequent | 0d00c18fc9df4e7bbe7e00d60e193791 | 0.5000 | 0.3337 |
| m3 | lightgbm_balanced | d167d658ee6b4bd69a0b4bc13ea39021 | 0.7042 | 0.7009 |
| m3 | logreg_balanced | 9d66bf41af9645cbb6b8ac3252ea51f7 | 0.7026 | 0.6988 |
| m3 | rule_threshold | 62bdbaeeab57404482f3c4796ea78e86 | 0.5410 | 0.5086 |

M1 `false_vacant_rate` is the conservative safety metric: true occupied but predicted empty.
