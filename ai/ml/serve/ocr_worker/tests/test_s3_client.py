"""S3Client wrapper 테스트 (5-10 / S14P31A206-440).

실 S3 호출 X — boto3 client 는 fake 로 monkeypatch.
"""
from __future__ import annotations

from pathlib import Path

import pytest

from ml.serve.ocr_worker.config import S3Settings
from ml.serve.ocr_worker.s3_client import S3Client, S3DownloadError


class FakeBoto3S3:
    """boto3.client('s3') 대체 — download_file 만 구현."""

    def __init__(self, *, fail: bool = False, write_size: int = 100) -> None:
        self.fail = fail
        self.write_size = write_size
        self.calls: list[dict] = []

    def download_file(self, *, Bucket: str, Key: str, Filename: str) -> None:
        self.calls.append({"Bucket": Bucket, "Key": Key, "Filename": Filename})
        if self.fail:
            raise RuntimeError("boto3 ClientError simulated")
        Path(Filename).write_bytes(b"X" * self.write_size)


@pytest.fixture
def settings() -> S3Settings:
    return S3Settings(
        bucket="test-bucket",
        region="ap-northeast-2",
        access_key="AKIA_TEST",
        secret_key="secret",
    )


def test_download_writes_file(settings, tmp_path: Path) -> None:
    fake = FakeBoto3S3(write_size=200)
    client = S3Client(settings, _client=fake)
    out = client.download("floor_plans/42/plan.png", tmp_path / "x.png")
    assert out.read_bytes() == b"X" * 200
    assert fake.calls[0]["Bucket"] == "test-bucket"
    assert fake.calls[0]["Key"] == "floor_plans/42/plan.png"


def test_download_creates_parent_dir(settings, tmp_path: Path) -> None:
    fake = FakeBoto3S3()
    client = S3Client(settings, _client=fake)
    deep = tmp_path / "a" / "b" / "c" / "img.png"
    client.download("k.png", deep)
    assert deep.is_file()


def test_download_failure_raises(settings, tmp_path: Path) -> None:
    fake = FakeBoto3S3(fail=True)
    client = S3Client(settings, _client=fake)
    with pytest.raises(S3DownloadError, match="S3 download fail"):
        client.download("k.png", tmp_path / "y.png")


def test_download_empty_file_raises(settings, tmp_path: Path) -> None:
    fake = FakeBoto3S3(write_size=0)
    client = S3Client(settings, _client=fake)
    with pytest.raises(S3DownloadError, match="empty file"):
        client.download("k.png", tmp_path / "z.png")


def test_download_temp_yields_then_cleans(settings) -> None:
    fake = FakeBoto3S3()
    client = S3Client(settings, _client=fake)
    captured_path = None
    with client.download_temp("floor_plans/42/plan.png") as p:
        captured_path = p
        assert p.is_file()
        assert p.suffix == ".png"
    assert captured_path is not None
    assert not captured_path.exists()  # tempdir 자동 정리


def test_download_temp_extension_from_key(settings) -> None:
    fake = FakeBoto3S3()
    client = S3Client(settings, _client=fake)
    with client.download_temp("a/b/c.JPG") as p:
        assert p.suffix == ".jpg"
