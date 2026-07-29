from pathlib import Path
import json
import shutil
import subprocess

import pytest


ROOT = Path(__file__).parent.parent
CONFIG_PY = (ROOT / "api" / "config.py").read_text(encoding="utf-8")
BOOT_JS = (ROOT / "static" / "boot.js").read_text(encoding="utf-8")
INDEX_HTML = (ROOT / "static" / "index.html").read_text(encoding="utf-8")
PANELS_JS = (ROOT / "static" / "panels.js").read_text(encoding="utf-8")
SESSIONS_JS = (ROOT / "static" / "sessions.js").read_text(encoding="utf-8")
MESSAGES_JS = (ROOT / "static" / "messages.js").read_text(encoding="utf-8")
UI_JS = (ROOT / "static" / "ui.js").read_text(encoding="utf-8")
NODE = shutil.which("node")


def _extract_function(source: str, name: str) -> str:
    marker = f"function {name}("
    start = source.index(marker)
    brace = source.index("{", start)
    depth = 0
    quote = None
    escaped = False
    for idx in range(brace, len(source)):
        char = source[idx]
        if quote:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == quote:
                quote = None
            continue
        if char in ("'", '"', "`"):
            quote = char
        elif char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                return source[start : idx + 1]
    raise AssertionError(f"Could not extract {name}")


def test_transcript_page_size_setting_is_exposed_and_validated():
    assert '"transcript_page_size": 5' in CONFIG_PY
    assert '"transcript_page_size": (1, 9999)' in CONFIG_PY
    assert 'id="settingsTranscriptPageSize"' in INDEX_HTML
    assert 'min="1"' in INDEX_HTML
    assert 'max="9999"' in INDEX_HTML
    assert "transcript_page_size: _transcriptPageSizeFromUi()" in PANELS_JS
    assert "settings.transcript_page_size" in PANELS_JS
    assert "window._transcriptPageSize" in BOOT_JS


def test_initial_and_progressive_history_use_configured_page_size():
    assert "function _getTranscriptPageSize()" in SESSIONS_JS
    assert "const _INITIAL_MSG_LIMIT" not in SESSIONS_JS
    assert "const pageSize=_getTranscriptPageSize();" in SESSIONS_JS
    assert "_currentLoadedConversationTurnCount() + pageSize" in SESSIONS_JS
    assert "turn_limit=${pageSize}" in SESSIONS_JS
    assert "Load up to ${historyTurnPageSize} earlier" in UI_JS
    assert "serverOlderCount" not in UI_JS


def test_done_settlement_uses_the_same_configured_page_size_floor():
    assert "function _transcriptPageSizeForSettlement()" in MESSAGES_JS
    assert "Math.max(_transcriptPageSizeForSettlement(),previousCapacity)" in MESSAGES_JS


@pytest.mark.skipif(NODE is None, reason="node is required for page-size behavior test")
@pytest.mark.parametrize("page_size", [1, 37, 9999])
def test_settlement_page_size_accepts_full_configurable_range(page_size):
    helper = _extract_function(MESSAGES_JS, "_transcriptPageSizeForSettlement")
    script = f"""
const window={{_transcriptPageSize:{page_size}}};
{helper}
console.log(JSON.stringify({{value:_transcriptPageSizeForSettlement()}}));
"""
    result = subprocess.run(
        [NODE, "-e", script], cwd=ROOT, capture_output=True, text=True, check=False
    )
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout) == {"value": page_size}
