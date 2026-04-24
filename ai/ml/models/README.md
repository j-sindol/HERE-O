# models

모델 구현체 (Protocol 인터페이스 통일: fit/predict/save/load).

| 모듈 | 역할 | 담당 Task |
|---|---|---|
| `m1_baseline/` | 재실 분류 (RG/IF/OCSVM/LGBM) | 3-5 |
| `m2_breathing/` | 호흡 감지 (FFT룰/LSTM/TCN) | 3-7 |
| `m3_location/` | 위치 추정 (LGBM/kNN) | 3-9 |
| `m4_floorplan/` | 도면 OCR (PaddleOCR/EasyOCR/OpenCV) | 5-1 |
| `m6_layout/` | Layout Recommender (룰 기반) | 5-5 |
