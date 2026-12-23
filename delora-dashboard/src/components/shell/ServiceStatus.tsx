/**
 * API and worker status in the top bar (I-34), from GET /readyz: a dot plus words, never colour
 * alone. "API" is ready, "not ready" (database or RUNS_DIR check failed) or "unreachable";
 * "Worker" is online or offline, and hidden when the deployment needs no worker. The title lists
 * every check with its reason. In a narrow bar only a part that is not ready keeps its words; the
 * status panel beside it lists all of them.
 */
import { useReadiness } from "../../api/queries";
import { cn } from "../../lib/cn";

type Tone = "ok" | "warn" | "bad";

function Dot({ tone }: { tone: Tone }) {
  return (
    <span
      aria-hidden
      className={cn(
        "size-2 rounded-full",
        tone === "ok" && "bg-allow",
        tone === "warn" && "bg-quarantine",
        tone === "bad" && "bg-reject",
      )}
    />
  );
}

export const CHECK_LABEL: Record<string, string> = {
  database: "Database",
  worker: "Worker",
  runs_dir: "Runs folder",
};

const part = "inline-flex items-center gap-1.5 px-1.5 whitespace-nowrap";
const WHEN_READY = "max-md:hidden @max-[900px]:hidden";

export function ServiceStatus() {
  const ready = useReadiness();
  if (ready.isPending) return null;
  if (ready.isError) {
    return (
      <span role="status" className={cn(part, "text-sm")} title="GET /readyz failed">
        <Dot tone="bad" />
        <span className="text-ink-muted">API unreachable</span>
      </span>
    );
  }
  const { checks } = ready.data;
  const apiOk = (["database", "runs_dir"] as const).every((k) => checks[k]?.status !== "fail");
  const worker = checks.worker;
  const title = Object.entries(checks)
    .map(([k, c]) => `${CHECK_LABEL[k] ?? k}: ${c.status}${c.detail ? ` (${c.detail})` : ""}`)
    .join("\n");
  return (
    <span
      role="status"
      aria-label={`API ${apiOk ? "ready" : "not ready"}${
        worker && worker.status !== "not_required"
          ? `, worker ${worker.status === "ok" ? "online" : "offline"}`
          : ""
      }`}
      title={`Readiness (GET /readyz)\n${title}`}
      className="inline-flex items-center text-sm whitespace-nowrap"
      data-testid="service-status"
    >
      <span className={cn(part, apiOk && WHEN_READY)}>
        <Dot tone={apiOk ? "ok" : "bad"} />
        <span className={apiOk ? "text-ink" : "text-ink-muted"}>
          {apiOk ? "API" : "API not ready"}
        </span>
      </span>
      {worker && worker.status !== "not_required" && (
        <span className={cn(part, worker.status === "ok" && WHEN_READY)}>
          <Dot tone={worker.status === "ok" ? "ok" : "warn"} />
          <span className={worker.status === "ok" ? "text-ink" : "text-ink-muted"}>
            {worker.status === "ok" ? "Worker" : "Worker offline"}
          </span>
        </span>
      )}
    </span>
  );
}
