# ADR-006: Authorized-Caller Fraud Proof Prototype Simplification

## Context
Deploying full Singular Value Decomposition (SVD) on an $N \times N$ covariance matrix with $M \approx 150{,}000$ dimensions directly on the EVM is computationally impossible due to the 30-million gas block limit. An off-chain arbitration mechanism is required to relay SVD dispute decisions on-chain.

## Decision
For the scope of this prototype, we implement an **authorized-verifier EIP-712 signature model**:
- The off-chain Python firewall daemon acts as an authorized oracle (`authorizedVerifier`).
- After completing SVD and temporal trajectory clustering, the daemon generates an EIP-712 structured digest:
  ```solidity
  bytes32 constant FRAUD_PROOF_TYPEHASH = keccak256(
      "FraudProof(uint256 roundId,address[] maliciousNodes,address[] honestNodes,uint256 nonce)"
  );
  ```
- `SlashingEngine.sol` verifies `ECDSA.recover(digest, signature) == authorizedVerifier` and executes economic penalties.

## Production Path & Future Evolution
In a commercial decentralized deployment, the centralized verifier key will be replaced by:
1. **Zero-Knowledge Validity Proofs (zk-SNARKs)**: Generating a zkVM receipt (via SP1 or RISC Zero) proving correct execution of the SVD and cosine calculations.
2. **Optimistic Interactive Dispute Games**: Similar to Arbitrum Nitro or Truebit, where verifiers post bonds and dispute intermediate matrix multiplication steps in a binary search challenge tree.
