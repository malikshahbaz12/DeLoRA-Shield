/**
 * The facts of the round, or of the run, on screen for the page header. They come from the API's
 * lists, so a round that the API does not list has none.
 */
import { Link } from "react-router";

import { useCan } from "../../api/account";
import type { Schemas } from "../../api/client";
import { useSelectionSearch } from "../../app/useRunSelection";
import { formatCount, formatMoment, formatTime } from "../../lib/format";
import { FactLine } from "../shared/FactLine";

const plural = (n: number, one: string) => `${formatCount(n)} ${one}${n === 1 ? "" : "s"}`;

/** A time to the minute in the reader's zone; the exact one in UTC stands behind it. */
function When({ iso }: { iso: string }) {
  return (
    <time dateTime={iso} title={formatTime(iso).utc}>
      {formatMoment(iso)}
    </time>
  );
}

/** How many clients, when, and with which policy the round was scored. */
export function RoundFacts({ round }: { round: Schemas["RoundSummary"] | undefined }) {
  const search = useSelectionSearch();
  const can = useCan();
  if (round === undefined) return null;
  const policy = `Policy ${round.policy_version ?? ""}`;
  return (
    <FactLine label="Facts">
      {round.n_clients != null && plural(round.n_clients, "client")}
      {round.created_utc != null && <When iso={round.created_utc} />}
      {round.policy_version != null && (
        <span title="The policy that scored this round">
          {can("listPolicies") ? (
            <Link
              to={{
                pathname: "/policy",
                search: `${search === "" ? "?" : `${search}&`}version=${round.policy_version}`,
              }}
            >
              {policy}
            </Link>
          ) : (
            policy
          )}
          {round.decision_rule != null && `, rule ${round.decision_rule}`}
        </span>
      )}
      {!round.result_available && "Not scored yet"}
    </FactLine>
  );
}

/** How many rounds the run has, and when the last one was made. */
export function RunFacts({
  experiment: e,
}: {
  experiment: Schemas["ExperimentSummary"] | undefined;
}) {
  if (e === undefined) return null;
  return (
    <FactLine label="Facts">
      {plural(e.round_count, "round")}
      {e.rounds_with_result < e.round_count &&
        `${formatCount(e.round_count - e.rounds_with_result)} not scored yet`}
      {e.last_run_utc != null && (
        <span>
          Last round <When iso={e.last_run_utc} />
        </span>
      )}
    </FactLine>
  );
}
