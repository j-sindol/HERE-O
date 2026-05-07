"""M3 segment metadata schema 와 validator.

readiness scaffold — handoff (docs/handoff/epic3_train_m3.md) 명시 필수
metadata 7종 (session_id / segment_id / label_source / node_ids /
link_ids / fs_hz / environment_memo). 누락 또는 형식 위반 시 즉시 ValueError.

dict 입력도 허용 (외부 loader 정합) — SegmentMetadata 인스턴스 또는 dict
모두 동일 검증 규칙 적용.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Final

REQUIRED_FIELDS: Final[tuple[str, ...]] = (
    "session_id",
    "segment_id",
    "label_source",
    "node_ids",
    "link_ids",
    "fs_hz",
    "environment_memo",
)


@dataclass(frozen=True)
class SegmentMetadata:
    """M3 segment 1건의 필수 metadata.

    Attributes:
        session_id: 측정 세션 unique id (group split key).
        segment_id: 세션 내 segment 식별자.
        label_source: 라벨 출처 (예: "manual", "auto-grid", "mock-fixture").
        node_ids: ESP32 node id 목록 (str tuple, 비어있지 않음).
        link_ids: 활성 link id 목록 (str tuple, 비어있지 않음).
        fs_hz: CSI 샘플링 주파수 (양수, 보통 10.0).
        environment_memo: 환경 메모 free text (비어있지 않음).
    """

    session_id: str
    segment_id: str
    label_source: str
    node_ids: tuple[str, ...]
    link_ids: tuple[str, ...]
    fs_hz: float
    environment_memo: str

    def __post_init__(self) -> None:
        validate_metadata(self)


def validate_metadata(md: object) -> None:
    """SegmentMetadata 또는 dict 검증 — 누락/빈값/형식 위반 즉시 실패.

    Raises:
        ValueError: 필수 필드 누락, 빈 문자열, fs_hz <= 0, node_ids/link_ids
                    빈 sequence, 잘못된 type.
    """
    if isinstance(md, SegmentMetadata):
        record = {f: getattr(md, f) for f in REQUIRED_FIELDS}
    elif isinstance(md, dict):
        missing = [f for f in REQUIRED_FIELDS if f not in md]
        if missing:
            raise ValueError(f"missing required metadata fields: {missing}")
        record = {f: md[f] for f in REQUIRED_FIELDS}
    else:
        raise ValueError(
            f"metadata must be SegmentMetadata or dict, got {type(md).__name__}"
        )

    for k in ("session_id", "segment_id", "label_source", "environment_memo"):
        v = record[k]
        if not isinstance(v, str):
            raise ValueError(
                f"metadata.{k} must be str, got {type(v).__name__}"
            )
        if not v.strip():
            raise ValueError(f"metadata.{k} must be non-empty")

    fs = record["fs_hz"]
    if isinstance(fs, bool) or not isinstance(fs, (int, float)):
        raise ValueError(
            f"metadata.fs_hz must be number, got {type(fs).__name__}"
        )
    if fs <= 0:
        raise ValueError(f"metadata.fs_hz must be > 0, got {fs}")

    for k in ("node_ids", "link_ids"):
        v = record[k]
        if not isinstance(v, (tuple, list)):
            raise ValueError(
                f"metadata.{k} must be tuple or list, got {type(v).__name__}"
            )
        if len(v) == 0:
            raise ValueError(f"metadata.{k} must be non-empty")
        for i, item in enumerate(v):
            if not isinstance(item, str):
                raise ValueError(
                    f"metadata.{k}[{i}] must be str, got {type(item).__name__}"
                )
