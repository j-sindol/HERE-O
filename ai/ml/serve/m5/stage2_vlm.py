"""M5 Stage 2 — VLM (InternVL2-26B-AWQ) × 5-pass + self-consistency.

GPU 7번 lock 강제. 모델은 lazy load + 1회 인스턴스. process_batch 후 unload 권장.
"""
from __future__ import annotations

import json
import logging
import os
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any

# GPU 7번 강제 (transformers/torch import 전 필수)
os.environ.setdefault("CUDA_VISIBLE_DEVICES", "7")
os.environ.setdefault("CUDA_DEVICE_ORDER", "PCI_BUS_ID")

import torch  # noqa: E402
from PIL import Image  # noqa: E402

from .prompts import build_vlm_prompt  # noqa: E402

log = logging.getLogger(__name__)

# InternVL2-8B FP16 — V100 32GB에 안전 (~17GB).
# 26B-AWQ는 V100 + transformers 조합에서 dequant 시 OOM (52GB 시도) → P6 v2에서
# lmdeploy + AWQ 노선으로 재시도 검토. 정확도 향상 필요 시.
MODEL_ID = "OpenGVLab/InternVL2-8B"

# 5-pass 다양성 설정 (P3a §2.2)
PASS_CONFIGS = [
    {"temperature": 0.3, "top_p": 0.9},
    {"temperature": 0.5, "top_p": 0.9},
    {"temperature": 0.5, "top_p": 0.95},
    {"temperature": 0.7, "top_p": 0.9},
    {"temperature": 0.7, "top_p": 0.95},
]

MAX_NEW_TOKENS = 512


def _assert_gpu_lock() -> None:
    """GPU LOCK 검증 — m5 패키지 entrypoint마다 호출."""
    cvd = os.environ.get("CUDA_VISIBLE_DEVICES")
    cdo = os.environ.get("CUDA_DEVICE_ORDER")
    assert cvd == "7", f"CUDA_VISIBLE_DEVICES must be '7', got {cvd!r}"
    assert cdo == "PCI_BUS_ID", f"CUDA_DEVICE_ORDER must be 'PCI_BUS_ID', got {cdo!r}"
    n = torch.cuda.device_count()
    assert n == 1, f"expected 1 GPU visible, got {n}"


@dataclass
class VLMRunner:
    """InternVL2-26B-AWQ chat wrapper. Lazy load + sequential 1-instance."""

    model_id: str = MODEL_ID
    _model: Any = None
    _tokenizer: Any = None

    def load(self) -> None:
        if self._model is not None:
            return
        _assert_gpu_lock()
        from transformers import AutoModel, AutoTokenizer  # local import (heavy)

        log.info(f"[Stage 2] VLM 로드 시작: {self.model_id}")
        self._tokenizer = AutoTokenizer.from_pretrained(
            self.model_id, trust_remote_code=True, use_fast=False
        )
        self._model = AutoModel.from_pretrained(
            self.model_id,
            torch_dtype=torch.float16,  # V100은 BF16 X
            trust_remote_code=True,
            low_cpu_mem_usage=True,     # 초기화 중 RAM 2배 로드 방지
            device_map={"": 0},         # auto 금지 — cuda:0만
        ).eval()
        log.info(f"[Stage 2] VLM 로드 완료. VRAM={torch.cuda.memory_allocated()/1024**3:.1f}GB")

    def unload(self) -> None:
        if self._model is None:
            return
        del self._model
        del self._tokenizer
        self._model = None
        self._tokenizer = None
        torch.cuda.empty_cache()
        log.info("[Stage 2] VLM 메모리 해제")

    def chat(self, image: Image.Image, prompt: str, **gen_kwargs) -> str:
        """단일 chat 호출. InternVL2 chat() API."""
        assert self._model is not None, "load() 먼저 호출"
        # InternVL2 표준 image preprocessing
        pixel_values = _preprocess_image_for_internvl(image).to(torch.float16).cuda()
        gen_config = {
            "max_new_tokens": MAX_NEW_TOKENS,
            "do_sample": gen_kwargs.get("temperature", 0.0) > 0,
            "temperature": gen_kwargs.get("temperature", 0.0) or 1.0,
            "top_p": gen_kwargs.get("top_p", 1.0),
        }
        response = self._model.chat(
            tokenizer=self._tokenizer,
            pixel_values=pixel_values,
            question=prompt,
            generation_config=gen_config,
        )
        return response


def _preprocess_image_for_internvl(image: Image.Image, input_size: int = 448) -> torch.Tensor:
    """InternVL2 표준 448x448 정규화.

    공식 docs의 dynamic_preprocess는 사용 안 함 (도면 1장 단순 처리 우선).
    """
    import torchvision.transforms as T
    from torchvision.transforms.functional import InterpolationMode

    transform = T.Compose([
        T.Lambda(lambda img: img.convert("RGB") if img.mode != "RGB" else img),
        T.Resize((input_size, input_size), interpolation=InterpolationMode.BICUBIC),
        T.ToTensor(),
        T.Normalize(mean=(0.485, 0.456, 0.406), std=(0.229, 0.224, 0.225)),
    ])
    return transform(image).unsqueeze(0)  # (1, 3, H, W)


# ─── Output parsing ─────────────────────────────────────────────────────────


_JSON_BLOCK = re.compile(r"\{[^{}]*(?:\{[^{}]*\}[^{}]*)*\}", re.DOTALL)


