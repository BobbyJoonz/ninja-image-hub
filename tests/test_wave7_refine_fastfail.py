"""Wave-7 regression: reuse refinement text-reply fast-fail.

Live evidence (v0.18.1, DeenRosamond): after a review turn in a reused chat, ChatGPT
answered the correction prompt with text ("Please upload the previously generated
banner…") and never rendered a new image. The gateway waited the full 240s generation
window and returned 504 (timeout = uncertain), which correctly blocked the Hub's
Image-Edit fallback and kept the original image. That outcome is deterministic, so the
gateway now reports ``no_new_image`` (422) quickly; the Hub treats it as a certain
no-image outcome and runs the real edit fallback.
"""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from hub import gateway_patches as patches
from hub.gateway_errors import parse_gateway_failure

ROOT = Path(__file__).resolve().parents[1]
VENDOR = ROOT / "vendor" / "gpt-web-gateway"
NODE = shutil.which("node")


def _fresh_worker(tmp_path):
    if not NODE or not (VENDOR / "src" / "chatgpt.js").is_file():
        pytest.skip("vendored gateway and Node are required")
    worker = tmp_path / "gateway"
    shutil.copytree(VENDOR / "src", worker / "src")
    return worker


def _node_check(path):
    result = subprocess.run(
        [NODE, "--check", str(path)], capture_output=True, text=True, encoding="utf-8"
    )
    assert result.returncode == 0, f"node --check failed for {path}:\n{result.stderr}"


def _run_node(script):
    result = subprocess.run(
        [NODE, "-"], input=script, capture_output=True, text=True, encoding="utf-8"
    )
    assert result.returncode == 0, f"node fixture failed:\n{result.stdout}\n{result.stderr}"


def test_patch_adds_predicate_text_reply_and_maps_to_no_new_image(tmp_path):
    worker = _fresh_worker(tmp_path)
    assert patches._patch_refine_no_stale_extract(worker) is True
    assert patches._patch_refine_text_reply_fastfail(worker) is True
    chatgpt_path = worker / "src" / "chatgpt.js"
    _node_check(chatgpt_path)
    _node_check(worker / "src" / "routes" / "images.js")

    content = chatgpt_path.read_text(encoding="utf-8")
    assert content.count(patches.REFINE_TEXT_REPLY_MARKER) == 1
    assert "return 'text_reply'" in content
    assert "text_reply: 'no_new_image'" in content
    assert "result_type === 'text_reply'" in content
    # marker registry includes the new patch and doctor imports it from PATCH_MARKERS
    assert patches.PATCH_MARKERS["refine_text_reply"] == patches.REFINE_TEXT_REPLY_MARKER
    assert "_patch_refine_text_reply_fastfail" in patches.PATCH_ORDER
    # idempotent: second call is a no-op
    before = chatgpt_path.read_text(encoding="utf-8")
    assert patches._patch_refine_text_reply_fastfail(worker) is False
    assert chatgpt_path.read_text(encoding="utf-8") == before


def test_apply_worker_patches_keeps_registry_and_js_valid(tmp_path):
    worker = _fresh_worker(tmp_path)
    applied = patches.apply_worker_patches(str(worker))
    assert "_patch_refine_text_reply_fastfail" in applied
    content = (worker / "src" / "chatgpt.js").read_text(encoding="utf-8")
    assert patches.REFINE_TEXT_REPLY_MARKER in content
    _node_check(worker / "src" / "chatgpt.js")
    for marker in patches.PATCH_MARKERS.values():
        assert marker in content or marker in "".join(
            p.read_text(encoding="utf-8")
            for p in (worker / "src").rglob("*.js")
        )


