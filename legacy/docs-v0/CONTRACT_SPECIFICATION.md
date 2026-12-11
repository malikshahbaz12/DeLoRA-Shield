# DeLoRA-Shield: Smart Contract Architecture & Security Specification

## 1. Overview & Trust Boundaries

The DeLoRA-Shield smart contract layer is implemented in Solidity (`^0.8.24`) using the Foundry toolchain. It provides deterministic cryptographic settlement and economic stake enforcement without exceeding EVM gas limits.

### 1.1 The On-Chain / Off-Chain Trust Boundary
- **Why Floating-Point SVD is Off-Chain**: Singular Value Decomposition of an $N \times M$ matrix ($M \approx 65{,}536$ coordinates for LoRA rank-8) requires floating-point linear algebra, consuming $\mathcal{O}(N^2 M)$ arithmetic operations. On Ethereum or Arbitrum, computing an SVD on-chain would exceed block gas limits (30,000,000 gas) by orders of magnitude.
- **The Authorized-Reporter Model**: Smart contracts verify deterministic preimages, enforce round deadlines, and execute access-controlled stake slashing upon receiving ECDSA-signed dispute digests from the designated Tier 3 verifier daemon.

---

## 2. Smart Contract Specifications

### 2.1 StakingVault.sol
Manages ERC-20 collateral deposits, authority access controls, and token confiscation.
- **`depositStake(uint256 amount)`**: Locks minimum stake (e.g. 100 `DLRA`).
- **`slash(address node, uint256 amount, address recipient)`**: Transfers 50% of slashed collateral to the burning address (`address(0xdead)`) and redistributes 50% to honest participants.
- **Authority Guards**: Only `RoundCoordinator` and `SlashingEngine` may mutate client stake balances.

### 2.2 RoundCoordinator.sol
Coordinates commit-reveal state transitions across federated rounds.
- **Commit Phase**:
  - `commitPayload(bytes32 commitmentHash)`: Records the cryptographic commitment before the round deadline:
    $$\text{commitmentHash} = \text{keccak256}(\text{abi.encodePacked}(\text{client}, \text{roundId}, \text{modelVersion}, \text{payloadHash}, \text{salt}))$$
- **Reveal Phase**:
  - `revealPayload(uint256 roundId, string modelVersion, bytes32 payloadHash, bytes32 salt)`: Validates that the revealed plaintext update matches the committed hash byte-for-byte.
- **Timeout Management**:
  - `recordMissingReveals(uint256 roundId, address[] missingClients)`: Records non-revealing nodes under an explicit `MissingRevealTimedOut` protocol state, ensuring they forfeit rewards without incurring adversarial poisoning slashing penalties.

### 2.3 SlashingEngine.sol
Enforces cryptographic dispute proofs and executes automated economic penalties.
- **EIP-712 Dispute Digest**:
  ```solidity
  bytes32 digest = keccak256(
      abi.encodePacked(
          "\x19\x01",
          DOMAIN_SEPARATOR,
          keccak256(abi.encode(FRAUD_PROOF_TYPEHASH, roundId, keccak256(abi.encodePacked(maliciousNodes)), keccak256(abi.encodePacked(honestNodes)), disputeNonce))
      )
  );
  ```
- **Replay Protection**: Increments `disputeNonce` upon each execution; duplicate dispute attempts revert with `AlreadySettled()`.
- **Gas Profile**:
  - Baseline execution: **91,097 to 108,209 gas** (verified against the 250,000 gas ceiling).

---

## 3. Mathematical Accounting Invariant

For every slash executed on node $k$ with staked collateral $S_k$:
$$\text{Burned}(k) = \frac{1}{2} S_k, \quad \text{Bounty}(k) = \frac{1}{2} S_k$$
$$\sum \text{Burned} + \sum \text{Bounty} \equiv \sum S_k$$
This invariant is formally fuzzed across 256 random iterations in `delora-contracts/test/DeLoRA.t.sol::testFuzz_SlashBurnPlusRedistributeEqualsStake`.
