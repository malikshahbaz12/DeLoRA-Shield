/**
 * In the place of verdicts that are not there: why the round has none, and one way on. The reason
 * comes from the round's lineage, so every page gives the same one (components/model/lineageText).
 * For the audit log the question is the whole run, and its newest round answers it.
 */
import { Hourglass, type LucideIcon, OctagonPause, ShieldOff } from "lucide-react";
import { useLocation } from "react-router";

import { useLineage } from "../../api/queries";
import { runOwner, type MissingRun } from "../../app/missingRun";
import { defaultExperiment, type RunSelection } from "../../app/useRunSelection";
import { Button } from "../../design/primitives/Button";
import { TextSkeleton } from "../../design/primitives/Skeleton";
import {
  madeSentence,
  notJudged,
  whyNoVerdicts,
  type Lineage,
  type NoVerdicts as Why,
} from "../model/lineageText";
import { ButtonLink } from "../shared/ButtonLink";
import { EmptyState } from "../shared/EmptyState";
import { QueryState } from "../shared/QueryState";

const ICONS: Record<Why, LucideIcon> = {
  "under-way": Hourglass,
  abandoned: OctagonPause,
  unscreened: ShieldOff,
};

export function NoVerdicts({
  missing: { of, run, round },
  sel,
}: {
  missing: Extract<MissingRun, { kind: "no-verdicts" }>;
  sel: RunSelection;
}) {
  const lineage = useLineage(run, round);
  // Of the round before, while this one's answer is on its way.
  if (round === null || (lineage.data !== undefined && lineage.data.round_id !== round))
    return <TextSkeleton />;
  return (
    <QueryState query={lineage}>
      {(l) => {
        const why = whyNoVerdicts(l);
        return (
          <NotJudged
            lineage={l}
            sel={sel}
            message={
              of === "round"
                ? madeSentence(l)
                : why === null
                  ? "This run has no audit log."
                  : `${notJudged(why, "run")}, so there is no audit log.`
            }
          />
        );
      }}
    </QueryState>
  );
}

/** One sentence with the mark of its reason and the way on; both follow once the round is read. */
export function NotJudged({
  lineage,
  message,
  sel,
}: {
  lineage: Lineage | undefined;
  message: string;
  sel: RunSelection;
}) {
  const why = lineage === undefined ? null : whyNoVerdicts(lineage);
  return (
    <EmptyState
      {...(why === null ? {} : { icon: ICONS[why] })}
      message={message}
      action={lineage && <WayOn lineage={lineage} sel={sel} />}
    />
  );
}

/** From a round without verdicts to its nodes, or to a round that has verdicts. */
function WayOn({ lineage: l, sel }: { lineage: Lineage; sel: RunSelection }) {
  const { pathname } = useLocation();
  const why = whyNoVerdicts(l);
  const judged = sel.rounds.filter((r) => r.result_available).at(-1);
  if (why === "abandoned" && judged !== undefined)
    return (
      <Button
        variant="primary"
        onClick={() => {
          sel.setRound(judged.round_id);
        }}
      >
        Show its newest judged round
      </Button>
    );
  if (why === "abandoned" && l.nodes.length === 0) return <NewestRun sel={sel} />;
  const owner = l.live ? runOwner(l.experiment_id) : null;
  if (why === "under-way" && owner !== null)
    return <ButtonLink to={`/live?live=${owner.id}`}>Watch its nodes</ButtonLink>;
  if (pathname === "/model") return null;
  const search = new URLSearchParams({ exp: l.experiment_id, round: l.round_id }).toString();
  return (
    <ButtonLink to={{ pathname: "/model", search }}>
      {why === "under-way"
        ? "Watch its nodes"
        : why === "abandoned"
          ? "See its nodes"
          : "See how its model was made"}
    </ButtonLink>
  );
}

/** The run a new visitor would see; nothing while there is none. */
export function NewestRun({ sel }: { sel: RunSelection }) {
  const newest = defaultExperiment(sel.experiments.data?.items ?? []);
  return (
    newest && (
      <Button
        variant="primary"
        onClick={() => {
          sel.open(newest.id);
        }}
      >
        Show the newest run
      </Button>
    )
  );
}
