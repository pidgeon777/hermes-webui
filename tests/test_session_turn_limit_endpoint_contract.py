from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
ROUTES = (ROOT / "api" / "routes.py").read_text(encoding="utf-8")


def test_turn_limit_is_parsed_and_uses_one_bounded_display_decision():
    assert 'turn_limit = _parse_turn_limit(query.get("turn_limit", [None])[0])' in ROUTES
    assert "bounded_display = msg_limit is not None or turn_limit is not None" in ROUTES


def test_turn_limit_uses_complete_turn_selector_and_limited_payload_clipping():
    assert "if turn_limit is not None:" in ROUTES
    assert "_message_window_for_turns(" in ROUTES
    assert "if bounded_display:" in ROUTES
    assert "_messages_for_limited_payload(_truncated_msgs)" in ROUTES


def test_all_window_metadata_and_tool_filtering_use_bounded_display():
    assert "and bounded_display" in ROUTES
    assert "_truncated = load_messages and bounded_display and _messages_offset > 0" in ROUTES
    assert 'raw["_turn_limit_max"] = _MAX_TURN_LIMIT' in ROUTES


def test_turn_limit_does_not_misuse_turn_count_as_state_db_visible_row_budget():
    limited_read_block = ROUTES[
        ROUTES.index("if is_messaging_session:") : ROUTES.index("_t2 = _time.monotonic()")
    ]
    assert "_state_db_since_timestamp_for_limited_display(\n                        s,\n                        msg_limit," in limited_read_block
    assert "_state_db_since_timestamp_for_limited_display(\n                        s,\n                        turn_limit," not in limited_read_block
