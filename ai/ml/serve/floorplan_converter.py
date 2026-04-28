"""STR + SPA segmentation 추론 + polygon 추출 파이프라인.

이전 프로토타입(feat/fe/three-d-floorplan-prototype-S14P31A206-157)의
floorplan-ai/infer.py를 ai/ml/serve로 마이그레이션 + 클래스 기반 재구성.

5-1 deliverable: 도면 이미지 → STR/SPA mask → polygon JSON (raw).
폴리곤 안정화 (Douglas-Peucker, 직각 보정 강화 등)는 5-2에서 추가.

사용:
    cd ai
    uv run python -m ml.serve.floorplan_converter --image <path> --out-dir <path>

Python:
    from ml.serve import FloorplanConverter
    converter = FloorplanConverter(str_model_path=..., spa_model_path=...)
    result = converter.convert("/path/to/floorplan.png")
"""
from __future__ import annotations

import argparse
import json
import time
from collections import Counter
from pathlib import Path
from typing import Any

import cv2
import numpy as np
import torch

from .polygon_utils import extract_polygons


STR_CLASS_NAMES: dict[int, str] = {1: "door", 2: "window", 3: "wall"}
STR_COLORS: dict[int, tuple[int, int, int]] = {
    1: (0, 0, 220),
    2: (0, 200, 0),
    3: (200, 50, 0),
}

SPA_CLASS_NAMES: dict[int, str] = {
    1: "multipurpose",
    2: "elevator_hall",
    3: "stairs",
    4: "living_room",
    5: "bedroom",
    6: "kitchen",
    7: "entrance",
    8: "balcony",
    9: "bathroom",
    10: "utility",
    11: "dressroom",
    12: "other",
    13: "elevator",
}
SPA_COLORS: dict[int, tuple[int, int, int]] = {
    1: (200, 200, 170),
    2: (200, 220, 255),
    3: (230, 230, 180),
    4: (150, 200, 255),
    5: (255, 200, 180),
    6: (180, 255, 200),
    7: (200, 200, 200),
    8: (200, 255, 255),
    9: (255, 220, 200),
    10: (220, 180, 220),
    11: (200, 200, 255),
    12: (230, 230, 230),
    13: (220, 230, 200),
}


# 모델 weight default 경로 (Windows 사용자 SSAFY 기준 — CLI/생성자에서 override 가능)
DEFAULT_STR_WEIGHT = Path(
    "C:/Users/SSAFY/Downloads/건축 도면 데이터/AI모델/extracted/STR/STR_FP_test_model.pth"
)
DEFAULT_SPA_WEIGHT = Path(
    "C:/Users/SSAFY/Downloads/건축 도면 데이터/AI모델/extracted/SPA/SPA_FP_test_model.pth"
)


def imread_unicode(path: str | Path, flags: int = cv2.IMREAD_COLOR) -> np.ndarray | None:
    """한글 path 안전 cv2.imread."""
    arr = np.fromfile(str(path), dtype=np.uint8)
    if arr.size == 0:
        return None
    return cv2.imdecode(arr, flags)


def imwrite_unicode(path: str | Path, image: np.ndarray) -> bool:
    """한글 path 안전 cv2.imwrite."""
    ext = Path(path).suffix
    ok, buffer = cv2.imencode(ext, image)
    if ok:
        buffer.tofile(str(path))
    return bool(ok)


