# DeLoRA-Shield: Experiment Register

| Exp ID | Scenario | N | Sybil % | Alpha | Defense | Precision | Recall | Honest FPIR | ASR | Latency (ms) | Verified Hash / File |
|---|---|---|---|---|---|---|---|---|---|---|---|
| **EXP-001** | Synthetic Coordinated Sybil | 10 | 30% | 0.5 | DeLoRA-Shield (Dual) | 100.0% | 100.0% | 0.0% | 0.0% | 14.2 ms | `delora-engine/tests/test_phase1_phase2.py` |
| **EXP-002** | Synthetic Gaussian Noise | 10 | 30% | 0.5 | DeLoRA-Shield (Dual) | 100.0% | 100.0% | 0.0% | 0.0% | 12.8 ms | `delora-client/synthetic_updates.py` |
| **EXP-003** | Synthetic Sign-Flip Attack | 10 | 30% | 0.5 | DeLoRA-Shield (Dual) | 100.0% | 100.0% | 0.0% | 0.0% | 13.5 ms | `delora-client/synthetic_updates.py` |
| **EXP-004** | Synthetic Scaled Outlier | 10 | 30% | 0.5 | DeLoRA-Shield (Dual) | 100.0% | 100.0% | 0.0% | 0.0% | 11.9 ms | `delora-client/synthetic_updates.py` |
| **EXP-005** | Multi-Round Non-IID Drift | 10 | 40% | 0.1 | DeLoRA-Shield (Dual) | 100.0% | 100.0% | 0.0% | 0.0% | 18.6 ms | `delora-engine/tests/test_phase4.py` |
| **EXP-006** | 45-Sweep Comprehensive Matrix | 20 | 10-60% | 0.1-1.0 | DeLoRA-Shield (Dual) | 100.0% | 65.8% (avg) | 0.0% | 34.2% | 15.3 ms | `docs/05-process/RESULTS.md` |
| **EXP-007** | EIP-712 Fraud Proof Slashing | 10 | 30% | 0.5 | SlashingEngine.sol | 100.0% | 100.0% | 0.0% | 0.0% | 91,097 gas | `delora-contracts/test/DeLoRAShield.t.sol` |
| **EXP-008** | Missing Reveal Protocol Timeout | 5 | 0% | 0.5 | RoundCoordinator.sol | N/A | N/A | 0.0% | N/A | 395,893 gas | `MissingRevealTimedOut` verified |
| **EXP-009** | Live Anvil Multi-Round Incursion | 10 | 30% | 0.5 | DeLoRA Full Stack | 100.0% | 100.0% | 0.0% | 0.0% | 231.1 ms | Tx `a109ffa6...` Block 28 |
| **EXP-010** | Empirical Benchmark Suite Sweep | 10 | 0-60% | 0.1-1.0 | 4 Defenses Compared | 100.0% (DeLoRA) | 98.4% (DeLoRA) | 0.0% (DeLoRA) | N/A | 4.8 ms/trial | `artifacts/benchmarks/benchmark_results.csv` |
| **EXP-011** | Host Hardware SVD & Memory Latency | 25 | 0% | 0.5 | Intel i5-8250U CPU | N/A | N/A | 0.0% | N/A | 22.35 ms | `artifacts/benchmarks/hardware_latency_profile.json` |
| **EXP-012** | Adversarial Boundary Stress Test | 10 | 10-60% | 0.05-1.0 | DeLoRA-Shield (Dual) | 100.0% | 100.0% | 0.0% | 0.0% | 0.47s suite | `delora-engine/tests/test_phase9_stress_and_adversarial.py` |
| **EXP-013** | Live Anvil Slashing Settlement | 10 | 30% | 0.5 | SlashingEngine.sol | 100.0% | 100.0% | 0.0% | 0.0% | 91,109 gas | Tx `79837d07...` Block 30 |
