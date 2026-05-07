"""M6 visualize.py + KPI / report 산출물 테스트 (5-5a-p3 / S14P31A206-498).

scope: synthetic smoke evidence. supervised CSI 데이터 / M1·M3 학습 출력 의존
없음. KPI / model performance / best-model / MLflow Registry 주장 없음.
"""
from __future__ import annotations

import json
import xml.etree.ElementTree as ET

from ml.datasets.schema_input import LayoutConstraint
from ml.models.m6_layout import OUTPUT_BREAKDOWN_KEYS
from ml.models.m6_layout.visualize import (
    REPORTS_DIR,
    KpiSummary,
    kpi_to_json,
    kpi_to_markdown,
    render_from_request,
    write_synthetic_evidence,
)


# ─────────────────────────────────────────────────────────────────────
# 1. SVG 구조
# ─────────────────────────────────────────────────────────────────────


def _parse_svg(svg_text: str) -> ET.Element:
    """SVG 문자열 → 첫 줄(XML decl) 제거 후 parse."""
    # ET.fromstring 은 XML decl 가 root 가 아닌 prolog 로 들어와도 OK.
    return ET.fromstring(svg_text)


def test_svg_root_is_svg(make_request):
    svg, _kpi, _g, _r = render_from_request(
        make_request(n_nodes=3), fixture_id="t0"
    )
    root = _parse_svg(svg)
    # ET 의 tag 는 namespace prefix 형식: {http://www.w3.org/2000/svg}svg
    assert root.tag.endswith("svg")
    assert root.attrib.get("width", "").isdigit()
    assert root.attrib.get("height", "").isdigit()


def test_svg_contains_required_elements(make_request):
    svg, _kpi, _g, _r = render_from_request(
        make_request(n_nodes=4), fixture_id="t0"
    )
    # XML declaration 명시 (UTF-8)
    assert svg.startswith('<?xml version="1.0" encoding="UTF-8"?>')
    # 핵심 element 존재
    assert "<polygon " in svg
    assert "<circle " in svg
    assert "<text " in svg
    # 노드 group + 범례
    assert 'id="rooms"' in svg
    assert 'id="nodes"' in svg
    assert 'id="legend"' in svg
    # smoke claim 명시
    assert "synthetic smoke evidence" in svg
    assert "no supervised CSI claim" in svg
    assert 'data-m6-algo="rule_based"' in svg


def test_svg_node_count_matches_recommendations(make_request):
    n = 4
    svg, _kpi, _g, rec = render_from_request(
        make_request(n_nodes=n), fixture_id="t0"
    )
    # circle 은 노드 마커 N개 (legend 에는 circle 없음)
    assert svg.count('<circle ') == n
    assert len(rec.recommendations) == n


def test_svg_polygon_count_matches_rooms(make_request):
    svg, _kpi, geom, _r = render_from_request(
        make_request(n_nodes=3), fixture_id="t0"
    )
    # polygon 은 room 수 만큼 (synthetic_3room → 3개)
    assert svg.count('<polygon ') == len(geom.rooms)


# ─────────────────────────────────────────────────────────────────────
# 2. Determinism
# ─────────────────────────────────────────────────────────────────────


def test_svg_deterministic_repeated_calls(make_request):
    s1, _, _, _ = render_from_request(make_request(n_nodes=3), fixture_id="d0")
    s2, _, _, _ = render_from_request(make_request(n_nodes=3), fixture_id="d0")
    assert s1 == s2


def test_kpi_json_deterministic(make_request):
    _, k1, _, _ = render_from_request(make_request(n_nodes=3), fixture_id="d0")
    _, k2, _, _ = render_from_request(make_request(n_nodes=3), fixture_id="d0")
    assert kpi_to_json(k1) == kpi_to_json(k2)


def test_kpi_md_deterministic(make_request):
    _, k1, _, _ = render_from_request(make_request(n_nodes=3), fixture_id="d0")
    _, k2, _, _ = render_from_request(make_request(n_nodes=3), fixture_id="d0")
    assert kpi_to_markdown(k1) == kpi_to_markdown(k2)


