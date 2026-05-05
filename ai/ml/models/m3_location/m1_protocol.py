"""M3 후보가 reuse 하는 통합 Protocol re-export.

자매 worktree epic3 의 m1_baseline.protocol 정의를 그대로 import 한다.
M3Candidate / M3Prediction 은 m1_baseline.protocol 에서 alias 로 노출된다.
별도 모듈로 두는 이유 — candidates/_helpers 등에서 깊은 상대 import 단순화.
"""

from __future__ import annotations

from ..m1_baseline.protocol import M1Candidate, M1Prediction, M3Candidate, M3Prediction

__all__ = ["M1Candidate", "M1Prediction", "M3Candidate", "M3Prediction"]
