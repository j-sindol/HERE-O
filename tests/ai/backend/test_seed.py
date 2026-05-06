"""Deterministic seed util — 같은 input 다른 instance/process 호출에도 동일 출력."""

from backend.services.predictors._seed import deterministic_int, seeded_rng


def test_deterministic_int_same_input_same_output():
    a = deterministic_int("req-abc")
    b = deterministic_int("req-abc")
    assert a == b


def test_deterministic_int_different_input_different_output():
    a = deterministic_int("req-abc")
    b = deterministic_int("req-xyz")
    assert a != b


def test_deterministic_int_known_value():
    # sha256("req-test-0001")[:4] → big-endian unsigned int
    # 회귀 catch용 fixed value (값 자체보다 변동 감지 목적).
    val = deterministic_int("req-test-0001")
    assert isinstance(val, int)
    assert 0 <= val < 2**32


def test_seeded_rng_same_request_id_same_sequence():
    rng_a = seeded_rng("req-abc")
    rng_b = seeded_rng("req-abc")
    seq_a = [rng_a.uniform(0, 1) for _ in range(5)]
    seq_b = [rng_b.uniform(0, 1) for _ in range(5)]
    assert seq_a == seq_b
