# HERE:O AI ML 모듈

CSI 기반 재실·호흡·위치 추정 + 도면 OCR·Layout 추천 모델·학습·서빙 코드.

## 디렉토리

| 경로 | 역할 |
|---|---|
| `configs/` | 모델·학습 하이퍼파라미터 yaml 설정 |
| `datasets/` | 입출력 DTO, Mock 생성기, fixture, 라벨 CLI |
| `features/` | CSI 전처리, feature 추출, feature store entry |
| `models/` | M1·M2·M3·M4·M6 모델 구현체 (Protocol 통일) |
| `train/` | 학습 스크립트 (MLflow 연동) |
| `tune/` | Optuna 기반 하이퍼파라미터 튜닝 |
| `serve/` | Cold/Warm phase switcher, Polygon 변환 등 서빙 로직 |
| `registry/` | Model Card, manifest, load 인터페이스 |
| `tools/` | 유틸 (MATLAB 검증, 데이터 다운로드 등) |

## 의존성

`ai/pyproject.toml` 참조. `uv sync`로 설치.
