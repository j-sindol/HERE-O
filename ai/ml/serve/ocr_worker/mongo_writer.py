"""MongoDB INSERT wrapper (5-10 / S14P31A206-440).

⚠ DEPRECATED in 5-12 (S14P31A206-445):
    polygon JSON 을 RMQ 메시지에 직접 담기로 BE 와 합의
    (`producer.make_success_result(..., polygon_json=...)`).
    runner.py 는 본 모듈을 더 이상 import 하지 않음.
    파일 자체는 backward 호환 + 향후 BE polygon 저장 API 결정 시 재사용 가능성을 위해 유지.

(5-10 원본 docstring) polygon JSON 을 BE 정합 camelCase 키로 floor_plans collection 에 INSERT.
pymongo lazy import — 단위 테스트에서 monkeypatch 가능.

camelCase 정합 근거:
- BE FloorPlanMongoRepository 가 mongoObjectMapper (camelCase) 사용
- AI 가 snake_case 로 INSERT 하면 BE 가 read 시 None
"""
from __future__ import annotations

import logging
from typing import Any

from .config import MongoSettings

log = logging.getLogger(__name__)


def _make_pymongo_client(settings: MongoSettings):
    """pymongo lazy import + client 생성."""
    from pymongo import MongoClient

    return MongoClient(settings.uri, serverSelectionTimeoutMS=5000)


class MongoInsertError(Exception):
    """MongoDB INSERT 실패."""


def _to_camel(snake: str) -> str:
    """snake_case → camelCase. 단일 단어는 그대로."""
    parts = snake.split("_")
    if len(parts) == 1:
        return parts[0]
    return parts[0] + "".join(p.capitalize() for p in parts[1:])


def to_camel_keys(obj: Any) -> Any:
    """dict 의 모든 키를 재귀적으로 camelCase 변환. list 안의 dict 도 처리."""
    if isinstance(obj, dict):
        return {_to_camel(k): to_camel_keys(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [to_camel_keys(item) for item in obj]
    return obj


class MongoWriter:
    """floor_plans collection INSERT. _id (ObjectId) → str 회수."""

    def __init__(self, settings: MongoSettings, *, _client=None) -> None:
        self.settings = settings
        self._client = _client

    def _client_lazy(self):
        if self._client is None:
            self._client = _make_pymongo_client(self.settings)
        return self._client

    def insert_polygon(self, polygon_doc: dict[str, Any]) -> str:
        """polygon JSON INSERT → mongo_doc_id (str(_id)) 반환.

        Args:
            polygon_doc: snake_case 또는 camelCase dict. 자동 camelCase 변환.

        Returns:
            str(ObjectId) — BE OcrResultMessage.mongo_doc_id 로 회신
        """
        doc = to_camel_keys(polygon_doc)
        try:
            client = self._client_lazy()
            db = client[self.settings.db]
            coll = db[self.settings.floorplan_collection]
            result = coll.insert_one(doc)
        except Exception as exc:  # noqa: BLE001 — pymongo Errors 다양
            raise MongoInsertError(
                f"MongoDB insert fail: db={self.settings.db!r} "
                f"collection={self.settings.floorplan_collection!r} "
                f"cause={type(exc).__name__}: {exc}"
            ) from exc
        if result.inserted_id is None:
            raise MongoInsertError("MongoDB insert returned no _id")
        mongo_doc_id = str(result.inserted_id)
        log.info(
            "mongo insert ok: db=%s collection=%s doc_id=%s",
            self.settings.db,
            self.settings.floorplan_collection,
            mongo_doc_id,
        )
        return mongo_doc_id

    def close(self) -> None:
        if self._client is not None:
            try:
                self._client.close()
            except Exception:  # noqa: BLE001
                pass
            self._client = None
