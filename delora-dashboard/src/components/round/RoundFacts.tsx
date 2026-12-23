/**
 * The facts of the round, or of the run, on screen for the page header. They come from the API's
 * lists, so a round that the API does not list has none.
 */
import { Link, useSearchParams } from "react-router";

import { useCan } from "../../api/account";
import type { Schemas } from "../../api/client";
import { useExperiments } from "../../api/queries";
import { useSelectionSearch } from "../../app/useRunSelection";
import { formatCount, formatMoment, formatTime, plural } from "../../lib/format";
import { FactLine } from "../shared/FactLine";

/** A time to the minute in the reader's zone; the exact one in UTC stands behind it. */
function When({ iso }: { iso: string }) {
  return (
    <time dateTime={iso} title={formatTime(iso).utc}>
      {formatMoment(iso)}
    </time>
  );
}

/** The open-source model the nodes trained; its page says how this round's model was made. */
function ModelLink({ name }: { name: string }) {
  const search = useSelectionSearch();
  return (
    <Link to={{ pathname: "/model", search }} title="How this round's model was made">
      Model {name}
    </Link>
  );
}

/** How many clients, when, on which model, and with which policy the round was scored. */
export function RoundFacts({ round }: { round: Schemas["RoundSummary"] | undefined }) {
  const search = useSelectionSearch();
  const can = useCan();
  const [params] = useSearchParams();
  const runs = useExperiments().data?.items;
  if (round === undefined) return null;
  const model = runs?.find((e) => e.id === params.get("exp"))?.model;
  const policy = `Policy ${round.policy_version ?? ""}`;
  return (
    <FactLine label="Facts">
      {round.n_clients != null && plural(round.n_clients, "client")}
      {round.created_utc != null && <When iso={round.created_utc} />}
      {model != null && <ModelLink name={model} />}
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
        </span>
      )}
      {round.decision_rule != null && `Rule ${round.decision_rule}`}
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
      {e.model != null && <ModelLink name={e.model} />}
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
