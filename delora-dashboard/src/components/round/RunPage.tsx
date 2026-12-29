/**
 * The frame of a page about a run: its title, the rounds and facts, where the run comes from, and
 * then the page; or, when there is nothing to show, one sentence that says why and one way on
 * (app/missingRun.ts finds out what is missing). A session or a live run without a round is asked
 * for its name; when it is gone too, the address is as good as unknown.
 *
 * The header stays where it is when a round without verdicts is chosen, and so does the focus.
 */
import { Hourglass, SearchX } from "lucide-react";
import type { ReactNode } from "react";

import type { ApiError } from "../../api/client";
import { useLiveRun } from "../../api/live";
import { useRetryFailed, useStudioSession } from "../../api/queries";
import { runOwner, type MissingRun } from "../../app/missingRun";
import type { RunSelection } from "../../app/useRunSelection";
import { Button } from "../../design/primitives/Button";
import { Panel } from "../../design/primitives/Panel";
import { TextSkeleton } from "../../design/primitives/Skeleton";
import { ButtonLink } from "../shared/ButtonLink";
import { EmptyState } from "../shared/EmptyState";
import { ErrorState } from "../shared/ErrorState";
import { PageHeader, type CrumbScope } from "../shell/PageHeader";
import { NoRunsYet } from "./NoRunsYet";
import { NewestRun, NoVerdicts } from "./NoVerdicts";
import { RoundFacts, RunFacts } from "./RoundFacts";
import { RoundStrip } from "./RoundStrip";
import { RunBanners } from "./RunBanners";

export function RunPage({
  title,
  description,
  scope = "round",
  strip = false,
  missing,
  sel,
  children,
}: {
  title: string;
  description: string;
  /** What the page is about: the round, or the run as a whole ("experiment"). */
  scope?: CrumbScope;
  /** The rounds of the run stand beside the title. */
  strip?: boolean;
  missing: MissingRun | null;
  sel: RunSelection;
  children: ReactNode;
}) {
  /** The run is there, also when nobody has judged it. */
  const there = missing === null || missing.kind === "no-verdicts";
  return (
    <>
      <PageHeader
        title={title}
        scope={scope}
        description={description}
        actions={there && strip ? <RoundStrip sel={sel} /> : undefined}
        facts={
          !there ? undefined : scope === "round" ? (
            <RoundFacts round={sel.roundSummary} />
          ) : (
            <RunFacts experiment={sel.experiment} />
          )
        }
      />
      {there && (
        <RunBanners
          experiment={sel.experiment}
          // A live run has no such line, and its id says that it is one.
          expected={sel.experiments.isPending && runOwner(sel.exp)?.kind !== "live"}
        />
      )}
      {missing === null ? (
        children
      ) : (
        <Panel>
          <Reason missing={missing} sel={sel} />
        </Panel>
      )}
    </>
  );
}

function Reason({ missing, sel }: { missing: MissingRun; sel: RunSelection }) {
  switch (missing.kind) {
    case "reading":
      return <TextSkeleton />;
    case "none":
      return <NoRunsYet />;
    case "unjudged":
      return (
        <EmptyState
          icon={Hourglass}
          message="No round has a verdict yet; the first one appears here by itself."
        />
      );
    case "failed":
      return <Failed error={missing.error} />;
    case "session":
      return <SessionWithoutRound id={missing.id} run={missing.run} sel={sel} />;
    case "live":
      return <LiveRunWithoutRound id={missing.id} run={missing.run} sel={sel} />;
    case "no-rounds":
      return (
        <EmptyState
          icon={Hourglass}
          message="This run has no round yet; the first one appears here by itself."
        />
      );
    case "unknown":
      return <Unknown run={missing.run} sel={sel} />;
    case "no-verdicts":
      return <NoVerdicts missing={missing} sel={sel} />;
    case "unknown-round":
      return (
        <EmptyState
          icon={SearchX}
          message={`This run has no round named “${missing.round}”.`}
          action={
            <Button
              variant="primary"
              onClick={() => {
                sel.open(missing.run);
              }}
            >
              Show its newest round
            </Button>
          }
        />
      );
  }
}

function Failed({ error }: { error: ApiError }) {
  return <ErrorState error={error} onRetry={useRetryFailed()} />;
}

function Unknown({ run, sel }: { run: string; sel: RunSelection }) {
  return (
    <EmptyState
      icon={SearchX}
      message={`No run is named “${run}”. It may have been removed, or the link is incomplete.`}
      action={<NewestRun sel={sel} />}
    />
  );
}

/** 403: sessions or live runs are off on this server, so nobody can say more about the run. */
const nobodyKnows = (error: ApiError) => error.status === 404 || error.status === 403;

interface Owned {
  id: string;
  run: string;
  sel: RunSelection;
}

function SessionWithoutRound({ id, run, sel }: Owned) {
  const session = useStudioSession(id);
  if (session.data !== undefined)
    return (
      <EmptyState
        icon={Hourglass}
        message={`“${session.data.name}” has not run a round yet.`}
        action={<ButtonLink to={`/studio/sessions/${id}`}>Open the session</ButtonLink>}
      />
    );
  if (session.error === null) return <TextSkeleton />;
  return nobodyKnows(session.error) ? (
    <Unknown run={run} sel={sel} />
  ) : (
    <Failed error={session.error} />
  );
}

function LiveRunWithoutRound({ id, run, sel }: Owned) {
  const live = useLiveRun(id);
  if (live.data !== undefined)
    return (
      <EmptyState
        icon={Hourglass}
        message={`“${live.data.name}” has no judged round yet.`}
        action={<ButtonLink to={`/live?live=${id}`}>Open the live run</ButtonLink>}
      />
    );
  if (live.error === null) return <TextSkeleton />;
  return nobodyKnows(live.error) ? <Unknown run={run} sel={sel} /> : <Failed error={live.error} />;
}
