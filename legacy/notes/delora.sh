#!/usr/bin/env bash
# ==============================================================================
# DeLoRA-Shield: Enterprise Deep Tensor Inspection (DTI) & Slashing Protocol
# Root Unified Operations Orchestration CLI
# Bahria University Capstone Project (2026) | Malik Shahbaz & Muhammad Waqar
# ==============================================================================

set -e

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$PROJECT_ROOT"

# Terminal Colors
CYAN='\033[0;36m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
PURPLE='\033[0;35m'
BOLD='\033[1m'
NC='\033[0m' # No Color

print_banner() {
    echo -e "${CYAN}${BOLD}"
    cat << "EOF"
  ____       _             ____        ____  _     _      _     _ 
 |  _ \  ___| |    ___    |  _ \      / ___|| |__ (_) ___| | __| |
 | | | |/ _ \ |   / _ \---| |_) |_____\___ \| '_ \| |/ _ \ |/ _` |
 | |_| |  __/ |__| (_) |---|  _ <_____|___) | | | | |  __/ | (_| |
 |____/ \___|_____\___/   |_| \_\    |____/|_| |_|_|\___|_|\__,_|
                                                                  
      Deep Tensor Inspection (DTI) AI Firewall & Slashing Protocol
EOF
    echo -e "${NC}"
}

usage() {
    print_banner
    echo -e "${BOLD}USAGE:${NC} ./delora.sh [COMMAND]"
    echo ""
    echo -e "${BOLD}COMMANDS:${NC}"
    echo -e "  ${GREEN}start${NC}       Launch local Anvil EVM, deploy contracts, start FastAPI daemon & React UI"
    echo -e "  ${GREEN}demo${NC}        Execute live Red-Team vs. Blue-Team foundation model showdown"
    echo -e "  ${GREEN}test${NC}        Run full verification suite (49 Python pytest + 3 Foundry test suites)"
    echo -e "  ${GREEN}benchmark${NC}   Execute 4-defense empirical benchmark comparison suite"
    echo -e "  ${GREEN}profile${NC}     Profile CPU hardware latency across client cohort sizes (N=5 to 50)"
    echo -e "  ${GREEN}status${NC}      Display ecosystem health, active policy profile & Prometheus metrics"
    echo -e "  ${GREEN}clean${NC}       Gracefully terminate background services and clear temporary buffers"
    echo ""
}

cmd_start() {
    print_banner
    echo -e "${CYAN}=== Starting DeLoRA-Shield Ecosystem ===${NC}"

    # 1. Check or start Anvil localnet
    echo -e "\n${BOLD}[1/4] Checking Anvil Localnet (Port 8545)...${NC}"
    if nc -z 127.0.0.1 8545 2>/dev/null; then
        echo -e "${GREEN}✓ Anvil node is active on port 8545 (Chain ID: 31337).${NC}"
    else
        echo -e "${YELLOW}Starting Anvil localnet in background...${NC}"
        anvil --port 8545 > /dev/null 2>&1 &
        sleep 2
        echo -e "${GREEN}✓ Anvil localnet started on port 8545.${NC}"
    fi

    # 2. Deploy or verify smart contracts
    echo -e "\n${BOLD}[2/4] Verifying Smart Contract Deployments...${NC}"
    if [ -f "delora-contracts/.env" ] || [ -f ".env" ]; then
        echo -e "${GREEN}✓ Contract configuration found in .env.${NC}"
    else
        echo -e "${YELLOW}Deploying contracts via Foundry...${NC}"
        cd delora-contracts
        forge script script/DeployLocal.s.sol --rpc-url http://127.0.0.1:8545 --broadcast > /dev/null 2>&1
        cd ..
        echo -e "${GREEN}✓ Smart contracts deployed successfully.${NC}"
    fi

    # 3. Start FastAPI Defense Daemon
    echo -e "\n${BOLD}[3/4] Launching FastAPI Defense & Telemetry Daemon (Port 8000)...${NC}"
    if nc -z 127.0.0.1 8000 2>/dev/null; then
        echo -e "${GREEN}✓ FastAPI daemon is already running on port 8000.${NC}"
    else
        nohup python3 -m uvicorn api.app:app --app-dir delora-engine --host 0.0.0.0 --port 8000 > artifacts/logs/daemon.log 2>&1 &
        sleep 2
        echo -e "${GREEN}✓ FastAPI defense daemon running on http://127.0.0.1:8000.${NC}"
    fi

    # 4. Start React Security Console Dashboard
    echo -e "\n${BOLD}[4/4] Launching React 3D Security Console (Port 3000)...${NC}"
    if nc -z 127.0.0.1 3000 2>/dev/null; then
        echo -e "${GREEN}✓ React dashboard is already running on port 3000.${NC}"
    else
        cd delora-dashboard
        nohup npm run dev -- --port 3000 --host > ../artifacts/logs/dashboard.log 2>&1 &
        cd ..
        sleep 2
        echo -e "${GREEN}✓ React dashboard running on http://localhost:3000.${NC}"
    fi

    echo -e "\n${GREEN}${BOLD}================================================================${NC}"
    echo -e "${GREEN}${BOLD}  DeLoRA-Shield is fully operational!                           ${NC}"
    echo -e "${GREEN}${BOLD}  - Security Console  : http://localhost:3000                   ${NC}"
    echo -e "${GREEN}${BOLD}  - Defense Daemon API: http://127.0.0.1:8000                   ${NC}"
    echo -e "${GREEN}${BOLD}  - Prometheus Metrics: http://127.0.0.1:8000/metrics           ${NC}"
    echo -e "${GREEN}${BOLD}  - Interactive Swagger Docs: http://127.0.0.1:8000/docs        ${NC}"
    echo -e "${GREEN}${BOLD}================================================================${NC}"
}

