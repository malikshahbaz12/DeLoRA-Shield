/**
 * The policy that scored a round, for readers whose role may open policies; for everyone else
 * nothing is asked for, and the round's own record has to do. The catalogue's list is asked first:
 * a fast preview has a policy of its own that the catalogue does not hold.
 */
import { useCan } from "../../api/account";
import { usePolicies, usePolicy } from "../../api/queries";

export function useRoundPolicy(version: string | null | undefined) {
  const can = useCan();
  const readable = can("getPolicy") && can("listPolicies");
  const catalogue = usePolicies({ enabled: readable && version != null });
  const listed = catalogue.data?.items.some((p) => p.version === version);
  const policy = usePolicy(listed === true ? version : null);
  return { readable, catalogue, missing: listed === false, policy };
}