def _parse_vlm_json(raw: str) -> dict | None:
    """VLM 출력에서 첫 valid JSON 블록 추출. 실패 시 None."""
    if not raw:
        return None
    # 1차: 전체가 JSON인 경우
    try:
        return json.loads(raw.strip())
    except json.JSONDecodeError:
        pass
    # 2차: 첫 { ... } 블록 추출
    for m in _JSON_BLOCK.finditer(raw):
        try:
            return json.loads(m.group(0))
        except json.JSONDecodeError:
            continue
    return None


# ─── 5-pass aggregation ─────────────────────────────────────────────────────


def aggregate_5pass(passes: list[dict | None]) -> dict:
    """5-pass 결과 → self-consistency 집계.

    실패한 pass(None)는 제외. 남은 pass에서:
      - label: 다수결, tie면 confidence avg 1위
      - polygon verdict: 다수결
      - confidence_avg, agreement_5pass 계산
    """
    valid = [p for p in passes if p is not None]
    n_total = len(passes)
    n_valid = len(valid)

    if n_valid == 0:
        return {
            "label": {"value": None, "confidence_avg": 0.0, "agreement_5pass": 0.0,
                      "alternatives_seen": [], "n_valid": 0, "n_total": n_total},
            "polygon": {"verdict": None, "confidence_avg": 0.0, "agreement_5pass": 0.0,
                        "n_valid": 0, "n_total": n_total},
        }

    # Label 집계
    labels = [(p.get("label_proposal") or {}).get("label") for p in valid]
    label_confs = [(p.get("label_proposal") or {}).get("confidence", 0.0) for p in valid]
    label_count = Counter(label for label in labels if label)
    if not label_count:
        top_label = None
        top_count = 0
    else:
        top_label, top_count = label_count.most_common(1)[0]
    label_agreement = top_count / n_valid if n_valid else 0.0
    label_conf_avg = (
        sum(conf for label, conf in zip(labels, label_confs) if label == top_label)
        / max(top_count, 1)
        if top_label else 0.0
    )
    alternatives = [
        {"label": label, "count": count}
        for label, count in label_count.most_common()
        if label != top_label
    ]

    # Polygon 집계
    pverdicts = [(p.get("polygon_proposal") or {}).get("verdict") for p in valid]
    pconfs = [(p.get("polygon_proposal") or {}).get("confidence", 0.0) for p in valid]
    pverdict_count = Counter(v for v in pverdicts if v)
    if pverdict_count:
        top_verdict, top_vcount = pverdict_count.most_common(1)[0]
    else:
        top_verdict, top_vcount = "keep_base", 0
    pverdict_agree = top_vcount / n_valid if n_valid else 0.0
    pconf_avg = (
        sum(c for v, c in zip(pverdicts, pconfs) if v == top_verdict) / max(top_vcount, 1)
        if top_verdict else 0.0
    )

    return {
        "label": {
            "value": top_label,
            "confidence_avg": float(label_conf_avg),
            "agreement_5pass": float(label_agreement),
            "alternatives_seen": alternatives,
            "n_valid": n_valid,
            "n_total": n_total,
        },
        "polygon": {
            "verdict": top_verdict,
            "confidence_avg": float(pconf_avg),
            "agreement_5pass": float(pverdict_agree),
            "n_valid": n_valid,
            "n_total": n_total,
        },
    }


# ─── Stage 2 entry ──────────────────────────────────────────────────────────


def run_stage2(
    image_path: Path,
    base: dict,
    runner: VLMRunner | None = None,
) -> dict:
    """base의 zones[]에 대해 5-pass VLM 제안 + 집계.

    출력 dict: {"zones": [{"zone_id": ..., "label": ..., "polygon": ...}, ...]}
    """
    image = Image.open(image_path)
    image_size = image.size  # (w, h)

    if runner is None:
        runner = VLMRunner()
    runner.load()

    zones_out = []
    for zone in base.get("zones", []):
        prompt = build_vlm_prompt(zone, image_size)
        passes_raw = []
        passes_parsed = []
        for cfg in PASS_CONFIGS:
            try:
                raw = runner.chat(image, prompt, **cfg)
            except Exception as e:  # noqa: BLE001
                log.warning(f"[Stage 2] zone={zone.get('id')} pass fail: {e}")
                passes_raw.append(None)
                passes_parsed.append(None)
                continue
            passes_raw.append(raw)
            passes_parsed.append(_parse_vlm_json(raw))

        agg = aggregate_5pass(passes_parsed)
        zones_out.append({
            "zone_id": zone.get("id"),
            "label": agg["label"],
            "polygon": agg["polygon"],
            "raw_5pass": passes_raw,  # debug용 — final 단계에서 trim 가능
        })
        log.info(
            f"[Stage 2] zone={zone.get('id')} "
            f"label={agg['label']['value']} (agree={agg['label']['agreement_5pass']:.2f}) "
            f"polygon_verdict={agg['polygon']['verdict']}"
        )

    return {"image_path": str(image_path), "zones": zones_out}


def save_vlm_proposal(result: dict, out_path: Path, include_raw: bool = False) -> Path:
    if not include_raw:
        result = {
            **result,
            "zones": [{k: v for k, v in z.items() if k != "raw_5pass"} for z in result["zones"]],
        }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    return out_path