def preprocess(image_rgb: np.ndarray) -> tuple[np.ndarray, tuple[int, int, int, int, int, int]]:
    """이미지 → 모델 입력 텐서. 32-배수 crop + 비율 유지 resize + frame padding."""
    base_height, base_width = image_rgb.shape[:2]
    if base_height > base_width:
        width, height = 436, 620
        frame_width, frame_height = 448, 640
    else:
        width, height = 620, 436
        frame_width, frame_height = 640, 448

    cropped = image_rgb[: base_height // 32 * 32, : base_width // 32 * 32, :]
    resized = cv2.resize(cropped, dsize=(width, height), interpolation=cv2.INTER_AREA)
    resized_height, resized_width = resized.shape[:2]

    framed = (np.ones((frame_height, frame_width, 3)) * 255).astype(int)
    framed[:resized_height, :resized_width, :] = resized
    framed = (framed / 255.0).transpose(2, 0, 1).astype("float32")

    return framed, (base_height, base_width, frame_width, frame_height, resized_height, resized_width)


def postprocess(
    pred_mask: np.ndarray,
    meta: tuple[int, int, int, int, int, int],
    original_shape: tuple[int, ...],
    *,
    conf_threshold: float = 0.5,
) -> np.ndarray:
    """모델 출력 (C, H, W) → 원본 해상도 class id mask.

    전제 (STR/SPA 모델 모두 채널 간 exclusive multi-class segmentation):
        - 각 픽셀은 단일 클래스로만 매핑된다 (multi-label sigmoid 아님).
        - 따라서 채널 axis 기준 softmax + argmax + confidence threshold 조합이 정합.

    입력 처리:
        pred_mask 값이 [0, 1] 밖이면 raw logits로 간주하고 softmax 적용.
        이미 softmax/sigmoid 후 값이면 그대로 사용 (idempotent).
        픽셀 max confidence < conf_threshold → 0 (background).
    """
    base_height, base_width = original_shape[:2]
    _bh, _bw, _fw, _fh, resized_height, resized_width = meta

    # logits 감지 → softmax (channel axis = 0). 이미 [0,1] 범위면 그대로.
    if pred_mask.min() < 0.0 or pred_mask.max() > 1.0:
        shifted = pred_mask - pred_mask.max(axis=0, keepdims=True)
        exp = np.exp(shifted)
        prob = exp / exp.sum(axis=0, keepdims=True)
    else:
        prob = pred_mask

    max_conf = prob.max(axis=0)            # (H, W)
    cls_idx = prob.argmax(axis=0)          # (H, W) — 0-indexed
    pred_vis = np.where(max_conf >= conf_threshold, cls_idx + 1, 0).astype(np.uint8)

    crop_height = base_height // 32 * 32
    crop_width = base_width // 32 * 32
    pred_crop = pred_vis[:resized_height, :resized_width]
    pred_full = cv2.resize(pred_crop, (crop_width, crop_height), interpolation=cv2.INTER_NEAREST)

    full_mask = np.zeros((base_height, base_width), dtype=np.uint8)
    full_mask[:crop_height, :crop_width] = pred_full
    return full_mask


def visualize_overlay(
    image_bgr: np.ndarray,
    mask: np.ndarray,
    colors: dict[int, tuple[int, int, int]],
    alpha: float = 0.45,
) -> np.ndarray:
    """원본 BGR 이미지 위에 mask overlay 시각화."""
    overlay = image_bgr.copy()
    for class_id, color in colors.items():
        overlay[mask == class_id] = color
    return cv2.addWeighted(image_bgr, 1 - alpha, overlay, alpha, 0)


class FloorplanConverter:
    """STR + SPA segmentation → polygon JSON 변환 파이프라인.

    모델은 lazy load — 첫 호출 시 weight load (weights_only=False, model class 직렬화 신뢰).
    """

    def __init__(
        self,
        str_model_path: str | Path = DEFAULT_STR_WEIGHT,
        spa_model_path: str | Path = DEFAULT_SPA_WEIGHT,
        device: torch.device | None = None,
    ):
        self.str_model_path = Path(str_model_path)
        self.spa_model_path = Path(spa_model_path)
        self.device = device or torch.device("cuda" if torch.cuda.is_available() else "cpu")
        self._str_model: torch.nn.Module | None = None
        self._spa_model: torch.nn.Module | None = None

    def _load_model(self, path: Path) -> torch.nn.Module:
        if not path.exists():
            raise FileNotFoundError(f"Model weight not found: {path}")
        # weights_only=False: AI Hub 학습 모델은 nn.Module 자체를 pickle로 직렬화 (신뢰 가능).
        model = torch.load(str(path), map_location=self.device, weights_only=False).to(self.device)
        model.eval()
        return model

    @property
    def str_model(self) -> torch.nn.Module:
        if self._str_model is None:
            self._str_model = self._load_model(self.str_model_path)
        return self._str_model

    @property
    def spa_model(self) -> torch.nn.Module:
        if self._spa_model is None:
            self._spa_model = self._load_model(self.spa_model_path)
        return self._spa_model

    def _infer(
        self,
        x: torch.Tensor,
        meta: tuple[int, int, int, int, int, int],
        original_shape: tuple[int, ...],
        model: torch.nn.Module,
        class_names: dict[int, str],
        is_str: bool,
    ) -> tuple[np.ndarray, list[dict], float]:
        start = time.time()
        with torch.no_grad():
            logits = model(x)
        pred = logits.detach().squeeze().cpu().numpy()
        elapsed = time.time() - start

        mask = postprocess(pred, meta, original_shape)
        polygons = extract_polygons(mask, class_names, is_str=is_str)
        return mask, polygons, elapsed

    def convert(self, image_path: str | Path) -> dict[str, Any]:
        """도면 이미지 → polygon 결과 dict.

        반환:
            {
              "input": str,
              "original_shape": [h, w, c],
              "STR": {"inference_time_sec": float, "polygon_count": int, "polygons": [...]},
              "SPA": {"inference_time_sec": float, "polygon_count": int, "polygons": [...]},
            }
        """
        image_path = Path(image_path)
        image_bgr = imread_unicode(image_path, cv2.IMREAD_COLOR)
        if image_bgr is None:
            raise FileNotFoundError(f"Cannot read image: {image_path}")

        original_shape = image_bgr.shape
        image_rgb = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2RGB)
        image_tensor, meta = preprocess(image_rgb)
        x = torch.from_numpy(image_tensor).unsqueeze(0).to(self.device)

        _, str_polygons, str_time = self._infer(
            x, meta, original_shape, self.str_model, STR_CLASS_NAMES, is_str=True
        )
        _, spa_polygons, spa_time = self._infer(
            x, meta, original_shape, self.spa_model, SPA_CLASS_NAMES, is_str=False
        )

        return {
            "input": str(image_path),
            "original_shape": list(original_shape),
            "STR": {
                "inference_time_sec": str_time,
                "polygon_count": len(str_polygons),
                "polygons": str_polygons,
            },
            "SPA": {
                "inference_time_sec": spa_time,
                "polygon_count": len(spa_polygons),
                "polygons": spa_polygons,
            },
        }

    def convert_with_artifacts(
        self,
        image_path: str | Path,
        out_dir: str | Path,
    ) -> dict[str, Any]:
        """convert + mask/overlay PNG + polygons.json 파일 출력 (디버깅·검증용)."""
        out_dir = Path(out_dir)
        out_dir.mkdir(parents=True, exist_ok=True)

        image_path = Path(image_path)
        image_bgr = imread_unicode(image_path, cv2.IMREAD_COLOR)
        if image_bgr is None:
            raise FileNotFoundError(f"Cannot read image: {image_path}")

        original_shape = image_bgr.shape
        image_rgb = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2RGB)
        image_tensor, meta = preprocess(image_rgb)
        x = torch.from_numpy(image_tensor).unsqueeze(0).to(self.device)

        artifacts: dict[str, dict[str, Any]] = {}
        for model_name, model, class_names, color_map in [
            ("STR", self.str_model, STR_CLASS_NAMES, STR_COLORS),
            ("SPA", self.spa_model, SPA_CLASS_NAMES, SPA_COLORS),
        ]:
            mask, polygons, elapsed = self._infer(
                x, meta, original_shape, model, class_names, is_str=(model_name == "STR")
            )
            overlay = visualize_overlay(image_bgr, mask, color_map)

            stem = image_path.stem
            mask_path = out_dir / f"{stem}_{model_name}_mask.png"
            overlay_path = out_dir / f"{stem}_{model_name}_overlay.png"
            scale = 255 // max(class_names.keys())
            imwrite_unicode(str(mask_path), (mask * scale).astype(np.uint8))
            imwrite_unicode(str(overlay_path), overlay)

            artifacts[model_name] = {
                "inference_time_sec": elapsed,
                "polygon_count": len(polygons),
                "polygons": polygons,
                "mask_path": str(mask_path),
                "overlay_path": str(overlay_path),
            }

        result = {
            "input": str(image_path),
            "original_shape": list(original_shape),
            "STR": artifacts["STR"],
            "SPA": artifacts["SPA"],
        }
        json_path = out_dir / f"{image_path.stem}_polygons.json"
        with json_path.open("w", encoding="utf-8") as f:
            json.dump(result, f, ensure_ascii=False, indent=2)
        result["json_path"] = str(json_path)
        return result


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="STR+SPA segmentation polygon 변환")
    p.add_argument("--image", "-i", required=True, type=Path, help="입력 도면 이미지")
    p.add_argument("--str-model", type=Path, default=DEFAULT_STR_WEIGHT, help="STR weight")
    p.add_argument("--spa-model", type=Path, default=DEFAULT_SPA_WEIGHT, help="SPA weight")
    p.add_argument(
        "--out-dir",
        type=Path,
        default=Path(__file__).parent / "outputs",
        help="결과 출력 디렉토리 (mask/overlay/polygons.json)",
    )
    args = p.parse_args(argv)

    converter = FloorplanConverter(args.str_model, args.spa_model)
    result = converter.convert_with_artifacts(args.image, args.out_dir)

    print(f"[Output] polygons -> {result['json_path']}")
    print(f"[STR] inference: {result['STR']['inference_time_sec']:.3f}s, polygons: {result['STR']['polygon_count']}")
    str_counts = Counter(p["class_name"] for p in result["STR"]["polygons"])
    for cls_name, cnt in str_counts.most_common():
        print(f"  {cls_name}: {cnt}")
    print(f"[SPA] inference: {result['SPA']['inference_time_sec']:.3f}s, polygons: {result['SPA']['polygon_count']}")
    spa_counts = Counter(p["class_name"] for p in result["SPA"]["polygons"])
    for cls_name, cnt in spa_counts.most_common():
        print(f"  {cls_name}: {cnt}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
