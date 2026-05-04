"""MongoWriter 테스트 (5-10 / S14P31A206-440).

camelCase 변환 + INSERT 호출 검증. 실 mongo 연결 X (fake client 주입).
"""
from __future__ import annotations

import pytest

from ml.serve.ocr_worker.config import MongoSettings
from ml.serve.ocr_worker.mongo_writer import (
    MongoInsertError,
    MongoWriter,
    _to_camel,
    to_camel_keys,
)


# ---------- pure functions ----------


@pytest.mark.parametrize(
    "snake,camel",
    [
        ("floor_plan_id", "floorPlanId"),
        ("a", "a"),
        ("a_b_c_d", "aBCD"),
        ("UPPER", "UPPER"),  # already not snake
    ],
)
def test_to_camel(snake: str, camel: str) -> None:
    assert _to_camel(snake) == camel


def test_to_camel_keys_dict() -> None:
    src = {"floor_plan_id": 1, "building_id": 2}
    assert to_camel_keys(src) == {"floorPlanId": 1, "buildingId": 2}


def test_to_camel_keys_nested_dict_in_list() -> None:
    src = {"regions": [{"region_id": 0, "needs_review": True}]}
    out = to_camel_keys(src)
    assert out == {"regions": [{"regionId": 0, "needsReview": True}]}


def test_to_camel_keys_preserves_scalars() -> None:
    assert to_camel_keys(42) == 42
    assert to_camel_keys("a_b") == "a_b"  # str 값은 변환 X
    assert to_camel_keys(None) is None


# ---------- MongoWriter ----------


class FakeInsertResult:
    def __init__(self, _id: str) -> None:
        self.inserted_id = _id


class FakeCollection:
    def __init__(self, *, fail: bool = False, return_id: str = "65f1abcdef") -> None:
        self.fail = fail
        self.return_id = return_id
        self.inserted_docs: list[dict] = []

    def insert_one(self, doc: dict) -> FakeInsertResult:
        if self.fail:
            raise RuntimeError("pymongo OperationFailure simulated")
        self.inserted_docs.append(doc)
        return FakeInsertResult(self.return_id)


class FakeDb(dict):
    def __init__(self, coll: FakeCollection) -> None:
        super().__init__()
        self["floor_plans"] = coll


class FakeMongoClient:
    def __init__(self, db: FakeDb) -> None:
        self._db = db
        self.closed = False

    def __getitem__(self, name: str) -> FakeDb:
        return self._db

    def close(self) -> None:
        self.closed = True


@pytest.fixture
def settings() -> MongoSettings:
    return MongoSettings(
        host="localhost",
        port=27017,
        user="hereo",
        password="hereo",
        db="hereo",
        auth_source="admin",
        floorplan_collection="floor_plans",
    )


def test_insert_returns_str_id(settings: MongoSettings) -> None:
    coll = FakeCollection(return_id="65f1abc")
    client = FakeMongoClient(FakeDb(coll))
    writer = MongoWriter(settings, _client=client)

    doc_id = writer.insert_polygon({"floor_plan_id": 42, "regions": []})
    assert doc_id == "65f1abc"


def test_insert_converts_to_camel_case(settings: MongoSettings) -> None:
    coll = FakeCollection()
    client = FakeMongoClient(FakeDb(coll))
    writer = MongoWriter(settings, _client=client)

    writer.insert_polygon(
        {"floor_plan_id": 1, "regions": [{"region_id": 0, "needs_review": True}]}
    )
    inserted = coll.inserted_docs[0]
    assert "floorPlanId" in inserted
    assert "floor_plan_id" not in inserted
    assert inserted["regions"][0] == {"regionId": 0, "needsReview": True}


def test_insert_failure_raises(settings: MongoSettings) -> None:
    coll = FakeCollection(fail=True)
    client = FakeMongoClient(FakeDb(coll))
    writer = MongoWriter(settings, _client=client)

    with pytest.raises(MongoInsertError, match="MongoDB insert fail"):
        writer.insert_polygon({"floor_plan_id": 1})


def test_close_calls_client_close(settings: MongoSettings) -> None:
    client = FakeMongoClient(FakeDb(FakeCollection()))
    writer = MongoWriter(settings, _client=client)
    writer.close()
    assert client.closed
