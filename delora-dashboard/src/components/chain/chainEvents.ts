/**
 * The fields of a contract event in words: short addresses and hashes, amounts in the token,
 * deadlines as local time. Every field that is shortened carries its full value too.
 */
import {
  formatHash,
  formatMoment,
  formatTime,
  formatToken,
  isoFromSeconds,
  plural,
} from "../../lib/format";
import type { ChainEventRow } from "./readChain";

export interface EventField {
  name: string;
  text: string;
  /** The value in full, where the text is shortened. */
  full?: string;
}

type Shown = Omit<EventField, "name">;
type Format = (value: unknown) => Shown;

/** Whoever wrote the transaction chose this text, and its length. */
const LONGEST_TEXT = 80;
/** "ipfs://" and the first letters of the name; the end tells two files apart. */
const FILE = { longest: 32, head: 14, tail: 6 };
const NAMED_CLIENTS = 3;

const words: Format = (v) => {
  const text = typeof v === "string" ? v : String(v);
  if (text.length > LONGEST_TEXT) return { text: `${text.slice(0, LONGEST_TEXT)}…`, full: text };
  return { text: text === "" ? "—" : text };
};
const file: Format = (v) => {
  const { text, full = text } = words(v);
  if (full.length <= FILE.longest) return { text };
  return { text: `${full.slice(0, FILE.head)}…${full.slice(-FILE.tail)}`, full };
};
const hash: Format = (v) => ({ text: formatHash(String(v)), full: String(v) });
const time: Format = (v) => {
  const iso = isoFromSeconds(v as bigint);
  return { text: formatMoment(iso), full: formatTime(iso).utc };
};
const token: Format = (v) => {
  const { text, exact } = formatToken(v as bigint);
  return text === exact ? { text } : { text, full: exact };
};
const clients: Format = (v) => ({ text: plural(Number(v), "client") });
const decision: Format = (v) => ({ text: v === true ? "upheld" : "rejected" });
const addresses: Format = (v) => {
  const all = v as readonly string[];
  const named = all.slice(0, NAMED_CLIENTS).map(formatHash).join(", ");
  const more = all.length - NAMED_CLIENTS;
  return { text: more > 0 ? `${named} and ${String(more)} more` : named, full: all.join(", ") };
};

/** For each event: its fields in reading order, what they are called here and how they are read. */
const FIELDS: Record<string, readonly (readonly [field: string, name: string, as: Format])[]> = {
  RoundCreated: [
    ["modelVersion", "model", words],
    ["commitDeadline", "commit until", time],
    ["revealDeadline", "reveal until", time],
  ],
  CommitmentRecorded: [
    ["client", "client", hash],
    ["commitmentHash", "sealed hash", hash],
  ],
  UpdateRevealed: [
    ["client", "client", hash],
    ["payloadHash", "update", hash],
    ["artifactURI", "file", file],
  ],
  MissingRevealMarked: [["client", "client", hash]],
  RoundFinalized: [["aggregatedModelCID", "merged model", file]],
  AnomalyReportProposed: [
    ["maliciousNodes", "reported", addresses],
    ["disputeDeadline", "appeal until", time],
    ["metricsHash", "verdict table", hash],
    ["reporter", "reporter", hash],
  ],
  AnomalyReportAppealed: [
    ["appellant", "client", hash],
    ["appealDeadline", "decision until", time],
    ["reason", "reason", words],
  ],
  AppealResolved: [["upheld", "appeal", decision]],
  ReportCancelled: [],
  SlashingFinalized: [
    ["slashedNodes", "slashed", clients],
    ["burned", "burned", token],
    ["redistributed", "shared", token],
  ],
};

export function eventFields({ event, args }: ChainEventRow): EventField[] {
  const known = FIELDS[event];
  if (known !== undefined) return known.map(([key, name, as]) => ({ name, ...as(args[key]) }));
  return Object.entries(args)
    .filter(([key]) => key !== "roundId")
    .map(([name, value]) => ({ name, ...words(value) }));
}
