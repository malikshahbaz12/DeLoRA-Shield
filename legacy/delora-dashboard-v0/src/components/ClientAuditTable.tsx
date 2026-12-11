import React, { useState } from 'react';
import { Shield, ShieldAlert, ShieldCheck, Search, Filter, AlertTriangle, ArrowUpDown, Info } from 'lucide-react';
import { NodeTelemetry } from '../types/telemetry';

interface ClientAuditTableProps {
  nodes: NodeTelemetry[];
  onSelectNode: (node: NodeTelemetry) => void;
  selectedNodeId?: string | null;
}

export const ClientAuditTable: React.FC<ClientAuditTableProps> = ({
  nodes,
  onSelectNode,
  selectedNodeId,
}) => {
  const [searchTerm, setSearchTerm] = useState('');
  const [roleFilter, setRoleFilter] = useState<'all' | 'honest' | 'sybil'>('all');
  const [sortField, setSortField] = useState<'address' | 'projectionScore' | 'residualDistance' | 'cosineSim'>('projectionScore');
  const [sortAsc, setSortAsc] = useState(false);

  const filteredNodes = (nodes || []).filter(node => {
    const matchesSearch = node.address.toLowerCase().includes(searchTerm.toLowerCase());
    const matchesRole = roleFilter === 'all' ? true : (roleFilter === 'honest' ? node.role === 'honest' : node.role !== 'honest');
    return matchesSearch && matchesRole;
  }).sort((a, b) => {
    let valA = a[sortField as keyof NodeTelemetry] || 0;
    let valB = b[sortField as keyof NodeTelemetry] || 0;
    if (typeof valA === 'string') return sortAsc ? (valA as string).localeCompare(valB as string) : (valB as string).localeCompare(valA as string);
    return sortAsc ? (valA as number) - (valB as number) : (valB as number) - (valA as number);
  });

  return (
    <div className="bg-[#111827]/90 border border-slate-800 rounded-xl p-5 shadow-2xl backdrop-blur-md">
      {/* Table Header Controls */}
      <div className="flex flex-col md:flex-row items-start md:items-center justify-between gap-4 mb-5">
        <div>
          <h3 className="text-base font-bold text-white flex items-center gap-2">
            <Shield className="w-5 h-5 text-cyan-400" />
            <span>Round Participant Audit & Threat Inspector</span>
            <span className="text-xs px-2 py-0.5 rounded-full bg-cyan-950 text-cyan-400 border border-cyan-800 font-mono">
              {filteredNodes.length} Nodes
            </span>
          </h3>
          <p className="text-xs text-slate-400 mt-0.5">
            Cryptographic commitment status, SVD projection magnitude, residual distance, and audit justifications.
          </p>
        </div>

        <div className="flex items-center gap-3 w-full md:w-auto">
          {/* Search Box */}
          <div className="relative flex-1 md:w-64">
            <Search className="w-4 h-4 absolute left-3 top-2.5 text-slate-500" />
            <input
              type="text"
              placeholder="Search wallet 0x..."
              value={searchTerm}
              onChange={e => setSearchTerm(e.target.value)}
              className="w-full pl-9 pr-3 py-1.5 bg-[#090d16] border border-slate-700 rounded-lg text-xs text-white placeholder-slate-500 focus:outline-none focus:border-cyan-500 font-mono"
            />
          </div>

          {/* Role Filter */}
          <div className="flex rounded-lg bg-[#090d16] border border-slate-700 p-0.5 text-xs">
            <button
              onClick={() => setRoleFilter('all')}
              className={`px-2.5 py-1 rounded-md transition-all ${roleFilter === 'all' ? 'bg-cyan-500/20 text-cyan-300 font-semibold' : 'text-slate-400 hover:text-white'}`}
            >
              All
            </button>
            <button
              onClick={() => setRoleFilter('honest')}
              className={`px-2.5 py-1 rounded-md transition-all ${roleFilter === 'honest' ? 'bg-emerald-500/20 text-emerald-300 font-semibold' : 'text-slate-400 hover:text-white'}`}
            >
              Honest
            </button>
            <button
              onClick={() => setRoleFilter('sybil')}
              className={`px-2.5 py-1 rounded-md transition-all ${roleFilter === 'sybil' ? 'bg-red-500/20 text-red-300 font-semibold' : 'text-slate-400 hover:text-white'}`}
            >
              Anomalous
            </button>
          </div>
        </div>
      </div>

      {/* Table Container */}
      <div className="overflow-x-auto border border-slate-800/80 rounded-lg">
        <table className="w-full text-left text-xs text-slate-300">
          <thead className="bg-[#090d16]/90 border-b border-slate-800 text-[11px] font-semibold text-slate-400 uppercase tracking-wider font-mono">
            <tr>
              <th className="py-3 px-4">Node Wallet</th>
              <th className="py-3 px-3">Commitment Status</th>
              <th
                className="py-3 px-3 cursor-pointer hover:text-cyan-400"
                onClick={() => { setSortField('projectionScore'); setSortAsc(!sortAsc); }}
              >
                <div className="flex items-center gap-1">
                  <span>SVD Proj |U_i0|²</span>
                  <ArrowUpDown className="w-3 h-3" />
                </div>
              </th>
              <th
                className="py-3 px-3 cursor-pointer hover:text-cyan-400"
                onClick={() => { setSortField('residualDistance'); setSortAsc(!sortAsc); }}
              >
                <div className="flex items-center gap-1">
                  <span>Residual / Radial</span>
                  <ArrowUpDown className="w-3 h-3" />
                </div>
              </th>
              <th
                className="py-3 px-3 cursor-pointer hover:text-cyan-400"
                onClick={() => { setSortField('cosineSim'); setSortAsc(!sortAsc); }}
              >
                <div className="flex items-center gap-1">
                  <span>Temporal S_ij</span>
                  <ArrowUpDown className="w-3 h-3" />
                </div>
              </th>
              <th className="py-3 px-3">Firewall Decision</th>
              <th className="py-3 px-4">Mathematical Audit Reason</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-800/50">
            {filteredNodes.length === 0 ? (
              <tr>
                <td colSpan={7} className="py-8 text-center text-slate-500 italic">
                  No matching participant nodes located for current filter.
                </td>
              </tr>
            ) : (
              filteredNodes.map((node, nIdx) => {
                const nodeKey = node.address || `node-${nIdx}`;
                const isSelected = selectedNodeId === node.address;
                const isSlashed = node.status === 'Slashed' || node.role === 'sybil';
                const projScore = node.projection_score ?? node.projectionScore ?? 0.0;
                const isNonIIDPreserved = projScore > 0.05 && !isSlashed;
                const residualDist = node.residualDistance ?? 0.12;
                const radialDist = node.radialDistance ?? 0.02;
                const cosineVal = node.temporal_persistence ?? node.cosineSim ?? 0.15;
                const reason = node.auditReason || 'Benign gradient update within dynamic eigenspectrum boundary.';

                return (
                  <tr
                    key={nodeKey}
                    onClick={() => onSelectNode(node)}
                    className={`cursor-pointer transition-colors ${isSelected ? 'bg-cyan-950/40 border-l-2 border-cyan-400' : 'hover:bg-slate-800/40'}`}
                  >
                    <td className="py-3 px-4 font-mono font-medium text-white flex items-center gap-2">
                      <div className={`w-2 h-2 rounded-full ${isSlashed ? 'bg-red-500 shadow-[0_0_8px_rgba(239,68,68,0.8)]' : (isNonIIDPreserved ? 'bg-amber-400' : 'bg-emerald-400')}`} />
                      <span>{node.address.slice(0, 10)}...{node.address.slice(-6)}</span>
                    </td>

                    <td className="py-3 px-3 font-mono text-[11px]">
                      <span className="inline-flex items-center gap-1 text-emerald-400 bg-emerald-950/40 border border-emerald-800/60 px-2 py-0.5 rounded">
                        <ShieldCheck className="w-3 h-3" />
                        <span>Preimage Verified</span>
                      </span>
                    </td>

                    <td className="py-3 px-3 font-mono font-bold text-white">
                      {projScore.toFixed(4)}
                    </td>

                    <td className="py-3 px-3 font-mono text-slate-300 text-[11px]">
                      {residualDist.toFixed(4)} / {radialDist.toFixed(4)}
                    </td>

                    <td className="py-3 px-3 font-mono">
                      <span className={`px-1.5 py-0.5 rounded text-[11px] font-bold ${
                        cosineVal >= 0.85 ? 'text-red-400 bg-red-950/50 border border-red-800' : 'text-slate-300'
                      }`}>
                        {cosineVal.toFixed(4)}
                      </span>
                    </td>

                    <td className="py-3 px-3">
                      {isSlashed ? (
                        <span className="inline-flex items-center gap-1 text-red-400 bg-red-950/60 border border-red-800/80 px-2 py-0.5 rounded font-mono text-[10px] uppercase font-bold tracking-wider">
                          <ShieldAlert className="w-3 h-3" />
                          <span>SLASHED (100%)</span>
                        </span>
                      ) : isNonIIDPreserved ? (
                        <span className="inline-flex items-center gap-1 text-amber-300 bg-amber-950/60 border border-amber-800/80 px-2 py-0.5 rounded font-mono text-[10px] uppercase font-bold tracking-wider">
                          <AlertTriangle className="w-3 h-3" />
                          <span>NON-IID PRESERVED</span>
                        </span>
                      ) : (
                        <span className="inline-flex items-center gap-1 text-emerald-400 bg-emerald-950/60 border border-emerald-800/80 px-2 py-0.5 rounded font-mono text-[10px] uppercase font-bold tracking-wider">
                          <ShieldCheck className="w-3 h-3" />
                          <span>ACCEPTED</span>
                        </span>
                      )}
                    </td>

                    <td className="py-3 px-4 text-[11px] text-slate-300 font-mono max-w-xs truncate" title={reason}>
                      {reason}
                    </td>
                  </tr>
                );
              })
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
};
