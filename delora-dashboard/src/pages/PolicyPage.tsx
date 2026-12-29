/**
 * Policy (I-22): the firewall policies under policies/, read-only. Which one is active, when it
 * was first used (first audit record citing its hash), its hash, the rules it applies in order,
 * and every parameter with what it means. "Compare with" puts another version beside it: what its
 * rules say instead, and the parameters that differ, or all of them. Policies are changed by
 * editing the YAML files and re-running, never from the console.
 */
import { FileCode, FileQuestion } from "lucide-react";
import type { ReactNode } from "react";
import { useSearchParams } from "react-router";

import type { Schemas } from "../api/client";
import { usePolicies, usePolicy } from "../api/queries";
import { prov } from "../app/provenance";
import { PolicyParameters } from "../components/policy/PolicyParameters";
import { changedPaths, policyDoc, policyParams } from "../components/policy/policyParams";
import { policyRules } from "../components/policy/policyRules";
import { PolicyVersions } from "../components/policy/PolicyVersions";
import { RuleList } from "../components/policy/RuleList";
import { PageHeader } from "../components/shell/PageHeader";
import { CopyableHash } from "../components/shared/CopyableHash";
import { EmptyState } from "../components/shared/EmptyState";
import { QueryState } from "../components/shared/QueryState";
import { SourceLine } from "../components/shared/SourceLine";
import { Button } from "../design/primitives/Button";
import { Display } from "../design/primitives/Display";
import { Panel } from "../design/primitives/Panel";
import { Select } from "../design/primitives/Select";
import { Skeleton, TableSkeleton } from "../design/primitives/Skeleton";
import { Switch } from "../design/primitives/Switch";
import { formatScore, formatTime, plural } from "../lib/format";

type PolicyDetail = Schemas["PolicyDetail"];
type PolicyList = Schemas["PolicyList"];
const NONE = "none";

const everyPolicy = (list: PolicyList | undefined) =>
  list === undefined ? [] : [...list.items, ...(list.synthetic ? [list.synthetic] : [])];

/** What a reader must know before the rules: the policy judges less than it seems to. */
function limitOf(p: PolicyDetail): string | null {
  if (p.synthetic)
    return "Calibrated on the synthetic generator: it judges generated rounds only, never an update that was trained.";
  if (p.can_quarantine) return null;
  return "This policy only measures: its thresholds are infinite, so every score is computed and no update is ever quarantined. A calibration run with honest nodes uses it to find the real thresholds.";
}

function statusOf(p: PolicyDetail): string {
  if (p.synthetic) return "Decides synthetic rounds";
  return p.active ? "Active: new rounds are decided with it" : "Inactive";
}

/** The synthetic policy is not one of the files under policies/. */
const fileOf = (p: PolicyDetail) => (p.synthetic ? p.file : `policies/${p.file}`);

function Fact({ name, children }: { name: string; children: ReactNode }) {
  return (
    <div className="min-w-0 bg-surface-sunken px-4 py-3 max-sm:pl-6">
      <dt className="text-xs text-ink-muted">{name}</dt>
      <dd className="mt-0.5">{children}</dd>
    </div>
  );
}

function PolicyFacts({ policy: p }: { policy: PolicyDetail }) {
  const { model, lora_r } = p.content;
  return (
    <dl className="grid gap-px border-t border-border bg-border text-sm sm:grid-cols-3 sm:[&>:last-child]:col-span-2 sm:[&>:nth-child(3n+1)]:pl-6">
      <Fact name="Status">
        <span className={p.active ? "font-medium" : ""}>{statusOf(p)}</span>
      </Fact>
      <Fact name="Model">
        <span className="font-mono">{String(model)}</span>, LoRA rank {String(lora_r)}
      </Fact>
      <Fact name="First used">
        {p.effective_since === null ? (
          "Never cited by an audit record"
        ) : (
          <span title={formatTime(p.effective_since).utc}>
            {formatTime(p.effective_since).local}
          </span>
        )}
      </Fact>
      <Fact name="Decision rule">
        <span className="font-mono">{p.decision_rule}</span>
      </Fact>
      <Fact name="Hash (cited by every audit record)">
        <CopyableHash value={p.hash} label="policy hash" />
      </Fact>
    </dl>
  );
}

