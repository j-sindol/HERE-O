"""Mock CSI 현실성 benchmark — 공개 CSI 데이터셋 vs Mock 비교 (Task 2-3.1).

설계 원칙:
  - raw 데이터는 git 추적 X (`ai/data/external/`은 .gitignore 등재)
  - 본 모듈은 loader + metric + viz만 commit
  - 결과 리포트는 `reports/realism/`에 생성 (gitignored)
  - REALISM_README.md (공개) — 데이터셋 출처·라이선스·다운로드 절차 + 결론 명시

본 모듈 자체는 학습/모델용 코드 X — DTO·파이프라인 회귀 테스트용 Mock의 사용 한계 검증 목적.
"""

from __future__ import annotations

from pathlib import Path

# 외부 데이터 루트 — gitignored (raw 미커밋)
EXTERNAL_DATA_ROOT = Path(__file__).resolve().parents[3] / "data" / "external"
REPORTS_ROOT = Path(__file__).resolve().parents[4] / "reports" / "realism"

__all__ = ["EXTERNAL_DATA_ROOT", "REPORTS_ROOT"]
