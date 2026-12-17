"""Unit tests for the post-generation quality gate."""

from pathlib import Path

import httpx
import pytest

from hub import quality_gate as quality


def test_strict_review_prompt_mentions_literals_and_json():
    prompt = quality.build_review_prompt("بنر با عدد ۱۵ و متن «خبر فوری»")
    assert "single wrong character fails" in prompt
    assert "numbers_score" in prompt and "verdict" in prompt
    assert "RTL" in prompt
    assert "۱۵" in prompt


def test_parse_review_normalises_and_caps_scores():
    review = quality.parse_review(
        'noise {"text_score": 6, "numbers_score": 3, "overall": 9, '
        '"issues": ["15 is 51"], "verdict": "pass"} tail'
    )
    assert review["text_score"] == 6
    assert review["numbers_score"] == 3
    # overall cannot exceed the weakest content score.
    assert review["overall"] == 3
    assert review["issues"] == ["15 is 51"]


def test_parse_review_rejects_non_json():
    with pytest.raises(ValueError):
        quality.parse_review("the image is fine, 10/10")


def test_needs_refinement_any_wrong_literal_forces_fix():
    review = quality.parse_review(
        '{"text_score": 6, "numbers_score": 3, "overall": 9, "verdict": "pass"}'
    )
    assert quality.needs_refinement(review, 8) is True
    clean = quality.parse_review(
        '{"text_score": 9, "numbers_score": 10, "overall": 9, "verdict": "pass"}'
    )
    assert quality.needs_refinement(clean, 8) is False


def test_correction_prompt_lists_issues_and_keeps_composition():
    prompt = quality.build_correction_prompt("poster", ["number 15 rendered as 51"])
    assert "SAME composition" in prompt
    assert "number 15 rendered as 51" in prompt
    assert "Change ONLY" in prompt


def test_improved_prefers_higher_overall_or_fewer_issues():
    old = {"overall": 6, "issues": ["a", "b"]}
    assert quality.improved(old, {"overall": 8, "issues": ["a"]}) is True
    assert quality.improved(old, {"overall": 6, "issues": ["a"]}) is True
    assert quality.improved(old, {"overall": 5, "issues": ["a", "b", "c"]}) is False


from helpers import auth


def test_generate_validates_quality_rounds(loaded):
    client, _ = loaded

    headers = auth(client)
    account = client.post(
        "/api/accounts", json={"name": "QL", "autostart": False}, headers=headers
    ).json()
    base = {
        "account_id": account["id"],
        "prompt": "a poster with the number 15",
    }
    assert client.post(
        "/api/generate", headers=headers, json=base | {"quality_rounds": 4}
    ).status_code == 422
    created = client.post(
        "/api/generate",
        headers=headers,
        json=base | {"quality_rounds": 2, "idempotency_key": "quality-loop-r1"},
    )
    assert created.status_code == 202
    job_id = created.json()["id"]
    job = client.get(f"/api/jobs/{job_id}").json()
    assert job["quality_rounds"] == 2

    conflicting = client.post(
        "/api/generate",
        headers=headers,
        json=base | {"quality_rounds": 1, "idempotency_key": "quality-loop-r1"},
    )
    assert conflicting.status_code == 409


def test_quality_loop_refines_until_score_improves(monkeypatch):
    from types import SimpleNamespace

    from hub import execution

    prompts = iter(
        [
            '{"text_score": 5, "numbers_score": 2, "overall": 5, "verdict": "fix", '
            '"issues": ["15 rendered as 51"]}',
            '{"text_score": 10, "numbers_score": 10, "overall": 10, "verdict": "pass"}',
        ]
    )
    calls = {"refine": 0}

    seen_payloads = []

    def fake_chat(url, secret, payload, timeout=180.0):
        seen_payloads.append(payload)
        return SimpleNamespace(
            status_code=200,
            data={"choices": [{"message": {"content": next(prompts)}}]},
        )

    def fake_generation(url, secret, payload, n):
        calls["refine"] += 1
        return SimpleNamespace(
            status_code=200, data={"data": [{"url": "https://example.test/refined.png"}]}
        )

    monkeypatch.setattr(execution, "request_chat", fake_chat)
    monkeypatch.setattr(execution, "request_generation", fake_generation)
    # Verified different bytes: the refinement is a genuinely new image.
    monkeypatch.setattr(
        execution,
        "_image_digest",
        lambda url: "a" * 64 if "orig" in url else "b" * 64,
    )

    ctx = SimpleNamespace(
        setting=lambda key: {"quality_gate": 0, "quality_threshold": 8}[key],
        upstream=lambda acc: "http://127.0.0.1:41000",
    )
    acc = {"api_secret": "x"}
    body, meta = execution._apply_quality_gate(
        ctx, acc, "a poster with the number 15", "conv-1",
        "https://chatgpt.com/g/g-p-demo-ninja/c/conv-1",
        {"data": [{"url": "orig.png"}]},
        {"n": 1}, "http://127.0.0.1:41000/v1/images/generations", "extended", 1, rounds=2,
    )
    assert calls["refine"] == 1
    assert body["data"][0]["url"] == "https://example.test/refined.png"
    assert meta["refined"] is True
    assert meta["attempts"] == 1
    assert meta["score"] == 10
    assert meta["original_urls"] == ["orig.png"]
    assert meta["conversation_url"].endswith("/g/g-p-demo-ninja/c/conv-1")
    assert seen_payloads and seen_payloads[0]["conversation_url"].endswith(
        "/g/g-p-demo-ninja/c/conv-1"
    )
    assert seen_payloads[0]["messages"][0]["content"]