cmd_demo() {
    print_banner
    echo -e "${CYAN}=== Running Live Foundation Model Defense Showdown ===${NC}"
    python3 scripts/real_model_demo.py
}

cmd_test() {
    print_banner
    echo -e "${CYAN}=== Running Full DeLoRA-Shield Verification Suite ===${NC}"
    
    echo -e "\n${BOLD}[1/2] Python Pytest Monorepo Suite:${NC}"
    pytest delora-client/tests/ delora-engine/tests/ tests/ -v

    echo -e "\n${BOLD}[2/2] Foundry Solidity Test Suite:${NC}"
    cd delora-contracts
    forge test -vvv
    cd ..

    echo -e "\n${GREEN}${BOLD}✓ All verification gates passed successfully!${NC}"
}

cmd_benchmark() {
    print_banner
    echo -e "${CYAN}=== Executing 4-Defense Empirical Benchmark Sweep ===${NC}"
    python3 scripts/run_benchmark_sweep.py
}

cmd_profile() {
    print_banner
    echo -e "${CYAN}=== Profiling CPU Hardware Latency Envelope ===${NC}"
    python3 scripts/profile_hardware_latency.py
}

cmd_status() {
    print_banner
    echo -e "${CYAN}=== Ecosystem Operational Status ===${NC}"

    # Check Anvil
    if nc -z 127.0.0.1 8545 2>/dev/null; then
        echo -e "• EVM Localnet (Anvil 8545) : ${GREEN}ONLINE (Chain ID 31337)${NC}"
    else
        echo -e "• EVM Localnet (Anvil 8545) : ${RED}OFFLINE${NC}"
    fi

    # Check FastAPI
    if nc -z 127.0.0.1 8000 2>/dev/null; then
        echo -e "• Defense Daemon (Port 8000): ${GREEN}ONLINE${NC}"
        ACTIVE_POL=$(curl -s http://127.0.0.1:8000/api/policies 2>/dev/null | grep -o '"active_profile":"[^"]*"' | cut -d':' -f2 | tr -d '"' || echo "UNKNOWN")
        echo -e "  - Active Policy Profile   : ${PURPLE}${ACTIVE_POL}${NC}"
    else
        echo -e "• Defense Daemon (Port 8000): ${RED}OFFLINE${NC}"
    fi

    # Check Dashboard
    if nc -z 127.0.0.1 3000 2>/dev/null; then
        echo -e "• Security Console (Port 3000): ${GREEN}ONLINE${NC}"
    else
        echo -e "• Security Console (Port 3000): ${RED}OFFLINE${NC}"
    fi

    # Display live Prometheus metrics snippet if available
    if nc -z 127.0.0.1 8000 2>/dev/null; then
        echo -e "\n${BOLD}Prometheus Metrics Snapshot:${NC}"
        curl -s http://127.0.0.1:8000/metrics | grep -E "delora_consensus_rounds_total|delora_dominant_eigenvalue|delora_dynamic_mad_threshold|delora_active_participants|delora_firewall_policy" || true
    fi
}

cmd_clean() {
    print_banner
    echo -e "${YELLOW}Gracefully shutting down background processes...${NC}"
    pkill -f "uvicorn.*api.app" || true
    pkill -f "vite.*--port 3000" || true
    echo -e "${GREEN}✓ Daemon and UI processes terminated.${NC}"
}

# Main Dispatcher
case "$1" in
    start)
        cmd_start
        ;;
    demo)
        cmd_demo
        ;;
    test)
        cmd_test
        ;;
    benchmark)
        cmd_benchmark
        ;;
    profile)
        cmd_profile
        ;;
    status)
        cmd_status
        ;;
    clean)
        cmd_clean
        ;;
    *)
        usage
        exit 1
        ;;
esac
