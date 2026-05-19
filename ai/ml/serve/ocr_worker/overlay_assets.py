from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np


@dataclass(frozen=True)
class OverlayAssetBundle:
    display_overlay_path: Path
    zone_index_path: Path
    zone_index_map_path: Path
    zone_index_map: dict[str, str]


def build_overlay_assets(
    *,
    width: int,
    height: int,
    zones: list[dict],
    out_dir: Path,
) -> OverlayAssetBundle | None:
    if width <= 0 or height <= 0 or not zones:
        return None

    out_dir.mkdir(parents=True, exist_ok=True)
    display_overlay = np.zeros((height, width, 4), dtype=np.uint8)
    zone_index = np.zeros((height, width, 3), dtype=np.uint8)
    zone_index_map: dict[str, str] = {}

    for idx, zone in enumerate(zones, start=1):
        zone_id = str(zone.get("id") or f"zone_{idx:02d}")
        points = _polygon_points(zone.get("points"))
        if len(points) < 3:
            continue

        display_color = _display_color(zone_id)
        index_color = _index_color(idx)
        rgb_key = f"{index_color[2]},{index_color[1]},{index_color[0]}"
        zone_index_map[rgb_key] = zone_id

        cv2.fillPoly(display_overlay, [points], (*display_color, 96), lineType=cv2.LINE_8)
        cv2.polylines(display_overlay, [points], True, (*display_color, 220), 2, lineType=cv2.LINE_8)
        cv2.fillPoly(zone_index, [points], index_color, lineType=cv2.LINE_8)

    if not zone_index_map:
        return None

    display_overlay_path = out_dir / "display_overlay.png"
    zone_index_path = out_dir / "zone_index.png"
    zone_index_map_path = out_dir / "zone_index_map.json"

    _imwrite(display_overlay_path, display_overlay)
    _imwrite(zone_index_path, zone_index)
    zone_index_map_path.write_text(
        json.dumps(zone_index_map, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    return OverlayAssetBundle(
        display_overlay_path=display_overlay_path,
        zone_index_path=zone_index_path,
        zone_index_map_path=zone_index_map_path,
        zone_index_map=zone_index_map,
    )


def _polygon_points(raw_points) -> np.ndarray:
    if not isinstance(raw_points, list):
        return np.empty((0, 2), dtype=np.int32)
    points: list[list[int]] = []
    for point in raw_points:
        if not isinstance(point, (list, tuple)) or len(point) < 2:
            continue
        points.append([int(round(float(point[0]))), int(round(float(point[1])))])
    return np.asarray(points, dtype=np.int32)


def _display_color(zone_id: str) -> tuple[int, int, int]:
    digest = hashlib.md5(zone_id.encode("utf-8")).digest()
    return (
        40 + digest[0] % 180,
        40 + digest[1] % 180,
        40 + digest[2] % 180,
    )


def _index_color(index: int) -> tuple[int, int, int]:
    value = index & 0xFFFFFF
    r = (value >> 16) & 0xFF
    g = (value >> 8) & 0xFF
    b = value & 0xFF
    if r == 0 and g == 0 and b == 0:
        b = 1
    return (b, g, r)


def _imwrite(path: Path, image: np.ndarray) -> None:
    ext = path.suffix or ".png"
    ok, encoded = cv2.imencode(ext, image)
    if not ok:
        raise RuntimeError(f"failed to encode image: {path}")
    path.write_bytes(encoded.tobytes())