def test_quality_loop_without_rounds_uses_global_mode(monkeypatch):
    from types import SimpleNamespace

    from hub import execution

    def fake_chat(url, secret, payload, timeout=180.0):
        return SimpleNamespace(
            status_code=200,
            data={
                "choices": [
                    {
                        "message": {
                            "content": '{"text_score": 9, "numbers_score": 9, '
                            '"overall": 9, "verdict": "pass"}'
                        }
                    }
                ]
            },
        )

    monkeypatch.setattr(execution, "request_chat", fake_chat)
    ctx = SimpleNamespace(
        setting=lambda key: {"quality_gate": 1, "quality_threshold": 8}[key],
        upstream=lambda acc: "http://127.0.0.1:41000",
    )
    body, meta = execution._apply_quality_gate(
        ctx, {"api_secret": "x"}, "p", "conv-1", None,
        {"data": [{"url": "orig.png"}]},
        {"n": 1}, "http://127.0.0.1:41000/v1/images/generations", "extended", 1, rounds=0,
    )
    assert body["data"][0]["url"] == "orig.png"
    assert meta["refines_allowed"] == 0
    assert meta["score"] == 9


def test_quality_prompt_template_validation_and_render():
    from hub import quality_gate as quality

    with pytest.raises(ValueError):
        quality.validate_template("too short")
    with pytest.raises(ValueError):
        quality.validate_template("no placeholder " + "x" * 120)
    rendered = quality.build_review_prompt(
        "BANNER 15",
        "RUBRIC {request} END " + "x" * 100,
    )
    assert "BANNER 15" in rendered and "RUBRIC" in rendered


def test_quality_prompt_api_roundtrip(loaded):
    from helpers import auth

    client, _ = loaded
    headers = auth(client)
    default = client.get("/api/quality/prompt", headers=headers)
    assert default.status_code == 200
    assert default.json()["is_custom"] is False
    template = "CUSTOM RUBRIC {request} strict characters " + "x" * 100
    saved = client.put(
        "/api/quality/prompt", headers=headers, json={"template": template}
    )
    assert saved.status_code == 200 and saved.json()["is_custom"] is True
    assert client.get("/api/quality/prompt", headers=headers).json()[
        "is_custom"
    ] is True
    bad = client.put(
        "/api/quality/prompt",
        headers=headers,
        json={"template": "missing placeholder " + "y" * 100},
    )
    assert bad.status_code == 422
    reset = client.delete("/api/quality/prompt", headers=headers)
    assert reset.status_code == 200 and reset.json()["is_custom"] is False


