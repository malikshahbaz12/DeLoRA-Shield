/**
 * The rule Stage 1 judged a round by, in words, read from the policy that scored it. A policy that
 * was replaced is not in the catalogue, and not every role may open policies: then the rule and the
 * threshold that the round itself recorded are said instead.
 */
import { Link } from "react-router";

import type { Schemas } from "../../api/client";
import { useSelectionSearch } from "../../app/useRunSelection";
import { Panel } from "../../design/primitives/Panel";
import { formatScore } from "../../lib/format";
import { scoreName } from "../../lib/scoreFields";
import { policyDoc } from "../policy/policyParams";
import { RuleList } from "../policy/RuleList";
import { policyRules } from "../policy/policyRules";
import { QueryState } from "../shared/QueryState";
import { useRoundPolicy } from "./useRoundPolicy";

type RoundResult = Schemas["RoundResult"];

/** "rule v2, projected peer score above 0.285 (null p99)", from the round's own record. */
function recordedRule(result: RoundResult): string {
  const t = result.threshold;
  const rule = `rule ${result.decision_rule ?? "—"}`;
  if (t !== null)
    return `${rule}, ${scoreName(t.statistic)} above ${formatScore(t.value)} (${t.method})`;
  return result.measured_only == null
    ? `${rule} and no threshold`
    : `${rule}, ${scoreName(result.measured_only)} measured without a threshold`;
}

export function Stage1Rule({ result, className }: { result: RoundResult; className?: string }) {
  const { readable, catalogue, missing, policy } = useRoundPolicy(result.policy_version);
  const search = useSelectionSearch();
  const recorded = `The round recorded ${recordedRule(result)}.`;
  return (
    <Panel
      title="How Stage 1 decided"
      className={className}
      description={
        policy.data === undefined ? undefined : "The rule of the policy that scored this round"
      }
      actions={
        policy.data !== undefined && (
          <Link
            className="text-sm"
            to={{
              pathname: "/policy",
              search: `${search === "" ? "?" : `${search}&`}version=${result.policy_version}`,
            }}
          >
            Open policy {result.policy_version}
          </Link>
        )
      }
    >
      {readable ? (
        <QueryState query={catalogue}>
          {() =>
            missing ? (
              <p>
                Policy {result.policy_version} is not in the catalogue. {recorded}
              </p>
            ) : (
              <QueryState query={policy}>
                {(p) => (
                  <RuleList
                    rules={policyRules(policyDoc(p)).filter((r) => r.stage === "Stage 1")}
                    stages={false}
                  />
                )}
              </QueryState>
            )
          }
        </QueryState>
      ) : (
        <p>{recorded}</p>
      )}
    </Panel>
  );
}
