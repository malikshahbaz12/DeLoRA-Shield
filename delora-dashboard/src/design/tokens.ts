/** The design tokens as data: values read from the page, contrast, and what each one is for. */

/** "#fff" as "#ffffff": the production build shortens a colour wherever it can. */
function sixDigits(value: string): string {
  return value.replace(/^#([0-9a-f])([0-9a-f])([0-9a-f])$/i, "#$1$1$2$2$3$3");
}

/** A colour of the reader's system ("CanvasText", in high contrast) as #rrggbb. */
function systemColour(word: string): string {
  const probe = document.createElement("span");
  probe.style.setProperty("forced-color-adjust", "none");
  probe.style.color = word;
  document.body.append(probe);
  const rgb = getComputedStyle(probe).color.match(/\d+/g)?.slice(0, 3).map(Number) ?? [];
  probe.remove();
  return rgb.length === 3 ? `#${rgb.map((v) => v.toString(16).padStart(2, "0")).join("")}` : word;
}

/** Read a design token's value, e.g. tokenValue("--ds-allow"). Charts and the 3D view need real colours. */
export function tokenValue(name: string): string {
  const value = getComputedStyle(document.documentElement).getPropertyValue(name).trim();
  return /^[a-z]+$/i.test(value) ? systemColour(value) : sixDigits(value);
}

function luminance(hex: string): number {
  const channel = (i: number) => {
    const c = parseInt(hex.slice(i, i + 2), 16) / 255;
    return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
  };
  return 0.2126 * channel(1) + 0.7152 * channel(3) + 0.0722 * channel(5);
}

/** WCAG 2.2 contrast ratio of two #rrggbb colours, from 1 to 21. */
export function contrast(a: string, b: string): number {
  const [hi, lo] = [luminance(a), luminance(b)].sort((x, y) => y - x) as [number, number];
  return (hi + 0.05) / (lo + 0.05);
}

export interface ColourToken {
  /** Without the --ds- prefix; also the Tailwind name (bg-canvas, text-ink-muted). */
  name: string;
  use: string;
  /** The ground it is read against, for text and marks. */
  on?: string;
}

export const COLOUR_GROUPS: { title: string; tokens: ColourToken[] }[] = [
  {
    title: "Surfaces and lines",
    tokens: [
      { name: "canvas", use: "The page" },
      { name: "surface", use: "Panels, tables, menus" },
      { name: "surface-sunken", use: "Hover, code, disabled" },
      { name: "border", use: "Between rows and panels" },
      { name: "border-strong", use: "Under table headers, around menus" },
      { name: "placeholder", use: "In the place of content on its way" },
    ],
  },
  {
    title: "Text and marks",
    tokens: [
      { name: "ink", use: "Text, numbers, chart marks", on: "surface" },
      { name: "ink-muted", use: "Labels, notes, axes", on: "surface" },
      { name: "ink-subtle", use: "Quiet text and marks, control outlines", on: "surface" },
    ],
  },
  {
    title: "Accent: selection, focus, links, the primary button",
    tokens: [
      { name: "accent", use: "Links, focus ring, primary button", on: "surface" },
      { name: "accent-hover", use: "The same under the pointer", on: "surface" },
      { name: "accent-weak", use: "The ground of a selected row" },
    ],
  },
  {
    title: "Verdicts: nothing else uses these",
    tokens: [
      { name: "allow", use: "Allowed", on: "allow-bg" },
      { name: "quarantine", use: "Quarantined, warnings", on: "quarantine-bg" },
      { name: "block", use: "Blocked, errors", on: "block-bg" },
      { name: "reject", use: "Rejected", on: "reject-bg" },
    ],
  },
  {
    title: "The same verdicts as bars, dots and lines",
    tokens: [
      { name: "allow-mark", use: "Allowed", on: "surface" },
      { name: "quarantine-mark", use: "Quarantined", on: "surface" },
      { name: "block-mark", use: "Blocked", on: "surface" },
      { name: "reject-mark", use: "Rejected", on: "surface" },
    ],
  },
];

export interface TypeStep {
  /** The Tailwind class. */
  className: string;
  px: number;
  use: string;
}

export const TYPE_SCALE: readonly TypeStep[] = [
  { className: "text-xs", px: 12, use: "Captions, axes, table headers" },
  { className: "text-sm", px: 13, use: "Tables, notes, small controls" },
  { className: "text-base", px: 14, use: "Body text" },
  { className: "text-md font-semibold", px: 16, use: "Panel titles" },
  { className: "text-lg font-semibold tracking-heading", px: 20, use: "Dialog titles" },
  {
    className: "text-xl font-semibold tracking-heading",
    px: 24,
    use: "Page titles, headline numbers",
  },
  {
    className: "text-2xl font-semibold tracking-heading",
    px: 32,
    use: "One number that stands alone",
  },
];

/** The 4 px grid. */
export const SPACES = [4, 8, 12, 16, 24, 32, 48] as const;
export const RADII = [
  { px: 4, use: "Controls, tags" },
  { px: 6, use: "Panels" },
  { px: 8, use: "Dialogs" },
] as const;
