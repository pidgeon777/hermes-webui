"""Regression for #4720: settlement keeps scroll coordinates aligned.

The done handler used to replace the browser transcript with the complete SSE
snapshot. It now preserves the currently loaded bounded tail instead. The
scroll-coordinate contract therefore comes from `_boundedDone.offset`, not
blindly from the full payload's `_messages_offset`.
"""

from pathlib import Path


REPO = Path(__file__).resolve().parents[1]
MESSAGES_JS = (REPO / "static" / "messages.js").read_text(encoding="utf-8")


def _compact(text: str) -> str:
    return "".join(text.split())


def test_done_handler_applies_bounded_snapshot_coordinates():
    compact = _compact(MESSAGES_JS)
    assert "_messagesTruncated=_boundedDone.truncated" in compact
    assert "_oldestIdx=_boundedDone.offset" in compact


def test_bounded_offset_is_applied_before_filter_and_render():
    compact = _compact(MESSAGES_JS)
    reset_idx = compact.index("_oldestIdx=_boundedDone.offset")
    filter_idx = compact.index("S.messages=_filterRecoveryControlMessages")
    assert reset_idx < filter_idx


def test_done_handler_does_not_restore_full_payload_offset_directly():
    compact = _compact(MESSAGES_JS)
    assert "_oldestIdx=d.session._messages_offset||0" not in compact
