/**
 * What the ledger says about a round: where it stands, what it waits for and how long still. The
 * phases, the counts and the stakes come from the contracts' events (GET /chain/rounds); the
 * deadlines are compared with the chain's own clock, because a contract compares them with that.
 */
import type { Schemas } from "../../api/client";
import { formatCountdown, formatToken, plural, tokenUnits } from "../../lib/format";
import type { PhaseState } from "../shared/Station";

export type LedgerRound = Schemas["ChainRoundRow"];
export type LedgerDetail = Schemas["ChainRoundDetail"];
export type LedgerClient = Schemas["ChainClientRow"];
export type Bridge = Schemas["ChainBridgeState"];

/** A round has no number before the bridge has opened it on the chain. */
export const roundTitle = (r: LedgerRound) =>
  r.number === null ? "Not on the chain yet" : `Round ${String(r.number)}`;

export const bridgeRuns = (b: Bridge | null | undefined) => b != null && b.state !== "stopped";

/** The chain's time, in ms: this computer's plus what the bridge measured between the two. */
export const chainTime = (now: number, b: Bridge | null | undefined) =>
  now + (b?.clock_offset_s ?? 0) * 1000;

const left = (deadline: string | null, now: number) =>
  deadline === null ? 0 : Math.max(0, Date.parse(deadline) - now);

/** The station of a round on the track of rounds, and the word beside it. */
export function standing(r: LedgerRound): { state: PhaseState; word: string } {
  switch (r.status) {
    case "queued":
      return { state: "pending", word: "Waiting" };
    case "failed":
      return { state: "skipped", word: "Stopped" };
    case "settled":
      if (r.outcome === "slashed")
        return { state: "done", word: `${plural(r.slashed, "client")} slashed` };
      if (r.outcome === "cancelled") return { state: "done", word: "Report cancelled" };
      if (r.outcome === "expired") return { state: "done", word: "No report in time" };
      if (r.outcome === "refused") return { state: "done", word: "Validators refused" };
      return { state: "done", word: "Nobody slashed" };
    case "open": {
      if (r.report_status === "appealed") return { state: "active", word: "Appealed" };
      if (r.phase === "verifying") return { state: "active", word: "Reported" };
      if (r.phase === "reveal") return { state: "active", word: "Reveals" };
      return { state: "active", word: r.phase === "commit" ? "Commits" : "Opening" };
    }
  }
}

export type LedgerPhase = "commit" | "reveal" | "firewall" | "report" | "stake";

/**
 * Which part of the drawing the round has reached. The chain names a phase only when somebody sends
 * a transaction; the deadlines say what is still open.
 */
export function phaseState(r: LedgerRound, phase: LedgerPhase, now: number): PhaseState {
  if (phase === "firewall") return "done"; // the bridge begins when the verdicts are there
  if (r.phase === null) return "pending";
  const closed = r.phase === "finalized";
  const commits = now <= Date.parse(r.commit_deadline_utc ?? "");
  const reveals = now <= Date.parse(r.reveal_deadline_utc ?? "");
  switch (phase) {
    case "commit":
      return r.phase === "commit" && commits ? "active" : "done";
    case "reveal":
      if (closed || r.phase === "verifying") return r.revealed === 0 ? "skipped" : "done";
      return commits && r.phase === "commit" ? "pending" : reveals ? "active" : "done";
    case "report":
      if (r.report_status !== null)
        return r.report_status === "proposed" || r.report_status === "appealed" ? "active" : "done";
      return closed ? "skipped" : reveals ? "pending" : "active";
    case "stake":
      return closed ? "done" : "pending";
  }
}

export interface Now {
  text: string;
  /** What is left of the deadline that the text names; null when it names none. */
  left: string | null;
}

const said = (text: string): Now => ({ text, left: null });
const until = (text: string, deadline: string | null, now: number): Now => ({
  text,
  left: formatCountdown(left(deadline, now)),
});

const dlora = (amount: string | null) => formatToken(tokenUnits(amount ?? "0")).text;

