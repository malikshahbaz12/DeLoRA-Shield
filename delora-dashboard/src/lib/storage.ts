/**
 * localStorage wrapped in try/catch (INTERFACE MASTER): private mode, disabled storage or a full
 * quota must never break the page. All keys are prefixed with "delora." to avoid collisions.
 */
const PREFIX = "delora.";

export function readSetting(key: string): string | null {
  try {
    return window.localStorage.getItem(PREFIX + key);
  } catch {
    return null;
  }
}

export function writeSetting(key: string, value: string): void {
  try {
    window.localStorage.setItem(PREFIX + key, value);
  } catch {
    // Storage unavailable: the setting simply does not persist.
  }
}
