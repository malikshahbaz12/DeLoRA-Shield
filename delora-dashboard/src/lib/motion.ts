/**
 * The reader's "reduced motion" setting, for movement that a stylesheet does not control: tiles
 * that change place, the highlight of a new event, the glide of the 3D camera. Everything else is
 * switched off by one rule in tokens.css.
 */
import { mediaQuery, useMedia } from "./media";

const REDUCED = "(prefers-reduced-motion: reduce)";

export function prefersReducedMotion(): boolean {
  return mediaQuery(REDUCED)?.matches === true;
}

/** The same, and it follows a change of the setting while the page is open. */
export function useReducedMotion(): boolean {
  return useMedia(REDUCED);
}
