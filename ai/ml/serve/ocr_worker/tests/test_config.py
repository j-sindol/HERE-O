"""WorkerConfig env 로딩 테스트 (5-12 / S14P31A206-445)."""
from __future__ import annotations

import pytest

from ml.serve.ocr_worker.config import (
    MongoSettings,
    load_config,
)


def _full_env() -> dict[str, str]:
    return {
        "WSS_HOST": "k14a206.p.ssafy.io",
        "WSS_PORT": "443",
        "WSS_PATH": "/rabbitmq-ws/",
        "WSS_USE_SSL": "true",
        "WSS_USER": "hereo",
        "WSS_PASSWORD": "hereo",
        "WSS_VHOST": "/",
        "AWS_S3_BUCKET": "test-bucket",
        "AWS_REGION": "ap-northeast-2",
        "AWS_ACCESS_KEY": "AKIA_TEST",
        "AWS_SECRET_KEY": "secret_test",
    }


@pytest.fixture
def env(monkeypatch: pytest.MonkeyPatch):
    """기본 env 로 monkeypatch + .env 자동 로드 차단."""
    # 모든 관련 키 reset
    for k in [
        "WSS_HOST", "WSS_PORT", "WSS_PATH", "WSS_USE_SSL", "WSS_USER",
        "WSS_PASSWORD", "WSS_VHOST",
        "STOMP_OCR_REQUEST_DESTINATION", "STOMP_OCR_RESULT_DESTINATION",
        "AWS_S3_BUCKET", "AWS_REGION", "AWS_ACCESS_KEY", "AWS_SECRET_KEY",
        "MONGO_HOST", "MONGO_PORT", "MONGO_USER", "MONGO_PASSWORD", "MONGO_DB",
        "OCR_WORKER_MAX_RETRIES", "OCR_WORKER_PREFETCH_COUNT",
        "OCR_WORKER_RECONNECT_DELAY_SEC",
    ]:
        monkeypatch.delenv(k, raising=False)
    for k, v in _full_env().items():
        monkeypatch.setenv(k, v)
    yield


def test_full_env_loads(env, tmp_path) -> None:
    cfg = load_config(env_path=tmp_path / "nonexistent.env")
    assert cfg.wss.host == "k14a206.p.ssafy.io"
    assert cfg.wss.port == 443
    assert cfg.wss.path == "/rabbitmq-ws/"
    assert cfg.wss.use_ssl is True
    assert cfg.wss.user == "hereo"
    assert cfg.wss.vhost == "/"
    assert cfg.wss.ocr_request_destination == "/queue/ocr.request"
    assert cfg.wss.ocr_result_destination == "/exchange/hereo.direct/ocr.result"
    assert cfg.s3.bucket == "test-bucket"
    assert cfg.s3.access_key == "AKIA_TEST"
    assert cfg.mongo is None  # 5-12 default — Mongo 미사용
    assert cfg.worker.max_retries == 3
    assert cfg.worker.reconnect_delay_sec == 3


def test_missing_required_raises(env, tmp_path, monkeypatch) -> None:
    monkeypatch.delenv("WSS_HOST")
    with pytest.raises(SystemExit, match="WSS_HOST"):
        load_config(env_path=tmp_path / "nonexistent.env")


def test_placeholder_treated_as_missing(env, tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("AWS_ACCESS_KEY", "<GitLab CI 복사>")
    cfg = load_config(env_path=tmp_path / "nonexistent.env")
    # placeholder 는 None 처리 (IAM Role fallback)
    assert cfg.s3.access_key is None


def test_invalid_int_raises(env, tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("WSS_PORT", "not_a_number")
    with pytest.raises(SystemExit, match="WSS_PORT"):
        load_config(env_path=tmp_path / "nonexistent.env")


def test_use_ssl_bool_parsing(env, tmp_path, monkeypatch) -> None:
    """WSS_USE_SSL 다양한 truthy 값 파싱."""
    for truthy in ("true", "TRUE", "1", "yes", "on"):
        monkeypatch.setenv("WSS_USE_SSL", truthy)
        cfg = load_config(env_path=tmp_path / "nonexistent.env")
        assert cfg.wss.use_ssl is True
    for falsy in ("false", "0", "no", "off"):
        monkeypatch.setenv("WSS_USE_SSL", falsy)
        cfg = load_config(env_path=tmp_path / "nonexistent.env")
        assert cfg.wss.use_ssl is False


def test_mongo_optional_when_host_missing(env, tmp_path) -> None:
    """5-12: MONGO_HOST 미설정 → cfg.mongo = None (Mongo 미사용)."""
    cfg = load_config(env_path=tmp_path / "nonexistent.env")
    assert cfg.mongo is None


def test_mongo_loaded_when_host_set(env, tmp_path, monkeypatch) -> None:
    """MONGO_HOST 설정 시 MongoSettings 로드 (5-10 backward 호환)."""
    monkeypatch.setenv("MONGO_HOST", "localhost")
    monkeypatch.setenv("MONGO_USER", "hereo")
    monkeypatch.setenv("MONGO_PASSWORD", "root1234")
    monkeypatch.setenv("MONGO_DB", "hereo")
    cfg = load_config(env_path=tmp_path / "nonexistent.env")
    assert cfg.mongo is not None
    assert cfg.mongo.host == "localhost"
    assert cfg.mongo.db == "hereo"


def test_mongo_uri_constructed() -> None:
    settings = MongoSettings(
        host="localhost",
        port=27017,
        user="hereo",
        password="pass!@",
        db="hereo",
        auth_source="admin",
        floorplan_collection="floor_plans",
    )
    assert (
        settings.uri
        == "mongodb://hereo:pass!@@localhost:27017/hereo?authSource=admin"
    )


def test_defaults_for_optional_keys(env, tmp_path) -> None:
    cfg = load_config(env_path=tmp_path / "nonexistent.env")
    assert cfg.wss.path == "/rabbitmq-ws/"
    assert cfg.wss.vhost == "/"
    assert cfg.wss.ocr_request_destination == "/queue/ocr.request"
    assert cfg.wss.ocr_result_destination == "/exchange/hereo.direct/ocr.result"
    assert cfg.worker.prefetch_count == 1
    assert cfg.worker.reconnect_delay_sec == 3


def test_reconnect_delay_env(env, tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("OCR_WORKER_RECONNECT_DELAY_SEC", "7")
    cfg = load_config(env_path=tmp_path / "nonexistent.env")
    assert cfg.worker.reconnect_delay_sec == 7