def test_quality_gate_v2_project_url_patch(tmp_path):
    """v2 must upgrade a v1 worker and carry project-aware conversation URLs."""
    import shutil

    from hub import gateway_patches as patches

    if not (Path("vendor/gpt-web-gateway/src/chatgpt.js")).is_file():
        pytest.skip("vendored gateway checkout is not installed (optional runtime)")
    worker = tmp_path / "gateway"
    (worker / "src" / "routes").mkdir(parents=True)
    shutil.copy("vendor/gpt-web-gateway/src/chatgpt.js", worker / "src" / "chatgpt.js")
    shutil.copy(
        "vendor/gpt-web-gateway/src/routes/images.js",
        worker / "src" / "routes" / "images.js",
    )
    assert patches._patch_quality_gate(worker) is True
    assert patches._patch_quality_gate_v2(worker) is True
    chatgpt = (worker / "src" / "chatgpt.js").read_text(encoding="utf-8", errors="replace")
    routes = (worker / "src" / "routes" / "images.js").read_text(
        encoding="utf-8", errors="replace"
    )
    assert "normalizeConversationUrl" in chatgpt
    assert "openConversationUrl(p, options.conversationUrl)" in chatgpt
    assert "conversationUrlFromPage(p.url())" in chatgpt
    assert "req.body.conversation_url" in routes
    assert "firstConversationUrl" in routes
    # guard-scope regressions: the text turn must open the URL, and the generations
    # handler must declare conversationUrl before using it
    assert (
        "\n      if (options.conversationId) await openConversation(p, options.conversationId);"
        not in chatgpt
    )
    complete = chatgpt[chatgpt.index("async function completeText") :]
    assert "if (options.conversationUrl) await openConversationUrl" in complete[:4000]
    assert routes.count("const conversationUrl = typeof req.body.conversation_url") >= 2
    assert routes.index("const conversationUrl = typeof req.body.conversation_url") < routes.index(
        "conversationUrl: i === 0 ? conversationUrl : undefined"
    )
    # idempotent on the upgraded copy
    assert patches._patch_quality_gate_v2(worker) is False


def test_quality_meta_json_never_truncates(monkeypatch):
    import json

    from hub import execution

    huge = {
        "quality_loop": True,
        "score": 7,
        "verdict": "fix",
        "conversation_url": "https://chatgpt.com/g/g-p-x/c/abc",
        "history": [
            {"attempt": i, "overall": 5, "issues": ["x" * 400] * 8} for i in range(6)
        ],
        "review": {"overall": 5, "issues": ["y" * 500] * 10},
        "original_urls": ["https://example.test/u%d.png" % i for i in range(20)],
    }
    raw = execution._quality_meta_json(huge)
    assert len(raw) <= 3900
    parsed = json.loads(raw)  # must be valid JSON, never a sliced fragment
    assert parsed["score"] == 7
    assert len(parsed.get("history", [])) <= 4

def test_quality_loop_keeps_complete_batch_when_refinement_is_partial(monkeypatch):
    from types import SimpleNamespace

    from hub import execution

    review = iter([
        '{"text_score": 5, "numbers_score": 4, "overall": 5, "verdict": "fix", "issues": ["wrong 15"]}',
        '{"text_score": 10, "numbers_score": 10, "overall": 10, "verdict": "pass"}',
    ])

    def fake_chat(url, secret, payload, timeout=180.0):
        return SimpleNamespace(status_code=200, data={"choices": [{"message": {"content": next(review)}}]})

    def fake_generation(url, secret, payload, n):
        # one image instead of the two the original request produced
        return SimpleNamespace(status_code=200, data={"data": [{"url": "only-one.png"}]})

    monkeypatch.setattr(execution, "request_chat", fake_chat)
    monkeypatch.setattr(execution, "request_generation", fake_generation)

    def no_digest(url):
        raise AssertionError("a partial batch must be rejected before any digest fetch")

    monkeypatch.setattr(execution, "_image_digest", no_digest)
    ctx = SimpleNamespace(
        setting=lambda key: {"quality_gate": 0, "quality_threshold": 8}[key],
        upstream=lambda acc: "http://127.0.0.1:41000",
    )
    body, meta = execution._apply_quality_gate(
        ctx, {"api_secret": "x"}, "p", "conv-1", None,
        {"data": [{"url": "a.png"}, {"url": "b.png"}]},
        {"n": 2}, "http://127.0.0.1:41000/v1/images/generations", "extended", 2, rounds=1,
    )
    assert body["data"] == [{"url": "a.png"}, {"url": "b.png"}]
    assert meta["refined"] is False
    assert "fewer" not in meta["error"] and "1/2" in meta["error"]


