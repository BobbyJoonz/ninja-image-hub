// Pure prompt coaching: mirrors the server's overlay literal extraction and validates
// option combinations before the request is queued. No DOM access here so it is unit-testable.

const QUOTED = /[«"'“]([^«»"'“”\n]{2,200})[»"'”]/g;
const LABEL =
  /(?:^|\n)\s*(headline|badge|footer|title|text|label|heading|کد|عنوان|متن|پانویس|برچسب)\s*[:：]\s*([^\n]{2,200})/gi;

/** Exact strings the guaranteed-text overlay will typeset (same rules as hub/text_overlay.py). */
export function extractOverlayLiterals(prompt) {
  const text = String(prompt || "");
  const found = [];
  const push = (value) => {
    const clean = String(value || "")
      .trim()
      .replace(/^[«»"'“”„]+|[«»"'“”„]+$/g, "");
    if (clean && clean.length <= 200 && !found.includes(clean)) found.push(clean);
  };
  for (const match of text.matchAll(QUOTED)) push(match[1]);
  for (const match of text.matchAll(LABEL)) push(match[2]);
  return found.slice(0, 8);
}

const TEXT_INTENT =
  /\b(text|title|headline|caption|label|banner|poster|logo|typography|number|price|phone|slogan|quote)\b|متن|عنوان|بنر|پوستر|عدد|قیمت|شماره|شعار/i;

/**
 * Review the current generator options and return actionable hints.
 * Each hint: { tone: "ok" | "info" | "warn" | "error", text }.
 */
export function lintPrompt(options = {}) {
  const prompt = String(options.prompt || "").trim();
  const overlay = Boolean(options.textOverlay);
  const rounds = Number(options.qualityRounds || 0);
  const independent = Boolean(options.independentImages);
  const n = Math.max(1, Number(options.n || 1));
  const maxBatch = Number(options.maxBatch || 10);
  const hints = [];

  if (independent && n > 4) {
    hints.push({
      tone: "error",
      text: "Independent multi-image turns deliver at most 4 images. Lower the image count or turn off the single-turn option.",
    });
  }
  if (independent && n > 1 && rounds > 0) {
    hints.push({
      tone: "error",
      text: "Quality Loop cannot review an independent multi-image turn. Set Quality Loop to Off or disable independent images.",
    });
  }
  if (n > maxBatch) {
    hints.push({
      tone: "error",
      text: `This installation allows at most ${maxBatch} images per request.`,
    });
  }
  if (!prompt) {
    hints.push({ tone: "info", text: "Describe the image: subject, composition, lighting and style." });
    return hints;
  }
  if (prompt.length < 24) {
    hints.push({
      tone: "warn",
      text: "The prompt is short. Add the subject, setting, lighting and style for more predictable results.",
    });
  }

  const literals = extractOverlayLiterals(prompt);
  if (overlay) {
    if (!literals.length) {
      hints.push({
        tone: "warn",
        text: "Guaranteed text is on, but no literal was found. Wrap exact strings in «…» or \"…\" (or write Headline: …) so they are typeset verbatim.",
      });
    } else {
      hints.push({
        tone: "ok",
        text: `Overlay will typeset ${literals.length} exact string${literals.length > 1 ? "s" : ""}: ${literals
          .slice(0, 3)
          .map((item) => `«${item}»`)
          .join(", ")}${literals.length > 3 ? "…" : ""}`,
      });
    }
  } else if (literals.length || TEXT_INTENT.test(prompt)) {
    hints.push({
      tone: "info",
      text: "This prompt asks for text. Enable Guaranteed text to typeset exact strings with a real font, or Quality Loop to review and repair text/number errors.",
    });
  }

  if (rounds > 0 && !overlay) {
    hints.push({
      tone: "info",
      text: `Quality Loop is on (${rounds} round${rounds > 1 ? "s" : ""}). Each repair is an extra generation and costs quota; the first image is kept when no repair improves it.`,
    });
  }
  if (independent && n > 1 && n <= 4 && rounds === 0) {
    hints.push({
      tone: "info",
      text: "One ChatGPT turn will return separate images instead of a single collage.",
    });
  }
  return hints;
}
