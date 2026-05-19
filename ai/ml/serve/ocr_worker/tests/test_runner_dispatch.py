"""OCR worker category dispatch tests."""
from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
import shutil
import uuid

import pytest

from ml.datasets import OcrRequestMessage
from ml.serve.ocr_worker.config import (
    S3Settings,
    WorkerConfig,
    WorkerSettings,
    WssSettings,
)
from ml.serve.ocr_worker.pipeline import PipelineProcessError
from ml.serve.ocr_worker.runner import OcrWorker


class FakeS3:
    def __init__(self, tmp_path: Path) -> None:
        self.tmp_path = tmp_path
        self.keys: list[str] = []
        self.uploads: list[tuple[str, str | None]] = []

    @contextmanager
    def download_temp(self, key: str):
        self.keys.append(key)
        path = self.tmp_path / "plan.png"
        path.write_bytes(b"fake image")
        yield path

    def upload_file(self, local_path: Path, s3_key: str, *, content_type: str | None = None) -> str:
        self.uploads.append((s3_key, content_type))
        return s3_key


class FakePipeline:
    def __init__(self, name: str) -> None:
        self.name = name
        self.calls: list[Path] = []

    def process(self, image_path: Path) -> dict:
        self.calls.append(image_path)
        base = {
            "schemaVersion": "floorplan_polygon_v2",
            "pipelineCategory": self.name,
            "zones": [],
        }
        if self.name == "FLOOR":
            base["width"] = 100
            base["height"] = 80
            base["zones"] = [
                {"id": "zone_00", "points": [[10, 10], [40, 10], [40, 30], [10, 30]]},
            ]
        return base


class FakeProducer:
    def __init__(self) -> None:
        self.messages = []

    def publish(self, message) -> None:
        self.messages.append(message)

    def close(self) -> None:
        pass


@pytest.fixture
def config() -> WorkerConfig:
    return WorkerConfig(
        wss=WssSettings(
            host="k14a206.p.ssafy.io",
            port=443,
            path="/rabbitmq-ws/",
            use_ssl=True,
            user="hereo",
            password="hereo",
            vhost="/",
            ocr_request_destination="/queue/ocr.request",
            ocr_result_destination="/exchange/hereo.direct/ocr.result",
        ),
        s3=S3Settings(
            bucket="test-bucket",
            region="ap-northeast-2",
            access_key=None,
            secret_key=None,
        ),
        mongo=None,
        worker=WorkerSettings(
            max_retries=3,
            prefetch_count=1,
            s3_timeout_sec=30,
            reconnect_delay_sec=3,
        ),
        )


@pytest.fixture
def work_tmp_path() -> Path:
    path = Path("tests/__tmp_runner_dispatch") / uuid.uuid4().hex
    path.mkdir(parents=True, exist_ok=True)
    try:
        yield path
    finally:
        shutil.rmtree(path, ignore_errors=True)


def _msg(category: str) -> OcrRequestMessage:
    return OcrRequestMessage(
        floor_plan_id=42,
        building_id=7,
        category=category,  # type: ignore[arg-type]
        s3_image_key="floor_plans/42/plan.png",
        requested_at=datetime(2026, 5, 11, tzinfo=timezone.utc),
    )


def test_floor_category_uses_floor_pipeline(config: WorkerConfig, work_tmp_path: Path) -> None:
    home = FakePipeline("HOME")
    floor = FakePipeline("FLOOR")
    producer = FakeProducer()
    s3 = FakeS3(work_tmp_path)
    worker = OcrWorker(
        config,
        s3_client=s3,
        home_pipeline=home,
        floor_pipeline=floor,
        producer=producer,
    )

    worker.handle(_msg("FLOOR"))

    assert len(floor.calls) == 1
    assert home.calls == []
    assert producer.messages[0].status == "SUCCESS"
    assert producer.messages[0].polygon_json["pipelineCategory"] == "FLOOR"
    assert producer.messages[0].display_overlay_s3_key == "floor_plans/42/display_overlay.png"
    assert producer.messages[0].zone_index_s3_key == "floor_plans/42/zone_index.png"
    assert producer.messages[0].zone_index_map_s3_key == "floor_plans/42/zone_index_map.json"
    assert producer.messages[0].zone_index_map == {"0,0,1": "zone_00"}
    assert s3.uploads == [
        ("floor_plans/42/display_overlay.png", "image/png"),
        ("floor_plans/42/zone_index.png", "image/png"),
        ("floor_plans/42/zone_index_map.json", "application/json"),
    ]


