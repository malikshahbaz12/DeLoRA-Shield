/** The selected round's detail and client list, plus their provenance. */
import { useClients, useRound } from "../api/queries";
import { prov } from "./provenance";
import { useRunSelection } from "./useRunSelection";

export function useRoundData() {
  const sel = useRunSelection();
  const round = useRound(sel.exp, sel.round);
  const clients = useClients(sel.exp, sel.round);
  const exp = sel.exp ?? "";
  const rid = sel.round ?? "";
  return {
    sel,
    round,
    clients,
    source: { round: prov.round(exp, rid), clients: prov.clients(exp, rid) },
  };
}
