/**
 * Copies a text, on every address. Browsers offer their clipboard on HTTPS and localhost only, and
 * a round between computers in one network runs on http. The old way works there, after a press.
 *
 * The only place that may touch navigator.clipboard (a rule of the linter): components use
 * useCopy, which also tells the person how it went.
 */
export async function copyText(text: string): Promise<boolean> {
  const clipboard = navigator.clipboard as Clipboard | undefined;
  if (clipboard) {
    try {
      await clipboard.writeText(text);
      return true;
    } catch {
      // Refused, for example because the page is in a frame: the old way may still work.
    }
  }
  return copyOldWay(text);
}

function copyOldWay(text: string): boolean {
  const before = document.activeElement;
  const field = document.createElement("textarea");
  field.value = text;
  field.readOnly = true; // a phone would open its keyboard
  field.className = "fixed top-0 left-0 opacity-0";
  // A dialog takes the focus back from anything outside it.
  (before?.closest('[role="dialog"]') ?? document.body).append(field);
  try {
    field.focus({ preventScroll: true });
    field.setSelectionRange(0, text.length);
    // eslint-disable-next-line @typescript-eslint/no-deprecated -- there is no other way without HTTPS
    return document.execCommand("copy");
  } catch {
    return false;
  } finally {
    field.remove();
    if (before instanceof HTMLElement) before.focus({ preventScroll: true });
  }
}
