/**
 * The run the frame speaks of: in the run control, for the round keys, and in the links to the
 * other pages. Usually that is the run in the URL (?exp=&round=). A Studio page has its own: a
 * session its run and the round on screen (?view=), a scenario or a comparison none. Everything is
 * derived from the address and the cached answers, so the frame cannot disagree with the page.
 */
import { useCallback, useContext, useMemo } from "react";
import {
  UNSAFE_DataRouterContext,
  useLocation,
  useNavigate,
  useSearchParams,
  type NavigateOptions,
} from "react-router";

import type { Schemas } from "../api/client";
import { useLiveRun } from "../api/live";
import {
  useComparison,
  useExperiments,
  useScenario,
  useSessionRounds,
  useStudioSession,
  useSystem,
} from "../api/queries";
import { formatMoment } from "../lib/format";
import { LIVE_GROUP, runName, runText, STUDIO_GROUP } from "../lib/runName";
import { runOwner } from "./missingRun";
import { studioPage, viewedRound, type StudioPageKind } from "./studioPage";
import { useRunSelection } from "./useRunSelection";

type Experiment = Schemas["ExperimentSummary"];

/** A round as the frame needs it. */
export type ShellRound = Pick<
  Schemas["RoundSummary"],
  "round_id" | "result_available" | "n_clients" | "verdict_counts"
>;

export interface ShellLabel {
  /** The experiment, the session, the live run or the scenario. */
  name: string;
  /** True when `name` is the name of a folder. */
  folder: boolean;
  /** Its settings, or what it is. */
  detail: string;
  /** All of it, with the id. */
  title: string;
}

export interface ShellRun {
  /** The Studio page on screen; null on every other page. */
  page: StudioPageKind | null;
  exp: string | null;
  /**
   * The run whose files can be asked for. A Studio session names its run before the first round is
   * written, and until then the API knows no such run.
   */
  recorded: string | null;
  experiment: Experiment | undefined;
  /** Null until something is known. */
  label: ShellLabel | null;
  round: string | null;
  rounds: readonly ShellRound[];
  /** The rounds have arrived. */
  ready: boolean;
  prevRound: string | undefined;
  nextRound: string | undefined;
  setRound: (id: string, options?: NavigateOptions) => void;
  /** Goes one round back or on; false at the first and the last one. */
  step: (by: -1 | 1) => boolean;
  /** Shows a run, at its newest round when none is named. */
  open: (exp: string, round?: string) => void;
  /** The query of a link to another page: it takes the run and round on screen along. */
  search: string;
}

const NONE: readonly ShellRound[] = [];
const WHAT: Record<StudioPageKind | "live", string> = {
  scenario: "Scenario",
  session: "Studio session",
  live: "Live run",
  comparison: "Comparison",
};

/** Something that people gave a name. */
const given = (name: string, what: keyof typeof WHAT, id: string): ShellLabel => ({
  name,
  folder: false,
  detail: WHAT[what],
  title: `${name}\n${id}`,
});

/** What the run control says about a run; `name`: that of the session or the live run behind it. */
export function runLabel(e: Experiment, name?: string): ShellLabel {
  const n = runName(e, name);
  if (n.group === STUDIO_GROUP) return given(n.what, "session", e.id);
  if (n.group === LIVE_GROUP) return given(n.what, "live", e.id);
  if (!n.folder) {
    const at = formatMoment(e.last_run_utc);
    return { name: n.what, folder: false, detail: at, title: `${n.what}, ${at}\n${e.id}` };
  }
  const text = runText(n);
  return {
    name: n.group,
    folder: true,
    detail: runText(n, { short: true }),
    title: text === "" ? e.id : `${n.group}: ${text}\n${e.id}`,
  };
}

function neighbours(rounds: readonly ShellRound[], round: string | null) {
  const at = rounds.findIndex((r) => r.round_id === round);
  return {
    prevRound: at > 0 ? rounds[at - 1]?.round_id : undefined,
    nextRound: at >= 0 ? rounds[at + 1]?.round_id : undefined,
  };
}

/**
 * Steps from the round in the address, not from the one that is drawn: the address changes at
 * once, the page a moment later, and no press of a key or a button in between is lost.
 */
function useStep(
  rounds: readonly ShellRound[],
  roundAt: (params: URLSearchParams) => string | null,
  setRound: (id: string) => void,
) {
  const router = useContext(UNSAFE_DataRouterContext)?.router;
  const drawn = useLocation().search;
  return (by: -1 | 1) => {
    const now = roundAt(new URLSearchParams(router?.state.location.search ?? drawn));
    const at = rounds.findIndex((r) => r.round_id === now);
    const to = at < 0 ? undefined : rounds[at + by]?.round_id;
    if (to === undefined) return false;
    setRound(to);
    return true;
  };
}

