"""Fast-fail plan/usage-limit text and keep refusal fast-fail in the gateway predicate.

Live evidence (2026-12-18): ChatGPT answered an image request with a plain text usage
notice ("There's not enough usage available on your plan to create images right now, but
more will be…"). The base predicate only matched the "reached your image creation limit"
banner, so the gateway waited the full 240s window and returned 504 -> Hub `unknown`
(needing manual reconciliation). The refine fast-fail asset now also maps new usage-limit
text to the existing `limit` outcome (gateway `rate_limit`/429 -> Hub `rate_limited` +
account cooldown, no automatic retry).

It also restores the upstream `refusalPatterns -> 'refused'` return line that the v0.18.2
refine patch had accidentally replaced (refusals other than the "we're so sorry" banner
had silently fallen through to the timeout).
"""

import json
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


def test_asset_markers_and_refusal_preservation(tmp_path):
    asset = (ROOT / "hub" / "patches" / "refine_text_reply_fastfail.js").read_text(
        encoding="utf-8"
    )
    assert "ninja:usage-limit-text-fastfail" in asset
    assert "ninja:refine-text-reply-preserve-refusal" in asset
    assert "ninja:refine-text-reply-fastfail" in asset
    assert "not enough usage available" in asset
    assert "refusalPatterns.some(pattern => isNew(pattern))" in asset

    worker = _fresh_worker(tmp_path)
    applied = patches.apply_worker_patches(str(worker))
    assert "_patch_refine_text_reply_fastfail" in applied
    content = (worker / "src" / "chatgpt.js").read_text(encoding="utf-8")
    assert content.count(patches.REFINE_TEXT_REPLY_MARKER) == 1
    assert content.count("if (tailChanged && refusalPatterns.some(pattern => isNew(pattern))) return 'refused';") == 1
    assert content.count("usageLimitPatterns") >= 2  # definition + use
    assert content.count("ninja:usage-limit-text-fastfail") == 1
    _node_check(worker / "src" / "chatgpt.js")
    _node_check(worker / "src" / "routes" / "images.js")

    # Idempotent: a second apply does not duplicate the predicate blocks.
    before = content
    applied_again = patches.apply_worker_patches(str(worker))
    assert "_patch_refine_text_reply_fastfail" not in applied_again
    after = (worker / "src" / "chatgpt.js").read_text(encoding="utf-8")
    assert after == before


def _predicate_script(chatgpt_path, cases):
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


