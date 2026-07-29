from pathlib import Path
import json
import shutil
import subprocess

import pytest


ROOT = Path(__file__).parent.parent
UI_JS = (ROOT / "static" / "ui.js").read_text(encoding="utf-8")
NODE = shutil.which("node")


def _function_source(name: str) -> str:
    start = UI_JS.index(f"function {name}(")
    brace = UI_JS.index("{", start)
    depth = 0
    quote = None
    escaped = False
    for idx in range(brace, len(UI_JS)):
        char = UI_JS[idx]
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
                return UI_JS[start : idx + 1]
    raise AssertionError(f"Could not extract {name}")


@pytest.mark.skipif(NODE is None, reason="node is required for turn-boundary behavior test")
@pytest.mark.parametrize(
    ("window", "expected"),
    [
        ({"start": 40, "end": 45, "tailStart": 58}, {"start": 11, "end": 69, "tailStart": 11}),
        ({"start": 70, "end": 82, "tailStart": 90}, {"start": 69, "end": 90, "tailStart": 90}),
        ({"start": 0, "end": 8, "tailStart": 11}, {"start": 0, "end": 11, "tailStart": 11}),
    ],
)
def test_virtual_window_expands_to_complete_user_led_turns(window, expected):
    helper = _function_source("_messageVirtualWindowAlignedToTurns")
    roles = ["assistant"] * 108
    for idx in [0, 11, 69, 90, 96]:
        roles[idx] = "user"
    script = f"""
{helper}
const vis={json.dumps([{"m": {"role": role}, "rawIdx": idx} for idx, role in enumerate(roles)])};
const input={{virtualized:true,total:108,topPad:100,bottomPad:200,...{json.dumps(window)}}};
console.log(JSON.stringify(_messageVirtualWindowAlignedToTurns(input,vis)));
"""
    result = subprocess.run(
        [NODE, "-e", script], cwd=ROOT, capture_output=True, text=True, check=False
    )
    assert result.returncode == 0, result.stderr
    output = json.loads(result.stdout)
    assert {key: output[key] for key in expected} == expected


def test_current_virtual_window_applies_turn_alignment():
    fn = _function_source("_currentMessageVirtualWindow")
    assert "_messageVirtualWindowAlignedToTurns" in fn
