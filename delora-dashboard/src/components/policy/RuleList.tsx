/**
 * RuleList: a policy read as a ruleset, one rule per line with the verdict it gives. Values that
 * differ from the compared version are bold, like in the parameter table below it. Where all rules
 * are of one stage that the heading names, `stages={false}` leaves its column out.
 */
import { VerdictBadge } from "../shared/VerdictBadge";
import { cn } from "../../lib/cn";
import type { PolicyRule, RuleCondition } from "./policyRules";

function Condition({
  condition: c,
  changed,
}: {
  condition: RuleCondition;
  changed: ReadonlySet<string>;
}) {
  return (
    <>
      {c.text}
      {c.value !== undefined && " "}
      {c.value !== undefined && (
        <span
          title={c.path}
          className={cn(
            "font-mono text-sm",
            c.path !== undefined && changed.has(c.path) && "font-semibold",
          )}
        >
          {c.value}
        </span>
      )}
      {c.after !== undefined && ` ${c.after}`}
    </>
  );
}

const NONE: ReadonlySet<string> = new Set();

export function RuleList({
  rules,
  changed = NONE,
  stages = true,
}: {
  rules: readonly PolicyRule[];
  changed?: ReadonlySet<string>;
  stages?: boolean;
}) {
  return (
    <ol aria-label="Rules in order" className="divide-y divide-border">
      {rules.map((r) => (
        <li key={r.id} className="flex items-start gap-4 py-2.5">
          {stages && <span className="w-14 shrink-0 text-sm text-ink-muted">{r.stage}</span>}
          <span className="min-w-0 flex-1">
            {r.when.map((c, i) => (
              <span key={c.text}>
                {i > 0 && (
                  <span className="text-ink-muted">{r.join === "and" ? " and " : ", or "}</span>
                )}
                <Condition condition={c} changed={changed} />
              </span>
            ))}
            {r.note !== undefined && (
              <span className="mt-0.5 block text-sm text-ink-muted">
                <Condition condition={r.note} changed={changed} />
              </span>
            )}
          </span>
          <span className="w-28 shrink-0">
            <VerdictBadge verdict={r.verdict} size="sm" />
          </span>
        </li>
      ))}
    </ol>
  );
}
