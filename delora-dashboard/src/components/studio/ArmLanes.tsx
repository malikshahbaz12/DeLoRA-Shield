/**
 * ArmLanes: what each arm of a comparison did with the same updates. One block per arm, a lane for
 * the malicious ones over a lane for the honest ones, all on one scale. To the left they were
 * merged into the model, to the right they were kept out.
 *
 * The heavy line is the firewall, so it stands only in the arm that has one; the others divide on a
 * hairline. Where the names would run into the lanes, each stands above its two. Hollow: malicious and merged. No verdict colour, because an arm without the firewall
 * gave no verdict.
 */
import type { Schemas } from "../../api/client";
import { cn } from "../../lib/cn";
import { formatCount } from "../../lib/format";
import { useWidth } from "../charts/useWidth";
import { outcomeOf } from "./OutcomeBars";
import { ROLE_LABEL } from "./RoleRing";
import type { Role } from "./studioForm";

type Arm = Schemas["ComparisonArm"];

const ROLES: readonly Role[] = ["malicious", "honest"];
const HEAD = 32;
const BLOCK = 68;
const LANE = 20;
const BAR = 12;
/** The names' column where it stands beside the lanes, and the roles' alone. */
const NAMES = 352;
const ROLE = 72;
/** A line for the name above its lanes. */
const NAME_LINE = 22;
/** The widest letter mix of a name in 14 px, semibold. */
const CHAR_PX = 7.4;
const NUMBER = 48;

const said = (a: Arm) =>
  `${a.arm.label}: ${ROLES.map((role) => {
    const o = outcomeOf(a.matrix, role);
    return `${ROLE_LABEL[role].toLowerCase()} ${formatCount(o.merged)} merged, ${formatCount(o.excluded)} kept out`;
  }).join("; ")}`;

export function ArmLanes({ arms }: { arms: readonly Arm[] }) {
  const [box, width] = useWidth<HTMLDivElement>(1120);
  const all = arms.flatMap((a) => ROLES.map((role) => outcomeOf(a.matrix, role)));
  const mostMerged = Math.max(0, ...all.map((o) => o.merged));
  const mostOut = Math.max(0, ...all.map((o) => o.excluded));
  const longest = Math.max(0, ...arms.map((a) => a.arm.label.length)) * CHAR_PX;
  const beside = Math.min(NAMES, Math.round(width * 0.32));
  const stacked = longest + ROLE > beside;
  const names = stacked ? ROLE : beside;
  const block = BLOCK + (stacked ? NAME_LINE : 0);
  const unit = Math.max(0, width - names - 2 * NUMBER - 24) / Math.max(1, mostMerged + mostOut);
  const line = Math.round(names + NUMBER + mostMerged * unit);
  const height = HEAD + arms.length * block;
  return (
    <div ref={box} data-testid="arm-lanes">
      <svg
        width={width}
        height={height}
        role="img"
        aria-label={`Merged and kept-out updates of each arm. ${arms.map(said).join(". ")}.`}
        className="block"
      >
        <text x={line - 12} y={14} textAnchor="end" className="fill-ink-muted text-xs">
          Merged
        </text>
        <text x={line + 12} y={14} className="fill-ink-muted text-xs">
          Kept out
        </text>
        {arms.map((a, i) => {
          const top = HEAD + i * block;
          const first = top + (BLOCK - 2 * LANE) / 2 + (stacked ? NAME_LINE : 0);
          return (
            <g key={a.arm.id} data-arm={a.arm.id}>
              {i > 0 && <line x1={0} x2={width} y1={top} y2={top} className="stroke-border" />}
              <text
                x={0}
                y={stacked ? first - NAME_LINE / 2 : first + LANE}
                dy="0.32em"
                className={cn("fill-ink text-base", a.arm.firewall && "font-semibold")}
              >
                {a.arm.label}
              </text>
              {ROLES.map((role, k) => {
                const o = outcomeOf(a.matrix, role);
                const y = first + k * LANE + LANE / 2;
                const merged = o.merged * unit;
                const out = o.excluded * unit;
                const hollow = role === "malicious";
                return (
                  <g key={role}>
                    <text
                      x={stacked ? 0 : names - 8}
                      y={y}
                      dy="0.32em"
                      textAnchor={stacked ? "start" : "end"}
                      className="fill-ink-muted text-xs"
                    >
                      {ROLE_LABEL[role]}
                    </text>
                    {o.merged > 0 && (
                      <>
                        <rect
                          x={line - merged - 1 + (hollow ? 0.75 : 0)}
                          y={y - BAR / 2 + (hollow ? 0.75 : 0)}
                          width={Math.max(1, merged - (hollow ? 1.5 : 0))}
                          height={BAR - (hollow ? 1.5 : 0)}
                          strokeWidth={1.5}
                          className={hollow ? "fill-none stroke-ink" : "fill-ink-subtle"}
                        />
                        <text
                          x={line - merged - 9}
                          y={y}
                          dy="0.32em"
                          textAnchor="end"
                          className="tabular fill-ink text-xs font-medium"
                        >
                          {formatCount(o.merged)}
                        </text>
                      </>
                    )}
                    {o.excluded > 0 && (
                      <>
                        <rect
                          x={line + 1}
                          y={y - BAR / 2}
                          width={Math.max(1, out)}
                          height={BAR}
                          className="fill-ink"
                        />
                        <text
                          x={line + out + 9}
                          y={y}
                          dy="0.32em"
                          className="tabular fill-ink text-xs font-medium"
                        >
                          {formatCount(o.excluded)}
                        </text>
                      </>
                    )}
                  </g>
                );
              })}
              <line
                x1={line}
                x2={line}
                y1={stacked ? first - 2 : top + (a.arm.firewall ? 0 : 8)}
                y2={top + block - (a.arm.firewall ? 0 : 8)}
                strokeWidth={a.arm.firewall ? 2 : 1}
                className={a.arm.firewall ? "stroke-ink" : "stroke-border-strong"}
                {...(a.arm.firewall ? { "data-testid": "arm-wall" } : {})}
              />
            </g>
          );
        })}
      </svg>
    </div>
  );
}
