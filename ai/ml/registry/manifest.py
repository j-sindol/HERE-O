"""Registry manifest.json — 모델별 active version + history 추적.

archive_policy.promote_to_active 가 의존. {model_name}.modelcard.md 생성에 입력.
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path


@dataclass
class VersionEntry:
    version: str
    status: str  # Production | Staging | Archived
    promoted_at: str  # ISO-8601 UTC
    metrics: dict[str, float]
    run_id: str | None = None
    archived_at: str | None = None
    note: str | None = None


@dataclass
class Manifest:
    model_name: str
    active_version: str | None
    history: list[VersionEntry] = field(default_factory=list)

    def get(self, version: str | None) -> VersionEntry | None:
        if version is None:
            return None
        for h in self.history:
            if h.version == version:
                return h
        return None

    def to_dict(self) -> dict:
        return {
            "model_name": self.model_name,
            "active_version": self.active_version,
            "history": [asdict(h) for h in self.history],
        }

    @classmethod
    def from_dict(cls, d: dict) -> "Manifest":
        return cls(
            model_name=d["model_name"],
            active_version=d.get("active_version"),
            history=[VersionEntry(**h) for h in d.get("history", [])],
        )

    @classmethod
    def load(cls, path: Path) -> "Manifest":
        if not path.exists():
            raise FileNotFoundError(path)
        return cls.from_dict(json.loads(path.read_text(encoding="utf-8")))

    @classmethod
    def load_or_create(cls, path: Path, model_name: str) -> "Manifest":
        if path.exists():
            return cls.load(path)
        return cls(model_name=model_name, active_version=None, history=[])

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(self.to_dict(), indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
