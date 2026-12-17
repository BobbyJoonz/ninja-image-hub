  // ninja:refine-text-reply-fastfail — in a reused conversation an image is already in
  // the DOM; if the LAST assistant turn newly asks for the image to be uploaded, no new
  // image will ever appear. Report a determinate no-new-image outcome immediately instead
  // of waiting the whole generation window for an uncertain timeout (which blocks the
  // Hub's deterministic Image-Edit fallback).
  if (previousImageIds.length > 0 || previousLargeImages.length > 0) {
    const refineAskText = assistantTurns.length
      ? normApos(assistantTurns[assistantTurns.length - 1].innerText || '')
      : scanNorm;
    const refineAskOld = refineAskText
      ? prevTextLower.includes(refineAskText.trim().slice(-80))
      : false;
    if (refineAskText && !refineAskOld) {
      const pre = '(?:(?:previously|original|generated|new|uploaded|attached)\\s+)*';
      const noun = '(?:image|banner|picture|photo|file|attachment)';
      const asksForUpload = [
        new RegExp('please (?:upload|attach|provide|share|send|re-?upload) (?:the |an? )?' + pre + noun),
        new RegExp('(?:upload|attach|provide|share|send) (?:the |an? )?' + pre + noun + ' (?:so|and|to) i can'),
        /i (?:can't|cannot|don't|do not|am unable to) (?:see|access|view|edit) (?:the |your |that |this )?(?:image|banner|picture|upload)/,
        new RegExp('i need (?:the |an? )?' + pre + noun + ' (?:to|so)'),
      ];
      if (asksForUpload.some((re) => re.test(refineAskText))) return 'text_reply';
    }
  }

