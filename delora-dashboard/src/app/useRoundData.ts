/** The selected round's detail and client list, plus their provenance. */
import { useClients, useRound } from "../api/queries";
import { missingFor } from "./missingRun";
import { prov } from "./provenance";
import { useRunSelection } from "./useRunSelection";

export function useRoundData() {
  const sel = useRunSelection();
  const round = useRound(sel.exp, sel.round);
  const clients = useClients(sel.exp, sel.round);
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
    /** What there is instead of a round (MissingRunPage), or null. */
    missing: missingFor(sel, round),
    source: { round: prov.round(exp, rid, stamp), clients: prov.clients(exp, rid, stamp) },
  };
}
