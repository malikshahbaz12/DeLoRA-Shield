/**
 * I-25 guard: one light theme, no purple, no colour blends, no dark mode. Part of `npm run lint`
 * (so CI fails on a violation). Scans index.html and every .ts, .tsx and .css file in src/
 * (tests and recorded fixtures excluded) for:
 *   - a hex colour whose hue is purple (255-335 degrees, saturation 20% or more);
 *   - the words purple, violet, fuchsia or magenta;
 *   - the word "gradient" (CSS gradients, Tailwind bg-linear-*, SVG gradients);
 *   - theme switching: data-theme attributes, Tailwind dark: variants, prefers-color-scheme;
 *   - glass and glow: backdrop blur, blur and drop-shadow utilities;
 *   - the look of a generated page: sparkle, robot and brain icons, emoji, "AI-powered" and other
 *     marketing words. The console shows the project's own data and says plainly what it is.
 *
 * Usage: npm run check:theme
 */
import { readdir, readFile } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";

const pkg = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const src = path.join(pkg, "src");

/** Hue in degrees and HSL saturation of #rgb / #rrggbb. */
export function hueSat(hex: string): [number, number] {
  let h = hex.replace("#", "");
  if (h.length === 3) h = h.replace(/./g, "$&$&");
  const [r, g, b] = [0, 2, 4].map((i) => parseInt(h.slice(i, i + 2), 16) / 255) as [
    number,
    number,
    number,
  ];
  const max = Math.max(r, g, b);
  const min = Math.min(r, g, b);
  const d = max - min;
  if (d === 0) return [0, 0];
  const l = (max + min) / 2;
  const s = d / (1 - Math.abs(2 * l - 1));
  let hue: number;
  if (max === r) hue = ((g - b) / d) % 6;
  else if (max === g) hue = (b - r) / d + 2;
  else hue = (r - g) / d + 4;
  return [(hue * 60 + 360) % 360, s];
}

export function isPurple(hex: string): boolean {
  const [hue, sat] = hueSat(hex);
  return sat >= 0.2 && hue >= 255 && hue <= 335;
}

const RULES: [RegExp, string][] = [
  [/\b(purple|violet|fuchsia|magenta)\b/i, "purple colour name"],
  [/gradient/i, "colour blend (gradient)"],
  [/\bbg-(linear|radial|conic)-/, "Tailwind gradient utility"],
  [/data-theme/, "data-theme attribute"],
  [/(^|[\s"'`{])dark:/, "Tailwind dark: variant"],
  [/prefers-color-scheme/, "prefers-color-scheme rule"],
  [/\b(backdrop-(blur|filter)|drop-shadow|blur-(xs|sm|md|lg|[2-9]?xl|\[))/, "glass or glow effect"],
  [
    /\b(Sparkles?|Wand(2|Sparkles)?|Bot(MessageSquare|Off)?|Brain(Circuit|Cog)?)\b/,
    "decorative AI icon",
  ],
  [/(?![©®™])\p{Extended_Pictographic}/u, "emoji"],
  [/\bAI[- ](powered|driven|based|native|first)\b|\bpowered by AI\b/i, "AI badge"],
  [
    /\b(seamless(ly)?|effortless(ly)?|cutting-edge|next-gen(eration)?|revolutionary|state-of-the-art|supercharged?|unleash(es|ed)?|game-chang(er|ing)|blazing(ly)?)\b/i,
    "marketing word",
  ],
];

export function violations(text: string): string[] {
  const out: string[] = [];
  text.split("\n").forEach((line, i) => {
    for (const [re, what] of RULES) if (re.test(line)) out.push(`${String(i + 1)}: ${what}`);
    for (const m of line.matchAll(/#(?:[0-9a-f]{6}|[0-9a-f]{3})\b/gi)) {
      if (isPurple(m[0])) out.push(`${String(i + 1)}: purple hex ${m[0]}`);
    }
  });
  return out;
}

async function* files(dir: string): AsyncGenerator<string> {
  for (const entry of await readdir(dir, { withFileTypes: true })) {
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) {
      if (full === path.join(src, "test")) continue;
      yield* files(full);
    } else if (/\.(tsx?|css)$/.test(entry.name) && !/\.test\.tsx?$/.test(entry.name)) {
      yield full;
    }
  }
}

async function main() {
  const targets = [path.join(pkg, "index.html")];
  for await (const f of files(src)) targets.push(f);
  let bad = 0;
  for (const f of targets) {
    for (const v of violations(await readFile(f, "utf-8"))) {
      console.error(`${path.relative(pkg, f)}:${v}`);
      bad++;
    }
  }
  if (bad > 0) {
    console.error(`check-single-theme: ${String(bad)} violation(s); see docs/ui/DESIGN_TOKENS.md.`);
    process.exit(1);
  }
  console.log(
    `check-single-theme: ${String(targets.length)} files, one light theme, no purple, no generated look.`,
  );
}

if (process.argv[1] === fileURLToPath(import.meta.url)) void main();
