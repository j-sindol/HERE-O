"""BE OCR contract 정합 테스트 (5-11 / S14P31A206-438).

BE Kotlin DTO 와 1:1 정합:
  - com.hereo.backend.floorplan.messaging.OcrRequestMessage
  - com.hereo.backend.floorplan.messaging.OcrResultMessage

Adapter ocr_request_to_floorplan() 의 URL/format 추출, 호출자 영향 최소화 검증.
"""
from __future__ import annotations

from datetime import datetime, timezone

import msgpack
import pytest

from ml.datasets import (
    FloorplanRequest,
    OcrRequestMessage,
    OcrResultMessage,
    ocr_request_to_floorplan,
)

# ---------- OcrRequestMessage ----------


class TestOcrRequestMessage:
    def _payload(self) -> dict:
        return {
            "schema_version": "1.0.0",
            "floor_plan_id": 42,
            "building_id": 7,
            "category": "FLOOR",
            "s3_image_key": "floor_plans/42/plan.png",
            "requested_at": "2026-05-04T12:00:00+00:00",
        }

    def test_validates_be_payload(self) -> None:
        msg = OcrRequestMessage.model_validate(self._payload())
        assert msg.floor_plan_id == 42
        assert msg.building_id == 7
        assert msg.category == "FLOOR"
        assert msg.s3_image_key == "floor_plans/42/plan.png"
        assert msg.requested_at.tzinfo is not None

    def test_accepts_home_category(self) -> None:
        msg = OcrRequestMessage.model_validate(
            self._payload() | {"category": "HOME"}
        )
        assert msg.category == "HOME"

    def test_rejects_missing_category(self) -> None:
        bad = self._payload()
        bad.pop("category")
        with pytest.raises(ValueError):
            OcrRequestMessage.model_validate(bad)

    def test_rejects_invalid_category(self) -> None:
        bad = self._payload() | {"category": "OFFICE"}
        with pytest.raises(ValueError):
            OcrRequestMessage.model_validate(bad)

    def test_rejects_zero_or_negative_id(self) -> None:
        bad = self._payload() | {"floor_plan_id": 0}
        with pytest.raises(ValueError):
            OcrRequestMessage.model_validate(bad)

    def test_rejects_empty_s3_key(self) -> None:
        bad = self._payload() | {"s3_image_key": ""}
        with pytest.raises(ValueError):
            OcrRequestMessage.model_validate(bad)

    def test_rejects_extra_field(self) -> None:
        """extra='forbid' — BE 가 임의 필드 추가 시 즉시 검출."""
        bad = self._payload() | {"unexpected": "x"}
        with pytest.raises(ValueError):
            OcrRequestMessage.model_validate(bad)

    def test_msgpack_round_trip(self) -> None:
        """RabbitMQ payload 직렬화 (spec §1-2 정합)."""
        msg = OcrRequestMessage.model_validate(self._payload())
        packed = msgpack.packb(msg.model_dump(mode="json"))
        unpacked = msgpack.unpackb(packed)
        restored = OcrRequestMessage.model_validate(unpacked)
        assert restored == msg


# ---------- OcrResultMessage ----------


class TestOcrResultMessage:
    def _success(self) -> dict:
        return {
            "schema_version": "1.0.0",
            "floor_plan_id": 42,
            "status": "SUCCESS",
            "mongo_doc_id": "65f1a2b3c4d5e6f7g8h9i0j1",
            "computed_at": "2026-05-04T12:01:00+00:00",
        }

    def _failed(self) -> dict:
        return {
            "schema_version": "1.0.0",
            "floor_plan_id": 42,
            "status": "FAILED",
            "error_code": "MODEL_INFERENCE_FAILED",
            "error_message": "GPU OOM",
            "computed_at": "2026-05-04T12:01:00+00:00",
        }

    def test_success_validates(self) -> None:
        msg = OcrResultMessage.model_validate(self._success())
        assert msg.status == "SUCCESS"
        assert msg.mongo_doc_id == "65f1a2b3c4d5e6f7g8h9i0j1"
        assert msg.error_code is None

    def test_failed_validates(self) -> None:
        msg = OcrResultMessage.model_validate(self._failed())
        assert msg.status == "FAILED"
        assert msg.error_code == "MODEL_INFERENCE_FAILED"

    def test_success_requires_polygon_json_or_mongo_doc_id(self) -> None:
        """5-12: SUCCESS 시 polygon_json 또는 mongo_doc_id 둘 중 하나 필수."""
        bad = self._success() | {"mongo_doc_id": None, "polygon_json": None}
        with pytest.raises(ValueError, match="polygon_json/mongo_doc_id"):
            OcrResultMessage.model_validate(bad)

    def test_success_with_polygon_json_ok(self) -> None:
        """5-12: polygon_json 만 있고 mongo_doc_id 없어도 OK."""
        payload = self._success() | {
            "mongo_doc_id": None,
            "polygon_json": {"regions": [{"region_id": 0}]},
        }
        msg = OcrResultMessage.model_validate(payload)
        assert msg.status == "SUCCESS"
        assert msg.polygon_json == {"regions": [{"region_id": 0}]}
        assert msg.mongo_doc_id is None

    def test_failed_requires_error_code(self) -> None:
        bad = self._failed() | {"error_code": None}
        with pytest.raises(ValueError, match="error_code"):
            OcrResultMessage.model_validate(bad)

    def test_status_enum_strict(self) -> None:
        bad = self._success() | {"status": "DONE"}  # BE enum: SUCCESS/FAILED only
        with pytest.raises(ValueError):
            OcrResultMessage.model_validate(bad)


