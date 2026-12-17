/**
 * Which pages the signed-in user may open (I-33): a page with `need` needs that API operation;
 * a `serverOnly` page needs accounts. The API stays the authority; this only hides what would
 * be refused anyway.
 */
import { useCan, useMe } from "../api/account";
import type { RouteSpec } from "./routes";

export function useRouteAccess(): (route: Pick<RouteSpec, "need" | "serverOnly">) => boolean {
  const can = useCan();
  const { data } = useMe();
  return (route) =>
    (route.need === undefined || can(route.need)) &&
    !(route.serverOnly === true && data?.auth === "none");
}
