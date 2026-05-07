"""Registry dry-run check — M1/M3 promotion 금지 정책 검증.

재할당 (2026-05-06) — `frames_all.jsonl` 라벨 의미 확인 전까지 M1/M3 Registry
promotion 금지. 본 모듈은 promote_to_active 호출 없이 다음을 점검한다:

  1. 격리 대상 모델 (m1_baseline / m3_location) manifest 파일 상태
  2. manifest 가 존재할 경우 active_version 이 None / history Production 0건
  3. 결과 JSON 리포트 stdout 출력 + 옵션 파일 저장

CLI (cwd = ai/):
    uv run python -m ml.registry.dry_run_check
    uv run python ml/registry/dry_run_check.py --manifest-dir <path> --output <report.json>

Exit codes:
    0 — 격리 정책 충족 (manifest 부재 또는 active_version=None / Production 0건)
    2 — 정책 위반 (M1 또는 M3 active_version 설정 또는 Production 존재)

정합 SoT:
    - docs/handoff/reassignment_2026-05-06.md
    - docs/handoff/ops.md
    - reports/ops/data_quarantine/manifest.json (Jira S14P31A206-493)

본 모듈은 promote / archive / Model Card 생성 어떤 함수도 호출하지 않는다.
검증은 read-only — Manifest.load(path) 만 사용.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable

from .manifest import Manifest

QUARANTINED_MODELS: tuple[str, ...] = ("m1_baseline", "m3_location")

DEFAULT_MANIFEST_DIR = Path("ai/ml/registry/manifests")


def _check_one_model(manifest_dir: Path, model_name: str) -> dict:
    """단일 모델 manifest 점검 — promote/archive 호출 X."""
    candidate = manifest_dir / f"{model_name}.manifest.json"
    if not candidate.exists():
        return {
            "model": model_name,
            "manifest_path": candidate.as_posix(),
            "manifest_exists": False,
            "active_version": None,
            "history_count": 0,
            "production_versions": [],
            "policy_status": "OK",
            "reason": "manifest 부재 — promote 0건 (격리 정책 충족)",
        }

    m = Manifest.load(candidate)
    production_versions = [h.version for h in m.history if h.status == "Production"]
    violation = m.active_version is not None or bool(production_versions)
    return {
        "model": model_name,
        "manifest_path": candidate.as_posix(),
        "manifest_exists": True,
        "active_version": m.active_version,
        "history_count": len(m.history),
        "production_versions": production_versions,
        "policy_status": "VIOLATION" if violation else "OK",
        "reason": (
            f"active_version={m.active_version!r} 또는 Production={production_versions} — "
            "격리 정책 위반"
            if violation
            else "active_version=None / Production 0건 — 격리 정책 충족"
        ),
    }


def run_check(
    manifest_dir: Path, models: Iterable[str] = QUARANTINED_MODELS
) -> dict:
    timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    results = [_check_one_model(manifest_dir, m) for m in models]
    overall = "PASS" if all(r["policy_status"] == "OK" for r in results) else "FAIL"
    return {
        "schema_version": "1.0",
        "tool": "ml.registry.dry_run_check",
        "generated_at": timestamp,
        "manifest_dir": Path(manifest_dir).as_posix(),
        "policy": (
            "M1/M3 promotion forbidden until label clarification + 1-5 MLflow ops"
        ),
        "policy_source": [
            "docs/handoff/reassignment_2026-05-06.md",
            "docs/handoff/ops.md",
            "reports/ops/data_quarantine/manifest.json",
        ],
        "models_checked": list(models),
        "results": results,
        "overall": overall,
    }


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(
        prog="ml.registry.dry_run_check",
        description=(
            "Registry promotion 금지 정책 dry-run 검증 — promote 호출 없음. "
            "M1/M3 격리 상태를 read-only 로 확인."
        ),
    )
    p.add_argument(
        "--manifest-dir",
        type=Path,
        default=DEFAULT_MANIFEST_DIR,
        help=f"Manifest 디렉토리 (default: {DEFAULT_MANIFEST_DIR})",
    )
    p.add_argument(
        "--output",
        type=Path,
        default=None,
        help="결과 JSON 저장 경로 (옵션 — stdout 출력은 항상 수행)",
    )
    p.add_argument(
        "--allow-violation",
        action="store_true",
        help="정책 위반 발견 시 exit 0 으로 강제 (default: exit 2). "
        "운영 게이트 우회 — 분석 / 진단 목적에만 사용",
    )

    args = p.parse_args(argv)

    report = run_check(args.manifest_dir)

    out = json.dumps(report, indent=2, ensure_ascii=False)
    sys.stdout.write(out + "\n")

    if args.output is not None:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(out + "\n", encoding="utf-8")

    if report["overall"] != "PASS":
        if args.allow_violation:
            sys.stderr.write(
                "[dry-run-check] WARN: 정책 위반 발견했지만 --allow-violation "
                "지정으로 exit 0 처리\n"
            )
            return 0
        sys.stderr.write(
            "[dry-run-check] FAIL: M1/M3 격리 정책 위반 — 자세한 사유는 stdout JSON 참조\n"
        )
        return 2
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
