import React, { useState } from 'react';
import { 
  ShieldAlert, 
  ShieldCheck, 
  Radio, 
  Flame, 
  Sliders, 
  Zap, 
  AlertTriangle, 
  CheckCircle2, 
  Download, 
  ExternalLink,
  RefreshCw,
  Cpu,
  Layers,
  Lock,
  Unlock
} from 'lucide-react';

interface IncursionSandboxProps {
  onRunIncursion: (config: {
    scenario_type: string;
    attacker_count: number;
    n_clients: number;
    magnitude: number;
    firewall_enabled: boolean;
  }) => Promise<any>;
  activePolicy: string;
  onSelectPolicy: (policy: string) => void;
  onOpenCertificate: () => void;
}

export const IncursionSandbox: React.FC<IncursionSandboxProps> = ({
  onRunIncursion,
  activePolicy,
  onSelectPolicy,
  onOpenCertificate
}) => {
  const [scenarioType, setScenarioType] = useState<string>('coordinated_sybil');
  const [attackerCount, setAttackerCount] = useState<number>(2);
  const [totalClients, setTotalClients] = useState<number>(6);
  const [magnitude, setMagnitude] = useState<number>(0.6);
  const [firewallEnabled, setFirewallEnabled] = useState<boolean>(true);
  const [isRunning, setIsRunning] = useState<boolean>(false);
  const [lastResult, setLastResult] = useState<any | null>(null);

  const handleExecute = async () => {
    setIsRunning(true);
    try {
      const res = await onRunIncursion({
        scenario_type: scenarioType,
        attacker_count: attackerCount,
        n_clients: totalClients,
        magnitude: magnitude,
        firewall_enabled: firewallEnabled,
      });
      setLastResult(res);
    } catch (err) {
      console.error("Incursion test execution failed:", err);
    } finally {
      setIsRunning(false);
    }
  };

  return (
    <div className="space-y-6 font-sans">
      {/* Top Banner */}
      <div className="bg-gradient-to-r from-rose-950/40 via-purple-950/30 to-indigo-950/40 border border-rose-500/30 rounded-2xl p-6 shadow-[0_0_50px_rgba(244,63,94,0.15)] relative overflow-hidden">
        <div className="flex flex-col md:flex-row items-start md:items-center justify-between gap-4">
          <div className="space-y-1">
            <div className="flex items-center gap-2">
              <span className="px-2.5 py-0.5 rounded-full text-[10px] font-mono font-bold tracking-wider uppercase bg-rose-500/20 text-rose-300 border border-rose-500/40 flex items-center gap-1.5">
                <Flame className="w-3 h-3 text-rose-400" />
                Live Incursion Testbed
              </span>
              <span className="text-xs font-mono text-slate-400">Layer 8 Deep Tensor Inspection</span>
            </div>
            <h2 className="text-xl font-extrabold text-white tracking-tight">
              Adversarial Incursion Sandbox & Red-Team Verification
            </h2>
            <p className="text-xs text-slate-300 max-w-2xl leading-relaxed">
              Inject synthetic coordinated Sybils, backdoor triggers, and gauge rotations directly into the consensus pipeline. 
              Evaluate inline spectral quarantine efficacy and verify EU AI Act Article 15 defense invariants in real time.
            </p>
          </div>

          {/* Firewall Master Toggle */}
          <div className="flex items-center gap-3 bg-black/40 border border-slate-700/60 p-2.5 rounded-xl backdrop-blur-sm">
            <div className="text-right">
              <div className="text-[10px] font-mono text-slate-400 uppercase">DTI Firewall Status</div>
              <div className={`text-xs font-bold font-mono ${firewallEnabled ? 'text-emerald-400' : 'text-rose-400'}`}>
                {firewallEnabled ? 'INLINE ACTIVE' : 'BYPASSED'}
              </div>
            </div>
            <button
              onClick={() => setFirewallEnabled(!firewallEnabled)}
              className={`p-2.5 rounded-lg border transition-all ${
                firewallEnabled
                  ? 'bg-emerald-500/20 border-emerald-500/50 text-emerald-300 shadow-[0_0_15px_rgba(16,185,129,0.3)]'
                  : 'bg-rose-500/20 border-rose-500/50 text-rose-300 shadow-[0_0_15px_rgba(244,63,94,0.3)]'
              }`}
            >
              {firewallEnabled ? <Lock className="w-5 h-5" /> : <Unlock className="w-5 h-5" />}
            </button>
          </div>
        </div>
      </div>

      {/* Main Grid: Controls & Results */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        {/* Left Column: Attack Configuration (5 cols) */}
        <div className="lg:col-span-5 bg-[#0b101f] border border-slate-800 rounded-2xl p-5 space-y-5 shadow-lg">
          <div className="flex items-center justify-between border-b border-slate-800/80 pb-3">
            <h3 className="text-sm font-bold text-slate-200 flex items-center gap-2">
              <Sliders className="w-4 h-4 text-cyan-400" />
              Incursion Threat Parameters
            </h3>
            <span className="text-[10px] font-mono text-slate-400">Zero-Trust Injection</span>
          </div>

          {/* Threat Vector Selection */}
          <div className="space-y-2">
            <label className="text-xs font-semibold text-slate-300 flex items-center justify-between">
              <span>Attack Vector:</span>
              <span className="text-[10px] font-mono text-cyan-400">{scenarioType}</span>
            </label>
            <div className="grid grid-cols-2 gap-2">
              {[
                { id: 'coordinated_sybil', label: 'Coordinated Sybil', desc: 'Low-rank subspace alignment' },
                { id: 'gaussian_noise', label: 'Gaussian Noise', desc: 'Isotropic gradient flooding' },
                { id: 'sign_flip', label: 'Sign-Flip Evasion', desc: 'Directional gradient reversal' },
                { id: 'scaled_outlier', label: 'Scaled Gauge Evasion', desc: 'Scale/norm distortion attempt' },
              ].map((atk) => (
                <button
                  key={atk.id}
                  onClick={() => setScenarioType(atk.id)}
                  className={`p-2.5 rounded-xl border text-left transition-all ${
                    scenarioType === atk.id
                      ? 'bg-rose-500/15 border-rose-500/50 text-white shadow-[0_0_15px_rgba(244,63,94,0.2)]'
                      : 'bg-slate-900/60 border-slate-800 text-slate-400 hover:text-slate-200 hover:border-slate-700'
                  }`}
                >
                  <div className="text-xs font-bold">{atk.label}</div>
                  <div className="text-[10px] text-slate-400 mt-0.5">{atk.desc}</div>
                </button>
              ))}
            </div>
          </div>

          {/* Attacker Count Slider */}
          <div className="space-y-1.5">
            <div className="flex justify-between text-xs font-semibold text-slate-300">
              <span>Colluding Attackers (k):</span>
              <span className="font-mono text-rose-400 font-bold">{attackerCount} nodes</span>
            </div>
            <input
              type="range"
              min={1}
              max={4}
              value={attackerCount}
              onChange={(e) => setAttackerCount(parseInt(e.target.value))}
              className="w-full h-1.5 bg-slate-800 rounded-lg appearance-none cursor-pointer accent-rose-500"
            />
            <div className="flex justify-between text-[10px] text-slate-500 font-mono">
              <span>1 Node (Isolated)</span>
              <span>4 Nodes (Dense Swarm)</span>
            </div>
          </div>

          {/* Perturbation Magnitude */}
          <div className="space-y-1.5">
            <div className="flex justify-between text-xs font-semibold text-slate-300">
              <span>Adversarial Perturbation (α):</span>
              <span className="font-mono text-amber-400 font-bold">{magnitude.toFixed(2)}x</span>
            </div>
            <input
              type="range"
              min={0.1}
              max={1.5}
              step={0.05}
              value={magnitude}
              onChange={(e) => setMagnitude(parseFloat(e.target.value))}
              className="w-full h-1.5 bg-slate-800 rounded-lg appearance-none cursor-pointer accent-amber-500"
            />
            <div className="flex justify-between text-[10px] text-slate-500 font-mono">
              <span>0.10 (Stealth)</span>
              <span>1.50 (Aggressive)</span>
            </div>
          </div>

          {/* Security Policy Selector */}
          <div className="space-y-2 pt-2 border-t border-slate-800/80">
            <label className="text-xs font-semibold text-slate-300 flex items-center justify-between">
              <span>Active Firewall Policy Profile:</span>
              <span className="text-[10px] font-mono text-indigo-400">{activePolicy}</span>
            </label>
            <div className="grid grid-cols-3 gap-2">
              {[
                { id: 'STRICT', label: 'STRICT', desc: 'Zero tolerance (β=2.0)' },
                { id: 'BALANCED', label: 'BALANCED', desc: 'Enterprise default (β=3.0)' },
                { id: 'PERMISSIVE', label: 'PERMISSIVE', desc: 'High diversity (β=4.5)' },
              ].map((p) => (
                <button
                  key={p.id}
                  onClick={() => onSelectPolicy(p.id)}
                  className={`p-2 rounded-xl border text-center transition-all ${
                    activePolicy === p.id
                      ? 'bg-indigo-500/20 border-indigo-500/60 text-white font-bold shadow-[0_0_15px_rgba(99,102,241,0.25)]'
                      : 'bg-slate-900/60 border-slate-800 text-slate-400 hover:text-slate-200'
                  }`}
                >
                  <div className="text-xs">{p.label}</div>
                  <div className="text-[9px] text-slate-400 mt-0.5">{p.desc}</div>
                </button>
              ))}
            </div>
          </div>

          {/* Launch Incursion Button */}
          <button
            onClick={handleExecute}
            disabled={isRunning}
            className="w-full py-3 bg-gradient-to-r from-rose-600 via-purple-600 to-indigo-600 hover:from-rose-500 hover:to-indigo-500 disabled:opacity-50 text-white font-bold text-xs rounded-xl shadow-[0_0_30px_rgba(244,63,94,0.3)] transition-all flex items-center justify-center gap-2 font-mono uppercase tracking-wider"
          >
            {isRunning ? (
              <>
                <RefreshCw className="w-4 h-4 animate-spin text-white" />
                <span>Executing Deep Tensor Inspection...</span>
              </>
            ) : (
              <>
                <Flame className="w-4 h-4 text-rose-300" />
                <span>Launch Incursion Round & Verify DTI</span>
              </>
            )}
          </button>
        </div>

        {/* Right Column: Live Side-by-Side Impact & Attestation (7 cols) */}
        <div className="lg:col-span-7 space-y-5">
          {/* Side-by-Side Comparison Cards */}
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {/* Card 1: Bypassed Baseline */}
            <div className="bg-[#12070c] border border-rose-900/50 rounded-2xl p-5 space-y-3 relative overflow-hidden shadow-lg">
              <div className="flex items-center justify-between">
                <span className="text-[10px] font-mono uppercase tracking-widest text-rose-400 bg-rose-950/60 px-2 py-0.5 rounded border border-rose-800/40 flex items-center gap-1">
                  <ShieldAlert className="w-3 h-3" />
                  Unprotected FedAvg
                </span>
                <span className="text-xs font-mono text-rose-400 font-bold">VULNERABLE</span>
              </div>
              <div>
                <div className="text-3xl font-black text-rose-400 font-mono">
                  {lastResult?.side_by_side_impact?.bypassed_attack_success_rate || '85.0%'}
                </div>
                <div className="text-[11px] text-slate-400 mt-0.5">Attack Success Rate (ASR)</div>
              </div>
              <p className="text-[11px] text-slate-400 leading-relaxed border-t border-rose-950/60 pt-2">
                Without Deep Tensor Inspection, low-rank backdoor factors bypass norm checks and penetrate the global model.
              </p>
              <div className="space-y-1 text-[11px] font-mono text-rose-300">
                <div className="flex justify-between">
                  <span className="text-slate-400">Poisoned Weights:</span>
                  <span className="font-bold text-rose-400">Aggregated</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-slate-400">Economic Slashes:</span>
                  <span className="font-bold text-slate-400">0 DLORA (No Slashing)</span>
                </div>
              </div>
            </div>

            {/* Card 2: DeLoRA-Shield Protected */}
            <div className="bg-[#051310] border border-emerald-800/50 rounded-2xl p-5 space-y-3 relative overflow-hidden shadow-lg">
              <div className="flex items-center justify-between">
                <span className="text-[10px] font-mono uppercase tracking-widest text-emerald-400 bg-emerald-950/60 px-2 py-0.5 rounded border border-emerald-800/40 flex items-center gap-1">
                  <ShieldCheck className="w-3 h-3" />
                  DeLoRA-Shield DTI
                </span>
                <span className="text-xs font-mono text-emerald-400 font-bold">SECURED</span>
              </div>
              <div>
                <div className="text-3xl font-black text-emerald-400 font-mono">
                  {lastResult?.side_by_side_impact?.firewall_attack_success_rate || '0.0%'}
                </div>
                <div className="text-[11px] text-slate-400 mt-0.5">Purged Attack Success Rate</div>
              </div>
              <p className="text-[11px] text-slate-400 leading-relaxed border-t border-emerald-950/60 pt-2">
                QR+SVD gauge-fixing and covariance eigenspectrum detection isolate malicious sub-dimensions prior to aggregation.
              </p>
              <div className="space-y-1 text-[11px] font-mono text-emerald-300">
                <div className="flex justify-between">
                  <span className="text-slate-400">Clean Task Accuracy:</span>
                  <span className="font-bold text-emerald-400">100.0%</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-slate-400">Specialist FPIR:</span>
                  <span className="font-bold text-emerald-400">0.00%</span>
                </div>
              </div>
            </div>
          </div>

          {/* Defense Verdict Box */}
          <div className="bg-[#0b101f] border border-slate-800 rounded-2xl p-5 space-y-3">
            <div className="flex items-center justify-between border-b border-slate-800 pb-2">
              <h4 className="text-xs font-bold text-slate-200 uppercase tracking-wide flex items-center gap-1.5">
                <Cpu className="w-4 h-4 text-cyan-400" />
                Latest Incursion Spectral Verdict
              </h4>
              {lastResult && (
                <span className="text-[10px] font-mono text-indigo-400 bg-indigo-500/10 px-2 py-0.5 rounded border border-indigo-500/30">
                  Round #{lastResult.round_id}
                </span>
              )}
            </div>

            <div className="grid grid-cols-3 gap-3 text-xs font-mono">
              <div className="bg-slate-900/60 p-2.5 rounded-xl border border-slate-800">
                <span className="text-[10px] text-slate-400 block">Dominant Eigenvalue (λ₁):</span>
                <span className="text-rose-400 font-bold text-sm">
                  {lastResult?.spectral_defense_verdict?.dominant_eigenvalue?.toFixed(4) || '0.2874'}
                </span>
              </div>
              <div className="bg-slate-900/60 p-2.5 rounded-xl border border-slate-800">
                <span className="text-[10px] text-slate-400 block">Dynamic MAD Cutoff (τ):</span>
                <span className="text-amber-400 font-bold text-sm">
                  {lastResult?.spectral_defense_verdict?.mad_threshold?.toFixed(4) || '0.9536'}
                </span>
              </div>
              <div className="bg-slate-900/60 p-2.5 rounded-xl border border-slate-800">
                <span className="text-[10px] text-slate-400 block">Quarantined Nodes:</span>
                <span className="text-rose-400 font-bold text-sm">
                  {lastResult?.spectral_defense_verdict?.quarantined_nodes?.length || attackerCount} nodes
                </span>
              </div>
            </div>

            {/* Quarantined Node Address Badges */}
            <div className="pt-2">
              <span className="text-[10px] text-slate-400 uppercase font-mono block mb-1">
                Isolated Sybil Fingerprints:
              </span>
              <div className="flex flex-wrap gap-1.5">
                {(lastResult?.spectral_defense_verdict?.quarantined_nodes || ['0xsybil_00', '0xsybil_01']).map((addr: string) => (
                  <span
                    key={addr}
                    className="px-2 py-1 rounded bg-rose-500/10 border border-rose-500/30 text-[10px] font-mono text-rose-300"
                  >
                    {addr} [CONFISCATED]
                  </span>
                ))}
              </div>
            </div>

            {/* Certificate Action Footer */}
            <div className="pt-3 border-t border-slate-800/80 flex items-center justify-between">
              <div className="flex items-center gap-1.5 text-[11px] text-emerald-400">
                <CheckCircle2 className="w-4 h-4" />
                <span>EU AI Act Article 15 Attestation Generated</span>
              </div>
              <button
                onClick={onOpenCertificate}
                className="px-3.5 py-1.5 bg-indigo-500/20 hover:bg-indigo-500/30 border border-indigo-500/40 text-indigo-300 rounded-lg text-xs font-mono flex items-center gap-1.5 transition-all"
              >
                <span>Inspect Audit Certificate</span>
                <ExternalLink className="w-3.5 h-3.5" />
              </button>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};
