import React, { useState, useEffect } from 'react';
import { 
  Link2, 
  Flame, 
  Coins, 
  ShieldAlert, 
  CheckCircle, 
  ExternalLink, 
  RefreshCw, 
  Server, 
  Layers, 
  Cpu, 
  Clock, 
  FileCode,
  AlertTriangle
} from 'lucide-react';
import { ChainStatus, ChainEventItem } from '../types/telemetry';

export const OnChainLedgerView: React.FC = () => {
  const [status, setStatus] = useState<ChainStatus | null>(null);
  const [events, setEvents] = useState<ChainEventItem[]>([]);
  const [isLoading, setIsLoading] = useState<boolean>(true);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const fetchLedgerData = async () => {
    setIsLoading(true);
    setErrorMsg(null);
    try {
      // 1. Fetch Chain Status
      const statusRes = await fetch('http://127.0.0.1:8000/api/chain/status');
      if (statusRes.ok) {
        const sData: ChainStatus = await statusRes.json();
        setStatus(sData);
      }

      // 2. Fetch Events
      const eventsRes = await fetch('http://127.0.0.1:8000/api/chain/events');
      if (eventsRes.ok) {
        const eData = await eventsRes.json();
        if (eData && Array.isArray(eData.events)) {
          setEvents(eData.events);
        }
      }
    } catch (err: any) {
      console.warn('Failed to fetch chain ledger:', err);
      setErrorMsg('Failed to reach local daemon. Displaying offline contract interfaces.');
    } finally {
      setIsLoading(false);
    }
  };

  useEffect(() => {
    fetchLedgerData();
    const interval = setInterval(fetchLedgerData, 3000);
    return () => clearInterval(interval);
  }, []);

  return (
    <div className="space-y-6">
      {/* Header Banner */}
      <div className="bg-slate-900/90 border border-slate-800 rounded-xl p-6 backdrop-blur shadow-2xl relative overflow-hidden">
        <div className="absolute -top-16 -right-16 w-64 h-64 bg-amber-500/10 rounded-full blur-3xl pointer-events-none" />
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
          <div>
            <div className="flex items-center gap-2 mb-2">
              <Link2 className="w-5 h-5 text-amber-400" />
              <h2 className="text-xl font-bold text-white tracking-wide">
                On-Chain Staking & Slashing Settlement Ledger
              </h2>
              <span className="bg-amber-950/80 border border-amber-800 text-amber-300 text-xs px-2.5 py-0.5 rounded-full font-mono font-medium">
                TIER 2 & 4A CONSENSUS
              </span>
            </div>
            <p className="text-slate-400 text-sm max-w-3xl leading-relaxed">
              Cryptographic settlement layer enforcing EIP-712 fraud proofs, commit-reveal state machines, and 
              economic stake confiscation. Mathematical SVD anomaly reports from Tier 3 verifier daemons trigger 
              trust-minimized slashing, burning 50% of adversarial stake and distributing 50% to verified honest workers.
            </p>
          </div>
          <div className="flex items-center gap-3">
            <button
              onClick={fetchLedgerData}
              className="px-3.5 py-2 bg-slate-800 hover:bg-slate-700 text-slate-200 text-xs font-mono rounded-lg transition-all flex items-center gap-1.5"
            >
              <RefreshCw className={`w-3 h-3 ${isLoading ? 'animate-spin' : ''}`} />
              <span>Refresh Ledger</span>
            </button>
          </div>
        </div>
      </div>

      {/* Contract & Oracle Architecture Grid */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        {/* Network & Verifier Trust Status */}
        <div className="bg-slate-900/90 border border-slate-800 p-5 rounded-xl shadow-lg space-y-3">
          <div className="flex items-center justify-between border-b border-slate-800 pb-2">
            <span className="text-xs font-mono text-slate-400 uppercase">EVM Network State</span>
            <span
              className={`w-2.5 h-2.5 rounded-full ${
                status?.connected ? 'bg-emerald-400 animate-pulse' : 'bg-amber-500'
              }`}
            />
          </div>
          <div className="space-y-2 text-xs font-mono">
            <div className="flex justify-between">
              <span className="text-slate-500">Network:</span>
              <span className="text-white font-semibold">
                {status?.network_name || 'Foundry Anvil Localnet'}
              </span>
            </div>
            <div className="flex justify-between">
              <span className="text-slate-500">Chain ID:</span>
              <span className="text-cyan-400">{status?.chain_id || 31337}</span>
            </div>
            <div className="flex justify-between">
              <span className="text-slate-500">Latest Block:</span>
              <span className="text-emerald-400 font-bold">{status?.block_number || 0}</span>
            </div>
            <div className="flex justify-between">
              <span className="text-slate-500">Execution Mode:</span>
              <span
                className={`font-semibold ${
                  status?.execution_mode === 'LIVE_CHAIN' ? 'text-emerald-400' : 'text-amber-400'
                }`}
              >
                {status?.execution_mode || 'SYNTHETIC_OFFLINE'}
              </span>
            </div>
          </div>
        </div>

        {/* Slashing Economics Model */}
        <div className="bg-slate-900/90 border border-slate-800 p-5 rounded-xl shadow-lg space-y-3">
          <div className="flex items-center justify-between border-b border-slate-800 pb-2">
            <span className="text-xs font-mono text-slate-400 uppercase">Economic Slashing Matrix</span>
            <Flame className="w-4 h-4 text-rose-400" />
          </div>
          <div className="space-y-2 text-xs font-mono">
            <div className="flex items-center justify-between">
              <span className="text-slate-400 flex items-center gap-1.5">
                <Flame className="w-3.5 h-3.5 text-rose-400" />
                Deflationary Burn:
              </span>
              <span className="text-rose-400 font-bold">50.0% Confiscated</span>
            </div>
            <div className="flex items-center justify-between">
              <span className="text-slate-400 flex items-center gap-1.5">
                <Coins className="w-3.5 h-3.5 text-emerald-400" />
                Honest Bounty Pool:
              </span>
              <span className="text-emerald-400 font-bold">50.0% Pro-Rata</span>
            </div>
            <div className="flex items-center justify-between">
              <span className="text-slate-500">Target Gas per Slash:</span>
              <span className="text-slate-300">&lt; 250,000 gas</span>
            </div>
            <div className="text-[11px] text-slate-500 italic pt-1">
              Guarantees economic game-theoretic penalty exceeds malicious gains.
            </div>
          </div>
        </div>

        {/* Authorized Reporter / Trust Model */}
        <div className="bg-slate-900/90 border border-slate-800 p-5 rounded-xl shadow-lg space-y-3">
          <div className="flex items-center justify-between border-b border-slate-800 pb-2">
            <span className="text-xs font-mono text-slate-400 uppercase">Oracle Trust Boundary</span>
            <FileCode className="w-4 h-4 text-blue-400" />
          </div>
          <div className="space-y-1.5 text-xs font-mono">
            <div className="text-slate-500">Authorized Python Reporter:</div>
            <div className="text-blue-300 truncate text-[11px] bg-slate-950 p-1.5 rounded border border-slate-800">
              {status?.reporter_address || '0xf39Fd6e51aad88F6F4ce6aB8827279cffFb92266'}
            </div>
            <div className="text-[11px] text-slate-400 pt-1 leading-relaxed">
              Floating-point SVD is computed off-chain by the Tier 3 daemon; smart contracts 
              cryptographically verify ECDSA digests & dispute nonces.
            </div>
          </div>
        </div>
      </div>

      {/* Contract Addresses Card */}
      <div className="bg-slate-900/90 border border-slate-800 rounded-xl p-5 shadow-lg space-y-3">
        <div className="flex items-center justify-between border-b border-slate-800 pb-3">
          <div className="flex items-center gap-2 text-white font-medium text-sm">
            <Layers className="w-4 h-4 text-cyan-400" />
            Active DeLoRA Solidity Smart Contracts (Foundry Verified)
          </div>
        </div>
        <div className="grid grid-cols-1 md:grid-cols-3 gap-3 font-mono text-xs">
          <div className="bg-slate-950 p-3 rounded-lg border border-slate-800">
            <div className="text-slate-500 text-[10px]">ROUND COORDINATOR</div>
            <div className="text-cyan-400 font-bold truncate mt-1">
              {status?.contracts?.coordinator || '0xc3e53F4d16Ae77Db1c982e75a937B9f60FE63690'}
            </div>
            <div className="text-[10px] text-slate-500 mt-1">Commit-Reveal State Machine</div>
          </div>
          <div className="bg-slate-950 p-3 rounded-lg border border-slate-800">
            <div className="text-slate-500 text-[10px]">SLASHING ENGINE</div>
            <div className="text-rose-400 font-bold truncate mt-1">
              {status?.contracts?.slashing || '0x84eA74d481Ee0A5332c457a4d796187F6Ba67fEB'}
            </div>
            <div className="text-[10px] text-slate-500 mt-1">EIP-712 Fraud Proof Verifier</div>
          </div>
          <div className="bg-slate-950 p-3 rounded-lg border border-slate-800">
            <div className="text-slate-500 text-[10px]">STAKING VAULT (ERC-20)</div>
            <div className="text-amber-400 font-bold truncate mt-1">
              {status?.contracts?.staking || '0x5FbDB2315678afecb367f032d93F642f64180aa3'}
            </div>
            <div className="text-[10px] text-slate-500 mt-1">Collateral Deposit & Bounty Lock</div>
          </div>
        </div>
      </div>

      {/* Real-time On-Chain Event Stream */}
      <div className="bg-slate-900/90 border border-slate-800 rounded-xl p-5 shadow-lg space-y-4">
        <div className="flex items-center justify-between border-b border-slate-800 pb-3">
          <div className="flex items-center gap-2">
            <Clock className="w-4 h-4 text-emerald-400" />
            <span className="text-white font-medium text-sm">
              Live On-Chain Transaction & Slashing Event Log
            </span>
            <span className="text-xs text-slate-500 font-mono">({events.length} transactions)</span>
          </div>
          {events.length > 0 && (
            <span className="text-[11px] text-emerald-400 font-mono flex items-center gap-1">
              <span className="w-2 h-2 rounded-full bg-emerald-400 animate-ping" />
              LIVE STREAM ACTIVE
            </span>
          )}
        </div>

        {events.length === 0 ? (
          <div className="py-12 text-center text-slate-500 space-y-2">
            <Server className="w-8 h-8 mx-auto text-slate-600" />
            <div className="text-xs font-mono">No on-chain slashing events recorded yet.</div>
            <div className="text-[11px] text-slate-500 max-w-sm mx-auto">
              Execute a round with adversarial Sybils enabled in the Detection Lab to witness 
              real-time on-chain slashing and burn events.
            </div>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left border-collapse text-xs font-mono">
              <thead>
                <tr className="border-b border-slate-800 text-slate-400 bg-slate-950/60 uppercase text-[10px]">
                  <th className="py-2.5 px-3">Transaction Hash</th>
                  <th className="py-2.5 px-3">Block #</th>
                  <th className="py-2.5 px-3">Event Type</th>
                  <th className="py-2.5 px-3">Status</th>
                  <th className="py-2.5 px-3">Gas Used</th>
                  <th className="py-2.5 px-3">Event Payload Details</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/60">
                {events.map((evt, idx) => (
                  <tr key={idx} className="hover:bg-slate-800/40 transition-colors">
                    <td className="py-2.5 px-3 text-cyan-400 font-bold truncate max-w-[140px]">
                      {evt.tx_hash}
                    </td>
                    <td className="py-2.5 px-3 text-slate-300">{evt.block_number}</td>
                    <td className="py-2.5 px-3">
                      <span
                        className={`inline-block px-2 py-0.5 rounded text-[10px] ${
                          evt.event_type === 'StakeSlashed'
                            ? 'bg-rose-950/80 border border-rose-800 text-rose-300 font-bold'
                            : 'bg-slate-800 text-slate-300'
                        }`}
                      >
                        {evt.event_type}
                      </span>
                    </td>
                    <td className="py-2.5 px-3">
                      <span className="text-emerald-400 font-medium">{evt.status}</span>
                    </td>
                    <td className="py-2.5 px-3 text-slate-400">{evt.gas_used.toLocaleString()}</td>
                    <td className="py-2.5 px-3 text-slate-300 text-[11px] truncate max-w-xs">
                      {JSON.stringify(evt.details)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
};
