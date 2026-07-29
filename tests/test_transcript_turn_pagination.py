from api.routes import _message_window_for_turns


def _roles(messages):
    return [message.get("role") for message in messages]


def test_turn_window_keeps_every_row_inside_each_question_answer_turn():
    messages = [
        {"role": "system", "content": "system"},
        {"role": "user", "content": "question 1"},
        {"role": "assistant", "content": "thinking 1", "_partial": True},
        {"role": "assistant", "content": "calling tool", "tool_calls": [{"id": "call-1"}]},
        {"role": "tool", "content": "tool result", "tool_call_id": "call-1"},
        {"role": "assistant", "content": "answer 1"},
        {"role": "user", "content": "question 2"},
        {"role": "assistant", "content": "thinking 2", "_partial": True},
        {"role": "assistant", "content": "answer 2"},
        {"role": "user", "content": "question 3"},
        {"role": "assistant", "content": "thinking 3", "_partial": True},
        {"role": "assistant", "content": "calling tool 3", "tool_calls": [{"id": "call-3"}]},
        {"role": "tool", "content": "tool result 3", "tool_call_id": "call-3"},
        {"role": "assistant", "content": "answer 3"},
    ]

    window, offset = _message_window_for_turns(messages, turn_limit=2)

    assert offset == 6
    assert window[0]["content"] == "question 2"
    assert window[-1]["content"] == "answer 3"
    assert _roles(window) == [
        "user",
        "assistant",
        "assistant",
        "user",
        "assistant",
        "assistant",
        "tool",
        "assistant",
    ]


def test_turn_window_never_starts_with_an_internal_assistant_or_tool_row():
    messages = [
        {"role": "user", "content": "question 1"},
        {"role": "assistant", "content": "thinking"},
        {"role": "assistant", "content": "tool call", "tool_calls": [{"id": "call-1"}]},
        {"role": "tool", "content": "result", "tool_call_id": "call-1"},
        {"role": "assistant", "content": "final answer"},
    ]

    window, offset = _message_window_for_turns(messages, turn_limit=1)

    assert offset == 0
    assert window == messages
