"""MLflow S3 artifact cleanup CLI — decisions/07 §5 (M7-E, 자물쇠 ③).

매주 일요일 03:00 KST cron 으로 실행. 50GB 임계 도달 시 oldest 30% archive.
idempotent + dry-run 기본.

Core 로직: ai/ml/registry/cleanup.py
설정: ai/ml/configs/mlflow_operations.yaml

Usage:
  python scripts/mlflow_cleanup.py --dry-run                 # default — 의도만 보고
  python scripts/mlflow_cleanup.py --execute                  # 실 archive 수행
  python scripts/mlflow_cleanup.py --config <path> --bucket <override>
"""
from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path
from typing import Iterable

import yaml

logger = logging.getLogger("mlflow_cleanup")
DEFAULT_CONFIG = Path("ai/ml/configs/mlflow_operations.yaml")


def _resolve_repo_root() -> Path:
    """worktree root 기준으로 ai/ml 패키지를 import 가능하게 sys.path 보정."""
    here = Path(__file__).resolve().parent  # scripts/
    repo = here.parent
    for candidate in (repo / "ai", repo):
        sp = str(candidate)
        if sp not in sys.path:
            sys.path.insert(0, sp)
    return repo


def _load_yaml(path: Path) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def _get_s3_client(region: str | None):
    """boto3 S3 client. .env 의 AWS_ACCESS_KEY / AWS_SECRET_KEY (프로젝트 규약)
    을 boto3 표준 이름으로 매핑."""
    import os

    import boto3  # lazy — boto3 in optional 'floorplan-worker' extra

    try:
        from dotenv import load_dotenv

        load_dotenv()
    except ImportError:
        pass

    aws_key = os.getenv("AWS_ACCESS_KEY_ID") or os.getenv("AWS_ACCESS_KEY")
    aws_secret = os.getenv("AWS_SECRET_ACCESS_KEY") or os.getenv("AWS_SECRET_KEY")

    return boto3.client(
        "s3",
        region_name=region or os.getenv("AWS_REGION"),
        aws_access_key_id=aws_key,
        aws_secret_access_key=aws_secret,
    )


def main(argv: Iterable[str] | None = None) -> int:
    _resolve_repo_root()
    from ml.registry.alerts import Alert, fan_out
    from ml.registry.cleanup import run_cleanup

    parser = argparse.ArgumentParser(
        description="MLflow S3 artifact cleanup cron (decisions/07 자물쇠 ③)"
    )
    parser.add_argument(
        "--config", default=str(DEFAULT_CONFIG), help="YAML config path"
    )
    grp = parser.add_mutually_exclusive_group()
    grp.add_argument(
        "--dry-run",
        action="store_true",
        default=True,
        help="(default) preview actions",
    )
    grp.add_argument(
        "--execute",
        action="store_true",
        help="actually copy/delete S3 objects",
    )
    parser.add_argument("--bucket", help="override bucket")
    parser.add_argument("--prefix", help="override prefix")
    parser.add_argument(
        "--threshold-gb", type=float, help="override threshold"
    )
    parser.add_argument(
        "--no-alert",
        action="store_true",
        help="suppress slack/email fan-out",
    )
    args = parser.parse_args(list(argv) if argv is not None else None)

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )

    cfg_path = Path(args.config)
    cfg_full = _load_yaml(cfg_path)
    cfg = cfg_full["s3"]

    bucket = args.bucket or cfg["bucket"]
    prefix = args.prefix or cfg["prefix"]
    threshold_gb = (
        args.threshold_gb
        if args.threshold_gb is not None
        else float(cfg["threshold_gb"])
    )
    archive_percent = float(cfg.get("archive_percent", 30))
    archive_policy = cfg.get("archive_policy", "glacier")
    archive_prefix = cfg.get("archive_prefix")
    archive_storage_class = cfg.get("archive_storage_class")
    region = cfg.get("region")

    client = _get_s3_client(region=region)
    execute = bool(args.execute)

    report = run_cleanup(
        client,
        bucket=bucket,
        prefix=prefix,
        threshold_gb=threshold_gb,
        archive_percent=archive_percent,
        archive_policy=archive_policy,
        archive_prefix=archive_prefix,
        archive_storage_class=archive_storage_class,
        execute=execute,
    )

    print(report.as_json())

    if not args.no_alert and report.threshold_breached:
        try:
            fan_out(
                [
                    Alert(
                        level="warning",
                        title=(
                            f"MLflow cleanup ran — "
                            f"{report.total_size_gb:.1f}GB >= {threshold_gb}GB"
                        ),
                        message=(
                            f"bucket={bucket} prefix={prefix} "
                            f"selected={report.selected_count} "
                            f"({report.selected_size_gb:.2f}GB) "
                            f"executed={execute}"
                        ),
                    )
                ]
            )
        except Exception as exc:  # noqa: BLE001
            logger.exception("alert fan-out failed: %s", exc)

    return 0


if __name__ == "__main__":
    sys.exit(main())
