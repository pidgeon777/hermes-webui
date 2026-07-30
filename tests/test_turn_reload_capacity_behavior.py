from pathlib import Path
import json
import shutil
import subprocess

import pytest


ROOT = Path(__file__).resolve().parents[1]
SESSIONS = (ROOT / "static" / "sessions.js").read_text(encoding="utf-8")
NODE = shutil.which("node")


def _function_source(name: str) -> str:
    start = SESSIONS.index(f"function {name}(")
    brace = SESSIONS.index("{", start)
    depth = 0
    quote = None
    escaped = False
    for idx in range(brace, len(SESSIONS)):
        char = SESSIONS[idx]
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
                return SESSIONS[start : idx + 1]
    raise AssertionError(name)


@pytest.mark.skipif(NODE is None, reason="node is required")
def test_reload_hint_preserves_expanded_turn_capacity_and_full_history_state():
    helpers = "\n".join(
        _function_source(name)
        for name in (
            "_getTranscriptPageSize",
            "_currentLoadedConversationTurnCount",
            "_captureSameSessionForceReloadHint",
            "_messageReloadTurnLimitForSession",
        )
    )
    script = f"""
const window={{_transcriptPageSize:5}};
const _turnLimitMax=100;
const _TURN_LIMIT_MAX=100;
let _messagesTruncated=true;
let _sameSessionForceReloadHint=null;
const S={{session:{{session_id:'s',message_count:200}},messages:[]}};
for(let i=0;i<10;i++){{S.messages.push({{role:'user'}},{{role:'assistant'}});}}
{helpers}
_captureSameSessionForceReloadHint('s');
const expanded=_messageReloadTurnLimitForSession('s');
_messagesTruncated=false;
_captureSameSessionForceReloadHint('s');
const complete=_messageReloadTurnLimitForSession('s');
console.log(JSON.stringify({{expanded,complete,hint:_sameSessionForceReloadHint}}));
"""
    result = subprocess.run([NODE, "-e", script], cwd=ROOT, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    output = json.loads(result.stdout)
    assert output["expanded"] == 10
    assert output["complete"] is None
    assert output["hint"]["loaded_turn_count"] == 10
