"""5-13 (S14P31A206-490) — OCR 텍스트 분류 + alias 매칭.

PaddleOCR이 도면에서 추출하는 토큰은 다음 4종 + 기타로 분류한다.

  ROOM_LABEL : 공간명 (`강의장`, `LOUNGE`, `EPS`)
  DIMENSION  : 순수 치수 숫자 (`1,700`, `9,490`, `16.276`)
  AREA       : 면적/좌석 단위 (`75석`, `30㎡`, `12평`)
  META       : 마감재·층 표기 등 (`FL: ±0`, `CARPET TILE`, `FRAME`)
  OTHER      : 나머지

매칭 사전(`ai/ml/configs/spa_label_aliases.yaml`)은 두 카테고리로 분리한다.

  substring  : 한글 + 영문 ≥ 3자. case-insensitive substring 매칭
  word_token : 짧은 영문(≤ 2자) / ambiguous 토큰. word-boundary exact 매칭만

이렇게 하면 `ABCEVDEF` 같은 임의 토큰에 `EV`가 substring 매칭되는 overmatch 를 차단한다.
짧은 영문은 명시적으로 word token list 에 두고 정확 매칭만 허용한다.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any

import yaml


# ─────────────────────────────────────────────────────────────────────────────
# 1. 분류 enum
# ─────────────────────────────────────────────────────────────────────────────


class TextClass(str, Enum):
    """OCR 토큰 분류 결과."""
    ROOM_LABEL = "room_label"
    DIMENSION  = "dimension"
    AREA       = "area"
    META       = "meta"
    OTHER      = "other"


# ─────────────────────────────────────────────────────────────────────────────
# 2. alias 사전 데이터 모델
# ─────────────────────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class AliasMap:
    """ocr_text → semantic class 매핑 사전.

    substring  : {class_name: [한글/영문3자+ alias, ...]}
    word_token : {class_name: [짧은 영문 토큰(대문자/소문자 무관), ...]}
    """
    substring: dict[str, list[str]] = field(default_factory=dict)
    word_token: dict[str, list[str]] = field(default_factory=dict)

    @classmethod
    def empty(cls) -> "AliasMap":
        return cls(substring={}, word_token={})

    def is_empty(self) -> bool:
        return not self.substring and not self.word_token


def _clean_alias_section(raw_section: object) -> dict[str, list[str]]:
    """yaml 한 섹션(`substring` / `word_token`) 을 정형화한다.

    방어 정책:
      - 섹션 자체가 dict 가 아니면 {} 반환 (없거나 잘못된 형식)
      - alias 값이 list 가 아니면 해당 class 는 빈 list 로 skip.
        특히 yaml `lecture_room: 강의장` (scalar string) 가 들어왔을 때
        Python 이 string 을 iterable 로 펼쳐 `["강","의","장"]` 같은
        한 글자 alias 가 만들어지는 false-positive 매칭을 차단한다.
      - list 안 item 은 None 제외, str/int/float 만 str 캐스팅, 빈 토큰 제거.
    """
    if not isinstance(raw_section, dict):
        return {}
    out: dict[str, list[str]] = {}
    for cls_name, value in raw_section.items():
        if not isinstance(value, list):
            out[str(cls_name)] = []
            continue
        cleaned: list[str] = []
        for item in value:
            if item is None:
                continue
            if not isinstance(item, (str, int, float)):
                continue
            s = str(item).strip()
            if s:
                cleaned.append(s)
        out[str(cls_name)] = cleaned
    return out


def load_alias_map(yaml_path: str | Path) -> AliasMap:
    """yaml → AliasMap. 파일 없거나 비어있으면 empty 반환 (no-op fallback)."""
    p = Path(yaml_path)
    if not p.exists():
        return AliasMap.empty()
    raw: Any = yaml.safe_load(p.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        return AliasMap.empty()
    return AliasMap(
        substring=_clean_alias_section(raw.get("substring")),
        word_token=_clean_alias_section(raw.get("word_token")),
    )


# ─────────────────────────────────────────────────────────────────────────────
# 3. 분류 패턴
# ─────────────────────────────────────────────────────────────────────────────


# 순수 치수: 숫자 + ',' '.' 공백만 (예: "1,700", "9,490", "16.276")
_PURE_DIM_PATTERN = re.compile(r"^[\d,.\s]+$")

# 순수 면적/좌석: 숫자 + (석|㎡|m2|평) 만으로 끝나는 토큰 (예: "75석", "30㎡", "12평")
# `강의장 #1 75석` 같은 라인은 매칭 X — fullmatch 사용
_PURE_AREA_PATTERN = re.compile(r"^[\d,.\s]+(석|㎡|m2|평)$", re.IGNORECASE)

# 메타: 마감재·층 표기. 해당 키워드가 line 어디든 있으면 META
_META_PATTERN = re.compile(
    r"FL\s*[:±+\-]|CARPET|TILE|FRAME|FINISH",
    re.IGNORECASE,
)

# 영문/숫자/한글 단어 추출 (word-boundary token)
_WORD_PATTERN = re.compile(r"[A-Za-z가-힣]+", re.UNICODE)


# ─────────────────────────────────────────────────────────────────────────────
# 4. 정규화 + 분류
# ─────────────────────────────────────────────────────────────────────────────


def normalize_ocr_text(text: str) -> str:
    """NFKC + whitespace squeeze + strip.

    `LOUNGE`, `Ｌｏｕｎｇｅ`, `lounge` 같은 폭/케이스 변형을 정규화 비교에 가깝게.
    """
    if not text:
        return ""
    t = unicodedata.normalize("NFKC", text)
    t = re.sub(r"\s+", " ", t).strip()
    return t


def _extract_word_tokens_lower(text: str) -> set[str]:
    """단어 단위 토큰 (영문/한글) 소문자 set."""
    return {m.group(0).lower() for m in _WORD_PATTERN.finditer(text)}


def match_aliases(text: str, alias_map: AliasMap) -> list[tuple[str, str, int]]:
    """alias 매칭 후보 반환.

    반환 list[tuple[class_name, matched_alias, alias_len]] — 가능한 모든 후보.
    호출자가 specificity (alias_len) + ocr_conf 로 정렬·선택한다.

    매칭 규칙:
      substring  : `alias.lower() in text.lower()`
      word_token : `alias.lower() in word_tokens(text)`  (경계 강제)
    """
    if not text or alias_map.is_empty():
        return []

    out: list[tuple[str, str, int]] = []
    t = normalize_ocr_text(text)
    t_lower = t.lower()
    tokens = _extract_word_tokens_lower(t)

    for cls, aliases in alias_map.substring.items():
        for a in aliases:
            if not a:
                continue
            if a.lower() in t_lower:
                out.append((cls, a, len(a)))

    for cls, aliases in alias_map.word_token.items():
        for a in aliases:
            if not a:
                continue
            if a.lower() in tokens:
                out.append((cls, a, len(a)))

    return out


def classify_text(text: str, alias_map: AliasMap) -> TextClass:
    """단일 OCR 토큰 분류.

    우선순위 (위→아래 매칭 시 그 클래스로 확정):
      1. PURE_AREA  → AREA   (예: `75석`, `30㎡`)
      2. PURE_DIM   → DIMENSION (예: `1,700`)
      3. alias 매칭 → ROOM_LABEL (`강의장`, `LOUNGE`, `EPS` 등)
      4. META 패턴  → META   (`FL: ±0`, `CARPET TILE`)
      5. otherwise → OTHER

    핵심: `강의장 #1 75석` 같은 line은 (1)/(2) 의 fullmatch 에 걸리지 않으므로
          (3) alias substring 매칭으로 ROOM_LABEL 잡힌다 — `75석` 이 들어있어도 라벨 보존.
    """
    t = normalize_ocr_text(text)
    if not t:
        return TextClass.OTHER

    if _PURE_AREA_PATTERN.fullmatch(t):
        return TextClass.AREA
    if _PURE_DIM_PATTERN.fullmatch(t):
        return TextClass.DIMENSION

    if match_aliases(t, alias_map):
        return TextClass.ROOM_LABEL

    if _META_PATTERN.search(t):
        return TextClass.META

    return TextClass.OTHER


# ─────────────────────────────────────────────────────────────────────────────
# 5. 일괄 분류 helper
# ─────────────────────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class ClassifiedToken:
    """OCR 토큰 + 분류 결과 + center 좌표 (geometry score 계산용)."""
    text: str
    cls: TextClass
    confidence: float
    center: tuple[float, float]   # bbox 중심 (x, y)
    bbox_quad: list[list[float]]  # 원본 bbox quad


def _bbox_center(bbox_quad: list[list[float]]) -> tuple[float, float]:
    """4점 quad → 중심 (x, y) (단순 평균)."""
    if not bbox_quad:
        return (0.0, 0.0)
    xs = [p[0] for p in bbox_quad]
    ys = [p[1] for p in bbox_quad]
    return (sum(xs) / len(xs), sum(ys) / len(ys))


def classify_ocr_entries(
    ocr_entries: list,                # list[OCRRawEntry] — duck-typed (text/bbox/confidence)
    alias_map: AliasMap,
) -> list[ClassifiedToken]:
    """OCR entry list → ClassifiedToken list.

    OCRRawEntry import 의존성 회피를 위해 duck typing — text/bbox/confidence 속성만 요구.
    """
    out: list[ClassifiedToken] = []
    for ot in ocr_entries:
        text = getattr(ot, "text", "") or ""
        bbox = getattr(ot, "bbox", None) or []
        conf = float(getattr(ot, "confidence", 0.0) or 0.0)
        cls = classify_text(text, alias_map)
        out.append(ClassifiedToken(
            text=text,
            cls=cls,
            confidence=conf,
            center=_bbox_center(bbox),
            bbox_quad=bbox,
        ))
    return out