def test_home_category_uses_home_pipeline(config: WorkerConfig, work_tmp_path: Path) -> None:
    home = FakePipeline("HOME")
    floor = FakePipeline("FLOOR")
    producer = FakeProducer()
    s3 = FakeS3(work_tmp_path)
    worker = OcrWorker(
        config,
        s3_client=s3,
        home_pipeline=home,
        floor_pipeline=floor,
        producer=producer,
    )

    worker.handle(_msg("HOME"))

    assert len(home.calls) == 1
    assert floor.calls == []
    assert producer.messages[0].status == "SUCCESS"
    assert producer.messages[0].polygon_json["pipelineCategory"] == "HOME"
    assert producer.messages[0].display_overlay_s3_key is None
    assert producer.messages[0].zone_index_s3_key is None
    assert producer.messages[0].zone_index_map_s3_key is None
    assert producer.messages[0].zone_index_map is None
    assert s3.uploads == []


def test_select_pipeline_rejects_unknown_category(
    config: WorkerConfig,
    work_tmp_path: Path,
) -> None:
    worker = OcrWorker(
        config,
        s3_client=FakeS3(work_tmp_path),
        home_pipeline=FakePipeline("HOME"),
        floor_pipeline=FakePipeline("FLOOR"),
        producer=FakeProducer(),
    )

    with pytest.raises(PipelineProcessError):
        worker._select_pipeline("OFFICE")


def test_floor_pipeline_defaults_to_auto_geometry() -> None:
    from ml.serve.ocr_worker.pipeline import M5FloorPipeline

    pipeline = M5FloorPipeline()

    assert pipeline.geometry_detail == "auto"


def test_floor_pipeline_polygon_json_matches_pth_contract_shape() -> None:
    from ml.serve.ocr_worker.pipeline import M5FloorPipeline

    raw_final = {
        "image_path": "/tmp/floor.png",
        "image_size": [100, 80],
        "footprint_outline": [[0, 0], [100, 0], [100, 80], [0, 80]],
        "zones": [
            {
                "zone_id": "space_0",
                "label": {
                    "final": "lecture_room",
                    "trace": {"confidence": 0.8},
                },
                "polygon": {
                    "final": [[10, 10], [90, 10], [90, 70], [10, 70]],
                    "source": "geometry_polygonized",
                },
            }
        ],
    }

    out = M5FloorPipeline._to_polygon_json(raw_final)

    assert out["schemaVersion"] == "floorplan_polygon_v2"
    assert out["width"] == 100
    assert out["height"] == 80
    assert out["zones"][0]["points"] == [[10, 10], [90, 10], [90, 70], [10, 70]]
    assert out["zones"][0]["rawClassName"] == "floor_space"
    assert "rawPreview" in out
    assert "floorplanDrawing" in out
    assert out["floorplanDrawing"]["drawingModel"] == "outline_plus_partitions"
    assert out["floorplanDrawing"]["outline"]["polygon"] == [
        [0, 0],
        [100, 0],
        [100, 80],
        [0, 80],
    ]
    assert out["floorplanDrawing"]["spaces"][0]["polygon"] == [
        [10, 10],
        [90, 10],
        [90, 70],
        [10, 70],
    ]
    assert out["floorplanDrawing"]["boundarySegments"]
    assert out["rawPreview"]["regions"][0]["polygons"]["SPA"][0]["points"] == [
        [10, 10],
        [90, 10],
        [90, 70],
        [10, 70],
    ]
