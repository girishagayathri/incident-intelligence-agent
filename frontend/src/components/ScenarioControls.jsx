import React from 'react';
import {
  Zap,
  Play,
  Pause,
  RotateCcw,
  Cpu,
  MemoryStick,
  Database,
  ServerCrash,
  CheckCircle2,
  Loader2,
} from 'lucide-react';

const SCENARIO_BUTTONS = [
  { id: 'normal', label: 'Normal', icon: CheckCircle2 },
  { id: 'cpu_spike', label: 'CPU Spike', icon: Cpu },
  { id: 'memory_leak', label: 'Memory Leak', icon: MemoryStick },
  { id: 'db_bottleneck', label: 'DB Bottleneck', icon: Database },
  { id: 'service_failure', label: 'Service Failure', icon: ServerCrash },
];

export default function ScenarioControls({
  currentScenario = 'normal',
  isRunning = true,
  busy = false,
  onTriggerDemo,
  onSelectScenario,
  onToggleRun,
  onReset,
}) {
  return (
    <div className="panel rounded-xl p-3 flex flex-col xl:flex-row xl:items-center justify-between gap-2.5 border border-cyan-500/20">
      {/* Left: Prominent Demo CTA */}
      <div className="flex flex-wrap items-center gap-2 shrink-0">
        <button
          onClick={onTriggerDemo}
          disabled={busy}
          className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-gradient-to-r from-cyan-400 to-blue-500 hover:from-cyan-300 hover:to-blue-400 text-navy-950 font-extrabold text-[11px] tracking-wider shadow-lg shadow-cyan-500/25 transition disabled:opacity-60 whitespace-nowrap"
        >
          {busy ? (
            <Loader2 className="w-3.5 h-3.5 animate-spin" />
          ) : (
            <Zap className="w-3.5 h-3.5 fill-navy-950" />
          )}
          TRIGGER DEMO INCIDENT
        </button>

        <button
          onClick={onToggleRun}
          disabled={busy}
          className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg text-[11px] font-semibold bg-navy-800 hover:bg-navy-700 text-slate-200 border border-slate-700/80 transition disabled:opacity-60 whitespace-nowrap"
          title={isRunning ? 'Pause simulator stream' : 'Resume simulator stream'}
        >
          {isRunning ? <Pause className="w-3.5 h-3.5 text-amber-300" /> : <Play className="w-3.5 h-3.5 text-emerald-300" />}
          {isRunning ? 'Pause' : 'Start'}
        </button>

        <button
          onClick={onReset}
          disabled={busy}
          className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg text-[11px] font-semibold bg-navy-800 hover:bg-navy-700 text-slate-200 border border-slate-700/80 transition disabled:opacity-60 whitespace-nowrap"
          title="Reset simulator back to normal baseline"
        >
          <RotateCcw className="w-3.5 h-3.5 text-slate-300" />
          Reset
        </button>
      </div>

      {/* Right: Scenario Selector */}
      <div className="flex flex-wrap items-center gap-1.5">
        <span className="text-[10px] font-semibold uppercase tracking-widest text-slate-500 mr-0.5">
          Scenario:
        </span>
        {SCENARIO_BUTTONS.map((sc) => {
          const Icon = sc.icon;
          const active = currentScenario === sc.id;
          return (
            <button
              key={sc.id}
              onClick={() => onSelectScenario(sc.id)}
              disabled={busy}
              className={`inline-flex items-center gap-1 px-2 py-1.5 rounded-lg text-[11px] font-medium border transition disabled:opacity-60 whitespace-nowrap ${
                active
                  ? sc.id === 'normal'
                    ? 'bg-emerald-500/15 text-emerald-300 border-emerald-500/40'
                    : 'bg-rose-500/15 text-rose-200 border-rose-500/45'
                  : 'bg-navy-950/60 text-slate-400 hover:text-slate-100 border-slate-800 hover:border-slate-600'
              }`}
            >
              <Icon className="w-3.5 h-3.5" />
              {sc.label}
            </button>
          );
        })}
      </div>
    </div>
  );
}
