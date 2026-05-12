"""M5 prompt templates — VLM (InternVL2) + Gemini.

각 prompt는 한 zone 단위. 도면 전체 이미지 + zone bbox 강조 + base 라벨/polygon.
"""
from __future__ import annotations

# SPA 13 클래스 (모델 원본 라벨)
SPA_CLASS_SET = (
    "multipurpose elevator_hall stairs living_room bedroom kitchen entrance "
    "balcony bathroom utility dressroom other elevator"
).split()

# 한국 도면에서 자주 쓰는 semantic 라벨 (확장 가능)
SEMANTIC_LABEL_SET = SPA_CLASS_SET + [
    "lecture_room", "seminar_room", "lounge", "office", "warehouse",
    "machine_room", "lobby", "corridor", "eps", "pps", "trash_room",
]


def _zone_summary(zone: dict) -> str:
    pts = zone.get("points") or []
    return (
        f"  zone_id    : {zone.get('id')}\n"
        f"  base_label : {zone.get('label')}\n"
        f"  rawClassName: {zone.get('rawClassName')}\n"
        f"  source     : {zone.get('source')}\n"
        f"  confidence : {zone.get('confidence')}\n"
        f"  matchedText: {zone.get('matchedText')}\n"
        f"  matchedAlias: {zone.get('matchedAlias')}\n"
        f"  vertex_count: {len(pts)}\n"
    )


def build_vlm_prompt(zone: dict, image_size: tuple[int, int]) -> str:
    """InternVL2-26B-AWQ chat prompt (한 zone당)."""
    w, h = image_size
    return f"""<image>
당신은 한국 건축 도면 분석 전문가입니다. 위 도면 이미지를 보고
다음 zone(공간)의 라벨이 정확한지 판단하세요.

도면 크기: {w} x {h} px

[이 zone의 1차 분석 결과]
{_zone_summary(zone)}

[가능한 라벨 목록]
{', '.join(SEMANTIC_LABEL_SET)}

[Task]
1. 위 zone에 대해 base_label이 정확한지 판단하라.
2. 정확하다면 base_label을 그대로 채택, 부정확하다면 더 적절한 라벨을 제안하라.
3. polygon이 적절한지 판단 (vertex 수, 도면 윤곽 일치 여부).

[출력 — 반드시 다음 JSON 형식만 (다른 텍스트 X)]
{{
  "label_proposal": {{
    "label": "<목록 중 하나>",
    "confidence": <0.0~1.0>,
    "reasoning_kr": "<짧은 한국어 근거>"
  }},
  "polygon_proposal": {{
    "verdict": "keep_base" | "needs_refinement",
    "confidence": <0.0~1.0>,
    "reasoning_kr": "<짧은 한국어 근거>"
  }}
}}"""


# ─── Whole-image segmentation prompt (Stage 1c) ─────────────────────────


def build_whole_image_seg_prompt(image_size: tuple[int, int], has_fewshot: bool) -> str:
    """VLM whole-image segmentation prompt.

    has_fewshot=True: 첫 이미지가 정답 예시, 두 번째가 입력 도면.
    has_fewshot=False: 단일 입력 도면.
    """
    w, h = image_size
    if has_fewshot:
        intro = (
            "<image>\n"
            "이건 같은 종류 도면의 정답 라벨링 예시이다. 색깔로 구분된 영역과 한국어 라벨 패턴을 학습하라.\n"
            "각 색깔 영역은 하나의 의미적 zone (강의실/라운지/화장실 등)이고, "
            "여러 작은 객체(책상·의자 등)가 안에 있어도 통째로 한 zone으로 본다.\n\n"
            "<image>\n"
            f"위 패턴대로 이 도면의 주요 zones를 추출하라. (도면 크기: {w} x {h} px)\n"
        )
    else:
        intro = (
            "<image>\n"
            f"한국 건축 도면이다 (크기: {w} x {h} px). 주요 zones를 추출하라.\n"
        )

    return intro + """
[규칙]
- 큰 의미 단위로만 분할하라. 책상 격자나 가구로 인해 같은 방이 여러 zone으로 쪼개지면 안 됨.
- 각 zone은 하나의 사용 목적(강의실/라운지/화장실/계단/엘리베이터홀 등)을 가진다.
- 8층 강의장 도면이면 보통 6~10개 zone (강의실 2~3개 + 라운지 + 화장실 + 엘리베이터홀 + 계단 등).
- bbox는 입력 도면(마지막 이미지) 좌표계, [x_min, y_min, x_max, y_max] (px 단위).
- 한국어 라벨 우선 사용.

[가능한 라벨 (한국어)]
강의실, 라운지, 노트북보관함, 화장실, 엘리베이터홀, 계단, 사무실, 복도, 기계실, 창고, 현관, 기타

[출력 — 반드시 다음 JSON만 (다른 텍스트, 코드블록 X)]
{
  "zones": [
    {
      "label": "강의실",
      "bbox": [x_min, y_min, x_max, y_max],
      "reasoning_kr": "책상 격자 배열 + '강의장 #1 75석' 텍스트"
    }
  ]
}"""


def build_gemini_prompt(
    zone: dict,
    vlm_aggregated: dict,
    image_size: tuple[int, int],
) -> str:
    """Gemini 2.5 Pro verifier prompt — 한 zone당.

    base + VLM 5-pass 집계 결과를 보고 verdict.
    """
    w, h = image_size
    return f"""당신은 한국 건축 도면 분석 검증자입니다. 첨부된 도면 이미지와
1차/2차 분석 결과를 보고 어느 쪽이 더 정확한지 판단하세요.

도면 크기: {w} x {h} px

[1차 분석 (기존 OCR + segmentation)]
{_zone_summary(zone)}

[2차 분석 (VLM InternVL2-26B 5-pass 집계)]
  proposed_label    : {vlm_aggregated['label']['value']}
  confidence_avg    : {vlm_aggregated['label']['confidence_avg']:.3f}
  agreement_5pass   : {vlm_aggregated['label']['agreement_5pass']:.3f}
  alternatives_seen : {vlm_aggregated['label'].get('alternatives_seen', [])}
  polygon_verdict   : {vlm_aggregated['polygon']['verdict']}

[Task]
- VLM의 라벨 제안에 동의하는가? (agree / disagree)
- disagree면 어떤 라벨이 맞나?
- VLM의 polygon verdict에 동의하는가?

[가능한 라벨 목록]
{', '.join(SEMANTIC_LABEL_SET)}

[출력 — 반드시 다음 JSON schema (response_schema로 강제됨)]
{{
  "label_review": {{
    "verdict": "agree" | "disagree",
    "confidence": <0.0~1.0>,
    "alt_proposal": <라벨 또는 null>,
    "reasoning_kr": "<짧은 한국어 근거>"
  }},
  "polygon_review": {{
    "verdict": "agree" | "disagree",
    "confidence": <0.0~1.0>,
    "reasoning_kr": "<짧은 한국어 근거>"
  }}
}}"""
