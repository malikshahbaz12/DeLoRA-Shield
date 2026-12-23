/**
 * RoundUnderWay: says on any page that the newest round of the run on screen is still training, how
 * far it is, and where to watch its nodes come in. Renders nothing otherwise.
 */
import { Link } from "react-router";

import { useLineage } from "../../api/queries";
import type { useRunSelection } from "../../app/useRunSelection";
import { Banner } from "../shared/Banner";
import { trainedText } from "./lineageText";

export function RoundUnderWay({ sel }: { sel: ReturnType<typeof useRunSelection> }) {
  const newest = sel.rounds.at(-1);
  const open = newest?.result_available === false ? newest.round_id : null;
  const { data } = useLineage(open === null ? null : sel.exp, open);
  if (open === null || data?.round_id !== open || data.under_way !== true) return null;
  const search = new URLSearchParams({ exp: sel.exp ?? "", round: open });
  return (
    <Banner tone="info" title={`${open} is under way.`}>
      {trainedText(data)}.{" "}
      {sel.round !== open && (
        <Link to={{ pathname: "/model", search: `?${search.toString()}` }}>Watch its nodes</Link>
      )}
    </Banner>
  );
}
