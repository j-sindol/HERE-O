# 5-18 E2E Visual Report

Lane: M5
Jira: S14P31A206-516
MR: !169 (https://lab.ssafy.com/s14-final/S14P31A206/-/merge_requests/169)
Goal: M5-5-18-POLYGON-POSTPROCESS-E2E-VISUAL

## Evidence type

Fixture-based. Production code path is exercised, but the real M4 model and OCR are not run.

- model_used: false (STR/SPA weights not present on the Worker host)
- ocr_used: false
- M4Pipeline.process direct: false
- pipeline_path: fixture(floorplan_polygon_v2) -> polygon_rectifier.refine_polygon_json()
  (same production function called by M4Pipeline.process)
- input_source: polygon_json_zone_sample.json
- production_kpi_claim: none

## Scenarios

| ID | Input | Vertex (before -> after) | Area before | Area after | Drift % | Verdict | Schema | rawPreview | Non-points | Keys added |
|---|---|---|---|---|---|---|---|---|---|
| A_canonical_sample | bedroom (region_0:spa:0) | 4 -> 4 | 8000.00 | 8000.00 | 0.0000% | noop_or_fallback | pass | pass | pass | none |
| B_synthetic_noisy_variant | bedroom (region_0:spa:0) | 8 -> 4 | 8085.65 | 7987.61 | 1.2125% | rectified | pass | pass | pass | none |

## Production payload contract (gate result)

- schemaVersion = floorplan_polygon_v2 preserved: pass (all scenarios)
- width and height preserved: pass (all scenarios)
- rawPreview preserved (no change): pass (all scenarios)
- zones[*] non-points fields preserved (id, label, source, confidence, rawClassName, rawClassId, regionId, matchedText, matchedAlias): pass (all zones)
- production payload runtime keys added (pointsOriginal / refineSource / rulesApplied / etc.): none

## SVG visual evidence

- before_after_e2e.svg (2742 bytes)
- Each scenario shows BEFORE on the left (red) and AFTER on the right (green). Vertex markers and zone id / rawClassName labels are included. Standalone SVG (no extra dependency) so it renders in browsers and IDE previews.

## Limitations and notes

- This is fixture-based evidence. The real M4 pipeline (input image -> STR/SPA -> OCR -> polygon_json -> rectifier) is not run.
- Real 8F SSAFY E2E remains deferred to 5-19 once the model host and 8F GT placeholder are in place. Per Semi-Master IMPL packet, 8F GT/SVG is soft / deferred and not a blocker for MR !169.
- The synthetic noisy variant (Scenario B) approximates the 1-3 pixel wiggling observed in 5-12 polygon_success records. It is illustrative only and is not a production KPI claim.