def test_quality_loop_rejects_identical_refinement(monkeypatch):
    from types import SimpleNamespace

    from hub import execution

    reviews = iter([
        '{"text_score": 5, "numbers_score": 5, "overall": 5, "verdict": "fix", "issues": ["bad"]}',
        '{"text_score": 10, "numbers_score": 10, "overall": 10, "verdict": "pass"}',
    ])
    edit_calls = []

    def fake_chat(url, secret, payload, timeout=180.0):
        return SimpleNamespace(
            status_code=200,
            data={"choices": [{"message": {"content": next(reviews)}}]},
        )

    def fake_generation(url, secret, payload, n):
        return SimpleNamespace(
            status_code=200, data={"data": [{"url": "http://127.0.0.1:41000/images/same.png"}]}
        )

    def fake_edit(url, secret, raw, mime, filename, prompt, n=1, thinking_mode=None, timeout=720.0):
        edit_calls.append(1)
        return SimpleNamespace(
            status_code=200,
            data={"data": [{"url": "http://127.0.0.1:41000/images/edited-same.png"}]},
        )

    monkeypatch.setattr(execution, "request_chat", fake_chat)
    monkeypatch.setattr(execution, "request_generation", fake_generation)
    monkeypatch.setattr(execution, "request_edit", fake_edit)
    monkeypatch.setattr(execution, "_download_image_bytes", lambda url: (b"same-bytes", "image/png"))
    # Every URL hashes to the same bytes: both the same-chat candidate and the edit
    # fallback are proved identical to the original and must not replace it.
    monkeypatch.setattr(execution, "_image_digest", lambda url: "a" * 64)
    ctx = SimpleNamespace(
        setting=lambda key: {"quality_gate": 0, "quality_threshold": 8}[key],
        upstream=lambda acc: "http://127.0.0.1:41000",
    )
    body, meta = execution._apply_quality_gate(
        ctx, {"api_secret": "x"}, "p", "conv-1", None,
        {"data": [{"url": "http://127.0.0.1:41000/images/orig.png"}]},
        {"n": 1}, "http://127.0.0.1:41000/v1/images/generations", "extended", 1, rounds=1,
    )
    assert body["data"][0]["url"].endswith("orig.png")
    assert meta["refined"] is False
    assert "identical" in meta["error"]
    # Identical bytes are a deterministic "no new image", so the edit fallback was tried;
    # its identical result was rejected as well.
    assert edit_calls == [1]


def test_quality_loop_falls_back_to_image_edit(monkeypatch):
    from types import SimpleNamespace

    from hub import execution

    reviews = iter([
        '{"text_score": 5, "numbers_score": 5, "overall": 5, "verdict": "fix", "issues": ["wrong 15"]}',
        '{"text_score": 10, "numbers_score": 10, "overall": 10, "verdict": "pass"}',
    ])
    payloads = []

    def fake_chat(url, secret, payload, timeout=180.0):
        payloads.append(payload)
        return SimpleNamespace(
            status_code=200,
            data={"choices": [{"message": {"content": next(reviews)}}]},
        )

    def fake_same_chat_generation(url, secret, payload, n):
        # the reused chat returned no new image
        return SimpleNamespace(status_code=500, data={"error_kind": "generation_failed"})

    def fake_edit(url, secret, raw, mime, filename, prompt, n=1, thinking_mode=None, timeout=720.0):
        assert raw == b"original-bytes"
        return SimpleNamespace(
            status_code=200,
            data={
                "data": [{"url": "http://127.0.0.1:41000/images/edited.png"}],
                "applied": {"conversation_url": "https://chatgpt.com/g/g-p-x/c/edited-chat"},
            },
        )

    monkeypatch.setattr(execution, "request_chat", fake_chat)
    monkeypatch.setattr(execution, "request_generation", fake_same_chat_generation)
    monkeypatch.setattr(execution, "request_edit", fake_edit)
    monkeypatch.setattr(execution, "_download_image_bytes", lambda url: (b"original-bytes", "image/png"))
    monkeypatch.setattr(execution, "_image_digest", lambda url: "a" * 64 if "orig" in url else "b" * 64)

    ctx = SimpleNamespace(
        setting=lambda key: {"quality_gate": 0, "quality_threshold": 8}[key],
        upstream=lambda acc: "http://127.0.0.1:41000",
    )
    body, meta = execution._apply_quality_gate(
        ctx, {"api_secret": "x"}, "p", "conv-1", None,
        {"data": [{"url": "http://127.0.0.1:41000/images/orig.png"}]},
        {"n": 1}, "http://127.0.0.1:41000/v1/images/generations", "extended", 1, rounds=1,
    )
    assert meta["refine_method"] == "edit"
    assert meta["refined"] is True
    assert body["data"][0]["url"].endswith("edited.png")
    assert any("edited-chat" in str(p.get("conversation_url", "")) for p in payloads)