/** What the policy does with an update, from its own threshold. */
export function policyAnswer(p: PolicyDetail): string {
  if (!p.can_quarantine) return "This policy measures and quarantines nobody";
  const { stage1 } = policyDoc(p) as { stage1?: Record<string, unknown> };
  const limit = stage1?.tau_projected_peer;
  return p.decision_rule === "v2" && typeof limit === "number"
    ? `A score above ${formatScore(limit)} is quarantined`
    : "Clients are judged only when their round stands out";
}

function differenceText(n: number, version: string): string {
  if (n === 0) return `No differences from ${version}.`;
  const [differ, they] = n === 1 ? ["differs", "it is"] : ["differ", "they are"];
  return `${plural(n, "parameter")} ${differ} from ${version}; ${they} shown in bold.`;
}

/** The rules and the facts of a policy that is still being read: as tall as those of most. */
function RulesSkeleton() {
  return (
    <div role="status" aria-label="Loading">
      <div className="divide-y divide-border">
        {[0, 1, 2, 3].map((rule) => (
          <div key={rule} className="h-18 px-6 py-4">
            <Skeleton className="h-3 w-3/4" />
            <Skeleton className="mt-3 h-3 w-1/2" />
          </div>
        ))}
      </div>
      <div className="grid gap-x-10 gap-y-10 border-t border-border px-6 py-5 sm:grid-cols-3">
        {[0, 1, 2, 3, 4].map((fact) => (
          <div key={fact}>
            <Skeleton className="h-3 w-16" />
            <Skeleton className="mt-3 h-3" />
          </div>
        ))}
      </div>
    </div>
  );
}

const COLUMNS =
  "grid grid-cols-1 items-start gap-5 min-[1400px]:grid-cols-[minmax(0,476px)_minmax(0,1fr)]";

/** The page while the list of policies is read: its two columns with the panels they will hold. */
function Reading() {
  return (
    <div className={COLUMNS}>
      <Panel title="Versions" className="order-2 min-w-0 min-[1400px]:order-none">
        <TableSkeleton rows={9} columns={4} className="-mx-4" />
      </Panel>
      <Display className="order-1 min-[1400px]:order-none" title="Reading the policies">
        <div className="mt-24 border-t border-border">
          <RulesSkeleton />
        </div>
      </Display>
    </div>
  );
}

