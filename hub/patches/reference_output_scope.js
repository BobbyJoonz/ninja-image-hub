  // ninja:reference-output-scope
  // Only assistant or explicitly generated cards can contain the output.
  let submittedTurn;
  // Compare a user turn's aggregated text with the prompt the Hub submitted. The gateway
  // prefixes the prompt with "Generate an image:" and may append an "Aspect ratio: ..."
  // hint; the DOM may split the message across text nodes or render markdown/emoji
  // differently. Normalise both sides so a split/re-rendered message still matches.
  function ninjaReferencePromptMatches(text, hubPrompt) {
    const canonical = (value) => {
      let s = String(value == null ? '' : value);
      // Invisible characters and emoji variation selectors can sit between text nodes.
      s = s.replace(/[\u200B-\u200D\uFEFF]/g, '').replace(/[\uFE0E\uFE0F]/g, '');
      s = s.replace(/\u00A0/g, ' ').replace(/\r\n?/g, '\n');
      // Drop the gateway's appended aspect-ratio hint (and any trailing copy of it).
      s = s.replace(/(?:^|\n)\s*Aspect ratio\s*:[^\n]*/gi, '\n');
      s = s.replace(/\s*\bAspect ratio\s*:\s*[\s\S]*$/i, '');
      // Drop markdown emphasis/code markers the DOM renders away, then the command prefix.
      s = s.replace(/[*_`~#]+/g, '');
      s = s.replace(/^\s*(?:Generate an image|Edit this image)\s*:\s*/i, '');
      return s.replace(/\s+/g, ' ').trim().toLowerCase();
    };
    const core = canonical(hubPrompt);
    if (!core) return false;
    const candidate = canonical(text);
    if (!candidate) return false;
    return candidate === core;
  }
  const fromAssistant = (element) => {
    if (!requireAssistant) return true;
    if (!element.closest || element.closest('[data-message-author-role="user"], [data-turn="user"], [data-user-message-bubble], form')) return false;
    const result = element.closest(
      '[data-testid="generated-image-preview"], [data-testid="generated-image-gallery"], [data-message-author-role="assistant"], [data-content-search-unit-key$=":assistant"], [data-turn="assistant"]'
    );
    if (!result || !hubPrompt) return !!result;
    if (submittedTurn === undefined) {
      submittedTurn = null;
      const turns = Array.from(document.querySelectorAll(
        '[data-message-author-role="user"], [data-turn="user"], [data-user-message-bubble]'
      )).filter((candidate) => !(candidate.closest && candidate.closest('form, textarea, [contenteditable], [data-testid="composer"]')));
      let matched = null;
      for (let index = turns.length - 1; index >= 0; index--) {
        const candidate = turns[index];
        const inner = typeof candidate.innerText === 'string' ? candidate.innerText : '';
        const content = typeof candidate.textContent === 'string' ? candidate.textContent : '';
        if (ninjaReferencePromptMatches(inner, hubPrompt) || ninjaReferencePromptMatches(content, hubPrompt)) {
          matched = candidate;
          break;
        }
      }
      // Fall back to the newest user turn when the DOM text cannot be matched exactly.
      submittedTurn = matched || (turns.length ? turns[turns.length - 1] : null);
    }
    return !!(submittedTurn && !result.contains(submittedTurn) && (submittedTurn.compareDocumentPosition(result) & 4));
  };
