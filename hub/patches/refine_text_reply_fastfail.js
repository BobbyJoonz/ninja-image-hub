  // ninja:usage-limit-text-fastfail — a plan/usage limit can arrive as a plain text
  // reply ("There's not enough usage available on your plan to create images right now,
  // but more will be…"), not only as the "reached your image creation limit" notice that
  // the base predicate already handles. Waiting the full generation window turned this
  // deterministic provider limit into an uncertain timeout (live 2026-12-18: job timed out
  // after 240s as unknown). Return the existing 'limit' outcome immediately instead:
  // gateway rate_limit/429 -> Hub rate_limited + account cooldown, no automatic retry.
  const usageLimitPatterns = [
    'not enough usage available',
    'image generation limit',
    'image creation limit',
    'limit for image generation',
    'limit for creating images',
    "you've reached your limit for image",
    'you have reached your image',
    'reached your usage limit',
    'usage limit for images',
    'daily image limit',
    'weekly image limit',
  ];
  if (tailChanged && usageLimitPatterns.some((phrase) => isNew(phrase))) return 'limit';

  // ninja:refine-text-reply-preserve-refusal — keep upstream refusal handling in place.
  // The original refine patch replaced the `refusalPatterns` return line; refusals other
  // than the "we're so sorry" banner must still fast-fail as 'refused' instead of waiting
  // the generation window.
  if (tailChanged && refusalPatterns.some(pattern => isNew(pattern))) return 'refused';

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
