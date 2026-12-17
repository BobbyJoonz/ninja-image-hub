  // ninja:reference-output-scope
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
  };
