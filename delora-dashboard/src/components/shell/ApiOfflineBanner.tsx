/**
 * When the API cannot be reached: an amber banner saying how to start it. Cached data stays on
 * screen and is marked stale by the panels (TanStack keeps the last data on a failed refetch).
 */
import { useSystem } from "../../api/queries";
import { Banner } from "./../shared/Banner";
import { CopyCommand } from "../shared/CopyCommand";

export function ApiOfflineBanner() {
  const system = useSystem();
  if (!system.isError || !system.error.offline) return null;
  return (
    <Banner tone="warning" title="API offline" actions={<CopyCommand command="make api" />}>
      Start it with make api. Data already loaded stays visible and is marked stale.
    </Banner>
  );
}
