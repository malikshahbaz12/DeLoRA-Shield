/** Read a design token's value, e.g. tokenValue("--ds-allow"). Charts and the 3D view need real colours. */
export function tokenValue(name: string): string {
  return getComputedStyle(document.documentElement).getPropertyValue(name).trim();
}
