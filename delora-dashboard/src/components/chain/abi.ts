/**
 * Read-only ABI fragments mirrored from delora-contracts/src (abi.test.ts checks the events against
 * the source). Only events and view functions: the console never signs or sends transactions.
 */
import { parseAbi } from "viem";

export const roundCoordinatorFragments = [
  "function currentRoundId() view returns (uint256)",
  "event RoundCreated(uint256 indexed roundId, string modelVersion, uint256 commitDeadline, uint256 revealDeadline)",
  "event CommitmentRecorded(uint256 indexed roundId, address indexed client, bytes32 commitmentHash)",
  "event UpdateRevealed(uint256 indexed roundId, address indexed client, bytes32 payloadHash, string artifactURI)",
  "event MissingRevealMarked(uint256 indexed roundId, address indexed client)",
  "event RoundFinalized(uint256 indexed roundId, string aggregatedModelCID)",
] as const;

export const slashingEngineFragments = [
  "event AnomalyReportProposed(uint256 indexed roundId, address indexed reporter, bytes32 metricsHash, uint256 disputeDeadline, address[] maliciousNodes)",
  "event AnomalyReportAppealed(uint256 indexed roundId, address indexed appellant, uint256 appealDeadline, string reason)",
  "event AppealResolved(uint256 indexed roundId, bool upheld)",
  "event ReportCancelled(uint256 indexed roundId)",
  "event SlashingFinalized(uint256 indexed roundId, uint256 slashedNodes, uint256 burned, uint256 redistributed)",
] as const;

export const roundCoordinatorAbi = parseAbi(roundCoordinatorFragments);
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
