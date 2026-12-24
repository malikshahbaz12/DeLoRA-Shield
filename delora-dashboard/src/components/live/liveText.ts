/** Live runs in words: what is happening, and what has to happen next. */
import type { LiveNode, LiveRun } from "../../api/live";
import { formatCount, plural } from "../../lib/format";

export const LIVE_STATUS: Record<LiveRun["status"], string> = {
  preparing: "Preparing",
  open: "Round open",
  judging: "Judging",
  finished: "Finished",
  stopped: "Stopped",
  failed: "Failed",
};

export const MODEL_NAME: Record<LiveRun["model"], string> = {
  distilbert: "DistilBERT",
  tinyllama: "TinyLlama",
};

export const roundId = (index: number) => `round-${String(index).padStart(3, "0")}`;

/** The last round that the firewall judged. */
export const judgedRound = (run: Pick<LiveRun, "current_round">): string | null =>
  run.current_round > 0 ? roundId(run.current_round - 1) : null;

/** The round to look at: the open one, or the last one that was judged. */
export function shownRound(run: LiveRun): string | null {
  if (run.status === "open" || run.status === "judging") return roundId(run.current_round);
  return judgedRound(run);
}

const ofRounds = (run: LiveRun) =>
  `Round ${formatCount(run.current_round + 1)} of ${formatCount(run.rounds)}`;

/** One sentence on where the run stands and one on what it waits for. */
export function standing(run: LiveRun): string {
  switch (run.status) {
    case "preparing":
      return "The worker is preparing the model: the frozen head, the first version and its accuracy. The first round opens when that is done; nodes can be added now.";
    case "judging":
      return `${ofRounds(run)} is closed. The firewall is judging ${plural(run.sent, "update")}; then the allowed ones are merged and the next round opens.`;
    case "finished":
      return run.rounds === 1
        ? "The round is judged."
        : `All ${plural(run.rounds, "round")} are judged.`;
    case "stopped":
      return `Stopped after ${plural(run.current_round, "judged round")}.`;
    case "failed":
      return "The model could not be prepared.";
    case "open":
      break;
  }
  const lead = `${ofRounds(run)} is open. `;
  if (run.nodes < run.min_nodes)
    return `${lead}The firewall compares the nodes with each other and needs ${formatCount(run.min_nodes)} updates; the run has ${plural(run.nodes, "node")}. Add ${formatCount(run.min_nodes - run.nodes)} more.`;
  const arrived = `${formatCount(run.sent)} of ${plural(run.nodes, "update")} ${run.sent === 1 ? "has" : "have"} arrived. `;
  return run.close_when_all_sent
    ? `${lead}${arrived}It is judged as soon as all are in.`
    : `${lead}${arrived}It is judged when an operator closes it.`;
}

/** The headline: who has sent, or what became of the last round. */
export function liveAnswer(
  run: LiveRun,
  judged: { allowed: number; all: number } | null = null,
): string {
  switch (run.status) {
    case "preparing":
      return "The model is being prepared";
    case "failed":
      return "The model could not be prepared";
    case "judging":
      return `The firewall is judging ${plural(run.sent, "update")}`;
    case "open":
      if (run.nodes === 0) return "The run is waiting for its first node";
      return run.sent === 0
        ? "No node has sent its update yet"
        : `${formatCount(run.sent)} of ${plural(run.nodes, "node")} ${run.sent === 1 ? "has" : "have"} sent their update`;
    default:
      if (judged !== null && judged.all > 0)
        return `${formatCount(judged.allowed)} of ${plural(judged.all, "update")} ${judged.allowed === 1 ? "was" : "were"} merged in the last round`;
      return run.status === "stopped" ? "The run was stopped" : "The run has finished";
  }
}

export type NodeState = "sent" | "training" | "silent" | "never" | "withdrawn";

/** A node's program asks for its task every few seconds, but not while it trains. */
const SILENT_AFTER_MS = 15 * 60_000;

export function nodeState(node: LiveNode, now: number): NodeState {
  if (node.revoked) return "withdrawn";
  if (node.sent) return "sent";
  if (node.last_seen_utc === null) return "never";
  return now - Date.parse(node.last_seen_utc) > SILENT_AFTER_MS ? "silent" : "training";
}

export const NODE_STATE: Record<NodeState, string> = {
  sent: "Update arrived",
  training: "Connected, no update yet",
  silent: "Not heard from for over 15 minutes",
  never: "Not connected yet",
  withdrawn: "Key withdrawn",
};

/** What the owner of a node types on their own computer, in the project folder. The key goes in by
 * itself, so that it does not stay in the list of running programs. The project's own Python, because
 * `uv run` would replace PyTorch for the GPU by the CPU version. */
export function commands(os: "unix" | "windows", server: string, key: string): [string, string] {
  const start = `-m delora_client.node --server ${server} --data my_texts.csv`;
  return os === "unix"
    ? [`export DELORA_NODE_KEY=${key}`, `.venv/bin/python ${start}`]
    : [`$env:DELORA_NODE_KEY="${key}"`, `.venv\\Scripts\\python ${start}`];
}
