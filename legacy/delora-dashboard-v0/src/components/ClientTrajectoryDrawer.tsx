import React from 'react';
import { X, Activity, ShieldCheck, ShieldAlert, Cpu, Wallet, TrendingUp, Layers } from 'lucide-react';
import { NodeTelemetry } from '../types/telemetry';

interface ClientTrajectoryDrawerProps {
  node: NodeTelemetry | null;
  onClose: () => void;
  allNodes: NodeTelemetry[];
}

export const ClientTrajectoryDrawer: React.FC<ClientTrajectoryDrawerProps> = ({
  node,
  onClose,
  allNodes,
}) => {
  if (!node) return null;

  const isSlashed = node.status === 'Slashed' || node.role === 'sybil';

  return (
    <div className="fixed inset-y-0 right-0 w-full sm:w-[480px] bg-[#0c1222] border-l border-cyan-900/50 shadow-[-10px_0_40px_rgba(0,0,0,0.8)] z-50 p-6 overflow-y-auto backdrop-blur-xl">
      {/* Header */}
      <div className="flex items-center justify-between pb-4 border-b border-slate-800">
        <div className="flex items-center gap-3">
          <div className={`p-2 rounded-lg ${isSlashed ? 'bg-red-500/10 text-red-400 border border-red-500/30' : 'bg-cyan-500/10 text-cyan-400 border border-cyan-500/30'}`}>
            <Activity className="w-5 h-5" />
          </div>
          <div>
            <h3 className="text-sm font-bold text-white font-mono">Client Trajectory & State</h3>
            <p className="text-xs text-slate-400 font-mono truncate max-w-[280px]">
              {node.address}
            </p>
          </div>
        </div>
        <button
          onClick={onClose}
          className="p-1.5 rounded-lg bg-slate-800/60 text-slate-400 hover:text-white hover:bg-slate-700 transition-colors"
        >
          <X className="w-5 h-5" />
        </button>
      </div>

      {/* Core Metrics Grid */}
      <div className="grid grid-cols-2 gap-3 my-5">
        <div className="bg-[#111827] border border-slate-800 rounded-lg p-3">
          <div className="text-[11px] font-mono text-slate-400 flex items-center gap-1.5 mb-1">
            <Cpu className="w-3.5 h-3.5 text-cyan-400" />
            <span>SVD Projection</span>
          </div>
          <div className="text-lg font-mono font-bold text-white">
            {(node.projection_score ?? node.projectionScore ?? 0).toFixed(4)}
          </div>
        </div>

        <div className="bg-[#111827] border border-slate-800 rounded-lg p-3">
          <div className="text-[11px] font-mono text-slate-400 flex items-center gap-1.5 mb-1">
            <TrendingUp className="w-3.5 h-3.5 text-cyan-400" />
            <span>Temporal Cosine (S_ij)</span>
          </div>
          <div className={`text-lg font-mono font-bold ${(node.temporal_persistence ?? node.cosineSim ?? 0) >= 0.85 ? 'text-red-400' : 'text-emerald-400'}`}>
            {(node.temporal_persistence ?? node.cosineSim ?? 0.15).toFixed(4)}
          </div>
        </div>

        <div className="bg-[#111827] border border-slate-800 rounded-lg p-3">
          <div className="text-[11px] font-mono text-slate-400 flex items-center gap-1.5 mb-1">
            <Wallet className="w-3.5 h-3.5 text-cyan-400" />
            <span>Collateral Stake</span>
          </div>
          <div className="text-lg font-mono font-bold text-white">
            {isSlashed ? '0.00 DELORA' : '100.00 DELORA'}
          </div>
          <span className="text-[10px] text-slate-500 font-mono">
            {isSlashed ? '100% Confiscated & Burned' : 'Locked in StakingVault.sol'}
          </span>
        </div>

        <div className="bg-[#111827] border border-slate-800 rounded-lg p-3">
          <div className="text-[11px] font-mono text-slate-400 flex items-center gap-1.5 mb-1">
            <Layers className="w-3.5 h-3.5 text-cyan-400" />
            <span>Momentum Norm ||H_i||</span>
          </div>
          <div className="text-lg font-mono font-bold text-cyan-300">
            0.9842
          </div>
          <span className="text-[10px] text-slate-500 font-mono">beta = 0.25 (EMA)</span>
        </div>
      </div>

      {/* Historical Momentum Drift Curve (Simulated representation across rounds) */}
      <div className="bg-[#111827] border border-slate-800 rounded-lg p-4 mb-5">
        <h4 className="text-xs font-semibold text-slate-300 font-mono uppercase tracking-wider mb-3">
          Cross-Round Momentum Trajectory H_i^(t)
        </h4>
        <div className="flex items-end gap-2 h-24 pt-2 border-b border-slate-800">
          {[0.24, 0.31, 0.28, 0.35, (node.projectionScore || 0.3)].map((val, idx) => (
            <div key={idx} className="flex-1 flex flex-col items-center gap-1">
              <div
                className={`w-full rounded-t ${isSlashed ? 'bg-gradient-to-t from-red-600 to-rose-400' : 'bg-gradient-to-t from-cyan-600 to-cyan-300'}`}
                style={{ height: `${Math.min(100, Math.max(15, val * 120))}%` }}
              />
              <span className="text-[10px] font-mono text-slate-500">R{idx + 1}</span>
            </div>
          ))}
        </div>
        <p className="text-[11px] text-slate-400 mt-2">
          {isSlashed
            ? 'Persistent directional locking observed across successive epochs toward poisoned trigger.'
            : 'Healthy gradient drift across epochs consistent with diverse local Dirichlet partition.'}
        </p>
      </div>

      {/* Pairwise Cosine Correlation Heatmap List */}
      <div className="bg-[#111827] border border-slate-800 rounded-lg p-4">
        <h4 className="text-xs font-semibold text-slate-300 font-mono uppercase tracking-wider mb-3">
          Inter-Client Collinear Correlation Matrix S_ij
        </h4>
        <div className="space-y-2 max-h-48 overflow-y-auto pr-1">
          {allNodes.filter(n => n.address !== node.address).slice(0, 8).map(peer => {
            const isPeerSybil = peer.role === 'sybil' || peer.status === 'Slashed';
            const peerScore = peer.projection_score ?? peer.projectionScore ?? 0.0;
            const nodeScore = node.projection_score ?? node.projectionScore ?? 0.0;
            const sim = (isSlashed && isPeerSybil) ? 0.9421 : (Math.abs(peerScore - nodeScore) < 0.05 ? 0.42 : 0.12);
            const isHighCollusion = sim >= 0.85;

            return (
              <div key={peer.address} className="flex items-center justify-between p-2 rounded bg-[#090d16] border border-slate-800/80 text-xs font-mono">
                <span className="text-slate-300 truncate max-w-[180px]">{peer.address}</span>
                <div className="flex items-center gap-2">
                  <span className={`px-1.5 py-0.5 rounded text-[10px] font-bold ${isHighCollusion ? 'text-red-400 bg-red-950/60 border border-red-800' : 'text-slate-400'}`}>
                    S_ij = {sim.toFixed(4)}
                  </span>
                  {isHighCollusion && (
                    <span className="text-[10px] text-red-400 font-bold">CLIQUE</span>
                  )}
                </div>
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
};
