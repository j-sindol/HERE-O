# FLOOR Zone Pixel Overlay Handoff

## 목적

층도면(FLOOR) 구역을 기존 `polygon hover/click` 대신, `원본 PNG + zone index overlay` 기반으로도 FE에서 처리할 수 있는지 전달하기 위한 문서입니다.

현재 AI 쪽 최종 산출은 여전히 `zones[].polygon`을 유지할 수 있습니다.  
다만 FE에서 더 안정적인 `hover / click / highlight`를 원하면, polygon hit-test 대신 `pixel lookup` 방식으로 처리할 수 있습니다.

## 권장 산출물

AI가 FE에 함께 넘겨줄 수 있는 파일/데이터:

1. `display_overlay.png`
- 사람이 보는 반투명 구역 overlay
- 원본 도면 PNG 위에 색만 덧씌운 시각화 용도

2. `zone_index.png`
- hover/click 판정용 마스크 이미지
- 각 구역을 고유 색 또는 고유 정수 ID에 대응되는 RGB 값으로 채운 이미지
- anti-aliasing 없이 저장 필요

3. `zone_index_map.json`
- `RGB(or integer id) -> zoneId` 매핑
- 예시:

```json
{
  "1": "zone_00",
  "2": "zone_01",
  "3": "zone_02"
}
```

4. 기존 `polygonJson`
- 기존 계약 유지용
- fallback hit-test 또는 운영 호환성 용도

## FE 처리 방식

### 1. 표시

- 화면에는 원본 floor PNG를 렌더링
- 그 위에 `display_overlay.png`를 겹쳐서 구역 시각화

### 2. hover

- 마우스 좌표를 원본 이미지 좌표로 역변환
- 같은 좌표를 `zone_index.png`에서 읽음
- 읽은 픽셀의 색/ID를 `zone_index_map.json`에 매핑
- zoneId가 있으면 hover 상태로 처리

### 3. click

- hover와 동일하게 픽셀을 읽고 `zoneId`를 찾음
- 최종 이벤트는 기존과 동일하게 `onZoneClick(zoneId)` 호출

## 장점

- polygon point-in-polygon 계산 없이 hover/click 가능
- 좁고 복잡한 구역에서 hover 판정이 단순함
- 시각용 overlay와 판정용 mask를 분리할 수 있음

## 주의사항

1. 좌표계 일치
- 원본 PNG, display overlay, zone index image의 해상도와 좌표계가 동일해야 함

2. anti-aliasing 금지
- zone index image는 경계 픽셀이 섞이면 안 됨
- 정수 ID 또는 단색 RGB fill로 저장 필요

3. 확대/축소 시 역변환 필요
- FE 표시 크기와 원본 이미지 크기가 다르면 mouse event 좌표를 원본 기준으로 환산해야 함

4. fallback 유지 권장
- 초기 도입 시에는 polygon hit-test를 fallback으로 남기는 것이 안전함

## 현재 AI 쪽 권장안

- 내부 분할은 `OpenCV/component 기반`
- 외부 계약은 `polygonJson 유지`
- FE hover/click 안정화를 위해 `zone_index.png + zone_index_map.json` 추가 제공

즉:

- 분할 원천: pixel/component
- 계약/호환성: polygon
- FE 상호작용: pixel lookup

---

## BE 수신 메시지 스키마 (Sprint 7 wiring 완료, S14P31A206-615)

AI 가 산출물을 만들고 `hereo.ocr.result` 메시지에 다음 필드를 채워 BE 에 보내면, BE 는 자동으로 MongoDB `floor_plans` 문서에 저장하고 FE 응답에 presigned URL + zoneIndexMap 으로 노출함.

```jsonc
// hereo.ocr.result payload (FLOOR 카테고리 SUCCESS)
{
  "floorPlanId": 33,
  "status": "SUCCESS",
  "polygonJson": { /* schema v2: width, height, zones, floorplanDrawing... */ },
  "display_overlay_s3_key": "floor_plans/33/display_overlay.png",
  "zone_index_s3_key": "floor_plans/33/zone_index.png",
  "zoneIndexMap": {
    "1": "zone_00",
    "2": "zone_01",
    "3": "zone_02"
  },
  "computedAt": "2026-05-19T03:21:00Z"
}
```

- 필드 모두 optional — 셋 다 누락이면 BE 는 polygon 만 저장 (FE 가 polygon fallback)
- 셋 다 채워지면 BE 응답의 `FloorPlanInfo` 에 다음이 함께 노출됨
  - `displayOverlayUrl`: presigned GET (S3, 7일)
  - `zoneIndexUrl`: presigned GET (S3, 7일)
  - `zoneIndexMap`: 메시지로 받은 그대로 (RGB/정수 → zoneId)
- `zoneIndexMap` 키 형식: AI 의 mask 약속에 따름 — `"r,g,b"` 또는 정수 문자열 둘 다 FE `zoneIndexLookup` 에서 지원

### S3 키 규약

| 산출 | 권장 키 |
|---|---|
| 원본 PNG | `floor_plans/{floorPlanId}/plan.{ext}` *(기존)* |
| display overlay | `floor_plans/{floorPlanId}/display_overlay.png` |
| zone index mask | `floor_plans/{floorPlanId}/zone_index.png` |

AI 가 위와 다른 키로 올려도 메시지에 그 키를 넣어 보내면 BE 가 받은 키 그대로 사용함. 일관성을 위해 권장값 유지를 추천.

### FAILED 케이스

`status=FAILED` 면 폴리곤/오버레이 필드 모두 무시. `errorCode` + `errorMessage` 만 사용.

