import React from 'react';
import {
  Eye,
  Radar,
  SearchCode,
  BrainCircuit,
  FileText,
  ArrowRight,
  CheckCircle2,
  Clock3,
  SkipForward,
  AlertCircle,
} from 'lucide-react';

const AGENT_ICONS = {
  observer: Eye,
  detection: Radar,
  investigation: SearchCode,
  root_cause: BrainCircuit,
  reporting: FileText,
};

const STATUS_STYLE = {
  completed: {
    ring: 'border-emerald-500/40 bg-emerald-500/5',
    badge: 'bg-emerald-500/15 text-emerald-300 border-emerald-500/35',
    icon: CheckCircle2,
  },
  running: {
    ring: 'border-cyan-400/60 bg-cyan-500/10',
    badge: 'bg-cyan-500/20 text-cyan-200 border-cyan-400/40',
    icon: Clock3,
  },
  skipped: {
    ring: 'border-slate-700/80 bg-navy-900/60',
    badge: 'bg-slate-700/40 text-slate-300 border-slate-600/40',
    icon: SkipForward,
  },
  error: {
    ring: 'border-rose-500/50 bg-rose-500/10',
    badge: 'bg-rose-500/20 text-rose-300 border-rose-500/40',
    icon: AlertCircle,
  },
  idle: {
    ring: 'border-slate-800 bg-navy-900/60',
    badge: 'bg-slate-800 text-slate-400 border-slate-700',
    icon: Clock3,
  },
};

export default function AgentWorkflowPanel({ agentsState, compact = false, onOpenAgents }) {
  const agents = agentsState?.agents || [];

  return (
    <div className="panel rounded-xl p-4">
      <div className="flex flex-wrap items-center justify-between gap-2 mb-4">
        <div>
          <h3 className="text-sm font-semibold text-white">
            Five-Agent Investigation Pipeline
          </h3>
          <p className="text-[11px] text-slate-400">
            Sequential autonomous workflow • Run #{agentsState?.run_count ?? 0}
            {agentsState?.last_incident_id ? ` • Last incident: ${agentsState.last_incident_id}` : ''}
          </p>
        </div>
        {compact && onOpenAgents && (
          <button
            onClick={onOpenAgents}
            className="text-xs font-medium text-cyan-300 hover:text-cyan-200 flex items-center gap-1"
          >
            Inspect details <ArrowRight className="w-3.5 h-3.5" />
          </button>
        )}
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-5 gap-3">
        {agents.map((agent, idx) => {
          const Icon = AGENT_ICONS[agent.id] || Eye;
          const st = STATUS_STYLE[agent.status] || STATUS_STYLE.idle;
          const StatusIcon = st.icon;
          return (
            <div
              key={agent.id}
              className={`relative rounded-xl border p-3.5 flex flex-col gap-2 transition-colors ${st.ring}`}
            >
              <div className="flex items-start justify-between gap-2">
                <div className="flex items-center gap-2">
                  <div className="w-8 h-8 rounded-lg bg-navy-950 border border-slate-700/80 flex items-center justify-center text-cyan-300">
                    <Icon className="w-4 h-4" />
                  </div>
                  <div className="text-[10px] font-mono text-slate-500">
                    STEP {idx + 1}
                  </div>
                </div>
                <span
                  className={`inline-flex items-center gap-1 px-1.5 py-0.5 rounded-full text-[10px] font-semibold border uppercase ${st.badge}`}
                >
                  <StatusIcon className="w-2.5 h-2.5" />
                  {agent.status}
                </span>
              </div>

              <div>
                <div className="text-xs font-bold text-white leading-tight">
                  {agent.name}
                </div>
                <div className="text-[10px] text-cyan-300/80 mt-0.5">
                  {agent.current_task}
                </div>
              </div>

              <p className="text-[11px] text-slate-300 leading-relaxed flex-1">
                {agent.last_result}
              </p>

              <div className="flex items-center justify-between text-[10px] font-mono text-slate-500 pt-1.5 border-t border-slate-800/70">
                <span>{agent.duration_ms ? `${agent.duration_ms.toFixed(1)} ms` : '0.0 ms'}</span>
                <span>READ-ONLY</span>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