export default function PolicyPage() {
  const policies = usePolicies();
  const [params, setParams] = useSearchParams();
  const all = everyPolicy(policies.data);
  const known = (v: string | null) => all.some((p) => p.version === v);
  const active = (all.find((p) => p.active) ?? all[0])?.version ?? null;
  const version = params.get("version") ?? active;
  const asked = params.get("compare");
  const compareTo = asked !== version && known(asked) ? asked : null;
  const showAll = params.get("all") === "1";

  // Only what the list has is asked for: a request that must fail helps nobody.
  const policy = usePolicy(known(version) ? version : null);
  const other = usePolicy(compareTo).data;

  const change = (next: Partial<Record<"version" | "compare" | "all", string | null>>) => {
    setParams(
      (prev) => {
        const query = new URLSearchParams(prev);
        for (const [key, value] of Object.entries(next)) {
          if (value === null) query.delete(key);
          else query.set(key, value);
        }
        return query;
      },
      { replace: true },
    );
  };
  const open = (v: string) => {
    // the version it is compared with changes places with this one
    change(v === compareTo ? { version: v, compare: version } : { version: v });
  };

  const changed =
    policy.data && other
      ? changedPaths(policyParams(policy.data), policyParams(other))
      : new Set<string>();

  return (
    <>
      <PageHeader
        title="Policy"
        description="Firewall policies: thresholds and rules every verdict cites by hash. Read-only."
      />
      <QueryState
        query={policies}
        loadingView={<Reading />}
        empty={(d) => d.items.length === 0}
        emptyView={
          <Panel>
            <EmptyState
              icon={FileCode}
              message="No policies found; they are YAML files under policies/."
            />
          </Panel>
        }
      >
        {() => (
          <div className={COLUMNS}>
            <Panel
              title="Versions"
              bodyClassName="p-0"
              // the list stays at hand along the parameters, which are several screens long
              className="order-2 min-w-0 min-[1400px]:order-none min-[1400px]:sticky min-[1400px]:top-[calc(var(--spacing-topbar)+24px)]"
            >
              <div className="p-4 pt-2">
                <PolicyVersions policies={all} selected={version} onSelect={open} />
                <SourceLine source={prov.policies()} className="mt-3" />
              </div>
            </Panel>
            {known(version) ? (
              <div className="min-w-0 space-y-5 max-[1399px]:contents">
                <Display
                  className="order-1 min-[1400px]:order-none"
                  title={
                    policy.data !== undefined
                      ? policyAnswer(policy.data)
                      : policy.isPending
                        ? // As long as the answer that takes its place, so that nothing moves.
                          `Reading what policy ${version ?? ""} does with an update`
                        : `Policy ${version ?? ""}`
                  }
                  lede={`Policy ${version ?? ""}: the rules in the order the firewall applies them. A later stage can only make a verdict stricter.`}
                  actions={
                    <Select
                      label="Compare with"
                      showLabel
                      mono
                      value={compareTo ?? NONE}
                      onValueChange={(v) => {
                        change(v === NONE ? { compare: null, all: null } : { compare: v });
                      }}
                      options={[
                        { value: NONE, label: "Nothing" },
                        ...all
                          .filter((p) => p.version !== version)
                          .map((p) => ({ value: p.version, label: p.version })),
                      ]}
                    />
                  }
                >
                  <div className="mt-4 border-t border-border">
                    <QueryState query={policy} loadingView={<RulesSkeleton />}>
                      {(p) => (
                        <>
                          {limitOf(p) !== null && (
                            <p className="max-w-prose px-6 pt-4 text-ink-muted">{limitOf(p)}</p>
                          )}
                          <RuleList
                            path
                            rules={policyRules(policyDoc(p))}
                            other={
                              other && {
                                version: other.version,
                                rules: policyRules(policyDoc(other)),
                              }
                            }
                            changed={changed}
                          />
                          <PolicyFacts policy={p} />
                        </>
                      )}
                    </QueryState>
                  </div>
                </Display>
                <Panel
                  className="order-3 min-[1400px]:order-none"
                  title="Parameters"
                  description={
                    other
                      ? differenceText(changed.size, other.version)
                      : asked !== null && asked !== version && !known(asked)
                        ? `Policy ${asked} is not in the catalogue, so there is nothing to compare with.`
                        : "Every value in the policy file, with what it does."
                  }
                  bodyClassName="p-0"
                  actions={
                    other && changed.size > 0 ? (
                      <Switch
                        label="Only differences"
                        checked={!showAll}
                        onCheckedChange={(on) => {
                          change({ all: on ? null : "1" });
                        }}
                      />
                    ) : undefined
                  }
                >
                  <div className="p-4 pt-2">
                    <QueryState
                      query={policy}
                      loadingView={<TableSkeleton rows={12} columns={3} className="-mx-4" />}
                    >
                      {(p) => (
                        <>
                          <PolicyParameters policy={p} other={other} onlyDifferences={!showAll} />
                          <SourceLine
                            source={{
                              ...prov.policy(p.version),
                              artifact: [p, ...(other ? [other] : [])].map(fileOf).join(", "),
                            }}
                            className="mt-3"
                          />
                        </>
                      )}
                    </QueryState>
                  </div>
                </Panel>
              </div>
            ) : (
              <Panel>
                <EmptyState
                  icon={FileQuestion}
                  message={`Policy ${version ?? ""} is not in the catalogue. A round keeps the version and the hash of the file that judged it, also after that file was replaced.`}
                  action={
                    active !== null && (
                      <Button
                        onClick={() => {
                          change({ version: null });
                        }}
                      >
                        Open the active policy, {active}
                      </Button>
                    )
                  }
                />
              </Panel>
            )}
          </div>
        )}
      </QueryState>
    </>
  );
}
