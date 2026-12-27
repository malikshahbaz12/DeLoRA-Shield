/**
 * What the Chain page reads from a chain, in one pass with viem. Nothing here signs or sends.
 */
import { createPublicClient, http, type PublicClient } from "viem";

import type { Schemas } from "../../api/client";
import {
  CONTRACT_PHASES,
  findContract,
  REPORT_STATUSES,
  roundCoordinatorAbi,
  roundSealsAbi,
  slashingEngineAbi,
  type ContractPhase,
  type ReportStatus,
} from "./abi";
import { describeArgs } from "./describeArgs";

export type ChainStatus = Schemas["ChainStatus"];
export const LOOKBACK_BLOCKS = 5000n;

function client(url: string): PublicClient {
  return createPublicClient({ transport: http(url, { retryCount: 0, timeout: 5000 }) });
}

export interface ChainEventRow {
  key: string;
  contract: string;
  event: string;
  roundId: string | null;
  block: string;
  tx: string;
  args: Record<string, unknown>;
  /** The fields exactly as the chain holds them, for a file. */
  detail: string;
}

/** The report on a round (SlashingEngine). */
export interface ChainReport {
  status: ReportStatus;
  /** How many clients it accuses. */
  reported: number;
  disputeDeadline: bigint;
  appealDeadline: bigint;
}

/** The current round (RoundCoordinator). Deadlines are in seconds since 1970. */
export interface ChainRound {
  id: bigint;
  phase: ContractPhase;
  commitDeadline: bigint;
  revealDeadline: bigint;
  reportDeadline: bigint;
  modelVersion: string;
  committed: number;
  /** Null when the round began before the blocks that are read: a part would look like the whole. */
  revealed: number | null;
  /** Null when there is none, or when the SlashingEngine did not answer. */
  report: ChainReport | null;
}

export interface ChainSnapshot {
  rpcChainId: number;
  blockNumber: bigint;
  /** When the last block was made, in seconds. */
  blockTime: bigint;
  /** Now, in seconds: the time of the last block, or this computer's if that is later. */
  now: bigint;
  code: Record<string, boolean>;
  /** Null when the RoundCoordinator did not answer; 0 before the first round. */
  currentRoundId: bigint | null;
  round: ChainRound | null;
  /** The address whose reports the SlashingEngine accepts. */
  reporter: string | null;
  events: ChainEventRow[];
  fromBlock: bigint;
}

async function readEvents(
  c: PublicClient,
  coordinator: `0x${string}` | null,
  slasher: `0x${string}` | null,
  keeper: `0x${string}` | null,
  fromBlock: bigint,
): Promise<ChainEventRow[]> {
  const [rounds, reports, seals] = await Promise.all([
    coordinator === null
      ? []
      : c.getContractEvents({ address: coordinator, abi: roundCoordinatorAbi, fromBlock }),
    slasher === null
      ? []
      : c.getContractEvents({ address: slasher, abi: slashingEngineAbi, fromBlock }),
    keeper === null ? [] : c.getContractEvents({ address: keeper, abi: roundSealsAbi, fromBlock }),
  ]);
  return [
    ...rounds.map((l) => ({ l, contract: "RoundCoordinator" })),
    ...reports.map((l) => ({ l, contract: "SlashingEngine" })),
    ...seals.map((l) => ({ l, contract: "RoundSeals" })),
  ]
    .sort((a, b) => Number(b.l.blockNumber - a.l.blockNumber) || b.l.logIndex - a.l.logIndex)
    .map(({ l, contract }) => {
      const args = l.args as Record<string, unknown>;
      const roundId = args.roundId;
      return {
        key: `${l.transactionHash}:${String(l.logIndex)}`,
        contract,
        event: l.eventName,
        roundId: typeof roundId === "bigint" ? roundId.toString() : null,
        block: l.blockNumber.toString(),
        tx: l.transactionHash,
        args,
        detail: describeArgs(args),
      };
    });
}