# ─────────────────────────────────────────────────────────────────────
# 3. KPI schema + 값 invariant
# ─────────────────────────────────────────────────────────────────────


def test_kpi_breakdown_keys_exact(make_request):
    _, kpi, _, _ = render_from_request(make_request(n_nodes=3), fixture_id="t0")
    assert set(kpi.overall_score_breakdown.keys()) == set(OUTPUT_BREAKDOWN_KEYS)


def test_kpi_invariants(make_request):
    _, kpi, _, _ = render_from_request(make_request(n_nodes=3), fixture_id="t0")
    assert isinstance(kpi, KpiSummary)
    assert kpi.algorithm_used == "rule_based"
    assert kpi.claim_policy == "rule/optimization smoke, no supervised CSI claim"
    assert 0.0 <= kpi.overall_score <= 1.0
    assert kpi.n_nodes_requested == kpi.n_recommended == 3
    assert kpi.spacing_violation_count == 0
    assert kpi.rooms_total >= 1
    assert 0.0 <= kpi.coverage_ratio <= 1.0


def test_kpi_json_is_valid_json(make_request):
    _, kpi, _, _ = render_from_request(make_request(n_nodes=4), fixture_id="t0")
    js = kpi_to_json(kpi)
    parsed = json.loads(js)
    assert parsed["algorithm_used"] == "rule_based"
    assert "claim_policy" in parsed
    assert set(parsed["overall_score_breakdown"].keys()) == set(OUTPUT_BREAKDOWN_KEYS)
    # JSON 정렬 키
    keys = list(parsed.keys())
    assert keys == sorted(keys)


def test_kpi_md_contains_smoke_claim(make_request):
    _, kpi, _, _ = render_from_request(make_request(n_nodes=3), fixture_id="t0")
    md = kpi_to_markdown(kpi)
    assert "rule/optimization smoke" in md
    assert "no supervised CSI claim" in md
    assert "supervised CSI training data" in md
    assert "M1·M3 학습 출력에 의존하지 않는다" in md


def test_kpi_n1_edge_no_pairwise(make_request):
    _, kpi, _, _ = render_from_request(make_request(n_nodes=1), fixture_id="t0")
    assert kpi.spacing_min_pairwise_m is None
    assert kpi.pairwise_cv is None
    assert kpi.spacing_violation_count == 0


# ─────────────────────────────────────────────────────────────────────
# 4. write_synthetic_evidence — 파일 출력 + 결정론
# ─────────────────────────────────────────────────────────────────────


def test_write_synthetic_evidence_creates_three_files(make_request, tmp_path):
    out = tmp_path / "reports"
    paths = write_synthetic_evidence(
        make_request(n_nodes=3),
        out_dir=out,
        fixture_id="t0",
        svg_basename="viz_t0.svg",
        kpi_basename="kpi_t0.md",
    )
    assert set(paths.keys()) == {"svg", "kpi_md", "kpi_json"}
    for p in paths.values():
        assert p.exists()
        assert p.stat().st_size > 0


def test_write_synthetic_evidence_byte_identical_repeated(make_request, tmp_path):
    out1 = tmp_path / "r1"
    out2 = tmp_path / "r2"
    write_synthetic_evidence(make_request(n_nodes=3), out_dir=out1, fixture_id="d")
    write_synthetic_evidence(make_request(n_nodes=3), out_dir=out2, fixture_id="d")
    for fname in ("viz_d.svg", "kpi_summary.md", "kpi_summary.json"):
        b1 = (out1 / fname).read_bytes()
        b2 = (out2 / fname).read_bytes()
        assert b1 == b2, f"{fname} not byte-identical"


# ─────────────────────────────────────────────────────────────────────
# 5. committed evidence 파일 (DoD §4)
# ─────────────────────────────────────────────────────────────────────


