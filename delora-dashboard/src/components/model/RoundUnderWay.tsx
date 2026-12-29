/**
 * RoundUnderWay: while another round is on screen, says that the newest one of the run is still
 * training, how far it is, and where to watch its nodes come in. Renders nothing otherwise: a round
 * under way says so itself.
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
  if (open === null || open === sel.round) return null;
  if (data?.round_id !== open || !data.under_way) return null;
  const search = new URLSearchParams({ exp: sel.exp ?? "", round: open });
  return (
    <Banner tone="info" title={`${open} is under way.`}>
      {trainedText(data)}.{" "}
      <Link to={{ pathname: "/model", search: `?${search.toString()}` }}>Watch its nodes</Link>
    </Banner>
  );
}
