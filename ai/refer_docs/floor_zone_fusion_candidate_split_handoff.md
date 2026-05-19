# FLOOR Zone Fusion Candidate-Split Handoff

## 목표

층도면 `Frame 2`, `Frame 5`를 기준으로 다음을 만족하는 fusion 방식을 찾는 중입니다.

1. 큰 구역 분할은 `OpenCV/component` 결과를 최대한 활용
2. `polygon/rule-based`가 가진 작은 방, 결손 구역은 적극 보강
3. 같은 영역을 양쪽이 모두 가지면 `공통 영역` 또는 `더 작은 쪽`을 우선 고려
4. FE는 최종적으로 `zoneId` 단위 hover/click 이 가능해야 함

## 현재 파일

- 실험/fusion 코드:
  - `ai/test/fuse_floorplan_zones.py`
- OpenCV 실험 기반:
  - `ai/test/opencv_floorplan_experiment.py`
- 운영 rule-based 기준:
  - `ai/ml/serve/m5/stage1c_space_candidates.py`

## 현재 산출 위치

- `ai/test/opencv_results_fusion_v2/Frame 2`
- `ai/test/opencv_results_fusion_v2/Frame 5`
- 요약:
  - `ai/test/opencv_results_fusion_v2/summary.json`

## 현재 시도한 방향

### 1. OpenCV 우선

- OpenCV zone을 기본 skeleton 으로 사용
- polygon/rule 은 supplement 로만 추가

문제:
- `Frame 2` 쪽방은 일부 살지만
- `Frame 5`에서 polygon 에는 보이는데 OpenCV 에서 없는 영역 보강이 약했음

### 2. polygon 영향력 증가

- 작은 polygon/rule zone 을 별도 zone 으로 적극 추가

문제:
- 쪽방은 살아나지만
- OpenCV 와 공통 영역 처리 없이 supplement 만 계속 붙어서 사용자 의도와 다름

### 3. 공통 영역 처리

- OpenCV zone 과 polygon/rule zone 이 같은 영역이면 `common_area_preferred`
- 더 작은 쪽이 더 타이트하면 `rule_smaller_preferred`

문제:
- `OpenCV 하나가 polygon 여러 개를 삼킨 경우`
  그 여러 polygon 을 다 살리지 못함

### 4. candidate split 전단 추가

- 하나의 OpenCV zone 이 여러 rule zone 과 겹치면
  작은 rule zone 을 먼저 carve-out 하여 pre-split room 으로 분리

현재 코드 반영 상태:
- `pre_split_rule_room`
- `common_area_preferred`
- `rule_small_room_supplement`
- `rule_small_polygon_supplement`
- `rule_polygon_supplement`
- `rule_supplement_missing`

## 현재 관찰 결과

### Frame 2

- 사용자 기대와 어느 정도 가까워짐
- polygon 쪽 작은 방들이 다수 살아남음
- 다만 여전히 “어떤 작은 방은 별도 room 으로, 어떤 것은 host 에 남는지” 일관성이 부족함

### Frame 5

- OpenCV 큰 구역은 잘 유지됨
- 하지만 `staff only` 류 작은 실은 여전히 충분히 별도 candidate 가 생성되지 않음
- 즉 이 문제는 fusion 후단보다 `candidate 생성 전단` 문제가 더 큼

## 핵심 미해결 포인트

1. `Frame 5` small-room candidate 생성
- rule/stage1c 쪽에서도 별도 zone 후보가 안 나오는 경우가 있음
- fusion 은 없는 후보를 살릴 수 없음

2. 하나의 OpenCV 큰 zone 안에 polygon 작은 zone 여러 개가 있을 때
- 그 여러 개를 다 분리해야 함
- 현재는 일부만 분리되거나 host 와 함께 남음

3. text/icon 영향
- OpenCV 결과는 더 정교하지만 글자 때문에 split 이 막히는 영역이 있음
- polygon/rule 은 coverage 는 좋지만 너무 크게 묶는 경향이 있음

## FE 연동 관련

별도 문서:
- `ai/refer_docs/floor_zone_pixel_overlay_handoff.md`

현재 AI 산출:
- `fusion_zone_index.png`
- `fusion_zone_index_map.json`

이걸 사용하면 FE 에서 polygon hit-test 없이도
- hover
- click
- highlight
를 픽셀 기반으로 처리 가능

## 다음 작업 추천

1. `stage1c_space_candidates.py` 수준에서 `Frame 5` small-room candidate 분리 강화
   - endpoint gap split
   - door-gap split
   - corridor 옆 작은 enclosed pocket 분리

2. 그 다음 `fuse_floorplan_zones.py` 에서
   - OpenCV host zone vs polygon 여러 개
   - pre-split small rooms 전부 독립 zone 으로 유지

3. 목표는
   - `OpenCV 큰 구역 유지`
   - `polygon 작은/결손 구역 적극 추가`
   - `공통 영역은 한쪽만 채택`
   - `Frame 2 / Frame 5` 모두 예시 PNG 방향에 최대한 근접

