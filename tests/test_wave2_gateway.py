"""Wave-2 gateway hardening tests.

Covers the reuse-mode stale-extract guard, reference-output prompt matching, the
assistant-scoped failure phrase, typed gateway error kinds, and the complete patch-marker
registry on a fresh vendor copy. All JS checks run against a temp copy of the vendored
gateway; the real vendor/ directory is never modified.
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
        [NODE, "--check", str(path)],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    assert result.returncode == 0, f"node --check failed for {path}:\n{result.stderr}"


def _run_node(script):
    result = subprocess.run(
        [NODE, "-"],
        input=script,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    assert result.returncode == 0, f"node fixture failed:\n{result.stdout}\n{result.stderr}"


REFINE_GUARDED = (
    "  let newImageId = newImageIds.length > 0\n"
    "    ? newImageIds[newImageIds.length - 1]\n"
    "    : context.reuseChat ? null : await p.evaluate(() => {"
)
REFINE_LEGACY = (
    "  let newImageId = newImageIds.length > 0\n"
    "    ? newImageIds[newImageIds.length - 1]\n"
    "    : await p.evaluate(() => {"
)


def test_refine_no_stale_patch_adds_reuse_guard_and_is_idempotent(tmp_path):
    worker = _fresh_worker(tmp_path)
    assert patches._patch_quality_gate(worker) is True
    assert patches._patch_quality_gate_v2(worker) is True
    assert patches._patch_refine_no_stale_extract(worker) is True

    chatgpt_path = worker / "src" / "chatgpt.js"
    _node_check(chatgpt_path)
    _node_check(worker / "src" / "routes" / "images.js")

    chatgpt = chatgpt_path.read_text(encoding="utf-8")
    assert REFINE_GUARDED in chatgpt
    assert REFINE_LEGACY not in chatgpt
    assert "err.code = 'no_new_image'" in chatgpt
    assert chatgpt.count("reuseChat: !!options.reuseChat") == 2
    assert chatgpt.count("ninja:refine-no-stale-extract") == 1

    assert patches._patch_refine_no_stale_extract(worker) is False
    assert chatgpt_path.read_text(encoding="utf-8") == chatgpt

    # Prove the selection expression yields null in reuse when no NEW image id exists, so
    # the wait/throw branch is reachable, while a fresh chat still falls back to the
    # existing container.
    start = chatgpt.index(REFINE_GUARDED)
    end = chatgpt.index("\n      });", start) + len("\n      });")
    declaration = chatgpt[start:end]
    script = (
        "const assert = require('node:assert/strict');\n"
        "const pick = (newImageIds, context, p) => (async () => {\n"
        + declaration
        + "\n  return newImageId;\n})();\n"
        "(async () => {\n"
        "  let calls = 0;\n"
        "  const p = { evaluate: async () => { calls += 1; return 'old-container'; } };\n"
        "  assert.equal(await pick([], { reuseChat: true }, p), null);\n"
        "  assert.equal(calls, 0);\n"
        "  assert.equal(await pick([], { reuseChat: false }, p), 'old-container');\n"
        "  assert.equal(calls, 1);\n"
        "  assert.equal(await pick(['fresh-id'], { reuseChat: true }, p), 'fresh-id');\n"
        "  assert.equal(calls, 1);\n"
        "})().catch((error) => { console.error(error); process.exitCode = 1; });\n"
    )
    _run_node(script)


def test_refine_no_stale_patch_upgrades_old_marker_copy(tmp_path):
    worker = _fresh_worker(tmp_path)
    assert patches._patch_quality_gate(worker) is True
    assert patches._patch_quality_gate_v2(worker) is True
    assert patches._patch_refine_no_stale_extract(worker) is True
    chatgpt_path = worker / "src" / "chatgpt.js"
    upgraded = chatgpt_path.read_text(encoding="utf-8")

    # Simulate a v1 worker: marker + wait branch present, but the old unconditional
    # fallback still selected the previous image's container.
    v1 = upgraded.replace(
        "    : context.reuseChat ? null : await p.evaluate(() => {",
        "    : await p.evaluate(() => {",
        1,
    )
    assert v1 != upgraded
    chatgpt_path.write_text(v1, encoding="utf-8")

    assert patches._patch_refine_no_stale_extract(worker) is True
    assert chatgpt_path.read_text(encoding="utf-8") == upgraded
    assert patches._patch_refine_no_stale_extract(worker) is False
    _node_check(chatgpt_path)


LEGACY_REFERENCE_ASSET = r"""  // ninja:reference-output-scope
  // Only assistant or explicitly generated cards can contain the output.
  let submittedTurn;
  const fromAssistant = (element) => {
    if (!requireAssistant) return true;
    if (!element.closest || element.closest('[data-message-author-role="user"], [data-turn="user"], [data-user-message-bubble], form')) return false;
    const result = element.closest(
      '[data-testid="generated-image-preview"], [data-testid="generated-image-gallery"], [data-message-author-role="assistant"], [data-content-search-unit-key$=":assistant"], [data-turn="assistant"]'
    );
    if (!result || !hubPrompt) return !!result;
    if (submittedTurn === undefined) {
      submittedTurn = null;
      const walker = document.createTreeWalker(document.querySelector('main') || document.body, NodeFilter.SHOW_TEXT);
      const probe = hubPrompt.replace(/\s+/g,' ').trim().slice(0,72);
      let remaining = 4500;
      for (let node=walker.nextNode(); node && remaining-- > 0; node=walker.nextNode()) {
        const parent=node.parentElement;
        if (parent && !parent.closest('form, textarea, [contenteditable], [data-testid="composer"]') &&
            (node.nodeValue || '').replace(/\s+/g,' ').trim().startsWith(probe)) submittedTurn=parent;
      }
    }
    return !!(submittedTurn && !result.contains(submittedTurn) && (submittedTurn.compareDocumentPosition(result) & 4));
  };"""


def test_reference_output_scope_prompt_matching_and_upgrade(tmp_path):
    worker = _fresh_worker(tmp_path)
    assert patches._patch_reference_output_scope(worker) is True
    chatgpt_path = worker / "src" / "chatgpt.js"
    _node_check(chatgpt_path)
    chatgpt = chatgpt_path.read_text(encoding="utf-8")
    assert chatgpt.count("ninja:reference-output-scope") == 2
    assert chatgpt.count("function ninjaReferencePromptMatches(") == 2
    assert patches._patch_reference_output_scope(worker) is False
    assert chatgpt_path.read_text(encoding="utf-8") == chatgpt

    helper_start = chatgpt.index("function ninjaReferencePromptMatches(")
    helper_end = chatgpt.index("  const fromAssistant", helper_start)
    helper = chatgpt[helper_start:helper_end]
    script = (
        helper
        + "\nconst assert = require('node:assert/strict');\n"
        "const prefix = 'Generate an image: ';\n"
        "const core = 'a blue mug with a red star';\n"
        "const prompt = prefix + core + '\\n\\nAspect ratio: 16:9.';\n"
        "// single node (full prompt with the gateway hint)\n"
        "assert.equal(ninjaReferencePromptMatches(prompt, prompt), true);\n"
        "// aggregated text from split nodes\n"
        "assert.equal(ninjaReferencePromptMatches(['Generate an image: a blue ', 'mug with a red star'].join(''), prompt), true);\n"
        "// markdown rendered away in the DOM\n"
        "assert.equal(ninjaReferencePromptMatches('Generate an image: a **blue** mug with a red star', prompt), true);\n"
        "// 'Aspect ratio' suffix ignored on either side\n"
        "assert.equal(ninjaReferencePromptMatches('Generate an image: a blue mug with a red star\\nAspect ratio: 16:9.', prefix + core), true);\n"
        "assert.equal(ninjaReferencePromptMatches('Generate an image: a blue mug with a red star', prompt), true);\n"
        "// unrelated text stays unmatched\n"
        "assert.equal(ninjaReferencePromptMatches('unrelated text about a cat', prompt), false);\n"
        "assert.equal(ninjaReferencePromptMatches('Generate an image: a red car', prompt), false);\n"
    )
    _run_node(script)

    # Upgrade an already-patched worker whose injected block is the old single-text-node
    # matcher. The regex must replace the whole block and keep node --check green.
    legacy_re = re.compile(r"(?ms)^  // ninja:reference-output-scope\n.*?^  \};$")
    downgraded, count = legacy_re.subn(lambda match: LEGACY_REFERENCE_ASSET, chatgpt)
    assert count == 2
    assert "ninjaReferencePromptMatches" not in downgraded
    chatgpt_path.write_text(downgraded, encoding="utf-8")
    assert patches._patch_reference_output_scope(worker) is True
    upgraded = chatgpt_path.read_text(encoding="utf-8")
    assert upgraded == chatgpt
    assert patches._patch_reference_output_scope(worker) is False
    _node_check(chatgpt_path)


def test_image_failure_detection_ignores_user_prompt_text(tmp_path):
    worker = _fresh_worker(tmp_path)
    assert patches._patch_image_failure_detect(worker) is True
    chatgpt_path = worker / "src" / "chatgpt.js"
    _node_check(chatgpt_path)
    _node_check(worker / "src" / "routes" / "images.js")
    chatgpt = chatgpt_path.read_text(encoding="utf-8")
    assert "assistantFailureText" in chatgpt
    assert "failedPhrases.some((phrase) => isNew(phrase))" not in chatgpt

    predicate_start = chatgpt.index("function imageOutcomePredicate(")
    predicate_end = chatgpt.index("async function readProgressIndicators(", predicate_start)
    predicate = chatgpt[predicate_start:predicate_end]
    script = (
        predicate
        + "\nconst assert = require('node:assert/strict');\n"
        "let assistantTurns = [];\n"
        "global.document = {\n"
        "  body: { innerText: 'Generate an image: Image generation failed and retry' },\n"
        "  querySelectorAll(selector) {\n"
        "    if (selector.includes(':assistant')) return assistantTurns;\n"
        "    return [];\n"
        "  },\n"
        "};\n"
        "const base = { previousImageIds: [], previousLargeImages: [], previousTailText: '' };\n"
        "// The user prompt contains the phrase, but no assistant turn does.\n"
        "assert.equal(imageOutcomePredicate(base), false);\n"
        "assistantTurns = [{ innerText: 'Image generation failed' }];\n"
        "assert.equal(imageOutcomePredicate({ ...base, previousTailText: 'old turn' }), 'generation_failed');\n"
        "assistantTurns = [{ innerText: 'Here is your image' }];\n"
        "assert.equal(imageOutcomePredicate({ ...base, previousTailText: 'old turn' }), false);\n"
    )
    _run_node(script)

    progress_start = chatgpt.index("async function readProgressIndicators(")
    progress_end = chatgpt.index("async function readUiErrorBanner(", progress_start)
    progress_fn = chatgpt[progress_start:progress_end]
    script = (
        progress_fn
        + "\nconst assert = require('node:assert/strict');\n"
        "let assistantTurns = [];\n"
        "global.document = {\n"
        "  body: { innerText: 'Generate an image: Image generation failed and retry' },\n"
        "  querySelectorAll(selector) {\n"
        "    if (selector.includes(':assistant')) return assistantTurns;\n"
        "    return [];\n"
        "  },\n"
        "  querySelector() { return null; },\n"
        "};\n"
        "const page = { evaluate: (fn, arg) => Promise.resolve(fn(arg)) };\n"
        "(async () => {\n"
        "  let progress = await readProgressIndicators(page, '');\n"
        "  assert.equal(progress.generationFailed, false);\n"
        "  assistantTurns = [{ innerText: 'Image generation failed' }];\n"
        "  progress = await readProgressIndicators(page, 'old turn');\n"
        "  assert.equal(progress.generationFailed, true);\n"
        "})().catch((error) => { console.error(error); process.exitCode = 1; });\n"
    )
    _run_node(script)


def test_image_failure_patch_upgrades_legacy_body_tail_probe(tmp_path):
    worker = _fresh_worker(tmp_path)
    assert patches._patch_image_failure_detect(worker) is True
    chatgpt_path = worker / "src" / "chatgpt.js"
    content = chatgpt_path.read_text(encoding="utf-8")

    legacy = content.replace(
        patches._IMAGE_FAILURE_PROBE, patches._IMAGE_FAILURE_PROBE_LEGACY, 1
    )
    assert legacy != content
    legacy = legacy.replace(
        "      generationFailed: isNewAssistantMatch(generationFailed),",
        "      generationFailed: isNewMatch(generationFailed),",
        1,
    )
    legacy = legacy.replace(patches._IMAGE_FAILURE_ASSISTANT_MATCHER + "\n", "", 1)
    assert "isNewAssistantMatch" not in legacy
    chatgpt_path.write_text(legacy, encoding="utf-8")

    assert patches._patch_image_failure_detect(worker) is True
    upgraded = chatgpt_path.read_text(encoding="utf-8")
    assert patches._IMAGE_FAILURE_PROBE in upgraded
    assert "isNewAssistantMatch(generationFailed)" in upgraded
    assert "assistantFailureText" in upgraded
    _node_check(chatgpt_path)
    assert patches._patch_image_failure_detect(worker) is False


def test_gateway_error_kinds_patch_adds_metrics_status_and_classification(tmp_path):
    worker = _fresh_worker(tmp_path)
    # A v1 worker already has the image-failure patch (image_generation_failed: 422) but
    # lacks the metrics keys and the other two status entries.
    assert patches._patch_image_failure_detect(worker) is True
    metrics_path = worker / "src" / "metrics.js"
    images_path = worker / "src" / "routes" / "images.js"
    before = metrics_path.read_text(encoding="utf-8")
    assert "no_new_image" not in before
    assert "image_generation_failed" not in before

    assert patches._patch_gateway_error_kinds(worker) is True
    _node_check(metrics_path)
    _node_check(images_path)

    metrics = metrics_path.read_text(encoding="utf-8")
    errors_start = metrics.index("  errors_total: {")
    errors_block = metrics[errors_start : metrics.index("\n  },", errors_start)]
    for key in patches._TYPED_ERROR_KINDS:
        assert len(re.findall(rf"(?m)^\s*{key}: 0,$", errors_block)) == 1, key
    labels = metrics[metrics.index("const DURATION_LABELS = ["):]
    labels = labels[: labels.index("];")]
    for key in patches._TYPED_ERROR_KINDS:
        assert f"'{key}'" in labels, key
    images = images_path.read_text(encoding="utf-8")
    for key in patches._TYPED_ERROR_KINDS:
        assert f"{key}: 422" in images, key
    assert metrics.count("ninja:typed-error-kinds") == 1

    assert patches._patch_gateway_error_kinds(worker) is False
    assert metrics_path.read_text(encoding="utf-8") == metrics
    assert images_path.read_text(encoding="utf-8") == images

    # classifyError honours err.code only when errors_total[code] exists.
    script = (
        "const assert = require('node:assert/strict');\n"
        f"const metrics = require({json.dumps(str(metrics_path))});\n"
        "for (const code of ['image_generation_failed', 'generation_failed', 'no_new_image']) {\n"
        "  assert.equal(metrics.classifyError('provider reported a problem', code), code);\n"
        "}\n"
        "assert.equal(metrics.classifyError('unexpected failure', 'not_a_registered_kind'), 'server_error');\n"
    )
    _run_node(script)


def test_parse_gateway_failure_no_new_image_and_message_fallback():
    body = {
        "error_kind": "no_new_image",
        "error": {
            "message": "No new image was generated in this conversation (stale image only)."
        },
    }
    parsed = parse_gateway_failure(422, body)
    assert parsed["kind"] == "no_new_image"
    assert parsed["certain_failure"] is True
    assert parsed["status"] == 422

    # Older gateway bodies carry server_error/empty kind but the same explicit message.
    for kind in ("server_error", ""):
        fallback = {"error": {"message": "No new image was generated in this conversation."}}
        if kind:
            fallback["error_kind"] = kind
        parsed = parse_gateway_failure(500, fallback)
        assert parsed["kind"] == "no_new_image", kind
        assert parsed["certain_failure"] is True

    # Unrelated server errors must stay ambiguous.
    parsed = parse_gateway_failure(
        500, {"error_kind": "server_error", "error": {"message": "socket closed"}}
    )
    assert parsed["kind"] == "server_error"
    assert parsed["certain_failure"] is False


def test_apply_worker_patches_fresh_copy_installs_every_marker(tmp_path):
    worker = _fresh_worker(tmp_path)
    applied = patches.apply_worker_patches(worker)
    assert "_patch_gateway_error_kinds" in applied
    text = "\n".join(
        path.read_text(encoding="utf-8", errors="replace")
        for path in (worker / "src").rglob("*.js")
    )
    missing = [key for key, marker in patches.PATCH_MARKERS.items() if marker not in text]
    assert missing == []
    for js in sorted((worker / "src").rglob("*.js")):
        _node_check(js)
