from pathlib import Path
import json
import shutil
import subprocess

import pytest


ROOT = Path(__file__).parent.parent
MESSAGES_JS = (ROOT / "static" / "messages.js").read_text(encoding="utf-8")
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


@pytest.mark.skipif(NODE is None, reason="node is required for settlement behavior test")
def test_done_snapshot_keeps_the_loaded_tail_bounded_instead_of_expanding_full_history():
    page_size_helper = _extract_function(MESSAGES_JS, "_transcriptPageSizeForSettlement")
    helper = _extract_function(MESSAGES_JS, "_boundedDoneSessionSnapshot")
    script = f"""
const window = {{_transcriptPageSize:10}};
{page_size_helper}
{helper}
function _messageIsRenderable(message) {{
  return !!message && message.role !== 'tool';
}}
const fullMessages = [];
for (let turn = 0; turn < 50; turn++) {{
  fullMessages.push({{role:'user',content:'u'+turn}});
  fullMessages.push({{role:'assistant',content:'a'+turn}});
}}
const previousTail = fullMessages.slice(-10);
const settled = _boundedDoneSessionSnapshot(
  previousTail,
  {{messages:fullMessages,_messages_truncated:false,_messages_offset:0}},
  true,
  90
);
console.log(JSON.stringify({{
  length:settled.messages.length,
  first:settled.messages[0].content,
  last:settled.messages[settled.messages.length-1].content,
  truncated:settled.truncated,
  offset:settled.offset,
}}));
"""
    result = subprocess.run(
        [NODE, "-e", script],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
        timeout=30,
    )
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout) == {
        "length": 20,
        "first": "u40",
        "last": "a49",
        "truncated": True,
        "offset": 80,
    }


def test_done_handler_uses_bounded_snapshot_before_assigning_messages():
    assert "const _boundedDone=_boundedDoneSessionSnapshot(" in MESSAGES_JS
    assert "S.messages=_carryForwardEphemeralTurnFields(S.messages||[], _boundedDone.messages);" in MESSAGES_JS
    assert "_messagesTruncated=_boundedDone.truncated;" in MESSAGES_JS
    assert "_oldestIdx=_boundedDone.offset;" in MESSAGES_JS


@pytest.mark.skipif(NODE is None, reason="node is required for settlement behavior test")
def test_done_snapshot_keeps_thinking_tools_and_final_answer_in_one_complete_turn():
    page_size_helper = _extract_function(MESSAGES_JS, "_transcriptPageSizeForSettlement")
    helper = _extract_function(MESSAGES_JS, "_boundedDoneSessionSnapshot")
    script = f"""
const window = {{_transcriptPageSize:1}};
{page_size_helper}
{helper}
const fullMessages = [
  {{role:'user',content:'old question'}},
  {{role:'assistant',content:'old answer'}},
  {{role:'user',content:'latest question'}},
  {{role:'assistant',content:'thinking',_partial:true}},
  {{role:'assistant',content:'tool call',tool_calls:[{{id:'call-1'}}]}},
  {{role:'tool',content:'tool result',tool_call_id:'call-1'}},
  {{role:'assistant',content:'final answer'}},
];
const settled = _boundedDoneSessionSnapshot(
  fullMessages.slice(2),
  {{messages:fullMessages,_messages_truncated:false,_messages_offset:0}},
  true,
  2
);
console.log(JSON.stringify(settled.messages.map(message=>[message.role,message.content])));
"""
    result = subprocess.run(
        [NODE, "-e", script], cwd=ROOT, capture_output=True, text=True, check=False
    )
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout) == [
        ["user", "latest question"],
        ["assistant", "thinking"],
        ["assistant", "tool call"],
        ["tool", "tool result"],
        ["assistant", "final answer"],
    ]


@pytest.mark.skipif(NODE is None, reason="node is required for settlement behavior test")
@pytest.mark.parametrize("loaded_before_send", [5, 10])
def test_done_snapshot_rolls_the_loaded_turn_capacity_instead_of_growing(loaded_before_send):
    page_size_helper = _extract_function(MESSAGES_JS, "_transcriptPageSizeForSettlement")
    helper = _extract_function(MESSAGES_JS, "_boundedDoneSessionSnapshot")
    previous_turns = loaded_before_send + 1  # current user turn is already in the live window
    script = f"""
const window = {{_transcriptPageSize:5}};
{page_size_helper}
{helper}
const fullMessages=[];
for(let turn=0;turn<20;turn++){{
  fullMessages.push({{role:'user',content:'u'+turn}});
  fullMessages.push({{role:'assistant',content:'a'+turn}});
}}
const previous=fullMessages.slice(-{previous_turns * 2});
const settled=_boundedDoneSessionSnapshot(
  previous,
  {{messages:fullMessages,_messages_truncated:false,_messages_offset:0}},
  true,
  fullMessages.length-previous.length
);
console.log(JSON.stringify({{
  turns:settled.messages.filter(message=>message.role==='user').length,
  first:settled.messages[0].content,
  last:settled.messages[settled.messages.length-1].content,
}}));
"""
    result = subprocess.run(
        [NODE, "-e", script], cwd=ROOT, capture_output=True, text=True, check=False
    )
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout) == {
        "turns": loaded_before_send,
        "first": f"u{20 - loaded_before_send}",
        "last": "a19",
    }