def test_predicate_fast_fails_usage_limit_and_refusals(tmp_path):
    worker = _fresh_worker(tmp_path)
    patches.apply_worker_patches(str(worker))
    path = worker / "src" / "chatgpt.js"
    usage = (
        "There's not enough usage available on your plan to create images right now, "
        "but more will be available soon."
    )
    old_tail = "previous conversation tail before submit"
    cases = [
        {
            "name": "usage_plain",
            "doc": {"bodyText": usage, "assistantTurns": [usage], "imageIds": []},
            "args": {"previousImageIds": [], "previousLargeImages": [], "previousTailText": ""},
        },
        {
            "name": "usage_limit_phrase",
            "doc": {
                "bodyText": "You have reached your image generation limit for now.",
                "assistantTurns": ["You have reached your image generation limit for now."],
                "imageIds": [],
            },
            "args": {"previousImageIds": [], "previousLargeImages": [], "previousTailText": ""},
        },
        {
            "name": "usage_old_not_new",
            "doc": {"bodyText": usage, "assistantTurns": [usage], "imageIds": []},
            "args": {"previousImageIds": [], "previousLargeImages": [], "previousTailText": usage},
        },
        {
            "name": "refused",
            "doc": {
                "bodyText": "I can't create that image right now.",
                "assistantTurns": ["I can't create that image right now."],
                "imageIds": [],
            },
            "args": {"previousImageIds": [], "previousLargeImages": [], "previousTailText": ""},
        },
        {
            "name": "policy",
            "doc": {
                "bodyText": "We're so sorry, but the prompt may violate our content policies.",
                "assistantTurns": ["We're so sorry, but the prompt may violate our content policies."],
                "imageIds": [],
            },
            "args": {"previousImageIds": [], "previousLargeImages": [], "previousTailText": ""},
        },
        {
            "name": "neutral",
            "doc": {
                "bodyText": "I'm working on your image now.",
                "assistantTurns": ["I'm working on your image now."],
                "imageIds": [],
            },
            "args": {"previousImageIds": [], "previousLargeImages": [], "previousTailText": ""},
        },
        {
            "name": "reuse_upload_ask",
            "doc": {
                "bodyText": old_tail + "Please upload the previously generated banner so I can correct the Persian text.",
                "assistantTurns": ["Please upload the previously generated banner so I can correct the Persian text."],
                "imageIds": ["old-image"],
            },
            "args": {
                "previousImageIds": ["old-image"],
                "previousLargeImages": ["http://x/old.png"],
                "previousTailText": old_tail,
            },
        },
    ]
    result = subprocess.run(
        [NODE, "-"],
        input=_predicate_script(path, cases),
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    assert result.returncode == 0, f"{result.stdout}\n{result.stderr}"
    out = dict(line.split("=", 1) for line in result.stdout.strip().splitlines())
    assert out["usage_plain"] == '"limit"'
    assert out["usage_limit_phrase"] == '"limit"'
    assert out["usage_old_not_new"] == "false"
    assert out["refused"] == '"refused"'
    assert out["policy"] == '"policy"'
    assert out["neutral"] == "false"
    assert out["reuse_upload_ask"] == '"text_reply"'


def test_legacy_refine_worker_is_upgraded_in_place(tmp_path):
    """Existing workers (v0.18.2-v0.21.4) must receive usage-limit + refusal fix on start."""
    worker = _fresh_worker(tmp_path)
    assert patches._patch_refine_no_stale_extract(worker) is True
    assert patches._patch_refine_text_reply_fastfail(worker) is True
    path = worker / "src" / "chatgpt.js"
    content = path.read_text(encoding="utf-8")
    # Simulate the old injected block: no usage-limit fast-fail and the refusal return
    # line missing (the old refine patch had replaced it).
    start = content.index("  // ninja:usage-limit-text-fastfail")
    end = content.index("  // ninja:refine-text-reply-fastfail")
    legacy = content[:start] + content[end:]
    assert "ninja:usage-limit-text-fastfail" not in legacy
    assert patches.REFINE_REFUSAL_LINE not in legacy
    assert patches.REFINE_TEXT_REPLY_MARKER in legacy
    path.write_text(legacy, encoding="utf-8")

    assert patches._patch_refine_text_reply_fastfail(worker) is True
    upgraded = path.read_text(encoding="utf-8")
    assert upgraded.count("ninja:usage-limit-text-fastfail") == 1
    assert upgraded.count(patches.REFINE_REFUSAL_LINE) == 1
    assert upgraded.count(patches.REFINE_TEXT_REPLY_MARKER) == 1
    assert upgraded.count("const usageLimitPatterns = [") == 1
    _node_check(path)
    # No-op once current (worker restart on every Start must not rewrite churn).
    assert patches._patch_refine_text_reply_fastfail(worker) is False
    assert path.read_text(encoding="utf-8") == upgraded


def test_gateway_rate_limit_body_maps_to_rate_limit_kind():
    # Gateway maps the predicate's 'limit' outcome to error_kind=rate_limit (HTTP 429);
    # Hub execution turns 429/kind=rate_limit into `rate_limited` + account cooldown.
    failure = parse_gateway_failure(
        429,
        {
            "error_kind": "rate_limit",
            "error": {
                "message": "ChatGPT rate limit reached: not enough usage available on your plan",
            },
        },
    )
    assert failure["kind"] == "rate_limit"
    assert failure["certain_failure"] is False
    # It is not an uncertain upstream outcome; the Hub's execution path checks the kind.
    assert parse_gateway_failure(
        429, {"error_kind": "rate_limit", "error": {"message": "limit"}}
    )["kind"] == "rate_limit"
