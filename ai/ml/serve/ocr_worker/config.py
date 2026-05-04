"""OCR worker 환경변수 설정 로더 (5-10 / S14P31A206-440).

`.env` (gitignored) 또는 process env 에서 변수 로드. 누락 시 명확한 에러.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class RabbitMqSettings:
    host: str
    port: int
    user: str
    password: str
    vhost: str
    ocr_request_queue: str
    ocr_result_exchange: str
    ocr_result_routing_key: str


@dataclass(frozen=True)
class S3Settings:
    bucket: str
    region: str
    access_key: str | None  # None 이면 IAM Role 사용 (boto3 자동 감지)
    secret_key: str | None


@dataclass(frozen=True)
class MongoSettings:
    host: str
    port: int
    user: str
    password: str
    db: str
    auth_source: str
    floorplan_collection: str

    @property
    def uri(self) -> str:
        """pymongo connection URI."""
        return (
            f"mongodb://{self.user}:{self.password}@{self.host}:{self.port}"
            f"/{self.db}?authSource={self.auth_source}"
        )


@dataclass(frozen=True)
class WorkerSettings:
    max_retries: int
    prefetch_count: int
    s3_timeout_sec: int


@dataclass(frozen=True)
class WorkerConfig:
    rabbitmq: RabbitMqSettings
    s3: S3Settings
    mongo: MongoSettings
    worker: WorkerSettings


def _require(key: str, env: dict[str, str]) -> str:
    """필수 env 미설정 시 명확 에러."""
    v = env.get(key, "").strip()
    if not v or v.startswith("<"):  # placeholder ('<...>') 도 미설정으로 간주
        raise SystemExit(
            f"환경변수 '{key}' 미설정. ai/.env 를 작성하거나 process env 에 export 필요.\n"
            f"  cp ai/.env.example ai/.env  &&  편집"
        )
    return v


def _optional(key: str, env: dict[str, str], default: str = "") -> str:
    v = env.get(key, default).strip()
    if v.startswith("<"):
        return ""
    return v


def _int(key: str, env: dict[str, str], default: int) -> int:
    raw = env.get(key, str(default)).strip()
    try:
        return int(raw)
    except ValueError as exc:
        raise SystemExit(f"환경변수 '{key}' 정수 아님: {raw!r}") from exc


def load_config(env_path: Path | None = None) -> WorkerConfig:
    """`.env` (있으면) → process env 순으로 로드.

    Args:
        env_path: .env 경로 (기본: ai/.env)

    Returns:
        WorkerConfig 모든 필드 검증 완료
    """
    # .env 로드 (있을 때만)
    if env_path is None:
        env_path = Path(__file__).parents[3] / ".env"  # ai/.env
    if env_path.is_file():
        try:
            from dotenv import load_dotenv
        except ImportError:
            pass
        else:
            load_dotenv(env_path, override=False)

    env = dict(os.environ)

    return WorkerConfig(
        rabbitmq=RabbitMqSettings(
            host=_require("RABBITMQ_HOST", env),
            port=_int("RABBITMQ_PORT", env, 5672),
            user=_require("RABBITMQ_USER", env),
            password=_require("RABBITMQ_PASSWORD", env),
            vhost=_optional("RABBITMQ_VHOST", env, "/"),
            ocr_request_queue=_optional("RABBITMQ_OCR_REQUEST_QUEUE", env, "ocr.request"),
            ocr_result_exchange=_optional(
                "RABBITMQ_OCR_RESULT_EXCHANGE", env, "hereo.direct"
            ),
            ocr_result_routing_key=_optional(
                "RABBITMQ_OCR_RESULT_ROUTING_KEY", env, "ocr.result"
            ),
        ),
        s3=S3Settings(
            bucket=_require("AWS_S3_BUCKET", env),
            region=_require("AWS_REGION", env),
            access_key=_optional("AWS_ACCESS_KEY", env) or None,
            secret_key=_optional("AWS_SECRET_KEY", env) or None,
        ),
        mongo=MongoSettings(
            host=_require("MONGO_HOST", env),
            port=_int("MONGO_PORT", env, 27017),
            user=_require("MONGO_USER", env),
            password=_require("MONGO_PASSWORD", env),
            db=_require("MONGO_DB", env),
            auth_source=_optional("MONGO_AUTH_SOURCE", env, "admin"),
            floorplan_collection=_optional(
                "MONGO_FLOORPLAN_COLLECTION", env, "floor_plans"
            ),
        ),
        worker=WorkerSettings(
            max_retries=_int("OCR_WORKER_MAX_RETRIES", env, 3),
            prefetch_count=_int("OCR_WORKER_PREFETCH_COUNT", env, 1),
            s3_timeout_sec=_int("OCR_WORKER_S3_TIMEOUT_SEC", env, 30),
        ),
    )
