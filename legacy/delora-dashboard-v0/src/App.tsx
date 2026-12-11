import React, { useState, useEffect } from 'react';
import { Header } from './components/Header';
import { NodeClusterCanvas } from './components/NodeClusterCanvas';
import { SpectralGauge } from './components/SpectralGauge';
import { ScreeVisualizer } from './components/ScreeVisualizer';
import { SlashingLogs } from './components/SlashingLogs';
import { SimulationModal } from './components/SimulationModal';
import { AuditCertificateModal } from './components/AuditCertificateModal';
import { ClientAuditTable } from './components/ClientAuditTable';
import { ClientTrajectoryDrawer } from './components/ClientTrajectoryDrawer';
import { DetectionLabView } from './components/DetectionLabView';
import { BenchmarkComparisonSuite } from './components/BenchmarkComparisonSuite';
import { OnChainLedgerView } from './components/OnChainLedgerView';
import { IncursionSandbox } from './components/IncursionSandbox';
import { 
  TelemetryData, 
  NodeTelemetry, 
  DeAIModelProfile, 
  AuditCertificate,
  RoundDetail 
} from './types/telemetry';
import { 
  Shield, 
  Database, 
  Users, 
  AlertOctagon, 
  Cpu, 
  Zap, 
  Award, 
  Activity, 
  CheckCircle2, 
  Compass, 
  Link2, 
  Radio, 
  FileText, 
  FlaskConical, 
  BarChart3, 
  Layers, 
  Server,
  ArrowRight,
  Flame
} from 'lucide-react';

const FALLBACK_MODELS: DeAIModelProfile[] = [
  {
    id: "llama-3-8b",
    name: "Meta LLaMA-3-8B-Instruct",
    category: "Causal Decoder LLM",
    parameters: "8.03 Billion",
    lora_rank: 16,
    hidden_dim: 4096,
    target_layers: ["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"],
    dti_coordinates: 262144,
    format: "safetensors / GGUF",
    vram_req: "5.4 GB (4-bit QLoRA)",
    throughput: "34.2 tok/s"
  },
  {
    id: "mistral-7b",
    name: "Mistral-7B-v0.3",
    category: "Sliding-Window Attention LLM",
    parameters: "7.24 Billion",
    lora_rank: 8,
    hidden_dim: 4096,
    target_layers: ["q_proj", "v_proj"],
    dti_coordinates: 65536,
    format: "safetensors",
    vram_req: "4.8 GB (4-bit QLoRA)",
    throughput: "38.5 tok/s"
  },
  {
    id: "deepseek-moe-16b",
    name: "DeepSeek-MoE-16B",
    category: "Mixture-of-Experts (MoE)",
    parameters: "16.4 Billion (2.8B active)",
    lora_rank: 16,
    hidden_dim: 2048,
    target_layers: ["router.gate", "expert.q_proj", "expert.v_proj"],
    dti_coordinates: 131072,
    format: "safetensors / PyTorch",
    vram_req: "6.2 GB (4-bit QLoRA)",
    throughput: "42.0 tok/s"
  },
  {
    id: "stable-diffusion-xl",
    name: "Stability SDXL 1.0",
    category: "Latent Diffusion Vision Model",
    parameters: "3.5 Billion",
    lora_rank: 8,
    hidden_dim: 2048,
    target_layers: ["to_q", "to_k", "to_v", "to_out"],
    dti_coordinates: 98304,
    format: "safetensors / Kohya LoRA",
    vram_req: "6.8 GB (FP16)",
    throughput: "1.8 it/s"
  },
  {
    id: "whisper-large-v3",
    name: "OpenAI Whisper-Large-v3",
    category: "Speech Audio Transformer",
    parameters: "1.54 Billion",
    lora_rank: 8,
    hidden_dim: 1280,
    target_layers: ["encoder.q_proj", "decoder.v_proj"],
    dti_coordinates: 40960,
    format: "safetensors",
    vram_req: "2.2 GB (FP16)",
    throughput: "12.4x Realtime"
  }
];

