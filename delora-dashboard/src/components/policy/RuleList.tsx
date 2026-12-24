/**
 * RuleList: a policy read as a ruleset, one rule per line with the verdict it gives. Give it the
 * rules of another version and each line says what that version has in its place; values that
 * differ are bold, like in the parameter table below it. Where all rules are of one stage that the
 * heading names, `stages={false}` leaves its column out.
 *
 *   <RuleList rules={policyRules(policyDoc(detail))} />
 */
import { VerdictBadge } from "../shared/VerdictBadge";
import { cn } from "../../lib/cn";
import { VERDICTS } from "../../lib/verdicts";
import {
  compareRules,
  type ComparedRule,
  type PolicyRule,
  type RuleCondition,
} from "./policyRules";

const NONE: ReadonlySet<string> = new Set();

function Condition({
  condition: c,
  changed = NONE,
}: {
  condition: RuleCondition;
  changed?: ReadonlySet<string> | undefined;
}) {
  return (
    <>
      {c.text}
      {c.value !== undefined && " "}
      {c.value !== undefined && (
        <span
          title={c.path}
          className={cn(
            "font-mono whitespace-nowrap",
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

/** "Peer score above 0.572 and spectral score above 0.481" */
function Conditions({ rule: r, changed }: { rule: PolicyRule; changed?: ReadonlySet<string> }) {
  return r.when.map((c, i) => (
    <span key={c.text}>
      {i > 0 && <span className="text-ink-muted">{r.join === "and" ? " and " : ", or "}</span>}
      <Condition condition={c} changed={changed} />
    </span>
  ));
}

/** What the other version has in the place of a rule. */
function Instead({
  version,
  rule: r,
  note,
}: {
  version: string;
  rule: PolicyRule | null;
  note: string;
}) {
  if (r === null) return `Not in ${version}`;
  const own = r.note !== undefined && JSON.stringify(r.note) !== note ? r.note : undefined;
  return (
    <>
      In {version}: <Conditions rule={r} />
      {own !== undefined && ". "}
      {own !== undefined && <Condition condition={own} />}
    </>
  );
}

function RuleLine({
  line: { rule: r, other: instead, missing = false },
  version,
  changed,
  stages,
  path,
}: {
  line: ComparedRule;
  /** The version compared with. */
  version: string;
  changed: ReadonlySet<string>;
  stages: boolean;
  path: boolean;
}) {
  const note = missing ? undefined : r.note;
  return (
    <li
      className={cn(
        "group relative grid items-start gap-x-4 gap-y-1",
        path ? "py-4 pr-6 pl-16 text-md" : "py-2.5",
        // in a narrow panel the words get a line of their own under the stage and the verdict
        stages
          ? "grid-cols-[minmax(0,1fr)_auto] @md:grid-cols-[56px_minmax(0,1fr)_112px]"
          : "grid-cols-[minmax(0,1fr)_112px]",
      )}
    >
      {path && (
        // The way of an update: down through the rules. A rule that stops is a bar across it.
        <span aria-hidden className="absolute inset-y-0 left-6 w-6">
          <span className="absolute inset-y-0 left-1/2 -ml-px w-0.5 bg-ink-subtle group-last:bottom-auto group-last:h-6" />
          {r.verdict === "ALLOW" ? (
            <span className="absolute top-5 left-1/2 size-3 -translate-x-1/2 rounded-full bg-ink-subtle" />
          ) : (
            <span
              className={cn(
                "absolute inset-x-0 top-6",
                r.never === true || missing
                  ? "border-t border-dashed border-ink-muted"
                  : "h-0.5 bg-ink",
              )}
            />
          )}
        </span>
      )}
      {stages && (
        <span className={cn("text-sm text-ink-muted", r.stage === "" && "@max-md:hidden")}>
          {r.stage}
        </span>
      )}
      <span
        className={cn(
          "min-w-0",
          stages && r.stage !== "" && "@max-md:col-span-2 @max-md:row-start-2",
          missing && "text-ink-muted",
        )}
      >
        {missing && <span className="text-ink">Only in {version}: </span>}
        <Conditions rule={r} changed={changed} />
        {note !== undefined && (
          <span className="mt-0.5 block text-sm text-ink-muted">
            <Condition condition={note} changed={changed} />
          </span>
        )}
        {instead !== undefined && (
          <span className="mt-1 block text-sm text-ink-muted">
            <Instead version={version} rule={instead} note={JSON.stringify(r.note)} />
          </span>
        )}
      </span>
      {r.never === true || missing ? (
        // no badge: this policy gives nobody this verdict here
        <span className="text-sm text-ink-muted">
          {r.never === true ? "Never met" : VERDICTS[r.verdict].label}
        </span>
      ) : (
        <span>
          <VerdictBadge verdict={r.verdict} size="sm" />
        </span>
      )}
    </li>
  );
}

export function RuleList({
  rules,
  other,
  changed = NONE,
  stages = true,
  path = false,
}: {
  rules: readonly PolicyRule[];
  /** Another version to say beside each rule what that one has. */
  other?: { version: string; rules: readonly PolicyRule[] } | undefined;
  changed?: ReadonlySet<string>;
  stages?: boolean;
  /** Drawn as the way of an update through the rules, on a display. */
  path?: boolean;
}) {
  const lines: ComparedRule[] =
    other === undefined ? rules.map((rule) => ({ rule })) : compareRules(rules, other.rules);
  return (
    <ol aria-label="Rules in order" className="@container divide-y divide-border">
      {lines.map((line) => (
        <RuleLine
          key={line.rule.id}
          line={line}
          version={other?.version ?? ""}
          changed={changed}
          stages={stages}
          path={path}
        />
      ))}
    </ol>
  );
}