/** The run in the URL. */
function useSelectedRun(active: boolean): ShellRun {
  const { search } = useLocation();
  const sel = useRunSelection();
  const studioOn = useSystem().data?.lab_enabled === true;
  // Its owner has a name before the list of runs has the run.
  const owner = active ? runOwner(sel.exp) : null;
  const session = useStudioSession(studioOn && owner?.kind === "session" ? owner.id : null);
  const live = useLiveRun(owner?.kind === "live" ? owner.id : null, { poll: false });
  const name = session.data?.name ?? live.data?.name;
  const step = useStep(sel.rounds, (params) => params.get("round") ?? sel.round, sel.setRound);
  return {
    page: null,
    exp: sel.exp,
    recorded: sel.exp,
    experiment: sel.experiment,
    label:
      sel.experiment !== undefined
        ? runLabel(sel.experiment, name)
        : sel.exp === null
          ? null
          : owner !== null && name !== undefined
            ? given(name, owner.kind, sel.exp)
            : { name: sel.exp, folder: true, detail: "", title: sel.exp },
    round: sel.round,
    rounds: sel.rounds,
    ready: sel.roundsQuery.isSuccess,
    ...neighbours(sel.rounds, sel.round),
    setRound: sel.setRound,
    step,
    open: sel.open,
    search,
  };
}

/** What a Studio page shows. */
function useStudioRun(page: ReturnType<typeof studioPage>): ShellRun {
  const [params, setParams] = useSearchParams();
  const navigate = useNavigate();
  const idOf = (kind: StudioPageKind) => (page?.kind === kind ? page.id : null);
  const scenario = useScenario(idOf("scenario"));
  const comparison = useComparison(idOf("comparison"));
  const session = useStudioSession(idOf("session"));
  const sessionRounds = useSessionRounds(idOf("session"));
  const experiments = useExperiments();

  const items = sessionRounds.data?.items;
  const rounds = useMemo<readonly ShellRound[]>(
    () =>
      items?.map((r) => ({
        round_id: r.round_id,
        result_available: r.status === "completed",
        n_clients: r.nodes.length,
        verdict_counts: r.verdict_counts,
      })) ?? NONE,
    [items],
  );
  const roundAt = (address: URLSearchParams) => {
    const { view } = viewedRound(items ?? [], address.get("view"));
    return items?.find((r) => r.round_index === view)?.round_id ?? null;
  };
  const round = roundAt(params);
  const exp = session.data?.experiment_id ?? null;

  const setRound = useCallback(
    (id: string, options?: NavigateOptions) => {
      const to = items?.find((r) => r.round_id === id)?.round_index;
      if (to === undefined) return;
      setParams((prev) => {
        const next = new URLSearchParams(prev);
        // Without ?view= the page stays at the newest round.
        if (to === items?.at(-1)?.round_index) next.delete("view");
        else next.set("view", String(to));
        return next;
      }, options);
    },
    [items, setParams],
  );
  const step = useStep(rounds, roundAt, setRound);
  const open = useCallback(
    (id: string, roundId?: string) => {
      const to = new URLSearchParams({
        exp: id,
        ...(roundId === undefined ? {} : { round: roundId }),
      });
      void navigate({ pathname: "/", search: `?${to.toString()}` });
    },
    [navigate],
  );

  const shown = page === null ? undefined : { scenario, session, comparison }[page.kind].data;
  const link = new URLSearchParams({
    ...(exp === null ? {} : { exp, ...(round === null ? {} : { round }) }),
  }).toString();
  return {
    page: page?.kind ?? null,
    exp,
    recorded: rounds.some((r) => r.result_available) ? exp : null,
    experiment: experiments.data?.items.find((e) => e.id === exp),
    label:
      page === null || shown === undefined ? null : given(shown.name, page.kind, exp ?? page.id),
    round,
    rounds,
    ready: sessionRounds.isSuccess,
    ...neighbours(rounds, round),
    setRound,
    step,
    open,
    search: link === "" ? "" : `?${link}`,
  };
}

export function useShellRun(): ShellRun {
  const { pathname } = useLocation();
  const page = studioPage(pathname);
  const selected = useSelectedRun(page === null);
  const studio = useStudioRun(page);
  return page === null ? selected : studio;
}
