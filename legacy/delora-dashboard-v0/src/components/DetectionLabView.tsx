import React, { useState } from 'react';
import { 
  FlaskConical, 
  Play, 
  ShieldAlert, 
  Cpu, 
  Sliders, 
  Layers, 
  Percent, 
  CheckCircle, 
  AlertTriangle, 
  Activity, 
  Zap, 
  Server, 
  Database,
  RefreshCw,
  Hash
} from 'lucide-react';
import { RoundDetail } from '../types/telemetry';

interface DetectionLabViewProps {
  onRoundExecuted: (round: RoundDetail) => void;
  onNavigateToView: (viewIndex: number) => void;
}

export const DetectionLabView: React.FC<DetectionLabViewProps> = ({
  onRoundExecuted,
  onNavigateToView
}) => {
  // Form State
  const [mode, setMode] = useState<'synthetic' | 'cached_qlora'>('synthetic');
  const [scenarioType, setScenarioType] = useState<string>('coordinated_sybil');
  const [nClients, setNClients] = useState<number>(10);
  const [sybilFraction, setSybilFraction] = useState<number>(0.30);
  const [alpha, setAlpha] = useState<number>(0.5);
  const [trimFraction, setTrimFraction] = useState<number>(0.10);
  const [dimension, setDimension] = useState<number>(2000);
  const [seed, setSeed] = useState<number>(42);
  const [triggerOnChain, setTriggerOnChain] = useState<boolean>(true);

  // Execution State
  const [isLoading, setIsLoading] = useState<boolean>(false);
  const [currentStep, setCurrentStep] = useState<number>(0);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [latestResult, setLatestResult] = useState<RoundDetail | null>(null);

  const steps = [
    'Zero-Trust Ingestion & Float32 Normalization',
    'SVD Covariance & Dynamic Marchenko-Pastur Cutoff',
    'Temporal Cosine Momentum & Subspace Clustering',
    'On-Chain EIP-712 Settlement & Coordinate Trimmed Mean'
  ];

  const handleRunRound = async () => {
    setIsLoading(true);
    setErrorMsg(null);
    setCurrentStep(1);

    try {
      // Step progression simulation for UI feedback while waiting for API
      const stepTimer1 = setTimeout(() => setCurrentStep(2), 250);
      const stepTimer2 = setTimeout(() => setCurrentStep(3), 500);

      const response = await fetch('http://127.0.0.1:8000/api/rounds/run', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          mode,
          scenario_type: scenarioType,
          n_clients: nClients,
          sybil_fraction: sybilFraction,
          alpha,
          trim_fraction: trimFraction,
          dimension,
          seed,
          trigger_on_chain_settlement: triggerOnChain
        })
      });

      clearTimeout(stepTimer1);
      clearTimeout(stepTimer2);

      if (!response.ok) {
        const errData = await response.json().catch(() => ({ detail: 'API Error' }));
        throw new Error(errData.detail || `HTTP Error ${response.status}`);
      }

      const result: RoundDetail = await response.json();
      setCurrentStep(4);
      setLatestResult(result);
      onRoundExecuted(result);
    } catch (err: any) {
      console.error('Failed to execute round:', err);
      setErrorMsg(err.message || 'Failed to connect to backend engine on http://127.0.0.1:8000');
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <div className="space-y-6">
      {/* Header Banner */}
      <div className="bg-slate-900/90 border border-slate-800 rounded-xl p-6 backdrop-blur shadow-2xl relative overflow-hidden">
        <div className="absolute -top-16 -right-16 w-64 h-64 bg-cyan-500/10 rounded-full blur-3xl pointer-events-none" />
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
          <div>
            <div className="flex items-center gap-2 mb-2">
              <FlaskConical className="w-5 h-5 text-cyan-400" />
              <h2 className="text-xl font-bold text-white tracking-wide">
                Interactive Detection Lab & Stress-Testing Sandbox
              </h2>
              <span className="bg-cyan-950/80 border border-cyan-800 text-cyan-300 text-xs px-2.5 py-0.5 rounded-full font-mono font-medium">
                TIER 3 DTI ENGINE
              </span>
            </div>
            <p className="text-slate-400 text-sm max-w-3xl leading-relaxed">
              Inject adversarial collusive swarms, gradient poison attacks, or extreme Non-IID Dirichlet distributions 
              into the Deep Tensor Inspection (DTI) pipeline. Real-time SVD covariance matrix calculation, Marchenko-Pastur dynamic 
              threshold calibration, temporal trajectory clustering, and EVM EIP-712 slashing verification.
            </p>
          </div>
          <div className="bg-slate-950 border border-slate-800/80 px-4 py-3 rounded-lg text-xs font-mono space-y-1">
            <div className="text-slate-500">EXECUTION ENVIRONMENT</div>
            <div className="text-cyan-400 font-semibold flex items-center gap-1.5">
              <Cpu className="w-3.5 h-3.5" />
              {mode === 'synthetic' ? 'Pure NumPy Spectral Simulator' : 'Local Sequential QLoRA (Single Host)'}
            </div>
          </div>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        {/* Left Config Controls (5 cols) */}
        <div className="lg:col-span-5 space-y-5">
          <div className="bg-slate-900/90 border border-slate-800 rounded-xl p-5 space-y-5 shadow-lg">
            <div className="flex items-center justify-between border-b border-slate-800 pb-3">
              <div className="flex items-center gap-2 text-white font-medium text-sm">
                <Sliders className="w-4 h-4 text-cyan-400" />
                Experiment Hyperparameters
              </div>
              <span className="text-slate-500 text-xs font-mono">SEEDED & DETERMINISTIC</span>
            </div>

            {/* Mode Select */}
            <div className="space-y-1.5">
              <label className="text-xs font-medium text-slate-300 flex items-center justify-between">
                <span>Execution Mode</span>
                <span className="text-slate-500 text-[10px] uppercase font-mono">Hardware Target</span>
              </label>
              <div className="grid grid-cols-2 gap-2">
                <button
                  type="button"
                  onClick={() => setMode('synthetic')}
                  className={`px-3 py-2 text-xs rounded-lg border font-mono transition-all text-left ${
                    mode === 'synthetic'
                      ? 'bg-cyan-500/10 border-cyan-500 text-cyan-300 font-semibold'
                      : 'bg-slate-950/60 border-slate-800 text-slate-400 hover:border-slate-700'
                  }`}
                >
                  <div className="font-bold">Synthetic Vectors</div>
                  <div className="text-[10px] text-slate-500 mt-0.5">Instant Spectral Algebra</div>
                </button>
                <button
                  type="button"
                  onClick={() => setMode('cached_qlora')}
                  className={`px-3 py-2 text-xs rounded-lg border font-mono transition-all text-left ${
                    mode === 'cached_qlora'
                      ? 'bg-cyan-500/10 border-cyan-500 text-cyan-300 font-semibold'
                      : 'bg-slate-950/60 border-slate-800 text-slate-400 hover:border-slate-700'
                  }`}
                >
                  <div className="font-bold">Local QLoRA Sim</div>
                  <div className="text-[10px] text-slate-500 mt-0.5">Sequential Single-Host</div>
                </button>
              </div>
            </div>

            {/* Attack Scenario */}
            <div className="space-y-1.5">
              <label className="text-xs font-medium text-slate-300 flex items-center justify-between">
                <span>Threat / Scenario Type</span>
                <span className="text-slate-500 text-[10px] uppercase font-mono">Adversarial Vector</span>
              </label>
              <select
                value={scenarioType}
                onChange={(e) => setScenarioType(e.target.value)}
                className="w-full bg-slate-950 border border-slate-800 rounded-lg px-3 py-2 text-xs text-slate-200 focus:outline-none focus:border-cyan-500 font-mono"
              >
                <option value="coordinated_sybil">Coordinated Sybil (Low-Rank Subspace Collinearity)</option>
                <option value="sign_flip">Sign Flip (Gradient Direction Inversion)</option>
                <option value="gaussian_noise">Gaussian Noise (Untargeted Variance Poisoning)</option>
                <option value="scaled_outlier">Scaled Outlier (Magnitude Explosion Attack)</option>
                <option value="benign">Clean Benign (Honest Specialist Baseline)</option>
              </select>
            </div>

            {/* Node Count & Sybil Fraction */}
            <div className="grid grid-cols-2 gap-3">
              <div className="space-y-1.5">
                <div className="flex justify-between text-xs">
                  <span className="text-slate-300 font-medium">Node Count (N)</span>
                  <span className="text-cyan-400 font-mono font-bold">{nClients}</span>
                </div>
                <input
                  type="range"
                  min="3"
                  max="30"
                  step="1"
                  value={nClients}
                  onChange={(e) => setNClients(parseInt(e.target.value))}
                  className="w-full accent-cyan-500 bg-slate-950 cursor-pointer h-1.5 rounded-lg"
                />
              </div>

              <div className="space-y-1.5">
                <div className="flex justify-between text-xs">
                  <span className="text-slate-300 font-medium">Sybil Ratio (f)</span>
                  <span className="text-rose-400 font-mono font-bold">{(sybilFraction * 100).toFixed(0)}%</span>
                </div>
                <input
                  type="range"
                  min="0.0"
                  max="0.60"
                  step="0.05"
                  value={sybilFraction}
                  onChange={(e) => setSybilFraction(parseFloat(e.target.value))}
                  className="w-full accent-rose-500 bg-slate-950 cursor-pointer h-1.5 rounded-lg"
                />
              </div>
            </div>

            {/* Non-IID Alpha & Dimension */}
            <div className="grid grid-cols-2 gap-3">
              <div className="space-y-1.5">
                <label className="text-xs font-medium text-slate-300 block">
                  Dirichlet Alpha (α)
                </label>
                <select
                  value={alpha}
                  onChange={(e) => setAlpha(parseFloat(e.target.value))}
                  className="w-full bg-slate-950 border border-slate-800 rounded-lg px-2.5 py-1.5 text-xs text-slate-200 focus:outline-none focus:border-cyan-500 font-mono"
                >
                  <option value={0.1}>0.1 (Extreme Non-IID)</option>
                  <option value={0.5}>0.5 (Moderate Skew)</option>
                  <option value={1.0}>1.0 (Mild Non-IID)</option>
                  <option value={10.0}>10.0 (Homogeneous / IID)</option>
                </select>
              </div>

              <div className="space-y-1.5">
                <label className="text-xs font-medium text-slate-300 block">
                  Vector Dim (M)
                </label>
                <select
                  value={dimension}
                  onChange={(e) => setDimension(parseInt(e.target.value))}
                  className="w-full bg-slate-950 border border-slate-800 rounded-lg px-2.5 py-1.5 text-xs text-slate-200 focus:outline-none focus:border-cyan-500 font-mono"
                >
                  <option value={500}>500 coords</option>
                  <option value={2000}>2,000 coords</option>
                  <option value={10000}>10,000 coords</option>
                  <option value={65536}>65,536 (Full LoRA)</option>
                </select>
              </div>
            </div>

            {/* Seed & On-Chain Settlement */}
            <div className="grid grid-cols-2 gap-3 pt-1">
              <div className="space-y-1.5">
                <label className="text-xs font-medium text-slate-300 block">Random Seed</label>
                <div className="relative">
                  <Hash className="w-3.5 h-3.5 text-slate-500 absolute left-2.5 top-2.5" />
                  <input
                    type="number"
                    value={seed}
                    onChange={(e) => setSeed(parseInt(e.target.value) || 0)}
                    className="w-full bg-slate-950 border border-slate-800 rounded-lg pl-8 pr-2.5 py-1.5 text-xs text-slate-200 font-mono focus:outline-none focus:border-cyan-500"
                  />
                </div>
              </div>

              <div className="space-y-1.5 flex flex-col justify-end">
                <label className="text-xs font-medium text-slate-300 flex items-center gap-1.5 cursor-pointer pt-2">
                  <input
                    type="checkbox"
                    checked={triggerOnChain}
                    onChange={(e) => setTriggerOnChain(e.target.checked)}
                    className="accent-cyan-500 rounded bg-slate-950 cursor-pointer"
                  />
                  <span>On-Chain Slashing</span>
                </label>
                <span className="text-[10px] text-slate-500 font-mono">EIP-712 Dispute proof</span>
              </div>
            </div>

            {/* Primary Action Button */}
            <button
              type="button"
              disabled={isLoading}
              onClick={handleRunRound}
              className={`w-full py-3 px-4 rounded-lg font-semibold text-xs tracking-wider uppercase transition-all flex items-center justify-center gap-2 shadow-lg ${
                isLoading
                  ? 'bg-slate-800 text-slate-400 cursor-not-allowed'
                  : 'bg-gradient-to-r from-cyan-600 via-cyan-500 to-blue-600 hover:from-cyan-500 hover:to-blue-500 text-white shadow-cyan-500/20 active:scale-[0.99]'
              }`}
            >
              {isLoading ? (
                <>
                  <RefreshCw className="w-4 h-4 animate-spin text-cyan-400" />
                  <span>Computing SVD & Trajectories...</span>
                </>
              ) : (
                <>
                  <Play className="w-4 h-4 fill-current" />
                  <span>Execute DTI Firewall Round</span>
                </>
              )}
            </button>

            {/* Error Banner */}
            {errorMsg && (
              <div className="bg-rose-950/60 border border-rose-800/80 rounded-lg p-3 text-xs text-rose-300 flex items-start gap-2">
                <AlertTriangle className="w-4 h-4 text-rose-400 shrink-0 mt-0.5" />
                <div className="space-y-1">
                  <div className="font-semibold">Execution Failed</div>
                  <div className="text-[11px] font-mono leading-relaxed">{errorMsg}</div>
                </div>
              </div>
            )}
          </div>
        </div>

        {/* Right Output & Telemetry Progress (7 cols) */}
        <div className="lg:col-span-7 space-y-5">
          {/* Real-time Pipeline Stepper */}
          <div className="bg-slate-900/90 border border-slate-800 rounded-xl p-5 shadow-lg space-y-4">
            <div className="flex items-center justify-between border-b border-slate-800 pb-3">
              <div className="flex items-center gap-2 text-white font-medium text-sm">
                <Activity className="w-4 h-4 text-cyan-400" />
                DTI Inspection Pipeline Execution Status
              </div>
              {isLoading && (
                <span className="flex items-center gap-1.5 text-xs text-cyan-400 font-mono animate-pulse">
                  <span className="w-2 h-2 rounded-full bg-cyan-400 animate-ping" />
                  LIVE PROCESSING
                </span>
              )}
            </div>

            <div className="space-y-3">
              {steps.map((stepText, idx) => {
                const stepNum = idx + 1;
                const isDone = currentStep > stepNum || (!isLoading && latestResult !== null);
                const isCurrent = isLoading && currentStep === stepNum;
                return (
                  <div
                    key={idx}
                    className={`flex items-center gap-3 p-2.5 rounded-lg border text-xs font-mono transition-all ${
                      isDone
                        ? 'bg-emerald-950/20 border-emerald-800/50 text-emerald-300'
                        : isCurrent
                        ? 'bg-cyan-950/40 border-cyan-700 text-cyan-200 animate-pulse'
                        : 'bg-slate-950/40 border-slate-800/60 text-slate-500'
                    }`}
                  >
                    <div
                      className={`w-6 h-6 rounded-full flex items-center justify-center font-bold text-xs ${
                        isDone
                          ? 'bg-emerald-500 text-slate-950'
                          : isCurrent
                          ? 'bg-cyan-400 text-slate-950 animate-bounce'
                          : 'bg-slate-800 text-slate-400'
                      }`}
                    >
                      {isDone ? '✓' : stepNum}
                    </div>
                    <div className="flex-1 font-medium">{stepText}</div>
                    <div className="text-[10px] text-slate-500 uppercase">
                      {isDone ? 'COMPLETED' : isCurrent ? 'RUNNING' : 'PENDING'}
                    </div>
                  </div>
                );
              })}
            </div>
          </div>

          {/* Results Summary Card */}
          {latestResult ? (
            <div className="bg-slate-900/90 border border-slate-800 rounded-xl p-5 shadow-lg space-y-4">
              <div className="flex items-center justify-between border-b border-slate-800 pb-3">
                <div className="flex items-center gap-2">
                  <CheckCircle className="w-4 h-4 text-emerald-400" />
                  <span className="text-white font-bold text-sm">
                    Round #{latestResult.round_id} Inspection Verdict
                  </span>
                  <span className="bg-slate-800 text-slate-300 text-[10px] px-2 py-0.5 rounded font-mono">
                    {latestResult.execution_time_ms} ms latency
                  </span>
                </div>
                <div className="flex items-center gap-2">
                  <button
                    onClick={() => onNavigateToView(0)} // View 1: 3D Radar
                    className="text-xs text-cyan-400 hover:text-cyan-300 font-medium underline flex items-center gap-1"
                  >
                    View in 3D Radar →
                  </button>
                  <button
                    onClick={() => onNavigateToView(1)} // View 2: Audit Table
                    className="text-xs text-cyan-400 hover:text-cyan-300 font-medium underline flex items-center gap-1"
                  >
                    Inspect Audit Table →
                  </button>
                </div>
              </div>

              {/* Metric Highlights Grid */}
              <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
                <div className="bg-slate-950 p-3 rounded-lg border border-slate-800/80">
                  <div className="text-[10px] font-mono text-slate-400">DOMINANT EIGENVALUE (λ₁)</div>
                  <div className="text-lg font-bold font-mono text-cyan-400 mt-1">
                    {latestResult.dominant_eigenvalue.toFixed(4)}
                  </div>
                  <div className="text-[10px] text-slate-500 mt-0.5">
                    Cutoff: {latestResult.dynamic_threshold.toFixed(4)}
                  </div>
                </div>

                <div className="bg-slate-950 p-3 rounded-lg border border-slate-800/80">
                  <div className="text-[10px] font-mono text-slate-400">SPECTRAL ENERGY RATIO</div>
                  <div className="text-lg font-bold font-mono text-amber-400 mt-1">
                    {(latestResult.energy_ratio * 100).toFixed(1)}%
                  </div>
                  <div className="text-[10px] text-slate-500 mt-0.5">
                    {latestResult.is_spectral_spike ? '🚨 Collusive Spike' : '✓ Normal Decay'}
                  </div>
                </div>

                <div className="bg-slate-950 p-3 rounded-lg border border-slate-800/80">
                  <div className="text-[10px] font-mono text-slate-400">ACCEPTED WORKERS</div>
                  <div className="text-lg font-bold font-mono text-emerald-400 mt-1">
                    {latestResult.accepted_count} / {latestResult.total_clients}
                  </div>
                  <div className="text-[10px] text-slate-500 mt-0.5">Preserved in model</div>
                </div>

                <div className="bg-slate-950 p-3 rounded-lg border border-slate-800/80">
                  <div className="text-[10px] font-mono text-slate-400">SLASHED SYBILS</div>
                  <div className="text-lg font-bold font-mono text-rose-400 mt-1">
                    {latestResult.slashed_count} nodes
                  </div>
                  <div className="text-[10px] text-slate-500 mt-0.5">
                    {latestResult.on_chain_tx ? '⛓️ Slashing Executed' : 'Dry-Run Mode'}
                  </div>
                </div>
              </div>

              {/* Slashed Node List with Mathematical Reason */}
              {latestResult.slashed_client_ids.length > 0 && (
                <div className="space-y-2 pt-2">
                  <div className="text-xs font-semibold text-rose-400 flex items-center gap-1.5">
                    <ShieldAlert className="w-3.5 h-3.5" />
                    Quarantined & Slashed Nodes (Mathematical Disqualification)
                  </div>
                  <div className="space-y-1.5 max-h-48 overflow-y-auto">
                    {latestResult.slashed_client_ids.map((cid) => (
                      <div
                        key={cid}
                        className="bg-rose-950/30 border border-rose-900/50 rounded-lg p-2.5 text-xs font-mono flex flex-col md:flex-row md:items-center justify-between gap-2"
                      >
                        <span className="text-rose-300 font-bold">{cid}</span>
                        <span className="text-slate-400 text-[11px] truncate max-w-md">
                          {latestResult.audit_reasons[cid] || 'Sybil directional alignment detected'}
                        </span>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>
          ) : (
            <div className="bg-slate-900/60 border border-slate-800/80 rounded-xl p-8 text-center space-y-3">
              <FlaskConical className="w-10 h-10 text-slate-600 mx-auto" />
              <div className="text-sm font-semibold text-slate-300">Ready to Execute Test Round</div>
              <p className="text-xs text-slate-500 max-w-md mx-auto">
                Select your parameters on the left and click "Execute DTI Firewall Round" to observe 
                spectral decomposition and on-chain settlement in real time.
              </p>
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
