# DeLoRA-Shield Technical Interfaces Specification

This document formally specifies the Application Binary Interfaces (ABIs), data serialization contracts, and REST/WebSocket protocols connecting DeLoRA-Shield tiers.

---

## 1. On-Chain Smart Contract Interfaces

### `IF-CONTRACTS-1`: StakingVault.sol
```solidity
function depositStake(uint256 amount) external;
function lockStake(address node, uint256 roundId) external;
function executeSlash(
    address attacker,
    address[] calldata honestParticipants
) external returns (uint256 burned, uint256 bountyPerNode);
```

### `IF-CONTRACTS-2`: RoundCoordinator.sol
```solidity
function startRound(string calldata modelVersion, uint256 commitDuration, uint256 revealDuration) external;
function submitCommitment(uint256 roundId, bytes32 commitmentHash) external;
function revealUpdate(uint256 roundId, string calldata ipfsCID, bytes32 salt) external;
function finalizeRound(uint256 roundId, string calldata newModelCID) external;
```

### `IF-CONTRACTS-3`: SlashingEngine.sol
```solidity
function getDigest(
    uint256 roundId,
    address[] calldata maliciousNodes,
    address[] calldata honestNodes,
    uint256 nonce
) external view returns (bytes32);

function executeFraudProof(
    uint256 roundId,
    address[] calldata maliciousNodes,
    address[] calldata honestNodes,
    bytes calldata signature
) external;
```

---

## 2. Off-Chain Verifier Engine REST API

### `GET /api/v1/health`
Returns live connectivity status of the daemon, connected EVM node block number, and deployed contract addresses.

### `POST /api/v1/firewall/simulate_round`
Triggers simulated round with specified honest and Sybil counts; returns real-time SVD metrics and audit certificate.

### `POST /api/v1/firewall/execute_slash`
Constructs and signs EIP-712 fraud proof digest and calls `SlashingEngine.executeFraudProof()` on-chain.

### `GET /api/v1/certificate/{round_id}`
Returns immutable cryptographic audit certificate detailing honest/malicious node allocations, spectral scores, and execution timestamps.

---

## 3. Real-Time Telemetry WebSockets

### `WebSocket /ws/radar` & `/ws/telemetry`
Streams real-time 3D projected coordinates, live eigenspectrum $\Lambda$ singular values, and transaction confirmations at 60 FPS to the React 18 + Three.js frontend.