async function readReport(
  c: PublicClient,
  slasher: `0x${string}`,
  id: bigint,
): Promise<ChainReport | null> {
  const r = await c.readContract({
    address: slasher,
    abi: slashingEngineAbi,
    functionName: "getReport",
    args: [id],
  });
  const status = REPORT_STATUSES[r.status];
  if (status === undefined || status === "NONE") return null;
  return {
    status,
    reported: r.maliciousNodes.length,
    disputeDeadline: r.disputeDeadline,
    appealDeadline: r.appealDeadline,
  };
}

async function readRound(
  c: PublicClient,
  coordinator: `0x${string}`,
  slasher: `0x${string}` | null,
  id: bigint,
): Promise<Omit<ChainRound, "revealed"> | null> {
  const from = { address: coordinator, abi: roundCoordinatorAbi, args: [id] } as const;
  const [round, clients, report] = await Promise.all([
    c.readContract({ ...from, functionName: "rounds" }),
    c.readContract({ ...from, functionName: "getRoundParticipants" }),
    slasher === null ? null : readReport(c, slasher, id).catch(() => null),
  ]);
  const [commitDeadline, revealDeadline, reportDeadline, position, modelVersion] = round;
  const phase = CONTRACT_PHASES[position];
  if (phase === undefined) return null;
  return {
    id,
    phase,
    commitDeadline,
    revealDeadline,
    reportDeadline,
    modelVersion,
    committed: clients.length,
    report,
  };
}

/** Reveals of a round, or null when its first block is not among those that were read. */
function revealsOf(id: bigint, events: readonly ChainEventRow[]): number | null {
  const own = events.filter((e) => e.roundId === id.toString());
  if (!own.some((e) => e.event === "RoundCreated")) return null;
  return own.filter((e) => e.event === "UpdateRevealed").length;
}

export async function readChain(status: ChainStatus, url: string): Promise<ChainSnapshot> {
  const c = client(url);
  const coordinator = findContract(status.contracts, "RoundCoordinator");
  const slasher = findContract(status.contracts, "SlashingEngine");
  const [rpcChainId, block] = await Promise.all([c.getChainId(), c.getBlock()]);
  const fromBlock = block.number > LOOKBACK_BLOCKS ? block.number - LOOKBACK_BLOCKS : 0n;
  // An address without our contract gives no answer: the page says so beside the value.
  const [code, currentRoundId, reporter, events] = await Promise.all([
    Promise.all(
      Object.entries(status.contracts).map(async ([name, address]) => {
        const bytes = /^0x[0-9a-fA-F]{40}$/.test(address)
          ? await c.getCode({ address: address as `0x${string}` })
          : undefined;
        return [name, bytes !== undefined && bytes !== "0x"] as const;
      }),
    ).then((all) => Object.fromEntries(all)),
    coordinator === null
      ? null
      : c
          .readContract({
            address: coordinator,
            abi: roundCoordinatorAbi,
            functionName: "currentRoundId",
          })
          .catch(() => null),
    slasher === null
      ? null
      : c
          .readContract({
            address: slasher,
            abi: slashingEngineAbi,
            functionName: "authorizedReporter",
          })
          .catch(() => null),
    readEvents(c, coordinator, slasher, findContract(status.contracts, "RoundSeals"), fromBlock),
  ]);
  const found =
    coordinator === null || currentRoundId === null || currentRoundId === 0n
      ? null
      : await readRound(c, coordinator, slasher, currentRoundId).catch(() => null);
  const clock = BigInt(Math.floor(Date.now() / 1000));
  return {
    rpcChainId,
    blockNumber: block.number,
    blockTime: block.timestamp,
    now: block.timestamp > clock ? block.timestamp : clock,
    code,
    currentRoundId,
    round: found === null ? null : { ...found, revealed: revealsOf(found.id, events) },
    reporter,
    events,
    fromBlock,
  };
}
