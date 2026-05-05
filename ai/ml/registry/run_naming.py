"""MLflow Run 명명 규칙 builder/validator.

decisions/07 §6 (M7-F): {model}_{date}_{family}_{regime}_{data}_{trial}
예시: M1_2026-05-08_lightgbm_from-scratch_mock_v1
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime
from typing import ClassVar

MODEL_PATTERN = re.compile(r"^M[1-7]$")
SEGMENT_PATTERN = re.compile(r"^[a-z][a-z0-9-]*$")
TRIAL_PATTERN = re.compile(r"^v\d+$")
DATE_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}$")


@dataclass(frozen=True)
class RunName:
    model: str
    date: str
    family: str
    regime: str
    data: str
    trial: str

    PATTERN: ClassVar[re.Pattern] = re.compile(
        r"^(?P<model>M[1-7])"
        r"_(?P<date>\d{4}-\d{2}-\d{2})"
        r"_(?P<family>[a-z][a-z0-9-]*)"
        r"_(?P<regime>[a-z][a-z0-9-]*)"
        r"_(?P<data>[a-z][a-z0-9-]*)"
        r"_(?P<trial>v\d+)$"
    )

    @classmethod
    def build(
        cls,
        model: str,
        family: str,
        regime: str,
        data: str,
        trial: int,
        run_date: date | None = None,
    ) -> "RunName":
        d = (run_date or datetime.now().date()).strftime("%Y-%m-%d")
        rn = cls(
            model=model,
            date=d,
            family=family,
            regime=regime,
            data=data,
            trial=f"v{trial}",
        )
        rn.validate()
        return rn

    @classmethod
    def parse(cls, name: str) -> "RunName":
        m = cls.PATTERN.match(name)
        if not m:
            raise ValueError(f"Invalid run name: {name!r}")
        rn = cls(**m.groupdict())
        rn.validate()
        return rn

    def validate(self) -> None:
        if not MODEL_PATTERN.match(self.model):
            raise ValueError(f"model must match M[1-7], got {self.model!r}")
        if not DATE_PATTERN.match(self.date):
            raise ValueError(f"date must be YYYY-MM-DD, got {self.date!r}")
        try:
            datetime.strptime(self.date, "%Y-%m-%d")
        except ValueError as exc:
            raise ValueError(
                f"date must be valid calendar date, got {self.date!r}"
            ) from exc
        for fld in ("family", "regime", "data"):
            v = getattr(self, fld)
            if not SEGMENT_PATTERN.match(v):
                raise ValueError(
                    f"{fld} must match {SEGMENT_PATTERN.pattern}, got {v!r}"
                )
        if not TRIAL_PATTERN.match(self.trial):
            raise ValueError(f"trial must match v<int>, got {self.trial!r}")

    def __str__(self) -> str:
        return f"{self.model}_{self.date}_{self.family}_{self.regime}_{self.data}_{self.trial}"


def is_valid(name: str) -> bool:
    try:
        RunName.parse(name)
        return True
    except ValueError:
        return False