def _gate_ctx(mode=0):
    from types import SimpleNamespace

    return SimpleNamespace(
        setting=lambda key: {"quality_gate": mode, "quality_threshold": 8}[key],
        upstream=lambda acc: "http://127.0.0.1:41000",
    )


def _review_bot(reviews):
    from types import SimpleNamespace

    def fake_chat(url, secret, payload, timeout=180.0):
        return SimpleNamespace(
            status_code=200,
            data={"choices": [{"message": {"content": next(reviews)}}]},
        )

    return fake_chat


def _low_then_high():
    return iter(
        [
            '{"text_score": 5, "numbers_score": 5, "overall": 5, "verdict": "fix", '
            '"issues": ["wrong 15"]}',
            '{"text_score": 10, "numbers_score": 10, "overall": 10, "verdict": "pass"}',
        ]
    )


_ORIGINAL_BODY = {"data": [{"url": "http://127.0.0.1:41000/images/orig.png"}]}


def test_classify_refinement_states(monkeypatch):
    from hub import execution

    original = {"data": [{"url": "http://127.0.0.1:41000/images/a.png"}]}
    other = {"data": [{"url": "http://127.0.0.1:41000/images/b.png"}]}

    # Verified different bytes -> a usable new image.
    monkeypatch.setattr(
        execution,
        "_image_digest",
        lambda url: "a" * 64 if url.endswith("a.png") else "b" * 64,
    )
    assert execution._classify_refinement(original, other) == "ok"
    assert execution._refinement_problem(original, other) is None

    # Verified identical bytes -> deterministic "no new image".
    monkeypatch.setattr(execution, "_image_digest", lambda url: "a" * 64)
    assert execution._classify_refinement(original, other) == "identical"
    assert "identical" in execution._refinement_problem(original, other)

    # Same URL is rejected before any digest fetch; partial batches too.
    def no_digest(url):
        raise AssertionError("same-URL/partial rejection must not fetch digests")

    monkeypatch.setattr(execution, "_image_digest", no_digest)
    same_url = {"data": [{"url": "http://127.0.0.1:41000/images/a.png"}]}
    assert execution._classify_refinement(original, same_url) == "same_url"
    assert "URL" in execution._refinement_problem(original, same_url)
    assert execution._classify_refinement(
        {"data": [{"url": "u1"}, {"url": "u2"}]}, {"data": [{"url": "u3"}]}
    ) == "partial"
    assert execution._classify_refinement(original, {"data": [], "partial": True}) == "partial"

    # Unreadable digests / malformed bodies are unverifiable, never "ok".
    monkeypatch.setattr(execution, "_image_digest", lambda url: None)
    assert execution._classify_refinement(original, other) == "unverifiable"
    problem = execution._refinement_problem(original, other)
    assert problem and "verified" in problem
    assert execution._classify_refinement(original, None) == "unverifiable"
    assert execution._classify_refinement(original, {"data": "not-a-list"}) == "unverifiable"


@pytest.mark.parametrize(
    "exc",
    [
        pytest.param(httpx.ReadTimeout("refine timed out"), id="read-timeout"),
        pytest.param(httpx.ReadError("connection reset"), id="read-error"),
        pytest.param(RuntimeError("socket closed"), id="other-exception"),
    ],
)
def test_quality_loop_uncertain_attempt_does_not_edit_or_replay(monkeypatch, exc):
    from types import SimpleNamespace

    from hub import execution

    edits = []

    def fake_generation(url, secret, payload, n):
        raise exc

    def fake_edit(url, secret, raw, mime, filename, prompt, n=1, thinking_mode=None, timeout=720.0):
        edits.append(1)
        return SimpleNamespace(
            status_code=200,
            data={"data": [{"url": "http://127.0.0.1:41000/images/edited.png"}]},
        )

    monkeypatch.setattr(execution, "request_chat", _review_bot(_low_then_high()))
    monkeypatch.setattr(execution, "request_generation", fake_generation)
    monkeypatch.setattr(execution, "request_edit", fake_edit)
    monkeypatch.setattr(execution, "_download_image_bytes", lambda url: (b"original-bytes", "image/png"))
    monkeypatch.setattr(
        execution, "_image_digest", lambda url: "a" * 64 if "orig" in url else "b" * 64
    )
    body, meta = execution._apply_quality_gate(
        _gate_ctx(), {"api_secret": "x"}, "p", "conv-1", None,
        _ORIGINAL_BODY, {"n": 1},
        "http://127.0.0.1:41000/v1/images/generations", "extended", 1, rounds=1,
    )
    assert body == _ORIGINAL_BODY
    assert edits == []  # never a second generation after an uncertain same-chat attempt
    assert meta["refined"] is False
    assert meta["refine_uncertain"] is True
    assert "uncertain" in meta["error"]
    assert meta["refine_same_chat_error"]


