"""M3 readiness scaffold — mock fixture 기반 loader / smoke pipeline 진입점.

handoff: docs/handoff/epic3_train_m3.md.

본 서브패키지 산출물 (mock fixture) 은 localization 성능 근거 X — pipeline
정합성 / split no-leak / metric 함수 동작 검증에만 사용한다. 실 학습 /
KPI claim / Best 선정 / shared MLflow run / Registry write 모두 금지.
"""

from .fixture import MockSample, make_mock_fixture
from .loader import load_mock_segments

__all__ = ["MockSample", "make_mock_fixture", "load_mock_segments"]
