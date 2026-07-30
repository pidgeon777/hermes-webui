from api.routes import (
    _LIMITED_TOOL_CONTENT_MAX_CHARS,
    _message_window_for_turns,
    _messages_for_limited_payload,
)


def test_turn_window_keeps_every_internal_row_and_starts_at_user():
    messages = [
        {"role": "system", "content": "system"},
        {"role": "user", "content": "q1"},
        {"role": "assistant", "content": "thinking1", "_partial": True},
        {"role": "assistant", "content": "call1", "tool_calls": [{"id": "c1"}]},
        {"role": "tool", "content": "result1", "tool_call_id": "c1"},
        {"role": "assistant", "content": "a1"},
        {"role": "user", "content": "q2"},
        {"role": "assistant", "content": "thinking2", "_partial": True},
        {"role": "assistant", "content": "a2"},
        {"role": "user", "content": "q3"},
        {"role": "assistant", "content": "call3", "tool_calls": [{"id": "c3"}]},
        {"role": "tool", "content": "result3", "tool_call_id": "c3"},
        {"role": "assistant", "content": "a3"},
    ]

    window, offset = _message_window_for_turns(messages, turn_limit=2)

    assert offset == 6
    assert window == messages[6:]
    assert window[0]["role"] == "user"
    assert window[-1]["content"] == "a3"


def test_turn_window_msg_before_returns_complete_older_turns():
    messages = [
        {"role": "user", "content": "q1"},
        {"role": "assistant", "content": "a1"},
        {"role": "user", "content": "q2"},
        {"role": "assistant", "content": "thinking2"},
        {"role": "tool", "content": "result2"},
        {"role": "assistant", "content": "a2"},
        {"role": "user", "content": "q3"},
        {"role": "assistant", "content": "a3"},
    ]

    window, offset = _message_window_for_turns(messages, turn_limit=1, msg_before=6)

    assert offset == 2
    assert window == messages[2:6]


def test_turn_window_handles_no_user_legacy_prefix_without_dropping_data():
    messages = [
        {"role": "assistant", "content": "legacy imported prefix"},
        {"role": "tool", "content": "legacy tool"},
    ]

    window, offset = _message_window_for_turns(messages, turn_limit=5)

    assert offset == 0
    assert window == messages


def test_paginated_turn_payload_clips_pathological_tool_output_without_changing_boundaries():
    huge = "x" * (_LIMITED_TOOL_CONTENT_MAX_CHARS + 500)
    messages = [
        {"role": "user", "content": "q"},
        {"role": "assistant", "content": "call", "tool_calls": [{"id": "c"}]},
        {"role": "tool", "content": huge, "tool_call_id": "c"},
        {"role": "assistant", "content": "a"},
    ]

    window, offset = _message_window_for_turns(messages, turn_limit=1)
    bounded = _messages_for_limited_payload(window)

    assert offset == 0
    assert [row["role"] for row in bounded] == ["user", "assistant", "tool", "assistant"]
    assert bounded[2]["_content_truncated"] is True
    assert bounded[2]["_content_original_chars"] == len(huge)
    assert len(bounded[2]["content"]) < len(huge)
