"""M5 VLM provider abstraction — InternVL2 (local GPU) vs Gemini (API) swap.

환경변수 VLM_BACKEND 로 선택:
  internvl2     (default, GPU 7 무료)
  gemini-pro    (Vertex AI paid, 추후 활성화 시 swap)
  gemini-flash  (Free tier 한도 내)
"""
from __future__ import annotations

# GPU 7 lock — torch import 전 필수
import os
os.environ.setdefault("CUDA_VISIBLE_DEVICES", "7")
os.environ.setdefault("CUDA_DEVICE_ORDER", "PCI_BUS_ID")

import logging
from dataclasses import dataclass
from typing import Any

from PIL import Image

log = logging.getLogger(__name__)


@dataclass
class VLMResponse:
    text: str
    finish_reason: str = "ok"   # ok | error | filtered
    usage: dict | None = None
    provider: str = ""


# ─── InternVL2 implementation (GPU 7, FP16) ──────────────────────────


class InternVL2Provider:
    name = "internvl2-8b"

    def __init__(self, model_id: str = "OpenGVLab/InternVL2-8B"):
        self.model_id = model_id
        self._model = None
        self._tokenizer = None

    def _assert_gpu_lock(self) -> None:
        import torch
        cvd = os.environ.get("CUDA_VISIBLE_DEVICES")
        assert cvd == "7", f"CUDA_VISIBLE_DEVICES must be '7', got {cvd!r}"
        assert torch.cuda.device_count() == 1, \
            f"expected 1 GPU visible, got {torch.cuda.device_count()}"

    def load(self) -> None:
        if self._model is not None:
            return
        self._assert_gpu_lock()
        import torch
        from transformers import AutoModel, AutoTokenizer

        log.info(f"[VLM] loading {self.model_id} ...")
        self._tokenizer = AutoTokenizer.from_pretrained(
            self.model_id, trust_remote_code=True, use_fast=False
        )
        self._model = AutoModel.from_pretrained(
            self.model_id,
            torch_dtype=torch.float16,
            trust_remote_code=True,
            low_cpu_mem_usage=True,
            device_map={"": 0},
        ).eval()
        log.info(f"[VLM] loaded. VRAM={torch.cuda.memory_allocated()/1024**3:.1f}GB")

    def is_ready(self) -> bool:
        return self._model is not None

    def chat(
        self,
        prompt: str,
        images: list[Image.Image],
        *,
        temperature: float = 0.5,
        top_p: float = 0.9,
        max_tokens: int = 1024,
    ) -> VLMResponse:
        if self._model is None:
            self.load()

        import torch
        from torchvision.transforms import Compose, Resize, ToTensor, Normalize, Lambda
        from torchvision.transforms.functional import InterpolationMode

        # 단일 448x448 tile per image (PoC 단순화 — dynamic patching은 v2)
        transform = Compose([
            Lambda(lambda img: img.convert("RGB") if img.mode != "RGB" else img),
            Resize((448, 448), interpolation=InterpolationMode.BICUBIC),
            ToTensor(),
            Normalize(mean=(0.485, 0.456, 0.406), std=(0.229, 0.224, 0.225)),
        ])

        image_tensors = [transform(img).unsqueeze(0) for img in images]
        pixel_values = torch.cat(image_tensors, dim=0).to(torch.float16).cuda()
        num_patches_list = [1] * len(images)

        gen_config = {
            "max_new_tokens": max_tokens,
            "do_sample": temperature > 0,
            "temperature": temperature or 1.0,
            "top_p": top_p,
        }

        try:
            text = self._model.chat(
                tokenizer=self._tokenizer,
                pixel_values=pixel_values,
                question=prompt,
                generation_config=gen_config,
                num_patches_list=num_patches_list,
            )
            return VLMResponse(text=text, provider=self.name)
        except Exception as e:  # noqa: BLE001
            log.warning(f"[VLM] chat fail: {type(e).__name__}: {e}")
            return VLMResponse(text="", finish_reason="error", provider=self.name)

    def unload(self) -> None:
        if self._model is None:
            return
        import torch
        del self._model
        del self._tokenizer
        self._model = None
        self._tokenizer = None
        torch.cuda.empty_cache()
        log.info("[VLM] unloaded")


# ─── Gemini implementation (API) ──────────────────────────────────────


class GeminiProvider:
    def __init__(self, model: str = "gemini-2.5-flash"):
        self.model = model
        self.name = f"gemini:{model}"
        self._client = None

    def _ensure(self) -> None:
        if self._client is not None:
            return
        from google import genai
        api_key = os.environ.get("GEMINI_API_KEY")
        if not api_key:
            raise RuntimeError(
                "GEMINI_API_KEY 누락 — .env.floorplan-ai 확인 후 source"
            )
        self._client = genai.Client(api_key=api_key)

    def is_ready(self) -> bool:
        return os.environ.get("GEMINI_API_KEY") is not None

    def chat(
        self,
        prompt: str,
        images: list[Image.Image],
        *,
        temperature: float = 0.5,
        top_p: float = 0.9,
        max_tokens: int = 1024,
    ) -> VLMResponse:
        self._ensure()
        from google.genai import types as gtypes

        contents: list[Any] = [*images, prompt]
        try:
            resp = self._client.models.generate_content(
                model=self.model,
                contents=contents,
                config=gtypes.GenerateContentConfig(
                    temperature=temperature,
                    top_p=top_p,
                    max_output_tokens=max_tokens,
                ),
            )
            text = resp.text or ""
            usage = {}
            meta = getattr(resp, "usage_metadata", None)
            if meta is not None:
                usage = {
                    "input_tokens": getattr(meta, "prompt_token_count", 0),
                    "output_tokens": getattr(meta, "candidates_token_count", 0),
                }
            return VLMResponse(text=text, provider=self.name, usage=usage)
        except Exception as e:  # noqa: BLE001
            log.warning(f"[Gemini:{self.model}] chat fail: {type(e).__name__}: {e}")
            return VLMResponse(text="", finish_reason="error", provider=self.name)

    def unload(self) -> None:
        # API client는 unload 없음
        pass


# ─── Factory ──────────────────────────────────────────────────────────


def get_provider(backend: str | None = None):
    backend = backend or os.environ.get("VLM_BACKEND", "internvl2")
    if backend == "internvl2":
        return InternVL2Provider()
    if backend == "gemini-pro":
        return GeminiProvider("gemini-2.5-pro")
    if backend == "gemini-flash":
        return GeminiProvider("gemini-2.5-flash")
    raise ValueError(f"Unknown VLM_BACKEND: {backend!r} — internvl2/gemini-pro/gemini-flash 중 하나")
