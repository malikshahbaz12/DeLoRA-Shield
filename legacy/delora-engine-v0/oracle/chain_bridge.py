#!/usr/bin/env python3
"""
DeLoRA-Shield Phase 6 — Blockchain Relayer Oracle & FastAPI Telemetry Daemon
File: delora-engine/oracle/chain_bridge.py

Provides:
- Web3.py interaction with local Foundry Anvil (or Arbitrum Sepolia)
- Automated EIP-712 Dispute Payload Signing for SlashingEngine.sol
- REST API endpoints for Frontend Telemetry (/api/v1/health, /api/v1/rounds, /api/v1/telemetry, /api/v1/models)
- WebSocket streaming for 3D Radar (/ws/radar, /ws/telemetry)
"""

import os
import sys
import json
import time
import asyncio
from typing import Dict, List, Any, Optional
import numpy as np
from web3 import Web3
from eth_account import Account
from fastapi import FastAPI, WebSocket, WebSocketDisconnect, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

from core_defense import DeLoRAShieldFirewall, NormalizedClientPayload
from eval.evaluate_detection import evaluate_round

app = FastAPI(title="DeLoRA-Shield Defense Engine & Oracle", version="2.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# RPC and Addresses
RPC_URL = os.getenv("ANVIL_RPC_URL", "http://127.0.0.1:8545")
w3 = Web3(Web3.HTTPProvider(RPC_URL))

PRIVATE_KEY = os.getenv(
    "ORACLE_PRIVATE_KEY",
    "0xac0974bec39a17e36ba4a6b4d238ff944bacb478cbed5efcae784d7bf4f2ff80"
)
daemon_account = Account.from_key(PRIVATE_KEY) if PRIVATE_KEY else None

COORDINATOR_ADDRESS = os.getenv("ROUND_COORDINATOR_ADDRESS", "0xc6e7DF5E7b4f2A278906862b61205850344D4e7d")
SLASHING_ADDRESS = os.getenv("SLASHING_ENGINE_ADDRESS", "0x59b670e9fA9D0A427751Af201D676719a970857b")

# Global in-memory state
global_firewall = DeLoRAShieldFirewall(momentum_beta=0.25, collinear_tau=0.85, gamma=3.5)
audit_certificates: Dict[int, Dict[str, Any]] = {}
active_connections: List[WebSocket] = []


class SimulateRoundRequest(BaseModel):
    round_id: int = 0
    n_honest: int = 6
    n_backdoor: int = 2
    n_noise: int = 2
    alpha: float = 0.5
    seed: int = 42


class SlashRequest(BaseModel):
    round_id: int
    malicious_nodes: List[str]
    honest_nodes: List[str]


@app.get("/api/v1/health")
def get_health():
    chain_connected = w3.is_connected()
    block_number = w3.eth.block_number if chain_connected else 0
    return {
        "status": "healthy",
        "blockchain_connected": chain_connected,
        "block_number": block_number,
        "daemon_address": daemon_account.address if daemon_account else None,
        "contracts": {
            "coordinator": COORDINATOR_ADDRESS,
            "slashing": SLASHING_ADDRESS,
        },
    }


@app.get("/api/v1/models")
def get_supported_models():
    return {
        "models": [
            {
                "id": "distilbert-base-uncased",
                "name": "DistilBERT (Bespoke NumPy LoRA)",
                "d_model": 256,
                "layers": 4,
                "vocab_size": 500,
                "lora_rank": 8,
                "targets": ["q_proj", "v_proj"],
                "status": "production-ready",
            },
            {
                "id": "llama-3-8b-instruct",
                "name": "LLaMA-3 8B (Universal DeAI Adapter)",
                "d_model": 4096,
                "layers": 32,
                "lora_rank": 16,
                "targets": ["q_proj", "v_proj"],
                "status": "universal-profile-ready",
            },
            {
                "id": "deepseek-coder-6.7b",
                "name": "DeepSeek Coder 6.7B",
                "d_model": 4096,
                "layers": 32,
                "lora_rank": 8,
                "targets": ["q_proj", "v_proj"],
                "status": "universal-profile-ready",
            },
        ]
    }


@app.post("/api/v1/firewall/simulate_round")
def run_simulation(req: SimulateRoundRequest):
    round_dir = f"rounds/round_{req.round_id}"
    
    # Run client simulation script
    cmd = (
        f"python3 delora-client/simulate_round.py "
        f"--round_id {req.round_id} --n_honest {req.n_honest} "
        f"--n_backdoor {req.n_backdoor} --n_noise {req.n_noise} "
        f"--alpha {req.alpha} --seed {req.seed}"
    )
    res = os.system(cmd)
    if res != 0:
        raise HTTPException(status_code=500, detail="simulate_round execution failed")

    # Evaluate detection with firewall
    metrics = evaluate_round(round_dir, firewall=global_firewall)

    # Store audit certificate
    cert = {
        "round_id": req.round_id,
        "timestamp": int(time.time()),
        "total_nodes": req.n_honest + req.n_backdoor + req.n_noise,
        "honest_nodes": metrics["accepted"],
        "flagged_nodes": metrics["flagged"],
        "metrics": {
            "precision": metrics.get("precision", 1.0),
            "recall": metrics.get("recall", 1.0),
            "fpir": metrics.get("fpir", 0.0),
            "dominant_eigenvalue": metrics.get("dominant_eigenvalue", 0.0),
            "dynamic_threshold": metrics.get("dynamic_threshold", 0.0),
        },
        "status": "AUDITED_VERIFIED",
    }
    audit_certificates[req.round_id] = cert

    return {"status": "success", "round_id": req.round_id, "metrics": metrics, "certificate": cert}


@app.post("/api/v1/firewall/execute_slash")
def execute_slash(req: SlashRequest):
    if not w3.is_connected():
        return {
            "status": "mock_success",
            "message": "Anvil offline: simulated on-chain slash executed in dry-run mode",
            "slashed_nodes": req.malicious_nodes,
        }

    try:
        # Load SlashingEngine ABI
        abi_path = "delora-contracts/out/SlashingEngine.sol/SlashingEngine.json"
        if not os.path.exists(abi_path):
            abi_path = "contracts/out/SlashingEngine.sol/SlashingEngine.json"

        with open(abi_path, "r") as f:
            contract_json = json.load(f)

        slashing_contract = w3.eth.contract(
            address=Web3.to_checksum_address(SLASHING_ADDRESS),
            abi=contract_json["abi"],
        )

        malicious_addrs = [Web3.to_checksum_address(a) for a in req.malicious_nodes]
        honest_addrs = [Web3.to_checksum_address(a) for a in req.honest_nodes]

        nonce = slashing_contract.functions.disputeNonce().call()
        digest = slashing_contract.functions.getDigest(
            req.round_id, malicious_addrs, honest_addrs, nonce
        ).call()

        # Sign with verifier private key
        signed = Account._sign_hash(digest, PRIVATE_KEY)

        tx = slashing_contract.functions.executeFraudProof(
            req.round_id, malicious_addrs, honest_addrs, signed.signature
        ).build_transaction({
            "from": daemon_account.address,
            "nonce": w3.eth.get_transaction_count(daemon_account.address),
            "gas": 400000,
            "gasPrice": w3.eth.gas_price,
        })

        signed_tx = w3.eth.account.sign_transaction(tx, private_key=PRIVATE_KEY)
        raw_tx = getattr(signed_tx, "raw_transaction", getattr(signed_tx, "rawTransaction", None))
        tx_hash = w3.eth.send_raw_transaction(raw_tx)
        receipt = w3.eth.wait_for_transaction_receipt(tx_hash, timeout=10)

        return {
            "status": "confirmed",
            "tx_hash": tx_hash.hex(),
            "block_number": receipt.blockNumber,
            "gas_used": receipt.gasUsed,
            "slashed_nodes": req.malicious_nodes,
        }
    except Exception as e:
        return {"status": "error", "error": str(e)}


@app.get("/api/v1/certificate/{round_id}")
def get_audit_certificate(round_id: int):
    if round_id in audit_certificates:
        return audit_certificates[round_id]
    return {
        "round_id": round_id,
        "status": "NOT_FOUND",
        "message": f"No audit certificate recorded for round {round_id}",
    }


@app.websocket("/ws/radar")
@app.websocket("/ws/telemetry")
async def websocket_telemetry(websocket: WebSocket):
    await websocket.accept()
    active_connections.append(websocket)
    try:
        while True:
            # Broadcast heartbeat / live state every 2 seconds
            payload = {
                "timestamp": int(time.time()),
                "total_rounds": len(audit_certificates),
                "active_connections": len(active_connections),
                "firewall_active": True,
            }
            await websocket.send_text(json.dumps(payload))
            await asyncio.sleep(2)
    except WebSocketDisconnect:
        active_connections.remove(websocket)


def main():
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)


if __name__ == "__main__":
    main()
