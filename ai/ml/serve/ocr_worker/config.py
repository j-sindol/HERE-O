"""OCR worker 환경변수 설정 로더 (5-10 / 5-12, S14P31A206-440 / S14P31A206-445).

`.env` (gitignored) 또는 process env 에서 변수 로드. 누락 시 명확한 에러.

5-12 변경: RabbitMqSettings → WssSettings (BE Nginx Web-STOMP 정합).
- 외부 노출: wss://k14a206.p.ssafy.io/rabbitmq-ws/ → rabbitmq:15674
- pika (AMQP 5672 직접) 제거, stomp.py 도입
- nginx.conf line 85: GPU outbound 80/443 제한 → AMQP 직접 X

5-12 변경: MongoSettings 미사용 (polygon JSON 을 RMQ 메시지에 직접 담음).
호환성을 위해 MongoSettings dataclass 자체는 유지 (구버전 코드/테스트 backward 호환).
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class WssSettings:
    """STOMP over WebSocket Secure (BE Nginx 경유)."""

    host: str           # k14a206.p.ssafy.io
    port: int           # 443 (HTTPS/WSS)
    path: str           # /rabbitmq-ws/ (nginx upstream forward)
    use_ssl: bool       # True (WSS = WebSocket over TLS)
    user: str           # STOMP CONNECT login
    password: str       # STOMP CONNECT passcode
    vhost: str          # RabbitMQ vhost (CONNECT host header)
    ocr_request_destination: str   # /queue/ocr.request
    ocr_result_destination: str    # /exchange/hereo.direct/ocr.result


@dataclass(frozen=True)
class S3Settings:
    bucket: str
    region: str
    access_key: str | None  # None 이면 IAM Role 사용 (boto3 자동 감지)
    secret_key: str | None


@dataclass(frozen=True)
class MongoSettings:
    """5-10 호환 유지용 (5-12 부터 unused).

    향후 BE polygon 저장 API (HTTPS POST) 결정 시 다른 모듈로 대체 검토.
    """

    host: str
    port: int
    user: str
    password: str
    db: str
    auth_source: str
    floorplan_collection: str

    @property
    def uri(self) -> str:
        """pymongo connection URI (deprecated, 5-12 미사용)."""
        return (
            f"mongodb://{self.user}:{self.password}@{self.host}:{self.port}"
            f"/{self.db}?authSource={self.auth_source}"
        )


@dataclass(frozen=True)
class WorkerSettings:
    max_retries: int
    prefetch_count: int
    s3_timeout_sec: int
    reconnect_delay_sec: int


@dataclass(frozen=True)
class WorkerConfig:
    wss: WssSettings
    s3: S3Settings
    mongo: MongoSettings | None  # 5-12 부터 None 가능 (Mongo 미사용)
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


def _bool(key: str, env: dict[str, str], default: bool) -> bool:
    raw = env.get(key, "").strip().lower()
    if not raw:
        return default
    return raw in ("1", "true", "yes", "on")


def _load_mongo_optional(env: dict[str, str]) -> MongoSettings | None:
    """MONGO_HOST 미설정 시 None 반환 (5-12: optional)."""
    if not env.get("MONGO_HOST", "").strip():
        return None
    return MongoSettings(
        host=_require("MONGO_HOST", env),
        port=_int("MONGO_PORT", env, 27017),
        user=_require("MONGO_USER", env),
        password=_require("MONGO_PASSWORD", env),
        db=_require("MONGO_DB", env),
        auth_source=_optional("MONGO_AUTH_SOURCE", env, "admin"),
        floorplan_collection=_optional(
            "MONGO_FLOORPLAN_COLLECTION", env, "floor_plans"
        ),
    )


def load_config(env_path: Path | None = None) -> WorkerConfig:
    """`.env` (있으면) → process env 순으로 로드.

    Args:
        env_path: .env 경로 (기본: ai/.env)

    Returns:
        WorkerConfig — wss/s3 필수, mongo 는 optional (5-12)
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
        wss=WssSettings(
            host=_require("WSS_HOST", env),
            port=_int("WSS_PORT", env, 443),
            path=_optional("WSS_PATH", env, "/rabbitmq-ws/"),
            use_ssl=_bool("WSS_USE_SSL", env, default=True),
            user=_require("WSS_USER", env),
            password=_require("WSS_PASSWORD", env),
            vhost=_optional("WSS_VHOST", env, "/"),
            ocr_request_destination=_optional(
                "STOMP_OCR_REQUEST_DESTINATION", env, "/queue/ocr.request"
            ),
            ocr_result_destination=_optional(
                "STOMP_OCR_RESULT_DESTINATION",
                env,
                "/exchange/hereo.direct/ocr.result",
            ),
        ),
        s3=S3Settings(
            bucket=_require("AWS_S3_BUCKET", env),
            region=_require("AWS_REGION", env),
            access_key=_optional("AWS_ACCESS_KEY", env) or None,
            secret_key=_optional("AWS_SECRET_KEY", env) or None,
        ),
        mongo=_load_mongo_optional(env),
        worker=WorkerSettings(
            max_retries=_int("OCR_WORKER_MAX_RETRIES", env, 3),
            prefetch_count=_int("OCR_WORKER_PREFETCH_COUNT", env, 1),
            s3_timeout_sec=_int("OCR_WORKER_S3_TIMEOUT_SEC", env, 30),
            reconnect_delay_sec=_int("OCR_WORKER_RECONNECT_DELAY_SEC", env, 3),
        ),
    )
