/**
 * The keyboard layer of the console (I-26), mounted once in the Layout: global shortcuts, the
 * command palette (Ctrl/Cmd+K), the shortcuts help (?), lab-job toasts and the toaster.
 *
 * Palette commands: go to any page; switch experiment; switch round; open a client of the
 * selected round by id; start a quick run and open the latest Studio session (when the lab and
 * Studio are enabled); show the shortcuts.
 */
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useLocation, useNavigate } from "react-router";

import { useCan } from "../../api/account";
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
  shortcutTable,
  STUDIO_PATH,
  TABLE_SEARCH_SELECTOR,
  type ShortcutAction,
} from "../../app/shortcuts";
import { useShellRun } from "../../app/useShellRun";
import { toast } from "../../lib/toast";
import { defaultMode, LAB_DEFAULTS } from "../lab/labDefaults";
import { Toaster } from "../shell/Toaster";
import { CommandPalette, type Command } from "./CommandPalette";
import { ShortcutsHelp } from "./ShortcutsHelp";

const hasStudio = () => ROUTES.some((r) => r.path === STUDIO_PATH);

/** True while a modal other than the palette is open (a drawer or dialog handles its own keys). */
function modalOpen(): boolean {
  return document.querySelector("[role='dialog'], [role='alertdialog']") !== null;
}

/** The toast for a finished lab job (other events: none). Returns the toast id or null. */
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
        case "round": {
          const target = action.step < 0 ? s.prevRound : s.nextRound;
          if (target === undefined) return false;
          s.setRound(target);
          return true;
        }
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

  const commands = useMemo<Command[]>(() => {
    const keysFor = (path: string) =>
      shortcuts.find((s) => s.action.type === "go" && s.action.path === path)?.keys.join(" ");
    const list: Command[] = ROUTES.filter(allowed).map((r) => {
      const hint = keysFor(r.path);
      return {
        id: `page:${r.path}`,
        group: "Pages",
        label: `Go to ${r.title}`,
        keywords: r.description,
        ...(hint !== undefined ? { hint } : {}),
        run: () => {
          go(r.path);
        },
      };
    });
    if (system.data?.lab_enabled === true && mayRun) {
      list.push({
        id: "action:quick-run",
        group: "Actions",
        label: "Start a quick run",
        keywords: "lab job synthetic scenario default",
        hint: "lab defaults",
        run: quickRun,
      });
    }
    const latestSession = sessions.data?.items[0];
    if (studioOn && latestSession !== undefined) {
      list.push({
        id: "action:latest-session",
        group: "Actions",
        label: "Open the latest Studio session",
        keywords: `studio session live run console ${latestSession.name}`,
        hint: latestSession.id,
        run: () => {
          void navigate(`/studio/sessions/${latestSession.id}`);
        },
      });
    }
    list.push({
      id: "action:shortcuts",
      group: "Actions",
      label: "Show keyboard shortcuts",
      hint: "?",
      run: () => {
        setHelpOpen(true);
      },
    });
    for (const e of experiments.data?.items ?? []) {
      list.push({
        id: `exp:${e.id}`,
        group: "Experiments",
        label: `Switch to experiment ${e.id}`,
        keywords: e.lab ? "lab" : "",
        ...(e.id === sel.exp ? { hint: "current" } : {}),
        run: () => {
          sel.open(e.id);
        },
      });
    }
    for (const r of sel.rounds) {
      list.push({
        id: `round:${r.round_id}`,
        group: "Rounds",
        label: `Switch to round ${r.round_id}`,
        ...(r.round_id === sel.round ? { hint: "current" } : {}),
        run: () => {
          sel.setRound(r.round_id);
        },
      });
    }
    for (const c of clients.data?.items ?? []) {
      list.push({
        id: `client:${c.client_id}`,
        group: "Clients",
        label: `Open client ${c.client_id}`,
        keywords: c.verdict,
        hint: c.verdict,
        run: () => {
          const params = new URLSearchParams();
          if (sel.exp !== null) params.set("exp", sel.exp);
          if (sel.round !== null) params.set("round", sel.round);
          params.set("client", c.client_id);
          void navigate({ pathname: "/clients", search: `?${params.toString()}` });
        },
      });
    }
    return list;
  }, [
    shortcuts,
    system.data,
    sel,
    experiments.data,
    clients.data,
    go,
    navigate,
    quickRun,
    sessions.data,
    studioOn,
    allowed,
    mayRun,
  ]);

  return (
    <>
      <CommandPalette open={paletteOpen} onOpenChange={setPaletteOpen} commands={commands} />
      <ShortcutsHelp open={helpOpen} onOpenChange={setHelpOpen} shortcuts={shortcuts} />
      <Toaster />
    </>
  );
}
