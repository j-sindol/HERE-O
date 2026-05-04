"""S3 MLflow artifact cleanup core.

decisions/07 §5 (M7-E, 자물쇠 ③):
50GB 임계 도달 시 oldest 30% 를 Glacier 이동 또는 archive prefix 이동 또는 삭제.
idempotent — 매 실행 자체 size 측정 후 임계 미달 시 noop.

CLI wrapper: scripts/mlflow_cleanup.py.
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from datetime import datetime
from typing import Any


@dataclass
class S3Object:
    key: str
    size: int  # bytes
    last_modified: str  # ISO-8601


@dataclass
class CleanupReport:
    bucket: str
    prefix: str
    threshold_gb: float
    total_size_gb: float
    object_count: int
    archive_percent: float
    archive_policy: str
    archive_prefix: str | None
    archive_storage_class: str | None
    selected_count: int = 0
    selected_size_gb: float = 0.0
    executed: bool = False
    threshold_breached: bool = False
    actions: list[dict[str, Any]] = field(default_factory=list)

    def as_json(self) -> str:
        return json.dumps(asdict(self), indent=2, ensure_ascii=False)


def list_objects(client, bucket: str, prefix: str) -> list[S3Object]:
    paginator = client.get_paginator("list_objects_v2")
    out: list[S3Object] = []
    for page in paginator.paginate(Bucket=bucket, Prefix=prefix):
        for obj in page.get("Contents", []) or []:
            lm = obj["LastModified"]
            lm_str = lm.isoformat() if isinstance(lm, datetime) else str(lm)
            out.append(
                S3Object(
                    key=obj["Key"],
                    size=int(obj["Size"]),
                    last_modified=lm_str,
                )
            )
    return out


def select_oldest_by_percent(
    objects: list[S3Object], percent: float
) -> list[S3Object]:
    """oldest 부터 누적 size 가 전체의 percent% 이상이 될 때까지 선정."""
    if not objects or percent <= 0:
        return []
    total = sum(o.size for o in objects)
    target = total * (percent / 100.0)
    sorted_objs = sorted(objects, key=lambda o: o.last_modified)
    picked: list[S3Object] = []
    cum = 0
    for o in sorted_objs:
        if cum >= target:
            break
        picked.append(o)
        cum += o.size
    return picked


def archive_object(
    client,
    bucket: str,
    obj: S3Object,
    *,
    policy: str,
    archive_prefix: str | None,
    storage_class: str | None,
    execute: bool,
) -> dict[str, Any]:
    """policy 별 archive 동작. execute=False 시 의도만 기록."""
    action: dict[str, Any] = {
        "key": obj.key,
        "size": obj.size,
        "policy": policy,
        "executed": execute,
    }

    if policy == "glacier":
        action["target_storage_class"] = storage_class or "GLACIER"
        if execute:
            client.copy_object(
                Bucket=bucket,
                CopySource={"Bucket": bucket, "Key": obj.key},
                Key=obj.key,
                StorageClass=action["target_storage_class"],
                MetadataDirective="COPY",
            )
    elif policy == "move_prefix":
        if not archive_prefix:
            raise ValueError("archive_prefix required for policy=move_prefix")
        target_key = archive_prefix.rstrip("/") + "/" + obj.key
        action["target_key"] = target_key
        if execute:
            client.copy_object(
                Bucket=bucket,
                CopySource={"Bucket": bucket, "Key": obj.key},
                Key=target_key,
            )
            client.delete_object(Bucket=bucket, Key=obj.key)
    elif policy == "delete":
        if execute:
            client.delete_object(Bucket=bucket, Key=obj.key)
    else:
        raise ValueError(f"unknown archive_policy: {policy}")

    return action


def run_cleanup(
    client,
    *,
    bucket: str,
    prefix: str,
    threshold_gb: float,
    archive_percent: float,
    archive_policy: str,
    archive_prefix: str | None = None,
    archive_storage_class: str | None = None,
    execute: bool = False,
) -> CleanupReport:
    """idempotent S3 cleanup.

    1. bucket/prefix 전체 size 측정
    2. threshold 미달 → noop, threshold_breached=False
    3. threshold 초과 → oldest cumulative percent% 선정 → policy 별 archive
    """
    objects = list_objects(client, bucket, prefix)
    total_bytes = sum(o.size for o in objects)
    total_gb = total_bytes / (1024**3)

    report = CleanupReport(
        bucket=bucket,
        prefix=prefix,
        threshold_gb=threshold_gb,
        total_size_gb=total_gb,
        object_count=len(objects),
        archive_percent=archive_percent,
        archive_policy=archive_policy,
        archive_prefix=archive_prefix,
        archive_storage_class=archive_storage_class,
        executed=execute,
    )

    if total_gb < threshold_gb:
        return report

    report.threshold_breached = True
    selected = select_oldest_by_percent(objects, archive_percent)
    report.selected_count = len(selected)
    report.selected_size_gb = sum(o.size for o in selected) / (1024**3)

    for obj in selected:
        action = archive_object(
            client,
            bucket,
            obj,
            policy=archive_policy,
            archive_prefix=archive_prefix,
            storage_class=archive_storage_class,
            execute=execute,
        )
        report.actions.append(action)

    return report
