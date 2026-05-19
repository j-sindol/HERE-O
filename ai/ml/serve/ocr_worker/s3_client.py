"""S3 GET wrapper (5-10 / S14P31A206-440).

도면 PNG/JPG 를 S3 에서 임시 디렉토리로 다운로드.
boto3 lazy import — 단위 테스트에서 monkeypatch 가능.
"""
from __future__ import annotations

import logging
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Iterator

from .config import S3Settings

log = logging.getLogger(__name__)


def _make_boto3_client(settings: S3Settings):
    """boto3 lazy import + S3 client 생성.

    access_key/secret_key 가 설정되어 있으면 명시 사용, 없으면 IAM Role
    자동 감지 (ECS Task Role / EC2 Instance Profile).
    """
    import boto3

    kwargs = {"region_name": settings.region}
    if settings.access_key and settings.secret_key:
        kwargs["aws_access_key_id"] = settings.access_key
        kwargs["aws_secret_access_key"] = settings.secret_key
    return boto3.client("s3", **kwargs)


class S3DownloadError(Exception):
    """S3 GET 실패 — 5-10 worker 가 catch 후 OcrResultMessage(FAILED) publish."""


class S3UploadError(Exception):
    """S3 PUT 실패."""


class S3Client:
    """S3 GetObject wrapper. boto3 client 캐시."""

    def __init__(self, settings: S3Settings, *, _client=None) -> None:
        self.settings = settings
        self._client = _client  # 테스트용 주입 — 미주입 시 lazy 생성

    def _client_lazy(self):
        if self._client is None:
            self._client = _make_boto3_client(self.settings)
        return self._client

    def download(self, s3_key: str, local_path: Path) -> Path:
        """S3 object → local file. 디렉토리 미존재 시 생성."""
        local_path = Path(local_path)
        local_path.parent.mkdir(parents=True, exist_ok=True)
        try:
            self._client_lazy().download_file(
                Bucket=self.settings.bucket,
                Key=s3_key,
                Filename=str(local_path),
            )
        except Exception as exc:  # noqa: BLE001 — boto3 ClientError 다양
            raise S3DownloadError(
                f"S3 download fail: bucket={self.settings.bucket!r} key={s3_key!r} "
                f"local={local_path} cause={type(exc).__name__}: {exc}"
            ) from exc
        if not local_path.is_file() or local_path.stat().st_size == 0:
            raise S3DownloadError(
                f"S3 download empty file: bucket={self.settings.bucket!r} key={s3_key!r}"
            )
        log.info(
            "s3 download ok: bucket=%s key=%s size=%d",
            self.settings.bucket,
            s3_key,
            local_path.stat().st_size,
        )
        return local_path

    @contextmanager
    def download_temp(self, s3_key: str) -> Iterator[Path]:
        """tempdir 안에 다운로드 후 yield. context exit 시 자동 정리."""
        with TemporaryDirectory(prefix="ocr_worker_") as tmpdir:
            ext = s3_key.rsplit(".", 1)[-1].lower() if "." in s3_key else "bin"
            local = Path(tmpdir) / f"floorplan.{ext}"
            yield self.download(s3_key, local)

    def upload_file(self, local_path: Path, s3_key: str, *, content_type: str | None = None) -> str:
        local_path = Path(local_path)
        extra_args = {"ContentType": content_type} if content_type else None
        try:
            self._client_lazy().upload_file(
                Filename=str(local_path),
                Bucket=self.settings.bucket,
                Key=s3_key,
                ExtraArgs=extra_args or {},
            )
        except Exception as exc:  # noqa: BLE001
            raise S3UploadError(
                f"S3 upload fail: bucket={self.settings.bucket!r} key={s3_key!r} "
                f"local={local_path} cause={type(exc).__name__}: {exc}"
            ) from exc
        log.info("s3 upload ok: bucket=%s key=%s size=%d", self.settings.bucket, s3_key, local_path.stat().st_size)
        return s3_key
