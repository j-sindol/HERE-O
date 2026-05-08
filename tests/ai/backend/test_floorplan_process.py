"""POST /api/v1/floorplan/process — smoke endpoint."""


def test_floorplan_202(client, floorplan_payload):
    res = client.post("/api/v1/floorplan/process", json=floorplan_payload)
    assert res.status_code == 202
    body = res.json()
    assert body["accepted"] is True
    assert body["floor_plan_id"] == floorplan_payload["floor_plan_id"]
    assert body["request_id"] == str(floorplan_payload["floor_plan_id"])
    assert "smoke endpoint" in body["note"]


def test_floorplan_extra_fields_ignored(client, floorplan_payload):
    """`s3_image_url`, `s3ImageUrl` 등 추가 필드는 무시 후 202 통과."""
    assert "s3_image_url" in floorplan_payload  # fixture sanity
    assert "s3ImageUrl" in floorplan_payload
    res = client.post("/api/v1/floorplan/process", json=floorplan_payload)
    assert res.status_code == 202


def test_floorplan_missing_required_returns_422(client, floorplan_payload):
    payload = {k: v for k, v in floorplan_payload.items() if k != "s3_image_key"}
    res = client.post("/api/v1/floorplan/process", json=payload)
    assert res.status_code == 422


def test_floorplan_invalid_floor_plan_id_returns_422(client, floorplan_payload):
    payload = {**floorplan_payload, "floor_plan_id": 0}
    res = client.post("/api/v1/floorplan/process", json=payload)
    assert res.status_code == 422
