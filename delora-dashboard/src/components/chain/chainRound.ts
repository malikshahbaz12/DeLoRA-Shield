/**
 * What the current round on the chain waits for, in one sentence. The contract changes a round's
 * phase only when somebody sends a transaction, so its phase alone would say "commits" hours after
 * the last one was possible: the deadlines and the chain's clock decide what is still open.
 */
import { formatMoment, isoFromSeconds, plural } from "../../lib/format";
import type { ChainReport, ChainRound } from "./readChain";

export interface RoundNow {
  text: string;
  /** The deadline the sentence names, in seconds since 1970. */
  until: bigint | null;
}

const said = (text: string, until: bigint | null = null): RoundNow => ({ text, until });
const at = (seconds: bigint) => formatMoment(isoFromSeconds(seconds));
const has = (n: number) => (n === 1 ? "has" : "have");
const CLOSE = "The operator can close the round";

function beforeReport(r: ChainRound, now: bigint): RoundNow {
  const clients = plural(r.committed, "client");
  if (now <= r.commitDeadline) {
    const who =
      r.committed === 0
        ? "No client has committed yet"
        : `${clients} ${has(r.committed)} committed`;
    return said(`${who}. Commits are open until ${at(r.commitDeadline)}.`, r.commitDeadline);
  }
  const open = now <= r.revealDeadline;
  if (r.committed === 0) {
    return open
      ? said(`No client committed. ${CLOSE} after ${at(r.revealDeadline)}.`, r.revealDeadline)
      : said(`No client committed. ${CLOSE}.`);
  }
  const revealed = r.phase === "COMMIT" ? 0 : r.revealed;
  if (open) {
    const who =
      revealed === null
        ? `${clients} committed`
        : revealed === 0
          ? `${clients} committed, none has revealed yet`
          : `${String(revealed)} of ${clients} ${has(revealed)} revealed`;
    return said(`${who}. Reveals are open until ${at(r.revealDeadline)}.`, r.revealDeadline);
  }
  if (revealed === 0)
    return said(`${clients} committed and none revealed, so nobody can be reported. ${CLOSE}.`);
  if (now > r.reportDeadline)
    return said(`No report came in time, so nobody can be slashed. ${CLOSE}.`);
  const who =
    revealed === null ? `${clients} committed` : `${String(revealed)} of ${clients} revealed`;
  return said(
    `${who}. A report can come until ${at(r.reportDeadline)}; without one the operator closes the round.`,
    r.reportDeadline,
  );
}

function underReport(report: ChainReport, now: bigint): RoundNow {
  const who = `${plural(report.reported, "client")} ${report.reported === 1 ? "is" : "are"} reported`;
  if (report.status === "APPEALED") {
    return now <= report.appealDeadline
      ? said(
          `${who} and there is an appeal. The arbiter decides until ${at(report.appealDeadline)}.`,
          report.appealDeadline,
        )
      : said(
          "The arbiter did not decide in time. Anyone can now cancel the report; nobody is slashed.",
        );
  }
  return now <= report.disputeDeadline
    ? said(`${who} and may appeal until ${at(report.disputeDeadline)}.`, report.disputeDeadline)
    : said(`${who} and the time to appeal is over. Anyone can now carry out the slash.`);
}

function closed(report: ChainReport | null): RoundNow {
  if (report === null) return said("Closed without a report. Nobody lost any stake.");
  if (report.status === "EXECUTED") {
    const whose = report.reported === 1 ? "its" : "their";
    return said(`Closed. ${plural(report.reported, "client")} lost ${whose} stake.`);
  }
  return said("Closed. The report was cancelled and nobody lost any stake.");
}

export function roundNow(round: ChainRound, now: bigint): RoundNow {
  switch (round.phase) {
    case "COMMIT":
    case "REVEAL":
      return beforeReport(round, now);
    case "VERIFYING":
      return round.report === null
        ? said("Clients are reported; the report could not be read.")
        : underReport(round.report, now);
    case "FINALIZED":
      return closed(round.report);
    case "UNINITIALIZED":
      return said("No round has been opened yet.");
  }
}