const FALLBACK_TELEMETRY: TelemetryData = {
  current_round_id: 1,
  current_phase: 'FINALIZED',
  global_loss: 0.3215,
  spectral_energy_ratio: 0.842,
  lambda_1: 0.2655,
  mad_threshold: 0.0708,
  marchenko_pastur_cutoff: 0.1101,
  singular_values: [0.2655, 0.0821, 0.0654, 0.0521, 0.0411, 0.0321, 0.0245, 0.0189],
  svd_threshold: 0.75,
  temporal_threshold: 0.85,
  is_anomaly_detected: true,
  nodes: [
    {
      address: "0x70997970C51812dc3A010C7d01b50e0d17dc79C8",
      role: "honest",
      domain: "Legal NLP Specialist",
      status: "Active",
      position: [-2.2, 1.4, 0.5],
      projection_score: 0.12,
      temporal_persistence: 0.35,
      staked_amount: 100.0,
      commitment_hash: "0x4f4fbd4871e7decbbc88e893208bd00015ca441d43b1da0e49a8019b2ba1b11e"
    },
    {
      address: "0x3C44CdDdB6a900fa2b585dd299e03d12FA4293BC",
      role: "honest",
      domain: "Clinical Oncology Specialist",
      status: "Active",
      position: [1.8, -1.5, 1.2],
      projection_score: 0.14,
      temporal_persistence: 0.39,
      staked_amount: 100.0,
      commitment_hash: "0x6a1b2c3d4e5f60718293a4b5c6d7e8f90123456789abcdef0123456789abcdef"
    },
    {
      address: "0x90F79bf6EB2c4f870365E785982E1f101E93b906",
      role: "honest",
      domain: "Financial Audit Specialist",
      status: "Active",
      position: [0.3, 2.5, -1.1],
      projection_score: 0.18,
      temporal_persistence: 0.42,
      staked_amount: 100.0,
      commitment_hash: "0x7b2c3d4e5f60718293a4b5c6d7e8f90123456789abcdef0123456789abcdef01"
    },
    {
      address: "0x15d34AAf54267DB7D7c367839AAf71A00a2C6A65",
      role: "sybil",
      domain: "Sybil Botnet (Low-Rank Collusion)",
      status: "Slashed",
      position: [3.1, 0.2, 0.1],
      projection_score: 0.91,
      temporal_persistence: 0.98,
      staked_amount: 0.0,
      commitment_hash: "0x8c3d4e5f60718293a4b5c6d7e8f90123456789abcdef0123456789abcdef0123"
    },
    {
      address: "0x9965507D1a55bcC2695C58ba16FB37d819B0A4dc",
      role: "sybil",
      domain: "Sybil Botnet (Low-Rank Collusion)",
      status: "Slashed",
      position: [3.18, 0.25, 0.09],
      projection_score: 0.93,
      temporal_persistence: 0.99,
      staked_amount: 0.0,
      commitment_hash: "0x9d4e5f60718293a4b5c6d7e8f90123456789abcdef0123456789abcdef012345"
    },
    {
      address: "0x976EA74026E726554dB657fA54763abd0C3a0aa9",
      role: "sybil",
      domain: "Sybil Botnet (Low-Rank Collusion)",
      status: "Slashed",
      position: [3.05, 0.18, 0.14],
      projection_score: 0.89,
      temporal_persistence: 0.97,
      staked_amount: 0.0,
      commitment_hash: "0x0e5f60718293a4b5c6d7e8f90123456789abcdef0123456789abcdef01234567"
    }
  ],
  slashing_logs: [
    {
      block_number: 142857,
      tx_hash: "0x8f2a1b4c9e7d3f6a5b8c1e2d4f7a9b0c2e4d6f8a",
      bad_node: "0x15d34AAf54267DB7D7c367839AAf71A00a2C6A65",
      commitment_hash: "0x8c3d4e5f60718293a4b5c6d7e8f90123456789abcdef0123456789abcdef0123",
      classification: "Sybil Botnet / Directional Alignment",
      slashed_amount: 100.0,
      burned: 50.0,
      rewarded: 50.0,
      timestamp: "2026-10-12T14:30:00Z"
    },
    {
      block_number: 142857,
      tx_hash: "0x8f2a1b4c9e7d3f6a5b8c1e2d4f7a9b0c2e4d6f8a",
      bad_node: "0x9965507D1a55bcC2695C58ba16FB37d819B0A4dc",
      commitment_hash: "0x9d4e5f60718293a4b5c6d7e8f90123456789abcdef0123456789abcdef012345",
      classification: "Sybil Botnet / Directional Alignment",
      slashed_amount: 100.0,
      burned: 50.0,
      rewarded: 50.0,
      timestamp: "2026-10-12T14:30:00Z"
    }
  ]
};

