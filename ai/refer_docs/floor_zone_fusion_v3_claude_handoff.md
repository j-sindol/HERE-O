# FLOOR Zone Fusion V4 Handoff

## 목적

층도면(FLOOR)에서 구역 나누기를 개선한다.

- `OpenCV/component` 결과는 큰 영역 분할 기준으로 사용
- `polygon/rule-based` 결과는 작은 방, 누락 영역, 보조 분할 근거로 사용
- 최종 결과는 `zoneId + polygon` 계약을 유지한다
- FE에서는 필요 시 `PNG + zone index overlay`로 hover/click을 처리할 수 있게 한다

대상 이미지는 `Frame 2`, `Frame 5`만 본다.

## 현재 방향

현재 fusion 목표는 아래와 같다.

1. `OpenCV`와 `polygon`이 같은 공간을 가리키면 공통 영역으로 판단한다.
2. 공통 영역에서는 더 촘촘하고 과대분할이 적은 쪽을 우선한다.
3. `OpenCV` 큰 영역 하나 안에 `polygon` 작은 방 여러 개가 있으면, 그 작은 방들을 별도 zone으로 carve-out 한다.
4. `polygon`에는 있는데 `OpenCV`에는 없는 독립 공간은 supplement zone으로 추가한다.
5. 겹치는 픽셀은 한쪽 zone에만 속하게 정리한다.

## 현재 산출물

Fusion 결과는 다음 경로에 저장한다.

- `ai/test/opencv_results_fusion_v4`

각 프레임 폴더에는 아래 결과가 있다.

- `compare_polygon_opencv_fusion.png`
- `fusion_overlay.png`
- `fusion_zone_only.png`
- `fusion_polygon_fill.png`
- `fusion_polygon_outline.png`
- `fusion_zone_index.png`
- `fusion_zone_index_map.json`
- `fusion_result.json`
- `01_structural_mask.png`
- `02_separator_mask.png`
- `03_footprint_mask.png`
- `04_free_space.png`
- `05_overlay.png`

## 핵심 코드

- fusion 실험: `ai/test/fuse_floorplan_zones.py`
- OpenCV 실험: `ai/test/opencv_floorplan_experiment.py`
- 기존 rule-based candidate: `ai/ml/serve/m5/stage1c_space_candidates.py`

## 이번 v4에서 확인한 것

1. `Frame 2`
   - OpenCV host 하나에 겹친 polygon 여러 개를 순회하며 작은 polygon/rule 영역을 먼저 떼도록 변경
   - 공통영역에서 작은 쪽을 우선 반영한 뒤 남은 host를 유지
   - 남은 polygon residual을 2차 패스로 다시 candidate queue에 넣도록 변경
   - 결과적으로 `fused_zone_count = 20`

2. `Frame 5`
   - OpenCV가 잘 나눈 상단 큰 구역은 유지
   - polygon residual이 실제로 한 번 supplement 되는지 확인
   - 결과적으로 `fused_zone_count = 15`
   - `rule_polygon_supplement` 1개가 처음으로 추가됨
   - 다만 `staff only`류 작은 실은 여전히 candidate 생성 단계 부족 가능성이 큼

## FE 전달 포인트

추가 문서:

- `ai/refer_docs/floor_zone_pixel_overlay_handoff.md`

핵심:

- FE는 `polygon` 계약을 유지할 수 있다.
- 동시에 `fusion_zone_index.png` + `fusion_zone_index_map.json`으로 pixel hover/click도 구현 가능하다.
- 좌표계는 일반 이미지 좌표계와 동일하게 `좌상단 (0,0)` 기준이다.

## 현재 로직 변화 요약

`ai/test/fuse_floorplan_zones.py`에서 바뀐 핵심은 아래와 같다.

1. `best_rule 하나`만 선택하던 흐름을 약화
2. `OpenCV 1개 vs polygon/rule 여러 개`를 순회
3. 더 작은 polygon/rule mask를 먼저 후보로 채택
4. 채택 후 host(OpenCV)에서 해당 mask를 제거
5. 이후 polygon/rule residual을 다시 순회하며 빈 공간에 supplement 추가

현재 source 예시:

- `opencv_primary`
- `rule_smaller_preferred`
- `pre_split_rule_room`
- `rule_small_polygon_supplement`
- `rule_supplement_missing`
- `rule_polygon_supplement`

## 남은 리스크

- `Frame 5`의 일부 작은 실은 fusion만으로는 부족할 수 있다.
- 이 경우 `stage1c_space_candidates.py`에서 small-room candidate split을 먼저 강화해야 한다.
