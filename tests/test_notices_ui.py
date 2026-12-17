"""Owner notice UI contract: banner element, data wiring, styles and preview parity."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FRONTEND = ROOT / "frontend"


def _read(rel):
    return (FRONTEND / rel).read_text(encoding="utf-8")


def test_owner_notice_banner_is_wired_end_to_end():
    index = _read("index.html")
    assert 'id="ownerNotice"' in index
    assert 'class="notice owner-notice"' in index
    assert 'role="alert"' in index
    assert index.index('id="ownerNotice"') < index.index('data-page="overview"')

    controller = _read("modules/controller.js")
    assert '["notices", "/api/notices"]' in controller

    state = _read("modules/state.js")
    assert "notices: { items: [], unread: 0 }" in state

    views = _read("modules/views.js")
    assert 'import { renderOwnerNotices } from "./notices_ui.js";' in views
    assert "renderOwnerNotices();" in views

    ui = _read("modules/notices_ui.js")
    assert "export function renderOwnerNotices" in ui
    assert "/api/notices/ack-all" in ui
    assert "اعلان مالک" in ui
    assert "no_paid_accounts" in ui
    assert "ownerNoticeAck" in ui
    # XSS-safe: notice text is escaped before insertion.
    assert "esc(m)" in ui
    assert "${m}" not in ui  # never interpolate raw notice text

    css = _read("styles/features.css")
    assert ".owner-notice" in css
    assert ".owner-notice[hidden]" in css


def test_notices_ui_preview_copies_match_frontend():
    for rel in (
        "index.html",
        "modules/notices_ui.js",
        "modules/controller.js",
        "modules/state.js",
        "modules/views.js",
        "styles/features.css",
    ):
        src = FRONTEND / rel
        dst = ROOT / "preview" / "dist" / "static" / rel
        assert dst.is_file(), f"preview copy missing: {dst}"
        assert src.read_bytes() == dst.read_bytes(), f"preview drift: {rel}"
