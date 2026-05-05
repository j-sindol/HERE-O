"""Model Registry Active 변경 자동 archive + Model Card 갱신.

decisions/07 §8 (M7-H):
- 새 버전 promote 시 이전 Active 자동 Archived
- 회귀 (성능 ↓) 검출 시 promote 거부 (RegressionDetected)
- Model Card 자동 갱신 ({model_name}.modelcard.md)
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

from .manifest import Manifest, VersionEntry, utc_now


class RegressionDetected(Exception):
    """새 버전이 baseline 대비 회귀 — promote 거부."""


@dataclass
class PromotionResult:
    model_name: str
    new_active: str
    archived: str | None
    comparison: dict[str, dict[str, float | None]]


# 메트릭별 방향 — True = 클수록 좋음 (default)
_LARGER_IS_BETTER: dict[str, bool] = {
    "f1": True,
    "recall": True,
    "precision": True,
    "accuracy": True,
    "auc": True,
    "block_top1": True,
    "block_top2": True,
    "iou": True,
    "mae": False,
    "mse": False,
    "rmse": False,
    "loss": False,
}


def _is_regression(metric: str, old: float, new: float) -> bool:
    larger_better = _LARGER_IS_BETTER.get(metric, True)
    return new < old if larger_better else new > old


def _compare(
    old: dict[str, float], new: dict[str, float]
) -> dict[str, dict[str, float | None]]:
    out: dict[str, dict[str, float | None]] = {}
    for k in sorted(set(old) | set(new)):
        o = old.get(k)
        n = new.get(k)
        delta = (n - o) if (o is not None and n is not None) else None
        out[k] = {"old": o, "new": n, "delta": delta}
    return out


def detect_regression(
    old_metrics: dict[str, float],
    new_metrics: dict[str, float],
    metrics_to_check: Iterable[str] | None = None,
) -> list[str]:
    """회귀가 발생한 metric 키 리스트 반환."""
    if metrics_to_check is not None:
        keys = [k for k in metrics_to_check if k in old_metrics and k in new_metrics]
    else:
        keys = sorted(set(old_metrics) & set(new_metrics))
    return [k for k in keys if _is_regression(k, old_metrics[k], new_metrics[k])]


def promote_to_active(
    manifest: Manifest,
    new_version: str,
    new_metrics: dict[str, float],
    *,
    run_id: str | None = None,
    note: str | None = None,
    enforce_regression_check: bool = True,
    metrics_to_check: Iterable[str] | None = None,
) -> PromotionResult:
    """new_version 을 Production 으로 promote.

    이전 active → Archived 자동 이동. enforce_regression_check 시 회귀 detect 되면 거부.
    """
    prev_active = manifest.active_version
    prev_entry = manifest.get(prev_active)
    old_metrics = prev_entry.metrics if prev_entry else {}

    if enforce_regression_check and old_metrics and prev_active != new_version:
        regressed = detect_regression(old_metrics, new_metrics, metrics_to_check)
        if regressed:
            raise RegressionDetected(
                f"{manifest.model_name} {new_version} regressed on {regressed} "
                f"(old={ {k: old_metrics[k] for k in regressed} }, "
                f"new={ {k: new_metrics[k] for k in regressed} })"
            )

    now = utc_now()
    if prev_entry is not None and prev_entry.version != new_version:
        prev_entry.status = "Archived"
        prev_entry.archived_at = now

    existing = manifest.get(new_version)
    if existing is None:
        manifest.history.append(
            VersionEntry(
                version=new_version,
                status="Production",
                promoted_at=now,
                metrics=dict(new_metrics),
                run_id=run_id,
                note=note,
            )
        )
    else:
        existing.status = "Production"
        existing.promoted_at = now
        existing.metrics = dict(new_metrics)
        existing.archived_at = None
        if run_id is not None:
            existing.run_id = run_id
        if note is not None:
            existing.note = note

    manifest.active_version = new_version

    return PromotionResult(
        model_name=manifest.model_name,
        new_active=new_version,
        archived=prev_active if (prev_active and prev_active != new_version) else None,
        comparison=_compare(old_metrics, new_metrics),
    )


def render_model_card(
    manifest: Manifest, latest: PromotionResult | None = None
) -> str:
    lines = [
        f"# Model Card — {manifest.model_name}",
        "",
        f"- **Active version**: `{manifest.active_version or 'N/A'}`",
        f"- **Last updated**: {utc_now()}",
        "",
        "## Active metrics",
        "",
    ]
    active = manifest.get(manifest.active_version)
    if active:
        for k in sorted(active.metrics):
            lines.append(f"- `{k}`: {active.metrics[k]}")
        if active.run_id:
            lines.append(f"- run_id: `{active.run_id}`")
        if active.note:
            lines.append(f"- note: {active.note}")
    else:
        lines.append("- (none)")
    lines.append("")

    if latest is not None and latest.archived:
        lines += [
            f"## Last promotion ({latest.archived} → {latest.new_active})",
            "",
            "| metric | old | new | delta |",
            "|---|---|---|---|",
        ]
        for k, v in latest.comparison.items():
            lines.append(
                f"| `{k}` | {v['old']} | {v['new']} | {v['delta']} |"
            )
        lines.append("")

    lines += [
        "## History",
        "",
        "| version | status | promoted_at | archived_at | metrics |",
        "|---|---|---|---|---|",
    ]
    for h in manifest.history:
        m_str = ", ".join(f"{k}={v}" for k, v in sorted(h.metrics.items()))
        lines.append(
            f"| `{h.version}` | {h.status} | {h.promoted_at} "
            f"| {h.archived_at or ''} | {m_str} |"
        )
    return "\n".join(lines) + "\n"


def write_model_card(
    manifest: Manifest,
    target_dir: Path,
    latest: PromotionResult | None = None,
) -> Path:
    target_dir.mkdir(parents=True, exist_ok=True)
    card_path = target_dir / f"{manifest.model_name}.modelcard.md"
    card_path.write_text(
        render_model_card(manifest, latest=latest), encoding="utf-8"
    )
    return card_path
