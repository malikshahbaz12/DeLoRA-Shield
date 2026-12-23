/**
 * The policy that scored a round, for readers whose role may open policies; for everyone else
 * nothing is asked for, and the round's own record has to do. The list is asked first, because a
 * round can cite a version whose file was replaced since; the policy of synthetic rounds stands
 * beside the list.
 */
import { useCan } from "../../api/account";
import { usePolicies, usePolicy } from "../../api/queries";

export function useRoundPolicy(version: string | null | undefined) {
  const can = useCan();
  const readable = can("getPolicy") && can("listPolicies");
  const catalogue = usePolicies({ enabled: readable && version != null });
  const listed =
    catalogue.data === undefined
      ? undefined
      : [...catalogue.data.items, catalogue.data.synthetic].some((p) => p?.version === version);
  const policy = usePolicy(listed === true ? version : null);
  return { readable, catalogue, missing: listed === false, policy };
}
