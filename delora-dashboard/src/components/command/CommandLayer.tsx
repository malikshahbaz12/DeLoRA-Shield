/**
 * The keyboard layer of the console (I-26), mounted once in the Layout: global shortcuts, the
 * command palette (Ctrl/Cmd+K), the shortcuts help (?), lab-job toasts and the toaster.
 *
 * Palette commands: go back to what was open last (lib/recent.ts); go to any page; choose a run;
 * switch experiment; switch round; open a client of the selected round by id; start a quick run and
 * open the latest Studio session (when the lab and Studio are enabled); show the shortcuts.
 */
import { Check, FlaskConical, Keyboard, ListTree, Play, UserRound } from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useLocation, useNavigate } from "react-router";

import { useCan } from "../../api/account";
import type { Schemas } from "../../api/client";
import type { DeloraEvent } from "../../api/events";
import {
  useCapabilities,
  useClients,
  useCreateLabJob,
  useExperiments,
  useStudioSessions,
  useSystem,
} from "../../api/queries";
import { useEventListener } from "../../app/EventsProvider";
import { useRouteAccess } from "../../app/access";
import { searchFor } from "../../app/lastViewed";
import { ROUTES } from "../../app/routes";
import {
  createShortcutMatcher,
  RUN_CONTROL_SELECTOR,
  type ShortcutAction,
  SHORTCUTS_HELP_EVENT,
  shortcutTable,
  STUDIO_PATH,
  TABLE_SEARCH_SELECTOR,
} from "../../app/shortcuts";
import { studioPage } from "../../app/studioPage";
import { useRunNames } from "../../app/useRunNames";
import { runLabel, useShellRun } from "../../app/useShellRun";
import { cn } from "../../lib/cn";
import { formatCount, formatShare, plural } from "../../lib/format";
import { readRecent, recentKey, remember } from "../../lib/recent";
import { toast } from "../../lib/toast";
import { verdictInfo } from "../../lib/verdicts";
import { defaultMode, LAB_DEFAULTS } from "../lab/labDefaults";
import { VerdictBar } from "../shared/VerdictBar";
import { Toaster } from "../shell/Toaster";
import { CommandPalette, RECENT_GROUP, type Command } from "./CommandPalette";
import { ShortcutsHelp } from "./ShortcutsHelp";

/** The mark of the run and the round on screen, as in the run picker. */
const ON_SCREEN = { icon: Check, iconClass: "text-accent" } as const;

const hasStudio = () => ROUTES.some((r) => r.path === STUDIO_PATH);

/** True while a modal other than the palette is open (a drawer or dialog handles its own keys). */
function modalOpen(): boolean {
  return document.querySelector("[role='dialog'], [role='alertdialog']") !== null;
}

/** The quick-run tab of the Studio (the Detection Lab, I-21), where lab jobs are shown. */
export const QUICK_RUN_PATH = "/studio";

/** The toast for a finished Studio session (other events: none). Returns the toast id or null. */
export function studioFinishedToast(
  event: DeloraEvent,
  open: (path: string) => void,
): number | null {
  if (event.type !== "studio.session.finished") return null;
  const id = typeof event.payload.session_id === "string" ? event.payload.session_id : null;
  const status = typeof event.payload.status === "string" ? event.payload.status : "finished";
  if (id === null) return null;
  return toast(`Studio session ${id} ${status}.`, {
    tone: status === "failed" ? "error" : status === "finished" ? "success" : "info",
    action: {
      label: "Open",
      onClick: () => {
        open(`/studio/sessions/${encodeURIComponent(id)}`);
      },
    },
  });
}

/** The toast for a finished lab job (other events: none). Returns the toast id or null. */
export function labFinishedToast(event: DeloraEvent, open: (path: string) => void): number | null {
  if (event.type !== "lab.job.finished") return null;
  const id = typeof event.payload.job_id === "string" ? event.payload.job_id : null;
  const status = typeof event.payload.status === "string" ? event.payload.status : "finished";
  if (id === null) return null;
  return toast(`Lab job ${id} ${status}.`, {
    tone:
      status === "failed" || status === "interrupted"
        ? "error"
        : status === "succeeded"
          ? "success"
          : "info",
    action: {
      label: "Open",
      onClick: () => {
        open(`/studio?mode=quick&job=${encodeURIComponent(id)}`);
      },
    },
  });
}

