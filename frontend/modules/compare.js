// Before/after image comparison slider (Quality Loop original vs repaired image).
// The hidden full-size range input drives dragging and keyboard arrows; the CSS clip-path
// reveals the "before" layer up to the handle position.

export function mountCompare(container, options = {}) {
  if (!container) return null;
  const { beforeUrl, afterUrl, beforeLabel = "Before", afterLabel = "After" } = options;
  if (!beforeUrl || !afterUrl) return null;
  container.innerHTML = `
    <div class="compare" style="--pos: 50%">
      <img class="compare-after" alt="Repaired output" src="${afterUrl}" draggable="false" />
      <img class="compare-before" alt="Original output before repair" src="${beforeUrl}" draggable="false" />
      <span class="compare-divider" aria-hidden="true"></span>
      <span class="compare-handle" aria-hidden="true"></span>
      <input class="compare-range" type="range" min="0" max="100" step="1" value="50"
        aria-label="Compare original and repaired image" />
    </div>
    <div class="compare-labels"><span><b>Before</b> · ${beforeLabel}</span><span><b>After</b> · ${afterLabel}</span></div>`;
  const root = container.querySelector(".compare");
  const range = container.querySelector(".compare-range");
  const setPos = (value) => {
    const clamped = Math.max(0, Math.min(100, Number(value) || 0));
    root.style.setProperty("--pos", `${clamped}%`);
  };
  range.addEventListener("input", () => setPos(range.value));
  range.addEventListener("keydown", (event) => {
    if (event.key === "ArrowLeft" || event.key === "ArrowDown") {
      event.preventDefault();
      range.value = String(Math.max(0, Number(range.value) - 5));
      setPos(range.value);
    } else if (event.key === "ArrowRight" || event.key === "ArrowUp") {
      event.preventDefault();
      range.value = String(Math.min(100, Number(range.value) + 5));
      setPos(range.value);
    } else if (event.key === "Home" || event.key === "End") {
      event.preventDefault();
      range.value = event.key === "Home" ? "0" : "100";
      setPos(range.value);
    }
  });
  let failed = false;
  const fail = () => {
    if (failed) return;
    failed = true;
    container.innerHTML =
      '<div class="compare-unavailable">The original preview is no longer available on this worker — only the delivered image can be shown.</div>';
  };
  for (const img of container.querySelectorAll(".compare img")) {
    img.addEventListener("error", fail);
    if (img.complete && img.naturalWidth === 0) fail();
  }
  return container;
}
