// Full-screen image viewer with zoom (buttons, wheel, double-click) and drag pan.
import { $, uiIcon, esc } from "./dom.js";

const view = { scale: 1, x: 0, y: 0, initialized: false, drag: null };

function clampScale(value) {
  return Math.max(0.5, Math.min(6, Math.round(value * 100) / 100));
}

function applyTransform() {
  const img = $("lightboxImage");
  const stage = $("lightboxStage");
  if (!img || !stage) return;
  img.style.transform = `translate(${view.x}px, ${view.y}px) scale(${view.scale})`;
  stage.classList.toggle("dragging", Boolean(view.drag));
  $("lightboxZoomLevel").textContent = `${Math.round(view.scale * 100)}%`;
}

function resetView() {
  view.scale = 1;
  view.x = 0;
  view.y = 0;
  applyTransform();
}

function zoomBy(delta, clientX, clientY) {
  const stage = $("lightboxStage");
  const img = $("lightboxImage");
  if (!stage || !img) return;
  const next = clampScale(view.scale + delta);
  if (next === view.scale) return;
  if (clientX != null && clientY != null) {
    const rect = stage.getBoundingClientRect();
    const cx = clientX - (rect.left + rect.width / 2);
    const cy = clientY - (rect.top + rect.height / 2);
    const ratio = next / view.scale;
    view.x = cx - (cx - view.x) * ratio;
    view.y = cy - (cy - view.y) * ratio;
  }
  view.scale = next;
  applyTransform();
}

export function openLightbox({ url, title = "Image", caption = "", downloadUrl = "" } = {}) {
  const dialog = $("lightbox");
  if (!dialog || !url) return;
  const img = $("lightboxImage");
  const titleEl = $("lightboxTitle");
  const captionEl = $("lightboxCaption");
  const downloadEl = $("lightboxDownload");
  img.src = url;
  img.alt = title || "Image preview";
  if (titleEl) titleEl.textContent = title || "Image";
  if (captionEl) captionEl.textContent = caption || "";
  if (downloadEl) {
    downloadEl.hidden = !downloadUrl;
    if (downloadUrl) downloadEl.href = downloadUrl;
  }
  resetView();
  if (!dialog.open) dialog.showModal();
}

export function initLightbox() {
  const dialog = $("lightbox");
  if (!dialog || view.initialized) return;
  view.initialized = true;
  const stage = $("lightboxStage");
  const img = $("lightboxImage");
  const close = () => dialog.open && dialog.close();
  $("lightboxClose").addEventListener("click", close);
  $("lightboxZoomIn").addEventListener("click", () => zoomBy(0.25));
  $("lightboxZoomOut").addEventListener("click", () => zoomBy(-0.25));
  $("lightboxReset").addEventListener("click", resetView);
  dialog.addEventListener("close", () => {
    view.drag = null;
    if (img) img.style.transform = "";
    view.scale = 1;
    view.x = 0;
    view.y = 0;
    if (img) img.removeAttribute("src");
  });
  dialog.addEventListener("click", (event) => {
    // click on the dark backdrop area (not on the image or toolbars) closes.
    if (event.target === dialog) close();
  });
  stage.addEventListener(
    "wheel",
    (event) => {
      event.preventDefault();
      zoomBy(event.deltaY < 0 ? 0.15 : -0.15, event.clientX, event.clientY);
    },
    { passive: false },
  );
  stage.addEventListener("dblclick", () => {
    if (view.scale > 1) resetView();
    else {
      view.scale = 2;
      applyTransform();
    }
  });
  stage.addEventListener("pointerdown", (event) => {
    if (view.scale <= 1) return;
    if (event.button !== 0) return;
    view.drag = { x: event.clientX - view.x, y: event.clientY - view.y };
    stage.setPointerCapture?.(event.pointerId);
    applyTransform();
    event.preventDefault();
  });
  stage.addEventListener("pointermove", (event) => {
    if (!view.drag) return;
    view.x = event.clientX - view.drag.x;
    view.y = event.clientY - view.drag.y;
    applyTransform();
  });
  const endDrag = (event) => {
    if (!view.drag) return;
    view.drag = null;
    stage.releasePointerCapture?.(event.pointerId);
    applyTransform();
  };
  stage.addEventListener("pointerup", endDrag);
  stage.addEventListener("pointercancel", endDrag);
}

export { esc, uiIcon };