def test_committed_evidence_files_exist():
    """DoD: ai/ml/models/m6_layout/reports/ 의 결정론 산출물이 존재해야 한다."""
    assert REPORTS_DIR.exists()
    assert (REPORTS_DIR / "viz_S0_synthetic.svg").exists()
    assert (REPORTS_DIR / "kpi_summary.md").exists()
    assert (REPORTS_DIR / "kpi_summary.json").exists()


def test_committed_evidence_kpi_json_schema():
    """committed JSON 의 schema 검증 — 키 / claim policy / breakdown."""
    p = REPORTS_DIR / "kpi_summary.json"
    data = json.loads(p.read_text(encoding="utf-8"))
    assert data["algorithm_used"] == "rule_based"
    assert data["claim_policy"] == "rule/optimization smoke, no supervised CSI claim"
    assert set(data["overall_score_breakdown"].keys()) == set(OUTPUT_BREAKDOWN_KEYS)
    assert 0.0 <= float(data["overall_score"]) <= 1.0
    assert data["spacing_violation_count"] == 0
    # JSON deterministic — sort_keys 적용 시 키 정렬 보장
    keys = list(data.keys())
    assert keys == sorted(keys)


def test_committed_evidence_md_contains_smoke_claim():
    """committed MD 의 smoke claim 명시 검증 (DoD §4)."""
    md = (REPORTS_DIR / "kpi_summary.md").read_text(encoding="utf-8")
    assert "rule/optimization smoke" in md
    assert "no supervised CSI claim" in md
    assert "production KPI" in md


def test_committed_evidence_svg_well_formed():
    """committed SVG 가 유효 XML 이고 핵심 element 가 있어야 한다."""
    svg = (REPORTS_DIR / "viz_S0_synthetic.svg").read_text(encoding="utf-8")
    root = ET.fromstring(svg)
    assert root.tag.endswith("svg")
    assert "synthetic smoke evidence" in svg
    assert "<polygon " in svg
    assert "<circle " in svg


def test_committed_evidence_regenerates_byte_identical(synthetic_3room_dict, tmp_path):
    """committed SVG/JSON 을 재생성했을 때 byte-identical 인지 회귀 검증."""
    from ml.datasets.schema_input import LayoutRecommendationRequest

    req = LayoutRecommendationRequest(
        request_id="evidence-S0",
        building_id="evidence-bldg",
        floor_number=1,
        polygon_json=synthetic_3room_dict,
        n_nodes=4,
        constraint=None,
        algorithm="rule_based",
    )
    write_synthetic_evidence(
        req,
        out_dir=tmp_path,
        fixture_id="S0_synthetic",
        svg_basename="viz_S0_synthetic.svg",
    )
    for fname in ("viz_S0_synthetic.svg", "kpi_summary.md", "kpi_summary.json"):
        committed = (REPORTS_DIR / fname).read_bytes()
        regen = (tmp_path / fname).read_bytes()
        assert committed == regen, (
            f"{fname} drift — committed evidence should be regeneratable byte-identically. "
            f"len committed={len(committed)} regen={len(regen)}"
        )


# ─────────────────────────────────────────────────────────────────────
# 6. constraint / 다양한 입력 smoke
# ─────────────────────────────────────────────────────────────────────


def test_render_with_constraint_runs(make_request):
    c = LayoutConstraint(must_include_rooms=["bedroom"], min_distance_m=2.0)
    svg, kpi, _, _ = render_from_request(
        make_request(n_nodes=2, constraint=c), fixture_id="t0"
    )
    assert svg.startswith("<?xml")
    # constraint.min_distance_m 은 default 1.5 추정 (write_synthetic_evidence 가 None 분기)
    # render_from_request 는 request.constraint 기반 — 2.0 그대로 사용
    assert kpi.spacing_min_distance_m == 2.0
    assert _ is not None  # noqa: B018  (지오메트리/rec 사용 회피용 silence)


def test_n1_svg_renders_single_node(make_request):
    svg, _, _, rec = render_from_request(make_request(n_nodes=1), fixture_id="t0")
    assert len(rec.recommendations) == 1
    assert svg.count('<circle ') == 1
