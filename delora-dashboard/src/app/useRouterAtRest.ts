/**
 * The page writes to its own address in two cases: the default run, and the newest round of a run
 * that is still going. Neither may overtake a navigation that a reader or a redirect has started.
 *
 * The function this returns says whether the router stands where this page was drawn, with nothing
 * under way. It is asked inside an effect, because the router can be a step ahead of what is
 * rendered: a page that is still loading keeps the old one on screen, and a redirect in the same
 * tick has moved on already. A new function after every navigation runs the effect again.
 */
import { useCallback, useContext } from "react";
import { UNSAFE_DataRouterContext, useLocation, useNavigation } from "react-router";

export function useRouterAtRest(): () => boolean {
  const { key } = useLocation();
  const navigating = useNavigation().state !== "idle";
  const router = useContext(UNSAFE_DataRouterContext)?.router;
  return useCallback(() => {
    if (navigating) return false;
    if (router === undefined) return true;
    const { location, navigation } = router.state;
    return navigation.state === "idle" && location.key === key;
  }, [key, navigating, router]);
}
