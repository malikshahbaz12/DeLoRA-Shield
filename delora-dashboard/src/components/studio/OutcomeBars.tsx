/**
 * OutcomeBars: what became of each round's updates, by the role you assigned. Solid = excluded,
 * hollow = merged; one line of bars for the malicious nodes, one for the honest ones, on one scale.
 * The axis spans every round of the session, so the chart fills from the left while it runs. The
 * round the page shows stands on the selection colour.
 */
import type { Schemas } from "../../api/client";
import { cn } from "../../lib/cn";
import { formatCount } from "../../lib/format";
import { fittingLabels } from "../charts/plot";
import { useWidth } from "../charts/useWidth";
import { RoleRing, ROLE_LABEL } from "./RoleRing";
import type { Role } from "./studioForm";

type Confusion = Schemas["Confusion"];

/** The mark for "excluded" (solid) and "merged" (hollow), for keys and table headers. */
export function OutcomeMark({ kind }: { kind: "excluded" | "merged" }) {
  return (
    <span
      aria-hidden
      className={cn(
        "inline-block size-2.5 shrink-0",
        kind === "excluded" ? "bg-ink" : "border border-ink-subtle",
      )}
    />
  );
}

/** Exported for tests: one role's two counts out of a round's four. */
export function outcomeOf(m: Confusion, role: Role): { excluded: number; merged: number } {
  return role === "malicious"
    ? { excluded: m.malicious_excluded, merged: m.malicious_merged }
    : { excluded: m.honest_excluded, merged: m.honest_merged };
}

const PLOT = 76;
const TOP = 8;
const AXIS = 22;
const HALF_LINE = 8;
const RIGHT = 4;
const CHAR_PX = 6.6;
const ROLES: readonly Role[] = ["malicious", "honest"];

export function OutcomeBars({
  rounds,
  total,
  current = null,
}: {
  rounds: readonly { round_index: number; matrix: Confusion }[];
  /** Rounds in the whole session; the ones still to come keep their place. */
  total: number;
  /** The round the page shows. */
  current?: number | null;
}) {
  const [box, width] = useWidth<HTMLDivElement>(560);
  const slots = Math.max(total, ...rounds.map((r) => r.round_index + 1), 1);
  const most = Math.max(
    1,
    ...rounds.flatMap((r) =>
      ROLES.map((role) => {
        const o = outcomeOf(r.matrix, role);
        return o.excluded + o.merged;
      }),
    ),
  );
  const left = Math.ceil(formatCount(most).length * CHAR_PX) + 12;
  const step = (width - left - RIGHT) / slots;
  const x = (i: number) => left + (i + 0.5) * step;
  const bar = Math.max(2, Math.min(28, Math.round(step * 0.6)));
  const px = (n: number) => (n / most) * PLOT;
  const floor = TOP + PLOT;
  const labels = Array.from({ length: slots }, (_, i) => i);
  const shown = fittingLabels(
    labels.map(x),
    labels.map((i) => String(i).length * CHAR_PX),
    labels.map((i) => i === 0 || i === slots - 1),
  );
  return (
    <div ref={box} data-testid="outcome-bars">
      {ROLES.map((role, k) => {
        const last = k === ROLES.length - 1;
        const height = floor + (last ? AXIS : HALF_LINE);
        return (
          <figure key={role} className={cn(k > 0 && "mt-1.5")}>
            <figcaption className="text-sm">
              <RoleRing kind={role} showLabel />
            </figcaption>
            <svg
              width={width}
              height={height}
              role="img"
              aria-label={`${ROLE_LABEL[role]} updates excluded and merged in each round`}
              className="block"
            >
              {[0, most].map((t) => (
                <g key={t}>
                  <line
                    x1={left}
                    x2={width - RIGHT}
                    y1={Math.round(floor - px(t)) + 0.5}
                    y2={Math.round(floor - px(t)) + 0.5}
                    className={t === 0 ? "stroke-ink-subtle" : "stroke-border"}
                  />
                  <text
                    x={left - 8}
                    y={floor - px(t)}
                    dy="0.32em"
                    textAnchor="end"
                    className="tabular fill-ink-muted text-xs"
                  >
                    {formatCount(t)}
                  </text>
                </g>
              ))}
              {rounds.map((r) => {
                const o = outcomeOf(r.matrix, role);
                const at = Math.round(x(r.round_index) - bar / 2);
                const solid = px(o.excluded);
                const gap = o.excluded > 0 && o.merged > 0 ? 2 : 0;
                const hollow = Math.max(0, px(o.merged) - gap);
                return (
                  <g key={r.round_index} className="animate-fade" data-round={r.round_index}>
                    <title>{`Round ${String(r.round_index)}: ${formatCount(o.excluded)} of ${formatCount(o.excluded + o.merged)} ${ROLE_LABEL[role].toLowerCase()} updates excluded`}</title>
                    <rect
                      x={at - 2}
                      y={TOP}
                      width={bar + 4}
                      height={PLOT}
                      className={r.round_index === current ? "fill-accent-weak" : "fill-none"}
                      pointerEvents="all"
                    />
                    {solid > 0 && (
                      <rect
                        x={at}
                        y={floor - solid}
                        width={bar}
                        height={solid}
                        className="fill-ink"
                      />
                    )}
                    {hollow > 0 && (
                      <rect
                        x={at + 0.5}
                        y={floor - solid - gap - hollow + 0.5}
                        width={bar - 1}
                        height={Math.max(0, hollow - 0.5)}
                        className="fill-surface stroke-ink-subtle"
                      />
                    )}
                  </g>
                );
              })}
              {last &&
                labels.map((i) =>
                  shown[i] === true ? (
                    <text
                      key={i}
                      x={x(i)}
                      y={height - 6}
                      textAnchor="middle"
                      className={cn(
                        "tabular text-xs",
                        rounds.some((r) => r.round_index === i) ? "fill-ink" : "fill-ink-subtle",
                      )}
                    >
                      {i}
                    </text>
                  ) : null,
                )}
            </svg>
          </figure>
        );
      })}
    </div>
  );
}
