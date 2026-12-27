/**
 * Read-only ABI fragments mirrored from delora-contracts/src (abi.test.ts checks events, structs and
 * enums against the source). Only events and view functions: the console never signs or sends
 * transactions.
 */
import { parseAbi } from "viem";

/** RoundCoordinator.RoundPhase, in its order: the contract answers with the position. */
export const CONTRACT_PHASES = [
  "UNINITIALIZED",
  "COMMIT",
  "REVEAL",
  "VERIFYING",
  "FINALIZED",
] as const;
export type ContractPhase = (typeof CONTRACT_PHASES)[number];

/** SlashingEngine.ReportStatus, in its order. */
export const REPORT_STATUSES = ["NONE", "PROPOSED", "APPEALED", "EXECUTED", "CANCELLED"] as const;
export type ReportStatus = (typeof REPORT_STATUSES)[number];

export const roundCoordinatorFragments = [
  "function currentRoundId() view returns (uint256)",
  "function rounds(uint256 roundId) view returns (uint256 commitDeadline, uint256 revealDeadline, uint256 reportDeadline, uint8 phase, string modelVersion, string aggregatedModelCID)",
  "function getRoundParticipants(uint256 roundId) view returns (address[])",
  "event RoundCreated(uint256 indexed roundId, string modelVersion, uint256 commitDeadline, uint256 revealDeadline)",
  "event CommitmentRecorded(uint256 indexed roundId, address indexed client, bytes32 commitmentHash)",
  "event UpdateRevealed(uint256 indexed roundId, address indexed client, bytes32 payloadHash, string artifactURI)",
  "event MissingRevealMarked(uint256 indexed roundId, address indexed client)",
  "event RoundFinalized(uint256 indexed roundId, string aggregatedModelCID)",
] as const;

export const slashingEngineFragments = [
  "struct AnomalyReport { bytes32 metricsHash; address reporter; uint8 status; uint256 disputeDeadline; uint256 appealDeadline; address[] maliciousNodes; }",
  "function authorizedReporter() view returns (address)",
  "function getReport(uint256 roundId) view returns (AnomalyReport)",
  "event AnomalyReportProposed(uint256 indexed roundId, address indexed reporter, bytes32 metricsHash, uint256 disputeDeadline, address[] maliciousNodes)",
  "event AnomalyReportAppealed(uint256 indexed roundId, address indexed appellant, uint256 appealDeadline, string reason)",
  "event AppealResolved(uint256 indexed roundId, bool upheld)",
  "event ReportCancelled(uint256 indexed roundId)",
  "event SlashingFinalized(uint256 indexed roundId, uint256 slashedNodes, uint256 burned, uint256 redistributed)",
] as const;

/** Contracts that were deployed before ADR-028 have none. */
export const roundSealsFragments = [
  "event RoundSealed(uint256 indexed roundId, bytes32 tableHash)",
] as const;

export const roundCoordinatorAbi = parseAbi(roundCoordinatorFragments);
export const roundSealsAbi = parseAbi(roundSealsFragments);
export const slashingEngineAbi = parseAbi(slashingEngineFragments);

/** Contract names as configured in DELORA_API_CHAIN_CONTRACTS (case-insensitive match). */
export function findContract(
  contracts: Record<string, string>,
  name: string,
): `0x${string}` | null {
  const hit = Object.entries(contracts).find(([k]) => k.toLowerCase() === name.toLowerCase());
  const addr = hit?.[1];
  return addr !== undefined && /^0x[0-9a-fA-F]{40}$/.test(addr) ? (addr as `0x${string}`) : null;
}