def _predicate_script(chatgpt_path, cases):
    """Extract imageOutcomePredicate from the patched chatgpt.js and evaluate cases."""
    content = chatgpt_path.read_text(encoding="utf-8")
    start = content.index("function imageOutcomePredicate")
    end = content.index('// Discriminate "ChatGPT silently stuck"', start)
    fn_source = content[start:end]
    return (
        "const vm = require('node:vm');\n"
        "const src = " + json.dumps(fn_source) + ";\n"
        "const cases = " + json.dumps(cases) + ";\n"
        "function makeDoc(c) {\n"
        "  const turns = (c.assistantTurns || []).map(t => ({ innerText: t, closest: () => null }));\n"
        "  const imgs = (c.imageIds || []).map(id => ({ id, closest: () => null }));\n"
        "  const large = (c.largeImages || []).map(src => ({ naturalWidth: 1024, naturalHeight: 1024, src, closest: () => null }));\n"
        "  return {\n"
        "    body: { innerText: c.bodyText || '' },\n"
        "    querySelectorAll(sel) {\n"
        "      if (sel === 'div[id^=\"image-\"]') return imgs;\n"
        "      if (sel === 'img') return large;\n"
        "      if (sel.includes('assistant')) return turns;\n"
        "      return [];\n"
        "    },\n"
        "  };\n"
        "}\n"
        "const ctx = { document: makeDoc(cases[0].doc), console };\n"
        "vm.createContext(ctx);\n"
        "vm.runInContext(src + '; this.__fn = imageOutcomePredicate;', ctx);\n"
        "for (const item of cases) {\n"
        "  ctx.document = makeDoc(item.doc);\n"
        "  const out = ctx.__fn(item.args);\n"
        "  console.log(item.name + '=' + JSON.stringify(out));\n"
        "}\n"
    )


def test_predicate_returns_text_reply_only_for_new_upload_request_in_reuse(tmp_path):
    worker = _fresh_worker(tmp_path)
    assert patches._patch_refine_no_stale_extract(worker) is True
    assert patches._patch_refine_text_reply_fastfail(worker) is True
    chatgpt_path = worker / "src" / "chatgpt.js"
    ask = "Please upload the previously generated banner so I can correct the Persian text."
    old_tail = "previous conversation tail before submit"
    cases = [
        {
            "name": "reuse_ask",
            "doc": {
                "bodyText": old_tail + ask,
                "assistantTurns": [ask],
                "imageIds": ["old-image"],
            },
            "args": {
                "previousImageIds": ["old-image"],
                "previousLargeImages": ["http://x/old.png"],
                "previousTailText": old_tail,
            },
        },
        {
            "name": "fresh_ask",
            "doc": {
                "bodyText": ask,
                "assistantTurns": [ask],
                "imageIds": [],
            },
            "args": {
                "previousImageIds": [],
                "previousLargeImages": [],
                "previousTailText": "",
            },
        },
        {
            "name": "stale_ask",
            "doc": {
                "bodyText": ask,
                "assistantTurns": [ask],
                "imageIds": ["old-image"],
            },
            "args": {
                "previousImageIds": ["old-image"],
                "previousLargeImages": ["http://x/old.png"],
                "previousTailText": ask,
            },
        },
        {
            "name": "reuse_new_image",
            "doc": {
                "bodyText": old_tail + "Here is the corrected image.",
                "assistantTurns": ["Here is the corrected image."],
                "imageIds": ["old-image", "new-image"],
            },
            "args": {
                "previousImageIds": ["old-image"],
                "previousLargeImages": ["http://x/old.png"],
                "previousTailText": old_tail,
            },
        },
    ]
    script = _predicate_script(chatgpt_path, cases)
    result = subprocess.run(
        [NODE, "-"], input=script, capture_output=True, text=True, encoding="utf-8"
    )
    assert result.returncode == 0, f"{result.stdout}\n{result.stderr}"
    out = dict(line.split("=", 1) for line in result.stdout.strip().splitlines())
    assert out["reuse_ask"] == '"text_reply"'
    assert out["fresh_ask"] == "false"
    assert out["stale_ask"] == "false"
    assert out["reuse_new_image"] == '"success"'


def test_text_reply_kind_is_certain_no_new_image():
    # What the route sends after err.code='no_new_image' with status 422.
    failure = parse_gateway_failure(
        422,
        {
            "error_kind": "no_new_image",
            "error": {"message": "ChatGPT replied with text asking for the image upload"},
        },
    )
    assert failure["kind"] == "no_new_image"
    assert failure["certain_failure"] is True