@pytest.mark.parametrize(
    "status,data",
    [
        pytest.param(500, {"error_kind": "server_error"}, id="server-error"),
        pytest.param(500, {"error_kind": "timeout"}, id="timeout-kind"),
        pytest.param(500, None, id="empty-body"),
        pytest.param(503, {"error": {"message": "boom"}}, id="empty-kind"),
    ],
)
def test_quality_loop_uncertain_http_failure_does_not_edit(monkeypatch, status, data):
    from types import SimpleNamespace

    from hub import execution

    edits = []

    def fake_generation(url, secret, payload, n):
        return SimpleNamespace(status_code=status, data=data)

    def fake_edit(url, secret, raw, mime, filename, prompt, n=1, thinking_mode=None, timeout=720.0):
        edits.append(1)
        return SimpleNamespace(
            status_code=200,
            data={"data": [{"url": "http://127.0.0.1:41000/images/edited.png"}]},
        )

    monkeypatch.setattr(execution, "request_chat", _review_bot(_low_then_high()))
    monkeypatch.setattr(execution, "request_generation", fake_generation)
    monkeypatch.setattr(execution, "request_edit", fake_edit)
    monkeypatch.setattr(execution, "_download_image_bytes", lambda url: (b"original-bytes", "image/png"))
    monkeypatch.setattr(
        execution, "_image_digest", lambda url: "a" * 64 if "orig" in url else "b" * 64
    )
    body, meta = execution._apply_quality_gate(
        _gate_ctx(), {"api_secret": "x"}, "p", "conv-1", None,
        _ORIGINAL_BODY, {"n": 1},
        "http://127.0.0.1:41000/v1/images/generations", "extended", 1, rounds=1,
    )
    assert body == _ORIGINAL_BODY
    assert edits == []
    assert meta["refined"] is False
    assert meta["refine_uncertain"] is True
    assert f"HTTP {status}" in meta["error"]


@pytest.mark.parametrize(
    "status,data",
    [
        pytest.param(422, {"error_kind": "generation_failed"}, id="generation-failed"),
        pytest.param(500, {"error_kind": "image_generation_failed"}, id="image-generation-failed"),
        pytest.param(422, {"error_kind": "invalid_request"}, id="invalid-request"),
        # The reused-chat refine patch raises no_new_image -> HTTP 422 (typed-error-kinds).
        pytest.param(422, {"error_kind": "no_new_image"}, id="no-new-image"),
        # Older gateway builds surface no_new_image only through the message/500 path.
        pytest.param(
            500,
            {"error": {"message": "No new image was generated in this conversation (stale image only)."}},
            id="no-new-image-message-fallback",
        ),
    ],
)
def test_quality_loop_certain_failure_allows_edit(monkeypatch, status, data):
    from types import SimpleNamespace

    from hub import execution

    edits = []

    def fake_generation(url, secret, payload, n):
        return SimpleNamespace(status_code=status, data=data)

    def fake_edit(url, secret, raw, mime, filename, prompt, n=1, thinking_mode=None, timeout=720.0):
        edits.append(1)
        return SimpleNamespace(
            status_code=200,
            data={
                "data": [{"url": "http://127.0.0.1:41000/images/edited.png"}],
                "applied": {"conversation_url": "https://chatgpt.com/g/g-p-x/c/edited-chat"},
            },
        )

    monkeypatch.setattr(execution, "request_chat", _review_bot(_low_then_high()))
    monkeypatch.setattr(execution, "request_generation", fake_generation)
    monkeypatch.setattr(execution, "request_edit", fake_edit)
    monkeypatch.setattr(execution, "_download_image_bytes", lambda url: (b"original-bytes", "image/png"))
    monkeypatch.setattr(
        execution, "_image_digest", lambda url: "a" * 64 if "orig" in url else "b" * 64
    )
    body, meta = execution._apply_quality_gate(
        _gate_ctx(), {"api_secret": "x"}, "p", "conv-1", None,
        _ORIGINAL_BODY, {"n": 1},
        "http://127.0.0.1:41000/v1/images/generations", "extended", 1, rounds=1,
    )
    assert edits == [1]
    assert meta["refine_method"] == "edit"
    assert meta["refined"] is True
    assert body["data"][0]["url"].endswith("edited.png")
    assert "refine_uncertain" not in meta


