import React from 'react';
import { ArrowUpRight, ArrowDownRight, Minus } from 'lucide-react';

export default function MetricCard({
  label,
  value,
  unit,
  baseline,
  comparison,
  icon: Icon,
  accentColor = 'cyan',
  maxScale = 100,
}) {
  const status = comparison?.status || 'NORMAL';
  const pctChange = comparison?.pct_change;
  const isAnomaly = status === 'ANOMALOUS';
  const isElevated = status === 'ELEVATED';

  const borderClass = isAnomaly
    ? 'border-rose-500/50 glow-red'
    : isElevated
    ? 'border-amber-500/40'
    : 'border-slate-800/90';

  const accentIcon = {
    cyan: 'text-cyan-400 bg-cyan-500/10 border-cyan-500/20',
    purple: 'text-violet-400 bg-violet-500/10 border-violet-500/20',
    amber: 'text-amber-400 bg-amber-500/10 border-amber-500/20',
    rose: 'text-rose-400 bg-rose-500/10 border-rose-500/20',
    emerald: 'text-emerald-400 bg-emerald-500/10 border-emerald-500/20',
  }[accentColor] || 'text-cyan-400 bg-cyan-500/10 border-cyan-500/20';

  const barColor = isAnomaly
    ? 'bg-rose-500'
    : isElevated
    ? 'bg-amber-400'
    : accentColor === 'purple'
    ? 'bg-violet-400'
    : accentColor === 'amber'
    ? 'bg-amber-400'
    : accentColor === 'rose'
    ? 'bg-rose-400'
    : 'bg-cyan-400';

  const barPct =
    value !== undefined && value !== null
      ? Math.max(2, Math.min(100, (Number(value) / maxScale) * 100))
      : 0;

  return (
    <div className={`panel panel-hover rounded-xl p-4 border ${borderClass}`}>
      <div className="flex items-start justify-between gap-2">
        <div>
          <div className="text-xs font-medium text-slate-400 tracking-wide">
            {label}
          </div>
          <div className="mt-2 flex items-baseline gap-1.5">
            <span className="text-2xl font-bold font-mono tracking-tight text-white">
              {value !== undefined && value !== null ? Number(value).toFixed(unit === '%' && Number(value) < 10 ? 2 : 1) : '—'}
            </span>
            <span className="text-xs font-mono text-slate-400">{unit}</span>
          </div>
        </div>
        <div className={`p-2 rounded-lg border ${accentIcon}`}>
          {Icon && <Icon className="w-4 h-4" />}
        </div>
      </div>

      {/* Progress Bar */}
      <div className="mt-3 h-1.5 w-full rounded-full bg-navy-950 overflow-hidden">
        <div
          className={`h-full rounded-full transition-all duration-300 ${barColor}`}
          style={{ width: `${barPct}%` }}
        />
      </div>

      {/* Footer comparison */}
      <div className="mt-2.5 flex items-center justify-between text-[11px]">
        <span className="text-slate-500 font-mono">
          Baseline: {baseline !== undefined ? `${Number(baseline).toFixed(unit === '%' && baseline < 10 ? 2 : 0)}${unit}` : '—'}
        </span>
        {pctChange !== undefined && pctChange !== null ? (
          <span
            className={`inline-flex items-center gap-0.5 font-mono font-semibold ${
              isAnomaly
                ? 'text-rose-300'
                : isElevated
                ? 'text-amber-300'
                : Math.abs(pctChange) > 20
                ? 'text-slate-300'
                : 'text-emerald-400'
            }`}
          >
            {pctChange > 5 ? (
              <ArrowUpRight className="w-3 h-3" />
            ) : pctChange < -5 ? (
              <ArrowDownRight className="w-3 h-3" />
            ) : (
              <Minus className="w-3 h-3" />
            )}
            {pctChange > 0 ? '+' : ''}
            {pctChange.toFixed(0)}%
          </span>
        ) : (
          <span className="text-slate-600">—</span>
        )}
      </div>
    </div>
  );
}