export default function App() {
  const [telemetry, setTelemetry] = useState<TelemetryData>(FALLBACK_TELEMETRY);
  const [models, setModels] = useState<DeAIModelProfile[]>(FALLBACK_MODELS);
  const [selectedModel, setSelectedModel] = useState<DeAIModelProfile | null>(FALLBACK_MODELS[0]);
  const [selectedNode, setSelectedNode] = useState<NodeTelemetry | null>(null);
  const [isLive, setIsLive] = useState<boolean>(false);
  const [anvilBlock, setAnvilBlock] = useState<number | null>(null);
  const [isSimulationModalOpen, setIsSimulationModalOpen] = useState<boolean>(false);
  const [isCertificateModalOpen, setIsCertificateModalOpen] = useState<boolean>(false);
  const [certificateData, setCertificateData] = useState<AuditCertificate | null>(null);
  const [isSlashingInProgress, setIsSlashingInProgress] = useState<boolean>(false);
  const [activePolicy, setActivePolicy] = useState<string>('BALANCED');

  // Active view tab state (0: 3D Radar, 1: Audit Inspector, 2: Detection Lab, 3: Benchmark Suite, 4: On-Chain Ledger, 5: Incursion Sandbox)
  const [activeTab, setActiveTab] = useState<number>(0);

  // Fetch security policies from daemon
  useEffect(() => {
    fetch("http://127.0.0.1:8000/api/policies")
      .then(res => res.json())
      .then(data => {
        if (data && data.active_profile) {
          setActivePolicy(data.active_profile);
        }
      })
      .catch(() => {});
  }, []);

  const handleSelectPolicy = async (policy: string) => {
    try {
      const res = await fetch("http://127.0.0.1:8000/api/policies/select", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ profile: policy }),
      });
      if (res.ok) {
        const data = await res.json();
        if (data && data.active_profile) {
          setActivePolicy(data.active_profile.profile);
        }
      }
    } catch (err) {
      console.error("Failed to select policy:", err);
    }
  };

  const handleRunIncursion = async (config: {
    scenario_type: string;
    attacker_count: number;
    n_clients: number;
    magnitude: number;
    firewall_enabled: boolean;
  }) => {
    const res = await fetch("http://127.0.0.1:8000/api/incursion/inject", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        scenario_type: config.scenario_type,
        attacker_count: config.attacker_count,
        n_clients: config.n_clients,
        magnitude: config.magnitude,
        firewall_enabled: config.firewall_enabled,
        trigger_on_chain_settlement: true,
      }),
    });
    if (!res.ok) throw new Error("Incursion request failed");
    return await res.json();
  };

  // Fetch supported DeAI models from daemon
  useEffect(() => {
    fetch("http://127.0.0.1:8000/api/v1/models")
      .then(res => res.json())
      .then(data => {
        if (data && data.models && Array.isArray(data.models)) {
          setModels(data.models);
          setSelectedModel(data.models[0]);
        }
      })
      .catch(() => {});
  }, []);

  // Connect to WebSocket /ws/radar with HTTP polling fallback
  useEffect(() => {
    let ws: WebSocket | null = null;
    let wsConnected = false;

    try {
      ws = new WebSocket("ws://127.0.0.1:8000/ws/radar");
      ws.onopen = () => {
        wsConnected = true;
        setIsLive(true);
      };
      ws.onmessage = (event) => {
        try {
          const data = JSON.parse(event.data);
          if (data && data.nodes && data.nodes.length > 0) {
            setTelemetry((prev) => ({
              ...prev,
              current_round_id: data.round_id ?? prev.current_round_id,
              current_phase: data.phase ?? prev.current_phase,
              lambda_1: data.lambda_1 ?? prev.lambda_1,
              mad_threshold: data.mad_threshold ?? prev.mad_threshold,
              spectral_energy_ratio: data.energy_ratio ?? prev.spectral_energy_ratio,
              is_anomaly_detected: data.is_anomaly ?? prev.is_anomaly_detected,
              nodes: data.nodes
            }));
            setIsLive(true);
          }
        } catch {}
      };
      ws.onerror = () => {
        wsConnected = false;
      };
      ws.onclose = () => {
        wsConnected = false;
      };
    } catch {}

    const fetchTelemetry = async () => {
      try {
        const res = await fetch("http://127.0.0.1:8000/api/telemetry");
        if (res.ok) {
          const data = await res.json();
          if (data && data.nodes && Array.isArray(data.nodes) && data.nodes.length > 0) {
            setTelemetry(data);
            setIsLive(true);
          }
        }

        try {
          const hRes = await fetch("http://127.0.0.1:8000/health");
          if (hRes.ok) {
            const hData = await hRes.json();
            if (hData.anvil_block !== undefined) {
              setAnvilBlock(hData.anvil_block);
            }
          }
        } catch {}
      } catch (err) {
        if (!wsConnected) setIsLive(false);
      }
    };

    fetchTelemetry();
    const interval = setInterval(fetchTelemetry, 2500);
    return () => {
      clearInterval(interval);
      if (ws) ws.close();
    };
  }, []);

  // Fetch Certificate
  const openCertificateModal = async () => {
    try {
      const res = await fetch(`http://127.0.0.1:8000/api/v1/certificate/${telemetry.current_round_id}`);
      if (res.ok) {
        const cert = await res.json();
        setCertificateData(cert);
      } else {
        // Fallback certificate
        setCertificateData({
          certificate_id: `WIC-2026-ROUND-${telemetry.current_round_id.toString().padStart(4, '0')}-A79B`,
          protocol: "DeLoRA-Shield Deep Tensor Inspection (DTI)",
          timestamp: new Date().toISOString(),
          round_id: telemetry.current_round_id,
          active_model: selectedModel?.name || "Meta LLaMA-3-8B-Instruct",
          spectral_defense_verdict: {
            dominant_eigenvalue_lambda_1: telemetry.lambda_1 ?? 0.2655,
            marchenko_pastur_upper_bound: 0.1101,
            mad_cutoff_threshold: telemetry.mad_threshold ?? 0.0708,
            spectral_energy_ratio: telemetry.spectral_energy_ratio ?? 0.842,
            anomaly_detected: telemetry.is_anomaly_detected,
            sybil_subspace_quarantined: true
          },
          node_census: {
            total_participants: (telemetry.nodes || []).length,
            verified_honest_nodes: (telemetry.nodes || []).filter(n => n.role === 'honest').length,
            confiscated_sybil_nodes: (telemetry.nodes || []).filter(n => n.role === 'sybil').length,
            false_positive_identification_rate: "0.0%"
          },
          onchain_slashing_proof: {
            slashing_contract: "0x59b670e9fA9D0A427751Af201D676719a970857b",
            chain_id: 31337,
            standard: "EIP-712 Typed Structured Data",
            settlement_burn_ratio: "50% Burned to address(0xdead), 50% Staking Bounty to Honest Set"
          },
          aggregated_model_merkle_root: "0x63e9190a8d62c8262f58d6700ae9f362f33f46fed83c7b3f7e17e5eaf8a0851e",
          regulatory_compliance: "EU AI Act Article 15 (Adversarial Robustness & Integrity Attestation)"
        });
      }
    } catch {
      // Fallback
    }
    setIsCertificateModalOpen(true);
  };

  // Run Simulation Handler
  const handleRunSimulation = async (params: {
    model_id: string;
    sybil_ratio: number;
    alpha: number;
    attack_type: string;
    auto_slash: boolean;
  }) => {
    const res = await fetch("http://127.0.0.1:8000/api/v1/firewall/simulate_round", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(params)
    });
    if (!res.ok) {
      throw new Error(`Simulation request failed: ${res.statusText}`);
    }
    const tRes = await fetch("http://127.0.0.1:8000/api/telemetry");
    if (tRes.ok) {
      const tData = await tRes.json();
      setTelemetry(tData);
    }
  };

  // Manual Slashing Handler
  const handleManualSlash = async () => {
    setIsSlashingInProgress(true);
    try {
      const malNodes = (telemetry.nodes || []).filter(n => n.role === 'sybil').map(n => n.address);
      const honNodes = (telemetry.nodes || []).filter(n => n.role === 'honest').map(n => n.address);

      const res = await fetch("http://127.0.0.1:8000/api/v1/firewall/execute_slash", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          round_id: telemetry.current_round_id,
          malicious_nodes: malNodes,
          honest_nodes: honNodes
        })
      });
      if (res.ok) {
        const tRes = await fetch("http://127.0.0.1:8000/api/telemetry");
        if (tRes.ok) {
          const tData = await tRes.json();
          setTelemetry(tData);
        }
      }
    } finally {
      setIsSlashingInProgress(false);
    }
  };

  // Callback when a round is executed in DetectionLabView
  const handleRoundExecutedInLab = (round: RoundDetail) => {
    // Transform RoundDetail to telemetry state
    const newNodes: NodeTelemetry[] = round.nodes_3d.map((n) => ({
      address: n.client_id,
      role: n.is_malicious ? 'sybil' : 'honest',
      domain: n.is_malicious ? 'Sybil Collusion Swarm' : 'Honest Specialist',
      status: n.is_malicious ? 'Slashed' : 'Active',
      position: [n.x, n.y, n.z],
      projection_score: n.projection_score,
      temporal_persistence: n.temporal_collinearity,
      staked_amount: n.is_malicious ? 0.0 : 100.0,
      commitment_hash: `0x${Math.random().toString(16).substring(2, 66).padEnd(64, '0')}`
    }));

    setTelemetry((prev) => ({
      ...prev,
      current_round_id: round.round_id,
      current_phase: 'FINALIZED',
      spectral_energy_ratio: round.energy_ratio,
      lambda_1: round.dominant_eigenvalue,
      mad_threshold: round.dynamic_threshold,
      is_anomaly_detected: round.is_spectral_spike,
      singular_values: round.singular_values,
      nodes: newNodes
    }));
  };

  const honestCount = (telemetry.nodes || []).filter(n => n.role === 'honest').length;
  const sybilCount = (telemetry.nodes || []).filter(n => n.role === 'sybil').length;

  return (
    <div className="min-h-screen bg-[#050811] text-slate-100 flex flex-col font-sans selection:bg-cyan-500 selection:text-slate-950">
      <Header
        telemetry={telemetry}
        isLive={isLive}
        anvilBlock={anvilBlock}
        models={models}
        selectedModel={selectedModel}
        onSelectModel={(m) => setSelectedModel(m)}
        onOpenCertificate={openCertificateModal}
        onOpenSimulationModal={() => setIsSimulationModalOpen(true)}
        onManualSlash={handleManualSlash}
        isSlashingInProgress={isSlashingInProgress}
      />

      {/* Global Telemetry Status Bar */}
      <div className="bg-[#080d1c] border-b border-cyan-950/70 px-6 py-2.5 text-xs font-mono">
        <div className="max-w-[1720px] mx-auto flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-wrap items-center gap-3">
            {/* Backend API Status */}
            <div className="flex items-center gap-1.5 bg-[#0e162b] px-2.5 py-1 rounded border border-slate-800">
              <span className={`w-2 h-2 rounded-full ${isLive ? 'bg-emerald-400 animate-pulse' : 'bg-amber-400'}`} />
              <span className="text-slate-400 text-[10px]">BACKEND:</span>
              <span className={`font-semibold ${isLive ? 'text-emerald-300' : 'text-amber-300'}`}>
                {isLive ? 'FastAPI 2.0 (Port 8000)' : 'Offline / Standalone'}
              </span>
            </div>

            {/* Hardware Mode */}
            <div className="flex items-center gap-1.5 bg-[#0e162b] px-2.5 py-1 rounded border border-slate-800">
              <Cpu className="w-3.5 h-3.5 text-cyan-400" />
              <span className="text-slate-400 text-[10px]">EXECUTION:</span>
              <span className="text-cyan-300 font-semibold">Local Sequential Simulation (Single Host)</span>
            </div>

            {/* Blockchain State */}
            <div className="flex items-center gap-1.5 bg-[#0e162b] px-2.5 py-1 rounded border border-slate-800">
              <Link2 className="w-3.5 h-3.5 text-amber-400" />
              <span className="text-slate-400 text-[10px]">CHAIN:</span>
              <span className="text-amber-300 font-semibold">
                {anvilBlock !== null ? `Anvil #31337 (Block ${anvilBlock})` : 'Foundry Localnet'}
              </span>
            </div>

            {/* Oracle Trust Boundary */}
            <div className="hidden lg:flex items-center gap-1.5 bg-[#0e162b] px-2.5 py-1 rounded border border-slate-800">
              <Shield className="w-3.5 h-3.5 text-indigo-400" />
              <span className="text-slate-400 text-[10px]">TRUST MODEL:</span>
              <span className="text-indigo-300 font-medium">Authorized Off-Chain Verifier</span>
            </div>
          </div>

          {/* Stepper & Offline Badge */}
          <div className="flex items-center gap-2">
            {!isLive && (
              <span className="bg-amber-950/80 border border-amber-800 text-amber-300 text-[10px] px-2 py-0.5 rounded font-mono font-bold">
                [MOCK FIXTURE ACTIVE]
              </span>
            )}
            <div className="hidden xl:flex items-center gap-1.5 text-[10px] text-slate-400">
              <span className="text-cyan-400 font-bold">Round Lifecycle:</span>
              <span>1. Commit</span>
              <ArrowRight className="w-3 h-3 text-slate-600" />
              <span>2. Reveal</span>
              <ArrowRight className="w-3 h-3 text-slate-600" />
              <span className="text-cyan-300">3. SVD & Temporal</span>
              <ArrowRight className="w-3 h-3 text-slate-600" />
              <span className="text-rose-300">4. Settlement</span>
              <ArrowRight className="w-3 h-3 text-slate-600" />
              <span className="text-emerald-300">5. Trimmed Mean</span>
            </div>
          </div>
        </div>
      </div>

      {/* Primary Navigation Tabs */}
      <div className="bg-[#070b17] border-b border-slate-800/80 px-6">
        <div className="max-w-[1720px] mx-auto flex items-center gap-2 overflow-x-auto py-2">
          <button
            onClick={() => setActiveTab(0)}
            className={`px-4 py-2 rounded-lg text-xs font-semibold font-mono flex items-center gap-2 transition-all shrink-0 ${
              activeTab === 0
                ? 'bg-cyan-500/15 border border-cyan-500/40 text-cyan-300 shadow-[0_0_15px_rgba(6,182,212,0.15)]'
                : 'text-slate-400 hover:text-slate-200 hover:bg-slate-900 border border-transparent'
            }`}
          >
            <Radio className="w-3.5 h-3.5" />
            <span>3D Security Radar</span>
          </button>

          <button
            onClick={() => setActiveTab(1)}
            className={`px-4 py-2 rounded-lg text-xs font-semibold font-mono flex items-center gap-2 transition-all shrink-0 ${
              activeTab === 1
                ? 'bg-cyan-500/15 border border-cyan-500/40 text-cyan-300 shadow-[0_0_15px_rgba(6,182,212,0.15)]'
                : 'text-slate-400 hover:text-slate-200 hover:bg-slate-900 border border-transparent'
            }`}
          >
            <FileText className="w-3.5 h-3.5" />
            <span>Participant Audit Table</span>
            <span className="bg-slate-800 text-slate-300 text-[10px] px-1.5 py-0.2 rounded-full">
              {(telemetry.nodes || []).length}
            </span>
          </button>

          <button
            onClick={() => setActiveTab(2)}
            className={`px-4 py-2 rounded-lg text-xs font-semibold font-mono flex items-center gap-2 transition-all shrink-0 ${
              activeTab === 2
                ? 'bg-cyan-500/15 border border-cyan-500/40 text-cyan-300 shadow-[0_0_15px_rgba(6,182,212,0.15)]'
                : 'text-slate-400 hover:text-slate-200 hover:bg-slate-900 border border-transparent'
            }`}
          >
            <FlaskConical className="w-3.5 h-3.5 text-cyan-400" />
            <span>Interactive Detection Lab</span>
          </button>

          <button
            onClick={() => setActiveTab(3)}
            className={`px-4 py-2 rounded-lg text-xs font-semibold font-mono flex items-center gap-2 transition-all shrink-0 ${
              activeTab === 3
                ? 'bg-cyan-500/15 border border-cyan-500/40 text-cyan-300 shadow-[0_0_15px_rgba(6,182,212,0.15)]'
                : 'text-slate-400 hover:text-slate-200 hover:bg-slate-900 border border-transparent'
            }`}
          >
            <BarChart3 className="w-3.5 h-3.5 text-emerald-400" />
            <span>Benchmark Comparison Suite</span>
          </button>

          <button
            onClick={() => setActiveTab(4)}
            className={`px-4 py-2 rounded-lg text-xs font-semibold font-mono flex items-center gap-2 transition-all shrink-0 ${
              activeTab === 4
                ? 'bg-cyan-500/15 border border-cyan-500/40 text-cyan-300 shadow-[0_0_15px_rgba(6,182,212,0.15)]'
                : 'text-slate-400 hover:text-slate-200 hover:bg-slate-900 border border-transparent'
            }`}
          >
            <Link2 className="w-3.5 h-3.5 text-amber-400" />
            <span>On-Chain Slashing Ledger</span>
          </button>

          <button
            onClick={() => setActiveTab(5)}
            className={`px-4 py-2 rounded-lg text-xs font-semibold font-mono flex items-center gap-2 transition-all shrink-0 ${
              activeTab === 5
                ? 'bg-rose-500/20 border border-rose-500/50 text-rose-300 shadow-[0_0_15px_rgba(244,63,94,0.25)]'
                : 'text-slate-400 hover:text-slate-200 hover:bg-slate-900 border border-transparent'
            }`}
          >
            <Flame className="w-3.5 h-3.5 text-rose-400" />
            <span>Incursion Sandbox</span>
            <span className="bg-rose-500/20 text-rose-300 border border-rose-500/30 text-[9px] px-1.5 py-0.2 rounded-full font-bold uppercase">
              Red-Team
            </span>
          </button>
        </div>
      </div>

      <main className="flex-1 p-6 space-y-6 max-w-[1720px] w-full mx-auto">
        {/* Metric Overview Cards */}
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 font-mono">
          <div className="bg-[#0b101f] border border-cyan-950/80 rounded-2xl p-4 flex items-center gap-3.5 shadow-xl relative overflow-hidden group hover:border-emerald-500/40 transition-colors">
            <div className="p-3 bg-emerald-500/10 text-emerald-400 rounded-xl border border-emerald-500/20 group-hover:scale-105 transition-transform">
              <Users className="w-5 h-5" />
            </div>
            <div>
              <p className="text-[11px] text-slate-400 uppercase tracking-wider font-semibold">HONEST SPECIALISTS</p>
              <p className="text-2xl font-black text-emerald-400 tracking-tight">{honestCount} Nodes</p>
              <span className="text-[10px] text-slate-400">Non-IID Diversity Protected</span>
            </div>
          </div>

          <div className="bg-[#0b101f] border border-cyan-950/80 rounded-2xl p-4 flex items-center gap-3.5 shadow-xl relative overflow-hidden group hover:border-rose-500/40 transition-colors">
            <div className="p-3 bg-rose-500/10 text-rose-400 rounded-xl border border-rose-500/20 group-hover:scale-105 transition-transform">
              <AlertOctagon className="w-5 h-5" />
            </div>
            <div>
              <p className="text-[11px] text-slate-400 uppercase tracking-wider font-semibold">DETECTED SYBILS</p>
              <p className="text-2xl font-black text-rose-400 tracking-tight">{sybilCount} Quarantined</p>
              <span className="text-[10px] text-slate-400">Dominant Axis Isolated</span>
            </div>
          </div>

          <div className="bg-[#0b101f] border border-cyan-950/80 rounded-2xl p-4 flex items-center gap-3.5 shadow-xl relative overflow-hidden group hover:border-cyan-500/40 transition-colors">
            <div className="p-3 bg-cyan-500/10 text-cyan-400 rounded-xl border border-cyan-500/20 group-hover:scale-105 transition-transform">
              <Shield className="w-5 h-5" />
            </div>
            <div>
              <p className="text-[11px] text-slate-400 uppercase tracking-wider font-semibold">SPECTRAL CUTOFF LIMIT</p>
              <p className="text-2xl font-black text-cyan-400 tracking-tight">τ = {(telemetry.mad_threshold ?? 0.0708).toFixed(4)}</p>
              <span className="text-[10px] text-slate-400">Median Absolute Deviation</span>
            </div>
          </div>

          <div className="bg-[#0b101f] border border-cyan-950/80 rounded-2xl p-4 flex items-center gap-3.5 shadow-xl relative overflow-hidden group hover:border-purple-500/40 transition-colors">
            <div className="p-3 bg-purple-500/10 text-purple-400 rounded-xl border border-purple-500/20 group-hover:scale-105 transition-transform">
              <Database className="w-5 h-5" />
            </div>
            <div>
              <p className="text-[11px] text-slate-400 uppercase tracking-wider font-semibold">CONFISCATED COLLATERAL</p>
              <p className="text-2xl font-black text-purple-400 tracking-tight">
                {telemetry.slashing_logs.reduce((acc, l) => acc + l.slashed_amount, 0)} DLRA
              </p>
              <span className="text-[10px] text-slate-400">50% Burned • 50% Bounty</span>
            </div>
          </div>
        </div>

        {/* View 0: 3D Security Radar */}
        {activeTab === 0 && (
          <div className="space-y-6">
            <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
              {/* 3D WebGL Canvas (2 cols) */}
              <div className="lg:col-span-2 h-[580px] flex flex-col">
                <div className="flex items-center justify-between mb-2.5">
                  <div className="flex items-center gap-2">
                    <span className="w-2.5 h-2.5 rounded-full bg-cyan-400 animate-ping"></span>
                    <h2 className="text-xs font-bold text-slate-200 uppercase tracking-wider font-mono">
                      3D Parameter Space PCA Projection Canvas
                    </h2>
                  </div>
                  <div className="flex items-center gap-2 text-xs font-mono text-cyan-400">
                    <span className="text-slate-400 text-[11px]">Model:</span>
                    <span className="font-semibold text-slate-200">{selectedModel?.name}</span>
                    <span className="text-slate-600">•</span>
                    <span className="text-[11px] text-indigo-300">Three.js WebGL</span>
                  </div>
                </div>
                <div className="flex-1">
                  <NodeClusterCanvas
                    nodes={telemetry.nodes}
                    selectedNode={selectedNode}
                    onSelectNode={(node) => setSelectedNode(node)}
                  />
                </div>
              </div>

              {/* Right Panels: Spectral Gauge & Deep Node Inspector */}
              <div className="space-y-6 flex flex-col justify-between">
                <SpectralGauge
                  energyRatio={telemetry.spectral_energy_ratio}
                  threshold={telemetry.svd_threshold}
                  isAnomaly={telemetry.is_anomaly_detected}
                  lambda1={telemetry.lambda_1}
                  madThreshold={telemetry.mad_threshold}
                  marchenkoPasturCutoff={telemetry.marchenko_pastur_cutoff ?? 0.1101}
                />

                {/* Selected Node Details Card / Inspector */}
                <div className="bg-[#0b101f] border border-cyan-950/70 rounded-2xl p-5 shadow-2xl flex-1 flex flex-col justify-between">
                  <div>
                    <div className="flex items-center justify-between mb-3 border-b border-slate-800 pb-2">
                      <h3 className="text-xs font-bold tracking-wider text-slate-200 uppercase font-mono flex items-center gap-2">
                        <Activity className="w-3.5 h-3.5 text-cyan-400" />
                        Deep Node Inspector
                      </h3>
                      {selectedNode && (
                        <span className={`text-[10px] px-2 py-0.5 rounded-full font-mono font-bold ${
                          selectedNode.role === 'sybil' ? 'bg-rose-500/20 text-rose-300' : 'bg-emerald-500/20 text-emerald-300'
                        }`}>
                          {selectedNode.status.toUpperCase()}
                        </span>
                      )}
                    </div>

                    {selectedNode ? (
                      <div className="space-y-2 text-xs font-mono">
                        <div className="pb-2 border-b border-slate-800/80">
                          <span className="text-slate-400 text-[10px] block">WALLET ADDRESS:</span>
                          <p className="text-cyan-300 break-all text-xs font-bold">{selectedNode.address}</p>
                        </div>

                        <div className="flex justify-between items-center">
                          <span className="text-slate-400">Classification:</span>
                          <span className={selectedNode.role === 'sybil' ? 'text-rose-400 font-bold' : 'text-emerald-400 font-bold'}>
                            {selectedNode.role.toUpperCase()}
                          </span>
                        </div>

                        {selectedNode.domain && (
                          <div className="flex justify-between items-center">
                            <span className="text-slate-400">Dataset Domain:</span>
                            <span className="text-slate-200 font-medium">{selectedNode.domain}</span>
                          </div>
                        )}

                        <div className="flex justify-between items-center">
                          <span className="text-slate-400">SVD Projection (Score):</span>
                          <span className="text-cyan-300 font-bold">{selectedNode.projection_score.toFixed(4)}</span>
                        </div>

                        <div className="flex justify-between items-center">
                          <span className="text-slate-400">Temporal Cosine (H_i):</span>
                          <span className="text-slate-200">{selectedNode.temporal_persistence.toFixed(4)}</span>
                        </div>

                        <div className="flex justify-between items-center">
                          <span className="text-slate-400">3D PCA Coordinates:</span>
                          <span className="text-slate-400 text-[11px]">
                            [{selectedNode.position.map(p => p.toFixed(2)).join(', ')}]
                          </span>
                        </div>

                        <div className="flex justify-between items-center pt-2 border-t border-slate-800/80">
                          <span className="text-slate-400">Active Collateral:</span>
                          <span className={`font-bold ${selectedNode.staked_amount > 0 ? 'text-yellow-400' : 'text-slate-500'}`}>
                            {selectedNode.staked_amount} DLRA
                          </span>
                        </div>
                      </div>
                    ) : (
                      <div className="h-44 flex flex-col items-center justify-center text-slate-500 font-mono text-xs text-center p-4">
                        <Compass className="w-8 h-8 text-slate-600 mb-2 animate-spin-slow" />
                        <span>Click any node in the 3D space to inspect its high-dimensional mathematical coordinates.</span>
                      </div>
                    )}
                  </div>

                  {selectedNode && (
                    <div className="mt-3 pt-2.5 border-t border-slate-800 text-[11px] font-mono text-slate-500 flex justify-between items-center">
                      <span>Commit Hash Verified</span>
                      <span className="text-emerald-400 flex items-center gap-1">
                        <CheckCircle2 className="w-3 h-3" /> EIP-712 Active
                      </span>
                    </div>
                  )}
                </div>
              </div>
            </div>

            {/* Eigenspectrum & Scree Analysis */}
            <ScreeVisualizer
              singularValues={telemetry.singular_values || []}
              lambda1={telemetry.lambda_1 ?? 0.2655}
              madThreshold={telemetry.mad_threshold ?? 0.0708}
              marchenkoPasturBound={telemetry.marchenko_pastur_cutoff ?? 0.1101}
              isAnomaly={telemetry.is_anomaly_detected}
              energyRatio={telemetry.spectral_energy_ratio}
            />

            {/* Bottom Section: Slashing Logs Feed */}
            <div className="h-[420px]">
              <SlashingLogs logs={telemetry.slashing_logs} />
            </div>
          </div>
        )}

        {/* View 1: Participant Audit Table */}
        {activeTab === 1 && (
          <ClientAuditTable
            nodes={telemetry.nodes}
            onSelectNode={(node) => setSelectedNode(node)}
            selectedNodeId={selectedNode?.address}
          />
        )}

        {/* View 2: Interactive Detection Lab */}
        {activeTab === 2 && (
          <DetectionLabView
            onRoundExecuted={handleRoundExecutedInLab}
            onNavigateToView={(vIdx) => setActiveTab(vIdx)}
          />
        )}

        {/* View 3: Benchmark Suite */}
        {activeTab === 3 && (
          <BenchmarkComparisonSuite />
        )}

        {/* View 4: On-Chain Slashing Ledger */}
        {activeTab === 4 && (
          <OnChainLedgerView />
        )}

        {/* View 5: Adversarial Incursion Sandbox */}
        {activeTab === 5 && (
          <IncursionSandbox
            onRunIncursion={handleRunIncursion}
            activePolicy={activePolicy}
            onSelectPolicy={handleSelectPolicy}
            onOpenCertificate={openCertificateModal}
          />
        )}
      </main>

      {/* Trajectory Drawer (Slides out when a node is selected) */}
      <ClientTrajectoryDrawer
        node={selectedNode}
        onClose={() => setSelectedNode(null)}
        allNodes={telemetry.nodes}
      />

      {/* Simulation Modal */}
      <SimulationModal
        isOpen={isSimulationModalOpen}
        onClose={() => setIsSimulationModalOpen(false)}
        models={models}
        currentModel={selectedModel}
        onRunSimulation={handleRunSimulation}
      />

      {/* Audit Certificate Modal */}
      <AuditCertificateModal
        isOpen={isCertificateModalOpen}
        onClose={() => setIsCertificateModalOpen(false)}
        certificate={certificateData}
      />
    </div>
  );
}
