import random

from api.routes import _message_window_for_turns


def _reference(messages, turn_limit, msg_before=None):
    before = len(messages) if msg_before is None else max(0, min(int(msg_before), len(messages)))
    source = list(messages[:before])
    if not source:
        return [], 0
    users = [idx for idx, row in enumerate(source) if row.get("role") == "user"]
    if not users:
        return source, 0
    start = users[max(0, len(users) - max(1, int(turn_limit)))]
    return source[start:], start


def test_optimized_tail_scan_matches_reference_for_random_transcripts():
    rng = random.Random(20260730)
    roles = ["user", "assistant", "assistant", "tool", "assistant"]
    for _ in range(500):
        messages = [{"role": rng.choice(roles), "content": str(i)} for i in range(rng.randint(0, 400))]
        before = rng.choice([None, rng.randint(-20, len(messages) + 20)])
        limit = rng.randint(1, 100)
        assert _message_window_for_turns(messages, limit, before) == _reference(messages, limit, before)
