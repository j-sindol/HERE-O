# OCR Overlay Queue Handoff

## Purpose

This note records the missing pieces between the existing pixel-overlay handoff and the production OCR worker path.

The original overlay contract already existed in:

- `ai/refer_docs/floor_zone_pixel_overlay_handoff.md`
- `docs/floor_zone_pixel_overlay_handoff.md`

That contract says FE image-mode needs these three artifacts:

- `display_overlay.png`
- `zone_index.png`
- `zone_index_map.json`

The gap was that the production `ocr.result` payload only carried `polygon_json`, so the FE image-mode inputs never traveled through the queue path.

## Missing Fields

These fields needed to be added to the AI-side OCR result payload:

- `display_overlay_s3_key`
- `zone_index_s3_key`
- `zone_index_map_s3_key`
- `zone_index_map`

## Expected Runtime Flow

1. OCR worker builds `polygon_json`
2. FLOOR category only:
3. Build `display_overlay.png`
4. Build `zone_index.png`
5. Build `zone_index_map.json`
6. Upload image assets to S3
7. Publish `ocr.result` with:
   - `polygon_json`
   - `display_overlay_s3_key`
   - `zone_index_s3_key`
   - `zone_index_map_s3_key`
   - `zone_index_map`

`HOME` category is not part of this overlay/image-mode flow.

## Recommended S3 Keys

- `floor_plans/{floor_plan_id}/display_overlay.png`
- `floor_plans/{floor_plan_id}/zone_index.png`
- `floor_plans/{floor_plan_id}/zone_index_map.json`

## Example Payload

```json
{
  "floor_plan_id": 4001,
  "status": "SUCCESS",
  "polygon_json": {
    "schemaVersion": "floorplan_polygon_v2",
    "width": 1289,
    "height": 709,
    "zones": []
  },
  "display_overlay_s3_key": "floor_plans/4001/display_overlay.png",
  "zone_index_s3_key": "floor_plans/4001/zone_index.png",
  "zone_index_map_s3_key": "floor_plans/4001/zone_index_map.json",
  "zone_index_map": {
    "0,0,1": "zone_00",
    "0,0,2": "zone_01"
  },
  "computed_at": "2026-05-19T09:00:00+00:00"
}
```

## Notes

- Overlay/index asset generation should not fail the whole OCR success path by default.
- If asset generation or upload fails, keep `polygon_json` delivery intact and leave the overlay fields null.
- Consumers downstream must explicitly read or passthrough these fields if FE image-mode is expected to work.
