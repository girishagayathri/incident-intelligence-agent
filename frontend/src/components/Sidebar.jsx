import React from 'react';
import {
  LayoutDashboard,
  AlertTriangle,
  Bot,
  ShieldCheck,
  Activity,
} from 'lucide-react';
import { ReadOnlyBadge, SimulatedBadge } from './StatusBadges.jsx';

const NAV_ITEMS = [
  { id: 'dashboard', label: 'Overview', icon: LayoutDashboard },
  { id: 'incidents', label: 'Incidents', icon: AlertTriangle, showCount: true },
  { id: 'agents', label: 'Agent Workflow', icon: Bot },
];

export default function Sidebar({
  activeTab,
  onNavigate,
  incidentCount = 0,
  wsConnected = false,
  systemHealth,
}) {
  return (
    <aside className="w-64 shrink-0 bg-navy-900/95 border-r border-slate-800/80 flex flex-col min-h-screen sticky top-0 h-screen">
      {/* Branding */}
      <div className="px-5 py-5 border-b border-slate-800/80">
        <div className="flex items-center gap-3">
          <div className="w-10 h-10 rounded-xl bg-gradient-to-br from-cyan-400 to-blue-600 flex items-center justify-center shadow-lg shadow-cyan-500/20">
            <Activity className="w-5 h-5 text-navy-950 stroke-[2.5]" />
          </div>
          <div>
            <div className="text-base font-extrabold tracking-tight text-white">
              SmartOps <span className="text-cyan-400">AI</span>
            </div>
            <div className="text-[10px] font-medium uppercase tracking-widest text-slate-400">
              Observe. Investigate. Diagnose.
            </div>
          </div>
        </div>
        <div className="mt-3 text-[10px] text-slate-500 font-medium">
          IITM FedEx SMART Center • Level 1 MVP
        </div>
      </div>

      {/* Navigation */}
      <nav className="flex-1 px-3 py-4 space-y-1">
        <div className="px-3 mb-2 text-[10px] font-semibold uppercase tracking-widest text-slate-500">
          Observability
        </div>
        {NAV_ITEMS.map((item) => {
          const Icon = item.icon;
          const isActive =
            activeTab === item.id ||
            (item.id === 'incidents' && activeTab === 'incident-detail');
          return (
            <button
              key={item.id}
              onClick={() => onNavigate(item.id)}
              className={`w-full flex items-center justify-between px-3 py-2.5 rounded-lg text-sm font-medium transition-colors ${
                isActive
                  ? 'bg-cyan-500/15 text-cyan-300 border border-cyan-500/30'
                  : 'text-slate-400 hover:text-slate-100 hover:bg-navy-800/70 border border-transparent'
              }`}
            >
              <span className="flex items-center gap-2.5">
                <Icon className="w-4 h-4" />
                {item.label}
              </span>
              {item.showCount && incidentCount > 0 && (
                <span className="px-1.5 py-0.5 text-[10px] font-bold font-mono rounded-full bg-rose-500/20 text-rose-300 border border-rose-500/35">
                  {incidentCount}
                </span>
              )}
            </button>
          );
        })}
      </nav>

      {/* Bottom Posture Panel */}
      <div className="p-4 border-t border-slate-800/80 space-y-2.5 bg-navy-950/60">
        <div className="flex items-center justify-between text-xs">
          <span className="text-slate-400">Live Stream</span>
          <span className="inline-flex items-center gap-1.5 font-mono text-[11px]">
            <span
              className={`w-2 h-2 rounded-full ${
                wsConnected ? 'bg-emerald-400 animate-pulse' : 'bg-amber-400'
              }`}
            />
            <span className={wsConnected ? 'text-emerald-300' : 'text-amber-300'}>
              {wsConnected ? 'WS LIVE' : 'REST POLL'}
            </span>
          </span>
        </div>
        <div className="flex items-center justify-between text-xs">
          <span className="text-slate-400">Health Score</span>
          <span className="font-mono font-bold text-slate-200">
            {systemHealth?.score ?? '—'}/100
          </span>
        </div>
        <div className="pt-1 flex flex-col gap-1.5">
          <ReadOnlyBadge compact />
          <SimulatedBadge compact />
        </div>
        <div className="flex items-center gap-1.5 text-[10px] text-slate-500 pt-1">
          <ShieldCheck className="w-3 h-3 text-emerald-500" />
          Zero automated remediation enabled
        </div>
      </div>
    </aside>
  );
}
