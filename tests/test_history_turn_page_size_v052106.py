from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
CONFIG = (ROOT / "api" / "config.py").read_text(encoding="utf-8")
BOOT = (ROOT / "static" / "boot.js").read_text(encoding="utf-8")
INDEX = (ROOT / "static" / "index.html").read_text(encoding="utf-8")
PANELS = (ROOT / "static" / "panels.js").read_text(encoding="utf-8")
SESSIONS = (ROOT / "static" / "sessions.js").read_text(encoding="utf-8")
MESSAGES = (ROOT / "static" / "messages.js").read_text(encoding="utf-8")


def test_turn_page_size_setting_has_safe_default_and_server_aligned_range():
    assert '"transcript_page_size": 5' in CONFIG
    assert '"transcript_page_size": (1, 100)' in CONFIG
    assert 'id="settingsTranscriptPageSize"' in INDEX
    assert 'min="1"' in INDEX
    assert 'max="100"' in INDEX
    assert "transcript_page_size: _transcriptPageSizeFromUi()" in PANELS
    assert "window._transcriptPageSize" in BOOT


def test_cold_load_and_progressive_history_request_complete_turns():
    assert "function _getTranscriptPageSize()" in SESSIONS
    assert "function _currentLoadedConversationTurnCount()" in SESSIONS
    assert "turn_limit=${boundedReloadTurnLimit}" in SESSIONS
    assert "msg_before=${_oldestIdx}&turn_limit=${pageSize}" in SESSIONS
    assert "_turnLimitMax = data.session._turn_limit_max || _TURN_LIMIT_MAX" in SESSIONS


def test_load_earlier_cost_is_one_fixed_backward_turn_page_not_a_growing_tail():
    load_older = SESSIONS[
        SESSIONS.index("async function _loadOlderMessages()") :
        SESSIONS.index("async function _ensureAllMessagesLoaded()")
    ]
    assert load_older.count("await api(") == 1
    assert "msg_before=${_oldestIdx}&turn_limit=${pageSize}" in load_older
    assert "requestedLimit" not in load_older
    assert "msg_limit=" not in load_older


def test_same_session_reload_preserves_loaded_turn_capacity():
    assert "loaded_turn_count" in SESSIONS
    assert "_currentLoadedConversationTurnCount()" in SESSIONS
    assert "_messageReloadTurnLimitForSession" in SESSIONS


def test_done_settlement_uses_same_configured_floor_and_ceiling():
    assert "function _transcriptPageSizeForSettlement()" in MESSAGES
    assert "value>=1&&value<=100" in MESSAGES
    assert "Math.max(_transcriptPageSizeForSettlement(),previousCapacity)" in MESSAGES