# ---------- ocr_request_to_floorplan adapter ----------


class TestOcrRequestToFloorplanAdapter:
    @pytest.fixture
    def msg(self) -> OcrRequestMessage:
        return OcrRequestMessage(
            floor_plan_id=42,
            building_id=7,
            category="FLOOR",
            s3_image_key="floor_plans/42/plan.png",
            requested_at=datetime(2026, 5, 4, 12, 0, tzinfo=timezone.utc),
        )

    def test_converts_to_floorplan_request(self, msg: OcrRequestMessage) -> None:
        fr = ocr_request_to_floorplan(
            msg, bucket="hereo-floor-plans-local", region="ap-northeast-2"
        )
        assert isinstance(fr, FloorplanRequest)
        assert fr.request_id == "42"
        assert fr.building_id == "7"
        assert fr.image_format == "png"

    def test_url_construction(self, msg: OcrRequestMessage) -> None:
        fr = ocr_request_to_floorplan(
            msg, bucket="my-bucket", region="us-east-1"
        )
        assert (
            fr.image_s3_url
            == "https://my-bucket.s3.us-east-1.amazonaws.com/floor_plans/42/plan.png"
        )

    def test_floor_number_default_zero(self, msg: OcrRequestMessage) -> None:
        fr = ocr_request_to_floorplan(msg, bucket="b", region="r")
        assert fr.floor_number == 0

    def test_floor_number_override(self, msg: OcrRequestMessage) -> None:
        fr = ocr_request_to_floorplan(msg, bucket="b", region="r", floor_number=8)
        assert fr.floor_number == 8

    def test_jpeg_normalized_to_jpg(self) -> None:
        msg = OcrRequestMessage(
            floor_plan_id=1, building_id=1,
            category="HOME",
            s3_image_key="floor_plans/1/plan.jpeg",
            requested_at=datetime(2026, 5, 4, 0, 0, tzinfo=timezone.utc),
        )
        fr = ocr_request_to_floorplan(msg, bucket="b", region="r")
        assert fr.image_format == "jpg"

    def test_uppercase_extension(self) -> None:
        msg = OcrRequestMessage(
            floor_plan_id=1, building_id=1,
            category="HOME",
            s3_image_key="floor_plans/1/plan.PNG",
            requested_at=datetime(2026, 5, 4, 0, 0, tzinfo=timezone.utc),
        )
        fr = ocr_request_to_floorplan(msg, bucket="b", region="r")
        assert fr.image_format == "png"

    def test_missing_extension_raises(self) -> None:
        msg = OcrRequestMessage(
            floor_plan_id=1, building_id=1,
            category="HOME",
            s3_image_key="floor_plans/1/plan",  # no extension
            requested_at=datetime(2026, 5, 4, 0, 0, tzinfo=timezone.utc),
        )
        with pytest.raises(ValueError, match="확장자"):
            ocr_request_to_floorplan(msg, bucket="b", region="r")

    def test_unsupported_format_raises(self) -> None:
        msg = OcrRequestMessage(
            floor_plan_id=1, building_id=1,
            category="HOME",
            s3_image_key="floor_plans/1/plan.gif",
            requested_at=datetime(2026, 5, 4, 0, 0, tzinfo=timezone.utc),
        )
        with pytest.raises(ValueError, match="image_format"):
            ocr_request_to_floorplan(msg, bucket="b", region="r")

    def test_legacy_floorplan_request_unchanged(self, msg: OcrRequestMessage) -> None:
        """Adapter 통과 후에도 구형 FloorplanRequest 호출자는 영향 없음."""
        fr = ocr_request_to_floorplan(msg, bucket="b", region="r")
        # 기존 FloorplanRequest 필드 모두 유효
        assert fr.target_resolution_dpi == 200  # default
        assert fr.enable_polygon_simplification is True
        assert fr.callback_url is None
        assert fr.schema_version == "1.0.0"