function useQuickRun() {
  const create = useCreateLabJob();
  const caps = useCapabilities();
  const navigate = useNavigate();
  const { search } = useLocation();
  const can = useCan();
  const mayRun = can("createLabJob");
  return useCallback(() => {
    if (!mayRun) {
      toast("Your role cannot start runs (Operator or Admin needed).", { tone: "info" });
      return;
    }
    create.mutate(
      { ...LAB_DEFAULTS, mode: defaultMode(caps.data) },
      {
        onSuccess: (job) => {
          const params = new URLSearchParams(searchFor(QUICK_RUN_PATH, search));
          params.set("mode", "quick");
          params.set("job", job.id);
          void navigate({ pathname: QUICK_RUN_PATH, search: `?${params.toString()}` });
          toast(`Quick run ${job.id} started.`, { tone: "info" });
        },
        onError: (err) => {
          const detail = err.detail || err.title;
          toast(`Quick run not started: ${detail}`, {
            tone: "error",
            action: {
              label: "Open quick run",
              onClick: () => {
                void navigate({ pathname: QUICK_RUN_PATH, search: "?mode=quick" });
              },
            },
          });
        },
      },
    );
  }, [create, caps.data, navigate, search, mayRun]);
}

export function CommandLayer() {
  const navigate = useNavigate();
  const { pathname, search } = useLocation();
  const sel = useShellRun();
  const experiments = useExperiments();
  const system = useSystem();
  const [paletteOpen, setPaletteOpen] = useState(false);
  const [helpOpen, setHelpOpen] = useState(false);
  const clients = useClients(paletteOpen ? sel.exp : null, paletteOpen ? sel.round : null);
  const quickRun = useQuickRun();
  const studioOn = system.data?.lab_enabled === true;
  const allowed = useRouteAccess();
  const can = useCan();
  const mayRun = can("createLabJob");
  const sessions = useStudioSessions(paletteOpen && studioOn);
  const names = useRunNames(experiments.data?.items ?? [], paletteOpen);
  const shortcuts = useMemo(() => shortcutTable(hasStudio()), []);

  const go = useCallback(
    (path: string) => {
      void navigate({ pathname: path, search: searchFor(path, sel.search) });
    },
    [navigate, sel.search],
  );

  // Lab jobs finishing anywhere in the console raise a toast with a link to the job.
  useEventListener((event) => {
    const open = (path: string) => {
      void navigate(path);
    };
    labFinishedToast(event, open);
    studioFinishedToast(event, open);
  });

  useEffect(() => {
    const open = () => {
      setHelpOpen(true);
    };
    window.addEventListener(SHORTCUTS_HELP_EVENT, open);
    return () => {
      window.removeEventListener(SHORTCUTS_HELP_EVENT, open);
    };
  }, []);

  // Global shortcuts. The latest state is read through a ref so the listener is added once.
  const latest = useRef({ go, sel, pathname, search, navigate });
  useEffect(() => {
    latest.current = { go, sel, pathname, search, navigate };
  });
  useEffect(() => {
    const match = createShortcutMatcher(hasStudio);
    const runAction = (action: ShortcutAction): boolean => {
      const { go: goTo, sel: s, pathname: path, search: q, navigate: nav } = latest.current;
      switch (action.type) {
        case "palette":
          setHelpOpen(false);
          setPaletteOpen((v) => !v);
          return true;
        case "help":
          setHelpOpen(true);
          return true;
        case "go":
          goTo(action.path);
          return true;
        case "run": {
          const control = document.querySelector<HTMLButtonElement>(RUN_CONTROL_SELECTOR);
          if (control === null || control.disabled) return false;
          control.click();
          return true;
        }
        case "round":
          return s.step(action.step);
        case "search": {
          const box = document.querySelector<HTMLElement>(TABLE_SEARCH_SELECTOR);
          if (!box) return false;
          box.focus();
          return true;
        }
        case "escape": {
          // Drawers are modal and close themselves on Esc; this clears a drawer left open in the
          // URL (?client= / ?line=) when focus is outside it.
          const params = new URLSearchParams(q);
          if (!params.has("client") && !params.has("line")) return false;
          params.delete("client");
          params.delete("line");
          const rest = params.toString();
          void nav({ pathname: path, search: rest === "" ? "" : `?${rest}` });
          return true;
        }
      }
    };
    const onKey = (e: KeyboardEvent) => {
      if (e.defaultPrevented) return;
      const isPalette = (e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k";
      // While a dialog is open only Ctrl/Cmd+K (toggle the palette) is global.
      if (modalOpen() && !isPalette) return;
      const action = match(e);
      if (action === null) return;
      if (runAction(action)) e.preventDefault();
    };
    window.addEventListener("keydown", onKey);
    return () => {
      window.removeEventListener("keydown", onKey);
    };
  }, []);

  // What the reader looks at, to find the way back to it.
  const shownRun = sel.page === null ? sel.exp : null;
  const { round } = sel;
  const openClient = new URLSearchParams(search).get("client");
  const session = sel.page === "session" ? (studioPage(pathname)?.id ?? null) : null;
  const sessionName = sel.label?.name;
  useEffect(() => {
    if (shownRun !== null) remember({ kind: "run", exp: shownRun });
  }, [shownRun]);
  useEffect(() => {
    if (shownRun !== null && round !== null && openClient !== null)
      remember({ kind: "client", exp: shownRun, round, client: openClient });
  }, [shownRun, round, openClient]);
  useEffect(() => {
    if (session !== null && sessionName !== undefined)
      remember({ kind: "session", session, name: sessionName });
  }, [session, sessionName]);

  const commands = useMemo<Command[]>(() => {
    if (!paletteOpen) return [];
    const runs = experiments.data?.items ?? [];
    const openClientOf = (exp: string | null, roundId: string | null, client: string) => () => {
      const params = new URLSearchParams();
      if (exp !== null) params.set("exp", exp);
      if (roundId !== null) params.set("round", roundId);
      params.set("client", client);
      void navigate({ pathname: "/clients", search: `?${params.toString()}` });
    };

    const pages = ROUTES.filter(allowed).map((r): Command => {
      const keys = shortcuts.find((s) => s.action.type === "go" && s.action.path === r.path)?.keys;
      return {
        id: `page:${r.path}`,
        group: "Pages",
        label: `Go to ${r.title}`,
        keywords: r.description,
        icon: r.icon,
        ...(keys !== undefined ? { keys } : {}),
        run: () => {
          go(r.path);
        },
      };
    });

    const actions: Command[] = [
      {
        id: "action:choose-run",
        group: "Actions",
        label: "Choose a run",
        keywords: "experiment find search open",
        icon: ListTree,
        keys: ["r"],
        run: () => {
          // Once the palette has given the focus back: the picker closes when it loses it.
          window.setTimeout(() => {
            document.querySelector<HTMLButtonElement>(RUN_CONTROL_SELECTOR)?.click();
          });
        },
      },
    ];
    if (studioOn && mayRun) {
      actions.push({
        id: "action:quick-run",
        group: "Actions",
        label: "Start a quick run",
        keywords: "lab job synthetic scenario default",
        icon: Play,
        detail: `${formatCount(LAB_DEFAULTS.n_clients)} clients, ${formatShare(LAB_DEFAULTS.attacker_ratio)} attackers, ${formatCount(LAB_DEFAULTS.rounds)} rounds`,
        run: quickRun,
      });
    }
    const latestSession = sessions.data?.items[0];
    if (studioOn && latestSession !== undefined) {
      actions.push({
        id: "action:latest-session",
        group: "Actions",
        label: "Open the latest Studio session",
        keywords: `studio session live run console ${latestSession.name}`,
        icon: FlaskConical,
        detail: latestSession.name,
        run: () => {
          void navigate(`/studio/sessions/${latestSession.id}`);
        },
      });
    }
    actions.push({
      id: "action:shortcuts",
      group: "Actions",
      label: "Show keyboard shortcuts",
      icon: Keyboard,
      keys: ["?"],
      run: () => {
        setHelpOpen(true);
      },
    });

    const experiment = (e: Schemas["ExperimentSummary"]): Command => {
      const { name, folder, detail, title } = runLabel(e, names.get(e.id));
      return {
        id: `exp:${e.id}`,
        group: "Experiments",
        label: `Switch to experiment ${e.id}`,
        keywords: `${title} ${e.lab ? "lab" : ""}`,
        detail: (
          <>
            {folder ? detail : `${name}, ${detail}`}
            {e.id === sel.exp && <span className="sr-only">, on screen</span>}
          </>
        ),
        ...(e.id === sel.exp ? ON_SCREEN : {}),
        run: () => {
          sel.open(e.id);
        },
      };
    };

    const roundsOf = sel.rounds.map((r): Command => ({
      id: `round:${r.round_id}`,
      group: "Rounds",
      label: `Switch to round ${r.round_id}`,
      detail: (
        <span className="flex items-center gap-3">
          {r.verdict_counts != null && (
            <VerdictBar counts={r.verdict_counts} className="w-24 bg-transparent" />
          )}
          <span className="w-16 text-right tabular">{plural(r.n_clients ?? 0, "client")}</span>
          {r.round_id === sel.round && <span className="sr-only">, on screen</span>}
        </span>
      ),
      ...(r.round_id === sel.round ? ON_SCREEN : {}),
      run: () => {
        sel.setRound(r.round_id);
      },
    }));

    const client = (id: string, verdict: string): Command => {
      const info = verdictInfo(verdict);
      return {
        id: `client:${id}`,
        group: "Clients",
        label: `Open client ${id}`,
        keywords: `${verdict} ${info?.label ?? ""}`,
        ...(info === undefined ? {} : { icon: info.icon, iconClass: info.text }),
        detail: (
          <span className={cn(info !== undefined && info.verdict !== "ALLOW" && info.text)}>
            {info?.label ?? verdict}
          </span>
        ),
        run: openClientOf(sel.exp, sel.round, id),
      };
    };
    const inRound = clients.data?.items ?? [];

    const recent = readRecent().flatMap((r): Command[] => {
      const id = `recent:${recentKey(r)}`;
      if (r.kind === "session") {
        if (!studioOn || r.session === session) return [];
        const now = sessions.data?.items.find((s) => s.id === r.session)?.name;
        return [
          {
            id,
            group: RECENT_GROUP,
            label: `Open Studio session ${now ?? r.name}`,
            icon: FlaskConical,
            detail: "Studio session",
            run: () => {
              void navigate(`/studio/sessions/${r.session}`);
            },
          },
        ];
      }
      const e = runs.find((x) => x.id === r.exp);
      if (e === undefined) return []; // deleted since
      if (r.kind === "run")
        return r.exp === sel.exp
          ? []
          : [{ ...experiment(e), id, group: RECENT_GROUP, icon: ListTree, same: `exp:${e.id}` }];
      if (r.exp === sel.exp && r.round === sel.round) {
        const c = inRound.find((x) => x.client_id === r.client);
        if (c === undefined || r.client === openClient) return [];
        return [
          {
            ...client(c.client_id, c.verdict),
            id,
            group: RECENT_GROUP,
            same: `client:${r.client}`,
          },
        ];
      }
      const { name, folder, detail } = runLabel(e, names.get(e.id));
      return [
        {
          id,
          group: RECENT_GROUP,
          label: `Open client ${r.client}`,
          icon: UserRound,
          detail: `${folder ? detail || name : name}, ${r.round}`,
          run: openClientOf(r.exp, r.round, r.client),
        },
      ];
    });

    return [
      ...recent,
      ...pages,
      ...actions,
      ...runs.map(experiment),
      ...roundsOf,
      ...inRound.map((c) => client(c.client_id, c.verdict)),
    ];
  }, [
    paletteOpen,
    shortcuts,
    sel,
    experiments.data,
    clients.data,
    go,
    navigate,
    quickRun,
    sessions.data,
    names,
    studioOn,
    allowed,
    mayRun,
    session,
    openClient,
  ]);

  return (
    <>
      <CommandPalette open={paletteOpen} onOpenChange={setPaletteOpen} commands={commands} />
      <ShortcutsHelp open={helpOpen} onOpenChange={setHelpOpen} shortcuts={shortcuts} />
      <Toaster />
    </>
  );
}
