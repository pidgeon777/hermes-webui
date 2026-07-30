"""Security and compatibility contract for complete-turn pagination."""

from api.routes import _MAX_TURN_LIMIT, _parse_turn_limit


def test_max_turn_limit_is_finite_and_allows_normal_history_pages():
    assert isinstance(_MAX_TURN_LIMIT, int)
    assert 20 <= _MAX_TURN_LIMIT <= 500


def test_parse_turn_limit_keeps_normal_sizes_and_clamps_oversized_values():
    for value in (1, 5, 10, 20):
        assert _parse_turn_limit(str(value)) == value
    assert _parse_turn_limit("0") == 1
    assert _parse_turn_limit("-5") == 1
    assert _parse_turn_limit("9999") == _MAX_TURN_LIMIT
    assert _parse_turn_limit("1000000") == _MAX_TURN_LIMIT


def test_parse_turn_limit_absent_or_malformed_does_not_enable_pagination():
    assert _parse_turn_limit(None) is None
    assert _parse_turn_limit("") is None
    assert _parse_turn_limit("not-a-number") is None