def test_quality_loop_identical_same_chat_falls_back_to_edit(monkeypatch):
    from types import SimpleNamespace

    from hub import execution

    edit_calls = []

    def fake_generation(url, secret, payload, n):
        # The reused chat returned the old image bytes under a fresh URL.
        return SimpleNamespace(
            status_code=200,
            data={"data": [{"url": "http://127.0.0.1:41000/images/stale-copy.png"}]},
        )

    def fake_edit(url, secret, raw, mime, filename, prompt, n=1, thinking_mode=None, timeout=720.0):
        edit_calls.append(1)
        return SimpleNamespace(
            status_code=200,
            data={"data": [{"url": "http://127.0.0.1:41000/images/edited.png"}]},
        )

    monkeypatch.setattr(execution, "request_chat", _review_bot(_low_then_high()))
    monkeypatch.setattr(execution, "request_generation", fake_generation)
    monkeypatch.setattr(execution, "request_edit", fake_edit)
    monkeypatch.setattr(execution, "_download_image_bytes", lambda url: (b"original-bytes", "image/png"))
    # stale-copy.png has the original bytes; edited.png is genuinely different.
    monkeypatch.setattr(
        execution,
        "_image_digest",
        lambda url: "a" * 64 if url.endswith(("orig.png", "stale-copy.png")) else "b" * 64,
    )
    body, meta = execution._apply_quality_gate(
        _gate_ctx(), {"api_secret": "x"}, "p", "conv-1", None,
        _ORIGINAL_BODY, {"n": 1},
        "http://127.0.0.1:41000/v1/images/generations", "extended", 1, rounds=1,
    )
    assert edit_calls == [1]
    assert meta["refine_method"] == "edit"
    assert meta["refined"] is True
    assert body["data"][0]["url"].endswith("edited.png")


def test_quality_loop_unverifiable_digest_is_rejected_without_edit(monkeypatch):
    from types import SimpleNamespace

    from hub import execution

    edits = []

    def fake_generation(url, secret, payload, n):
        return SimpleNamespace(
            status_code=200,
            data={"data": [{"url": "http://127.0.0.1:41000/images/refined.png"}]},
        )

    def fake_edit(url, secret, raw, mime, filename, prompt, n=1, thinking_mode=None, timeout=720.0):
        edits.append(1)
        return SimpleNamespace(
            status_code=200,
            data={"data": [{"url": "http://127.0.0.1:41000/images/edited.png"}]},
        )

    monkeypatch.setattr(execution, "request_chat", _review_bot(_low_then_high()))
    monkeypatch.setattr(execution, "request_generation", fake_generation)
    monkeypatch.setattr(execution, "request_edit", fake_edit)
    monkeypatch.setattr(execution, "_image_digest", lambda url: None)  # bytes cannot be verified
    body, meta = execution._apply_quality_gate(
        _gate_ctx(), {"api_secret": "x"}, "p", "conv-1", None,
        _ORIGINAL_BODY, {"n": 1},
        "http://127.0.0.1:41000/v1/images/generations", "extended", 1, rounds=1,
    )
    assert body == _ORIGINAL_BODY
    assert edits == []  # unverifiable bytes must not trigger a second generation
    assert meta["refined"] is False
    assert meta["refine_uncertain"] is True
    assert "uncertain" in meta["error"]


def test_quality_loop_same_url_is_rejected_before_digest_and_keeps_original(monkeypatch):
    from types import SimpleNamespace

    from hub import execution

    original = {"data": [{"url": "http://127.0.0.1:41000/images/same.png"}]}
    edits = []

    def fake_generation(url, secret, payload, n):
        return SimpleNamespace(status_code=200, data=original)

    def fake_edit(url, secret, raw, mime, filename, prompt, n=1, thinking_mode=None, timeout=720.0):
        edits.append(1)
        return SimpleNamespace(
            status_code=200,
            data={"data": [{"url": "http://127.0.0.1:41000/images/edited.png"}]},
        )

    def no_digest(url):
        raise AssertionError("same URL must be rejected before any digest fetch")

    monkeypatch.setattr(execution, "request_chat", _review_bot(_low_then_high()))
    monkeypatch.setattr(execution, "request_generation", fake_generation)
    monkeypatch.setattr(execution, "request_edit", fake_edit)
    monkeypatch.setattr(execution, "_image_digest", no_digest)
    # Keep the edit path unavailable so the original is kept and no digest is ever needed.
    monkeypatch.setattr(
        execution, "_edit_refinement", lambda *a, **k: edits.append("edit-refinement")
    )
    body, meta = execution._apply_quality_gate(
        _gate_ctx(), {"api_secret": "x"}, "p", "conv-1", None,
        original, {"n": 1},
        "http://127.0.0.1:41000/v1/images/generations", "extended", 1, rounds=1,
    )
    assert body == original
    assert meta["refined"] is False
    assert "original batch" in meta["error"]
    # Same URL is a deterministic "no new image", so the edit fallback was allowed to try.
    assert edits == ["edit-refinement"]
    assert edits.count(1) == 0


