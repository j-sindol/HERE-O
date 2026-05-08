# 5-18 Polygon Rectification — Area Drift Evidence

Source: synthetic noisy rectangle fixtures. **Synthetic — production KPI 가 아니다**.

Jira: S14P31A206-516
Goal: M5-5-18-POLYGON-POSTPROCESS-IMPL

| Fixture | Zone | Vertex (before→after) | Area before | Area after | Drift % | Source | Note |
|---|---|---|---|---|---|---|---|
| polygon_json_noisy_rectangle.json | region_0:spa:0 | 17 → 4 | 35857.40 | 35626.50 | 0.644% | rectified | rectified — wiggling 1~3px → 4 vertex 정사각형 |
| polygon_json_noisy_rectangle_self_intersect.json | region_0:spa:0 | 4 → 4 | 0.00 | 0.00 | 0.000% | fallback/noop | fallback — hourglass self-intersection |
| polygon_json_noisy_rectangle_area_drift.json | region_0:spa:0 | 4 → 4 | 80.00 | 80.00 | 0.000% | fallback/noop | fallback — 매우 얇은 사각형 (drift_max=0.001) |

## Notes

- 본 evidence 는 synthetic 입력 기반. KPI 주장 대상 아님.
- Production polygon_json 출력에 신규 키 추가 0 (`pointsOriginal` / `refineSource` / `rulesApplied` 등).
- 8F SSAFY 도면 evidence 는 5-19 진입 시 GT placeholder 채워진 후 별도 산출 (soft / deferred).
- Production payload schema 는 `floorplan_polygon_v2` 그대로 유지.