/** The headline of a round: how it ended, or where it stands. */
export function ledgerAnswer(
  r: LedgerRound,
  clients: readonly Pick<LedgerClient, "client_id" | "state">[] = [],
): string {
  if (r.status !== "settled") return `${roundTitle(r)}: ${standing(r).word.toLowerCase()}`;
  if (r.outcome !== "slashed") return `${roundTitle(r)} closed without a slash`;
  const lost = formatToken(tokenUnits(r.burned ?? "0") + tokenUnits(r.redistributed ?? "0")).text;
  const one = clients.find((c) => c.state === "slashed");
  const who = r.slashed === 1 && one !== undefined ? one.client_id : plural(r.slashed, "client");
  return `${roundTitle(r)} closed, ${who} lost ${lost}`;
}

/** One sentence: what happened, or what the round waits for. */
export function ledgerNow(r: LedgerRound, now: number): Now {
  const { committed, revealed, clients, reported } = r;
  const who = plural(reported, "client");
  switch (r.status) {
    case "queued":
      return said("Its verdicts are there. The bridge settles the rounds of a run in their order.");
    case "failed":
      return said("The bridge tried several times and stopped at this round.");
    case "settled":
      switch (r.outcome) {
        case "slashed":
          return said(
            `${plural(r.slashed, "client")} lost ${r.slashed === 1 ? "its" : "their"} stake. ` +
              `${dlora(r.burned)} burned, ${dlora(r.redistributed)} shared out among the others that showed their update.`,
          );
        case "cancelled":
          return said("The report was cancelled after an appeal. Nobody lost any stake.");
        case "expired":
          return said("No report came in time, so nobody could lose any stake.");
        case "refused":
          return said("The validators did not agree to the report, so nobody lost any stake.");
        default:
          return said("Nobody was reported, so nobody lost any stake.");
      }
    case "open":
      break;
  }
  if (r.phase === null) return said("The bridge is opening the round on the chain.");
  if (r.report_status === "appealed") {
    return left(r.appeal_deadline_utc, now) > 0
      ? until(
          `${who} reported, and one of them has appealed. The arbiter decides within`,
          r.appeal_deadline_utc,
          now,
        )
      : said("The arbiter did not decide in time, so the report is cancelled.");
  }
  if (r.phase === "verifying") {
    return left(r.dispute_deadline_utc, now) > 0
      ? until(`${who} reported. Each may appeal for another`, r.dispute_deadline_utc, now)
      : said(`${who} reported, and the time to appeal is over. The slash comes next.`);
  }
  if (r.phase === "commit" && left(r.commit_deadline_utc, now) > 0) {
    return until(
      `${String(committed)} of ${plural(clients, "client")} committed. Commits are open for another`,
      r.commit_deadline_utc,
      now,
    );
  }
  if (left(r.reveal_deadline_utc, now) > 0) {
    return until(
      `${String(revealed)} of ${plural(committed, "client")} showed their update. Reveals are open for another`,
      r.reveal_deadline_utc,
      now,
    );
  }
  return said(
    "The reveals are over. The bridge reports the Blocked clients, or closes the round if there are none.",
  );
}

/** How far the strand of a client goes, and what became of its stake. */
export interface Strand {
  committed: boolean;
  /** Null while it can still come. */
  revealed: boolean | null;
  reported: boolean;
  end: "open" | "free" | "burned" | "held";
}

export function strandOf(c: LedgerClient, round: LedgerRound): Strand {
  const committed = c.commit_tx !== null;
  const closed = round.phase === "finalized";
  const revealed =
    c.reveal_tx !== null ? true : closed || c.state === "missing" || !committed ? false : null;
  return {
    committed,
    revealed,
    reported: c.reported,
    end:
      c.state === "slashed"
        ? "burned"
        : !closed || !committed
          ? "open"
          : c.state === "missing"
            ? "held"
            : "free",
  };
}

/** The round to show: the one that is selected on every page, else the newest there is. */
export function shownRound(
  rounds: readonly LedgerRound[],
  run: string | null,
  round: string | null,
): LedgerRound | undefined {
  return (
    rounds.find((r) => r.run_id === run && r.round_id === round) ??
    rounds.find((r) => r.run_id === run) ??
    rounds[0]
  );
}
