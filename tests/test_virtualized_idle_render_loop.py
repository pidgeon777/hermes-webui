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


def test_normal_virtualized_render_records_the_window_key_after_render():
    """An idle scroll event must not schedule the same virtual render forever.

    The scrollbar-drag path already records ``liveKey``. The normal path must do
    the same after its successful render; otherwise the key remains empty and
    every render-generated scroll event schedules another full DOM rebuild.
    """
    fn = _function_source("_scheduleMessageVirtualizedRender")
    normal_start = fn.index("_msgNodeRecycleEnabled=true")
    normal_path = fn[normal_start:]
    render_pos = normal_path.index("renderMessages({ preserveScroll:true })")
    key_pos = normal_path.index("_messageVirtualWindowKey=liveKey")
    assert render_pos < key_pos


@pytest.mark.skipif(NODE is None, reason="node is required for scheduler behavior test")
def test_same_idle_virtual_window_renders_once_then_stops():
    fn = _function_source("_scheduleMessageVirtualizedRender")
    script = f"""
const assert=require('assert');
const container={{}};
const inner={{}};
function $(id){{return id==='messages'?container:id==='msgInner'?inner:null;}}
const visible=[{{m:{{role:'user'}},rawIdx:0}}];
function _getVisibleMessagesWithIdx(){{return visible;}}
function _messageVirtualKeepTailCount(){{return 0;}}
const metrics={{virtualized:true,start:0,end:1,topPad:0,bottomPad:0,tailStart:1}};
function _currentMessageVirtualWindow(){{return metrics;}}
function _messageVirtualWindowKeyFor(){{return '1:0:1:0:0:1';}}
let _messageVirtualWindowKey='';
let _messageVirtualScrollRaf=0;
let _scrollbarDragActive=false;
let _msgNodeRecycleEnabled=false;
let _programmaticScroll=false;
let _programmaticScrollSetAt=0;
const performance={{now(){{return 0;}}}};
function requestAnimationFrame(fn){{fn();return 1;}}
function _compensateScrollForMeasurementDelta(fn){{fn();}}
function _deferClearProgrammaticScroll(){{_programmaticScroll=false;}}
let renders=0;
function renderMessages(){{renders+=1;}}
{fn}
_scheduleMessageVirtualizedRender(false);
_scheduleMessageVirtualizedRender(false);
console.log(JSON.stringify({{renders,key:_messageVirtualWindowKey}}));
"""
    result = subprocess.run(
        [NODE, "-e", script], cwd=ROOT, capture_output=True, text=True, check=False
    )
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout) == {"renders": 1, "key": "1:0:1:0:0:1"}
