/**
 * The foundations of the design: colour, type, spacing and corners, read from the page itself, so
 * this reference cannot drift from what the pages use. The contrast ratios are worked out here
 * from the colours on screen; tokens.test.ts fails when one of them is too low.
 */
import { useState } from "react";

import {
  COLOUR_GROUPS,
  contrast,
  RADII,
  SPACES,
  tokenValue,
  TYPE_SCALE,
  type ColourToken,
} from "../../design/tokens";
import { cn } from "../../lib/cn";
import { formatNumber } from "../../lib/format";

function useTokens(): Map<string, string> {
  const [values] = useState(
    () =>
      new Map(
        COLOUR_GROUPS.flatMap((g) =>
          g.tokens.flatMap((t) => [t.name, ...(t.on !== undefined ? [t.on] : [])]),
        ).map((name) => [name, tokenValue(`--ds-${name}`)]),
      ),
  );
  return values;
}

function Swatch({ token, values }: { token: ColourToken; values: ReadonlyMap<string, string> }) {
  const value = values.get(token.name) ?? "";
  const ground = token.on === undefined ? undefined : (values.get(token.on) ?? "");
  const ratio = value && ground ? contrast(value, ground) : null;
  return (
    <li className="flex items-center gap-3 py-1.5">
      <span
        aria-hidden
        className="inline-flex size-9 shrink-0 items-center justify-center rounded-sm border border-border-strong text-md font-semibold"
        style={
          token.on === undefined
            ? { backgroundColor: `var(--ds-${token.name})` }
            : { backgroundColor: `var(--ds-${token.on})`, color: `var(--ds-${token.name})` }
        }
      >
        {token.on !== undefined && "Aa"}
      </span>
      <span className="min-w-0 flex-1">
        <span className="block font-mono text-sm">{token.name}</span>
        <span className="block text-xs text-ink-muted">{token.use}</span>
      </span>
      <span className="shrink-0 text-right font-mono text-xs text-ink-muted">
        <span className="block uppercase">{value}</span>
        {ratio !== null && <span className="block">{`${formatNumber(ratio, 1)} : 1`}</span>}
      </span>
    </li>
  );
}

export function Colours() {
  const values = useTokens();
  return (
    <div className="grid grid-cols-1 gap-x-8 gap-y-5 md:grid-cols-2 xl:grid-cols-4">
      {COLOUR_GROUPS.map((g) => (
        <section key={g.title}>
          <h4 className="mb-1 min-h-8 text-xs font-medium text-ink-muted">{g.title}</h4>
          <ul>
            {g.tokens.map((t) => (
              <Swatch key={t.name} token={t} values={values} />
            ))}
          </ul>
        </section>
      ))}
    </div>
  );
}

const SAMPLE = "The firewall checks every update";

export function TypeScale() {
  return (
    <ul className="divide-y divide-border">
      {[...TYPE_SCALE].reverse().map((t) => (
        <li key={t.px} className="grid grid-cols-[132px_minmax(0,1fr)] items-baseline gap-4 py-2">
          <span className="text-xs text-ink-muted">
            <span className="block font-mono text-ink">{`${String(t.px)} px`}</span>
            {t.use}
          </span>
          <span className={cn("min-w-0", t.className)}>{SAMPLE}</span>
        </li>
      ))}
    </ul>
  );
}

export function SpaceAndCorners() {
  return (
    <div className="flex flex-wrap items-end gap-x-10 gap-y-5">
      <ul aria-label="Spacing" className="flex items-end gap-4">
        {SPACES.map((px) => (
          <li key={px} className="flex flex-col items-center gap-1.5">
            <span aria-hidden className="bg-ink-subtle" style={{ width: px, height: px }} />
            <span className="font-mono text-xs text-ink-muted">{px}</span>
          </li>
        ))}
      </ul>
      <ul aria-label="Corners" className="flex flex-wrap items-end gap-6">
        {RADII.map((r) => (
          <li key={r.px} className="flex items-center gap-2.5">
            <span
              aria-hidden
              className="size-9 border border-ink-subtle bg-surface-sunken"
              style={{ borderRadius: r.px }}
            />
            <span className="text-xs">
              <span className="block font-mono text-ink">{`${String(r.px)} px`}</span>
              <span className="block text-ink-muted">{r.use}</span>
            </span>
          </li>
        ))}
      </ul>
    </div>
  );
}
