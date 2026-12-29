/** The selected round's detail and client list, plus their provenance. */
import { useClients, useRound } from "../api/queries";
import { missingFor } from "./missingRun";
import { prov } from "./provenance";
import { useRunSelection } from "./useRunSelection";

export function useRoundData() {
  const sel = useRunSelection();
  // Of a round that the list knows without a result there is nothing to ask for.
  const available = sel.roundSummary?.result_available !== false;
  const round = useRound(sel.exp, sel.round, { enabled: available });
  const clients = useClients(sel.exp, sel.round, { enabled: available });
  const exp = sel.exp ?? "";
  const rid = sel.round ?? "";
  const stamp = round.data && {
    policy: round.data.result.policy_version,
    manifest: round.data.manifest_sha256,
  };
  return {
    sel,
    round,
    clients,
    /** False when the round is known to have no verdicts; true also while it is not known. */
    available,
    /** What there is instead of the round's verdicts (RunPage), or null. */
    missing: missingFor(sel, round, { verdicts: true }),
    source: { round: prov.round(exp, rid, stamp), clients: prov.clients(exp, rid, stamp) },
  };
}
