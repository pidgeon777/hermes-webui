from pathlib import Path
import json
import shutil
import subprocess

import pytest


ROOT = Path(__file__).parent.parent
SESSIONS_JS = (ROOT / "static" / "sessions.js").read_text(encoding="utf-8")
BOOT_JS = (ROOT / "static" / "boot.js").read_text(encoding="utf-8")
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


@pytest.mark.skipif(NODE is None, reason="node is required for shared-script scope test")
def test_boot_setting_binding_does_not_shadow_sessions_page_size_function():
    page_size_function = _extract_function(SESSIONS_JS, "_getTranscriptPageSize")
    boot_lines = BOOT_JS.splitlines()
    binding_idx = next(
        idx
        for idx, line in enumerate(boot_lines)
        if "parseInt(s.transcript_page_size,10)" in line
    )
    boot_binding = "\n".join(
        line.strip() for line in boot_lines[binding_idx : binding_idx + 2]
    )
    script = f"""
const vm=require('vm');
const context=vm.createContext({{s:{{transcript_page_size:10}}}});
context.window=context;
new vm.Script({json.dumps(page_size_function)},{{filename:'sessions.js'}}).runInContext(context);
new vm.Script({json.dumps(boot_binding)},{{filename:'boot.js'}}).runInContext(context);
const result=new vm.Script("JSON.stringify({{type:typeof _getTranscriptPageSize,value:_getTranscriptPageSize(),configured:window._transcriptPageSize}})").runInContext(context);
console.log(result);
"""
    result = subprocess.run(
        [NODE, "-e", script], cwd=ROOT, capture_output=True, text=True, check=False
    )
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout) == {"type": "function", "value": 10, "configured": 10}
