"""Deterministic seed util — Python `hash()`는 process salt로 비결정성, sha256 사용."""

import hashlib
import random


def deterministic_int(request_id: str) -> int:
    """`request_id` → 32-bit unsigned int. process/OS 무관 결정성."""
    digest = hashlib.sha256(request_id.encode("utf-8")).digest()
    return int.from_bytes(digest[:4], "big", signed=False)


def seeded_rng(request_id: str) -> random.Random:
    """`request_id` → seeded `random.Random` instance."""
    return random.Random(deterministic_int(request_id))