def test_quality_loop_same_url_allows_edit_fallback(monkeypatch):
    from types import SimpleNamespace

    from hub import execution

    original = {"data": [{"url": "http://127.0.0.1:41000/images/same.png"}]}
    edit_calls = []

    def fake_generation(url, secret, payload, n):
        return SimpleNamespace(status_code=200, data=original)

    def fake_edit(url, secret, raw, mime, filename, prompt, n=1, thinking_mode=None, timeout=720.0):
        edit_calls.append(1)
        return SimpleNamespace(
            status_code=200,
            data={"data": [{"url": "http://127.0.0.1:41000/images/edited.png"}]},
        )

    monkeypatch.setattr(execution, "request_chat", _review_bot(_low_then_high()))
    monkeypatch.setattr(execution, "request_generation", fake_generation)
    monkeypatch.setattr(execution, "request_edit", fake_edit)
    monkeypatch.setattr(execution, "_download_image_bytes", lambda url: (b"original-bytes", "image/png"))
    monkeypatch.setattr(
        execution,
        "_image_digest",
        lambda url: "a" * 64 if url.endswith("same.png") else "b" * 64,
    )
    body, meta = execution._apply_quality_gate(
        _gate_ctx(), {"api_secret": "x"}, "p", "conv-1", None,
        original, {"n": 1},
        "http://127.0.0.1:41000/v1/images/generations", "extended", 1, rounds=1,
    )
    assert edit_calls == [1]
    assert meta["refine_method"] == "edit"
    assert meta["refined"] is True
    assert body["data"][0]["url"].endswith("edited.png")


def test_text_overlay_extracts_only_explicit_literals():
    from hub import text_overlay

    prompt = (
        'A banner with «کد پیگیری ۷۳۹۲-الف» and "INV-2026/0042". '
        "Headline: «آزمون کیفیت ۱۵»\nFooter: «تلفن: ۰۹۱۲۳۴۵۶۷۸۹»"
    )
    literals = text_overlay.extract_literals(prompt)
    assert len(literals) == 4, literals
    assert all("«" not in item and "and" != item for item in literals)
    assert "INV-2026/0042" in literals
    guided = text_overlay.no_text_guidance(prompt, literals)
    assert "NO text" in guided and "Do NOT attempt to render them" in guided


def test_text_overlay_renders_exact_literal_bytes(loaded):
    import base64
    import io

    from hub import text_overlay
    from PIL import Image

    image = Image.new("RGB", (900, 500), (12, 24, 48))
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    raw = buffer.getvalue()
    literal = "کد پیگیری ۷۳۹۲-الف"
    out = text_overlay.render(raw, [literal])
    assert out != raw
    composed = Image.open(io.BytesIO(out))
    assert composed.size == (900, 500)
    # Deterministic: the same literal always produces the same pixels.
    assert text_overlay.render(raw, [literal]) == out


def test_generation_request_accepts_text_overlay(loaded):
    from helpers import auth

    client, _ = loaded
    headers = auth(client)
    account = client.post(
        "/api/accounts", json={"name": "Overlay", "autostart": False}, headers=headers
    ).json()
    created = client.post(
        "/api/generate",
        headers=headers,
        json={
            "account_id": account["id"],
            "prompt": "A banner with «EXACT-42»",
            "text_overlay": True,
            "quality_rounds": 0,
        },
    )
    assert created.status_code == 202
    job = client.get("/api/jobs/" + created.json()["id"]).json()
    assert bool(job["text_overlay"]) is True
    conflict = client.post(
        "/api/generate",
        headers=headers,
        json={
            "account_id": account["id"],
            "prompt": "A banner with «EXACT-42»",
            "text_overlay": False,
            "idempotency_key": "overlay-conflict-key",
        },
    )
    assert conflict.status_code == 202
