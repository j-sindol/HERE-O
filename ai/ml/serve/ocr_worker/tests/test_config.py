"""WorkerConfig env 로딩 테스트 (5-10 / S14P31A206-440)."""
from __future__ import annotations

import pytest

from ml.serve.ocr_worker.config import (
    MongoSettings,
    load_config,
)


def _full_env() -> dict[str, str]:
    return {
        "RABBITMQ_HOST": "localhost",
        "RABBITMQ_PORT": "5672",
        "RABBITMQ_USER": "hereo",
        "RABBITMQ_PASSWORD": "hereo",
        "RABBITMQ_VHOST": "/",
        "AWS_S3_BUCKET": "test-bucket",
        "AWS_REGION": "ap-northeast-2",
        "AWS_ACCESS_KEY": "AKIA_TEST",
        "AWS_SECRET_KEY": "secret_test",
        "MONGO_HOST": "localhost",
        "MONGO_PORT": "27017",
        "MONGO_USER": "hereo",
        "MONGO_PASSWORD": "hereo",
        "MONGO_DB": "hereo",
    }


@pytest.fixture
def env(monkeypatch: pytest.MonkeyPatch):
    """기본 env 로 monkeypatch + .env 자동 로드 차단."""
    for k in list(_full_env()):
        monkeypatch.delenv(k, raising=False)
    for k, v in _full_env().items():
        monkeypatch.setenv(k, v)
    yield


def test_full_env_loads(env, tmp_path) -> None:
    cfg = load_config(env_path=tmp_path / "nonexistent.env")
    assert cfg.rabbitmq.host == "localhost"
    assert cfg.rabbitmq.port == 5672
    assert cfg.rabbitmq.ocr_request_queue == "ocr.request"
    assert cfg.rabbitmq.ocr_result_exchange == "hereo.direct"
    assert cfg.s3.bucket == "test-bucket"
    assert cfg.s3.access_key == "AKIA_TEST"
    assert cfg.mongo.db == "hereo"
    assert cfg.mongo.auth_source == "admin"
    assert cfg.worker.max_retries == 3


def test_missing_required_raises(env, tmp_path, monkeypatch) -> None:
    monkeypatch.delenv("RABBITMQ_HOST")
    with pytest.raises(SystemExit, match="RABBITMQ_HOST"):
        load_config(env_path=tmp_path / "nonexistent.env")


def test_placeholder_treated_as_missing(env, tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("AWS_ACCESS_KEY", "<GitLab CI 복사>")
    cfg = load_config(env_path=tmp_path / "nonexistent.env")
    # placeholder 는 None 처리 (IAM Role fallback)
    assert cfg.s3.access_key is None


def test_invalid_int_raises(env, tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("RABBITMQ_PORT", "not_a_number")
    with pytest.raises(SystemExit, match="RABBITMQ_PORT"):
        load_config(env_path=tmp_path / "nonexistent.env")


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
    assert cfg.rabbitmq.ocr_request_queue == "ocr.request"
    assert cfg.rabbitmq.ocr_result_exchange == "hereo.direct"
    assert cfg.rabbitmq.ocr_result_routing_key == "ocr.result"
    assert cfg.mongo.floorplan_collection == "floor_plans"
    assert cfg.worker.prefetch_count == 1
