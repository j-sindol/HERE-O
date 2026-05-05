"""cleanup.py — S3 archive cron core (decisions/07 §5, M7-E)."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from ml.registry.cleanup import (
    archive_object,
    list_objects,
    run_cleanup,
    select_oldest_by_percent,
    S3Object,
)


class _FakePaginator:
    def __init__(self, contents: list[dict]):
        self._contents = contents

    def paginate(self, Bucket: str, Prefix: str):  # noqa: N803 — boto3 sig
        # 한 페이지로 단순화
        yield {"Contents": self._contents}


class _FakeS3Client:
    """boto3 S3 client 의 최소 인터페이스 — list/copy/delete."""

    def __init__(self, contents: list[dict] | None = None):
        self._contents = contents or []
        self.copy_calls: list[dict] = []
        self.delete_calls: list[dict] = []

    def get_paginator(self, name: str) -> _FakePaginator:
        assert name == "list_objects_v2"
        return _FakePaginator(self._contents)

    def copy_object(self, **kwargs):
        self.copy_calls.append(kwargs)

    def delete_object(self, **kwargs):
        self.delete_calls.append(kwargs)


def _make_contents(sizes_and_days: list[tuple[int, int]]) -> list[dict]:
    """sizes_and_days: [(size_bytes, days_ago), ...] → S3 Contents 목록."""
    base = datetime(2026, 5, 4, tzinfo=timezone.utc)
    out = []
    for i, (sz, days_ago) in enumerate(sizes_and_days):
        out.append(
            {
                "Key": f"mlflow/artifacts/run-{i:03d}/model.pth",
                "Size": sz,
                "LastModified": base - timedelta(days=days_ago),
            }
        )
    return out


class TestSelectOldest:
    def test_empty_returns_empty(self):
        assert select_oldest_by_percent([], 30) == []

    def test_zero_percent_returns_empty(self):
        objs = [
            S3Object(key="a", size=100, last_modified="2026-01-01T00:00:00Z")
        ]
        assert select_oldest_by_percent(objs, 0) == []

    def test_oldest_first(self):
        objs = [
            S3Object("new", 100, "2026-05-01T00:00:00Z"),
            S3Object("old", 100, "2026-01-01T00:00:00Z"),
            S3Object("mid", 100, "2026-03-01T00:00:00Z"),
        ]
        # 30% target = 90 bytes → oldest 1 (100 bytes 누적)
        picked = select_oldest_by_percent(objs, 30)
        assert [o.key for o in picked] == ["old"]

    def test_30_percent_of_uniform_sizes(self):
        # 10 objects × 1GB each → 30% target = 3GB → 3 objects 선정
        objs = [
            S3Object(
                key=f"k{i:02d}",
                size=1024**3,  # 1 GB
                last_modified=f"2026-01-{i + 1:02d}T00:00:00Z",
            )
            for i in range(10)
        ]
        picked = select_oldest_by_percent(objs, 30)
        # 3GB 누적 후 stop — 3 objects
        assert len(picked) == 3
        assert picked[0].key == "k00"
        assert picked[2].key == "k02"


class TestRunCleanup:
    def test_below_threshold_noop(self):
        # 10 GB < 50 GB — noop
        contents = _make_contents([(1024**3, i) for i in range(10)])
        client = _FakeS3Client(contents)
        report = run_cleanup(
            client,
            bucket="b",
            prefix="p/",
            threshold_gb=50.0,
            archive_percent=30,
            archive_policy="glacier",
            archive_storage_class="GLACIER",
            execute=True,
        )
        assert report.threshold_breached is False
        assert report.selected_count == 0
        assert client.copy_calls == []
        assert client.delete_calls == []

    def test_above_threshold_dry_run(self):
        # 60 GB total → threshold breached, but execute=False
        contents = _make_contents([(1024**3, i) for i in range(60)])
        client = _FakeS3Client(contents)
        report = run_cleanup(
            client,
            bucket="b",
            prefix="p/",
            threshold_gb=50.0,
            archive_percent=30,
            archive_policy="glacier",
            archive_storage_class="GLACIER",
            execute=False,
        )
        assert report.threshold_breached is True
        # 30% of 60GB = 18GB → 18 objects (1GB each)
        assert report.selected_count == 18
        assert client.copy_calls == []  # dry-run
        # 보고된 actions 는 그대로 — 의도만 기록
        assert all(a["executed"] is False for a in report.actions)

    def test_above_threshold_execute_glacier(self):
        contents = _make_contents([(1024**3, i) for i in range(60)])
        client = _FakeS3Client(contents)
        report = run_cleanup(
            client,
            bucket="b",
            prefix="p/",
            threshold_gb=50.0,
            archive_percent=30,
            archive_policy="glacier",
            archive_storage_class="GLACIER",
            execute=True,
        )
        assert report.threshold_breached is True
        assert report.selected_count == 18
        assert len(client.copy_calls) == 18
        assert client.copy_calls[0]["StorageClass"] == "GLACIER"
        # glacier 정책은 같은 키로 copy → delete 없음
        assert client.delete_calls == []
        # oldest 부터 — 가장 큰 days_ago=59 가 선두
        assert client.copy_calls[0]["CopySource"]["Key"].endswith("run-059/model.pth")

    def test_above_threshold_execute_move_prefix(self):
        contents = _make_contents([(1024**3, i) for i in range(60)])
        client = _FakeS3Client(contents)
        report = run_cleanup(
            client,
            bucket="b",
            prefix="mlflow/artifacts/",
            threshold_gb=50.0,
            archive_percent=30,
            archive_policy="move_prefix",
            archive_prefix="mlflow/artifacts-archive/",
            execute=True,
        )
        assert report.threshold_breached is True
        assert len(client.copy_calls) == 18
        assert len(client.delete_calls) == 18
        for call in client.copy_calls:
            assert call["Key"].startswith("mlflow/artifacts-archive/")

    def test_execute_delete_policy(self):
        contents = _make_contents([(1024**3, i) for i in range(60)])
        client = _FakeS3Client(contents)
        run_cleanup(
            client,
            bucket="b",
            prefix="p/",
            threshold_gb=50.0,
            archive_percent=30,
            archive_policy="delete",
            execute=True,
        )
        assert len(client.delete_calls) == 18
        assert client.copy_calls == []

    def test_idempotent_second_run_after_cleanup(self):
        # 첫 실행 후 archive 된 객체를 list 에서 제거 → 두번째 실행 noop
        contents = _make_contents([(1024**3, i) for i in range(60)])
        client = _FakeS3Client(contents)

        report1 = run_cleanup(
            client,
            bucket="b",
            prefix="p/",
            threshold_gb=50.0,
            archive_percent=30,
            archive_policy="move_prefix",
            archive_prefix="archive/",
            execute=True,
        )
        assert report1.threshold_breached is True

        # archive 후 남은 것만으로 재구성 (42 GB)
        client._contents = _make_contents([(1024**3, i) for i in range(42)])
        report2 = run_cleanup(
            client,
            bucket="b",
            prefix="p/",
            threshold_gb=50.0,
            archive_percent=30,
            archive_policy="move_prefix",
            archive_prefix="archive/",
            execute=True,
        )
        assert report2.threshold_breached is False
        assert report2.selected_count == 0


class TestArchiveObject:
    def test_unknown_policy_raises(self):
        client = _FakeS3Client()
        obj = S3Object("k", 100, "2026-01-01T00:00:00Z")
        with pytest.raises(ValueError, match="unknown"):
            archive_object(
                client,
                "b",
                obj,
                policy="bogus",
                archive_prefix=None,
                storage_class=None,
                execute=True,
            )

    def test_move_prefix_requires_archive_prefix(self):
        client = _FakeS3Client()
        obj = S3Object("k", 100, "2026-01-01T00:00:00Z")
        with pytest.raises(ValueError, match="archive_prefix"):
            archive_object(
                client,
                "b",
                obj,
                policy="move_prefix",
                archive_prefix=None,
                storage_class=None,
                execute=True,
            )


def test_list_objects_handles_iso_string_last_modified():
    client = _FakeS3Client(
        [
            {
                "Key": "k1",
                "Size": 100,
                "LastModified": "2026-01-01T00:00:00Z",
            }
        ]
    )
    out = list_objects(client, "b", "p/")
    assert out[0].last_modified == "2026-01-01T00:00:00Z"
