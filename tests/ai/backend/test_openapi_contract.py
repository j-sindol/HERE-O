"""OpenAPI contract smoke — 4 라우터 + /health 등록 + snake_case 필드 노출."""


def test_openapi_paths_include_all_endpoints(client):
    res = client.get("/openapi.json")
    assert res.status_code == 200
    spec = res.json()
    paths = spec["paths"]
    for endpoint in (
        "/api/v1/predict/occupancy",
        "/api/v1/predict/breath",
        "/api/v1/predict/location",
        "/api/v1/floorplan/process",
        "/api/v1/floorplan/ocr/request",
        "/api/v1/floorplan/ocr/result/validate",
        "/health",
    ):
        assert endpoint in paths, f"missing endpoint: {endpoint}"


def test_floorplan_process_has_202_response(client):
    res = client.get("/openapi.json")
    spec = res.json()
    responses = spec["paths"]["/api/v1/floorplan/process"]["post"]["responses"]
    assert "202" in responses


def test_floorplan_ocr_request_has_202_response(client):
    res = client.get("/openapi.json")
    spec = res.json()
    responses = spec["paths"]["/api/v1/floorplan/ocr/request"]["post"]["responses"]
    assert "202" in responses


def test_inference_request_schema_snake_case(client):
    res = client.get("/openapi.json")
    spec = res.json()
    schemas = spec["components"]["schemas"]
    assert "InferenceRequest" in schemas
    props = schemas["InferenceRequest"]["properties"]
    for field in ("request_id", "building_id", "household_id", "window_start_ms", "window_end_ms"):
        assert field in props, f"snake_case 필드 누락: {field}"
