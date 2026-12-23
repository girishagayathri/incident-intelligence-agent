import React from 'react';
import {
  ArrowLeft,
  ShieldCheck,
  CheckCircle2,
  AlertTriangle,
  Sparkles,
  Activity,
  FileText,
  GitBranch,
  Clock,
  Eye,
} from 'lucide-react';
import {
  ResponsiveContainer,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  CartesianGrid,
  Legend,
} from 'recharts';
import {
  SeverityBadge,
  ConfidenceBadge,
  ReadOnlyBadge,
  formatDateTime,
} from '../components/StatusBadges.jsx';

const EVIDENCE_BADGE = {
  metric: 'bg-cyan-500/15 text-cyan-300 border-cyan-500/35',
  correlation: 'bg-violet-500/15 text-violet-300 border-violet-500/35',
  log: 'bg-amber-500/15 text-amber-300 border-amber-500/35',
  event: 'bg-rose-500/15 text-rose-300 border-rose-500/35',
};

export default function IncidentDetailPage({ data, loading, onBack }) {
  if (loading) {
    return (
      <div className="panel rounded-xl p-10 text-center text-slate-400">
        Loading Root Cause Diagnosis report…
      </div>
    );
  }
  if (!data?.incident || !data?.diagnosis) {
    return (
      <div className="panel rounded-xl p-10 text-center space-y-3">
        <p className="text-slate-300">Incident diagnosis not found.</p>
        <button
          onClick={onBack}
          className="px-3 py-1.5 rounded-lg bg-navy-800 text-cyan-300 text-xs font-semibold"
        >
          Back to Incidents
        </button>
      </div>
    );
  }

  const { incident, diagnosis } = data;
  const conf = diagnosis.confidence || {};
  const breakdown = conf.breakdown || [];
  const comparisons = diagnosis.metric_comparisons || [];

  // Normalize metric comparison chart data (% change relative to baseline)
  const barData = comparisons
    .filter((c) => c.actual_value !== null && c.expected_value > 0)
    .map((c) => ({
      name: c.label.replace(' Utilization', '').replace(' Response Time', ' Lat'),
      Baseline: 100,
      Current: Math.round((c.actual_value / c.expected_value) * 100),
      actualLabel: `${c.actual_value}${c.unit}`,
      baselineLabel: `${c.expected_value}${c.unit}`,
    }));

  return (
    <div className="space-y-4">
      {/* Back button */}
      <button
        onClick={onBack}
        className="inline-flex items-center gap-1.5 text-xs font-medium text-slate-400 hover:text-cyan-300 transition"
      >
        <ArrowLeft className="w-3.5 h-3.5" /> Back to Incidents
      </button>

      {/* Header Banner */}
      <div className="panel rounded-xl p-5 border border-rose-500/30">
        <div className="flex flex-col lg:flex-row lg:items-start justify-between gap-4">
          <div className="space-y-2">
            <div className="flex flex-wrap items-center gap-2">
              <span className="font-mono text-sm font-bold text-cyan-300">
                {incident.id}
              </span>
              <SeverityBadge severity={incident.severity} />
              <ReadOnlyBadge compact />
              <span className="text-[11px] font-mono px-2 py-0.5 rounded bg-navy-950 text-slate-400 border border-slate-800">
                {diagnosis.analysis_mode === 'gemini+deterministic'
                  ? 'GEMINI + DETERMINISTIC'
                  : 'DETERMINISTIC ENGINE'}
              </span>
            </div>
            <h1 className="text-xl font-extrabold text-white">
              {incident.title}
            </h1>
            <div className="flex flex-wrap items-center gap-x-5 gap-y-1 text-xs text-slate-400">
              <span>
                Affected Component:{' '}
                <span className="font-mono text-slate-200 font-semibold">
                  {diagnosis.affected_component}
                </span>
              </span>
              <span>
                Detected:{' '}
                <span className="font-mono text-slate-200">
                  {formatDateTime(incident.timestamp)}
                </span>
              </span>
              <span>
                Primary Deviation:{' '}
                <span className="font-mono text-rose-300 font-semibold">
                  {incident.expected_value} → {incident.actual_value} ({incident.deviation})
                </span>
              </span>
            </div>
          </div>

          {/* Confidence Summary Card */}
          <div className="rounded-xl bg-navy-950/90 border border-slate-700/80 p-4 min-w-[210px]">
            <div className="text-[10px] uppercase tracking-widest text-slate-400 font-semibold">
              Diagnosis Confidence
            </div>
            <div className="mt-2 flex items-baseline gap-2">
              <span className="text-3xl font-extrabold font-mono text-white">
                {conf.score?.toFixed(1)}%
              </span>
            </div>
            <div className="mt-1.5">
              <ConfidenceBadge score={conf.score} level={conf.level} />
            </div>
            <div className="mt-2.5 h-2 rounded-full bg-navy-800 overflow-hidden">
              <div
                className={`h-full rounded-full ${
                  conf.score >= 80
                    ? 'bg-emerald-400'
                    : conf.score >= 60
                    ? 'bg-cyan-400'
                    : conf.score >= 40
                    ? 'bg-amber-400'
                    : 'bg-rose-400'
                }`}
                style={{ width: `${Math.min(100, conf.score || 0)}%` }}
              />
            </div>
          </div>
        </div>

        {/* Uncertainty Banner if flagged */}
        {conf.is_uncertain && (
          <div className="mt-4 rounded-lg border border-amber-500/40 bg-amber-500/10 p-3 flex items-start gap-2.5 text-xs text-amber-200">
            <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5 text-amber-300" />
            <div>
              <div className="font-bold">Uncertain Diagnosis Flagged</div>
              <ul className="mt-1 list-disc list-inside space-y-0.5 text-amber-100/90">
                {(conf.uncertainty_reasons || []).map((r, i) => (
                  <li key={i}>{r}</li>
                ))}
              </ul>
            </div>
          </div>
        )}
      </div>

      {/* Primary Root Cause Callout */}
      <div className="panel rounded-xl p-5 border border-cyan-500/30">
        <div className="flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-cyan-300 mb-2">
          <Sparkles className="w-4 h-4" />
          Most Probable Root Cause
        </div>
        <p className="text-base font-semibold text-white leading-relaxed">
          {diagnosis.root_cause}
        </p>
        {diagnosis.ai_summary && (
          <div className="mt-3 rounded-lg bg-cyan-500/10 border border-cyan-500/25 p-3 text-xs text-cyan-100">
            <span className="font-bold uppercase text-[10px] tracking-wider text-cyan-300 mr-2">
              Gemini Summary
            </span>
            {diagnosis.ai_summary}
          </div>
        )}

        {/* What / Where / Why */}
        <div className="grid grid-cols-1 md:grid-cols-3 gap-3 mt-4">
          <div className="rounded-lg bg-navy-950/75 border border-slate-800 p-3.5">
            <div className="text-[10px] font-bold uppercase tracking-widest text-slate-400 mb-1">
              What Happened?
            </div>
            <p className="text-xs text-slate-200 leading-relaxed">
              {diagnosis.what_happened}
            </p>
          </div>
          <div className="rounded-lg bg-navy-950/75 border border-slate-800 p-3.5">
            <div className="text-[10px] font-bold uppercase tracking-widest text-slate-400 mb-1">
              Where Did It Happen?
            </div>
            <p className="text-xs text-slate-200 leading-relaxed">
              {diagnosis.where_it_happened}
            </p>
          </div>
          <div className="rounded-lg bg-navy-950/75 border border-slate-800 p-3.5">
            <div className="text-[10px] font-bold uppercase tracking-widest text-slate-400 mb-1">
              Why Did It Happen?
            </div>
            <p className="text-xs text-slate-200 leading-relaxed">
              {diagnosis.why_it_happened}
            </p>
          </div>
        </div>
      </div>

      {/* Supporting Evidence + Confidence Breakdown */}
      <div className="grid grid-cols-1 xl:grid-cols-5 gap-4">
        <div className="xl:col-span-3 panel rounded-xl p-4">
          <h3 className="text-sm font-semibold text-white flex items-center gap-2 mb-3">
            <FileText className="w-4 h-4 text-cyan-400" />
            Supporting Evidence ({(diagnosis.supporting_evidence || []).length})
          </h3>
          <div className="space-y-2">
            {(diagnosis.supporting_evidence || []).map((ev, idx) => (
              <div
                key={idx}
                className="rounded-lg border border-slate-800 bg-navy-950/65 p-3 flex items-start gap-3"
              >
                <span
                  className={`shrink-0 px-2 py-0.5 rounded text-[10px] font-bold uppercase border ${
                    EVIDENCE_BADGE[ev.type] || EVIDENCE_BADGE.metric
                  }`}
                >
                  {ev.type}
                </span>
                <div className="text-xs leading-relaxed">
                  <div className="font-semibold text-white">{ev.title}</div>
                  <div className="text-slate-300 mt-0.5">{ev.detail}</div>
                </div>
              </div>
            ))}
          </div>
        </div>

        <div className="xl:col-span-2 panel rounded-xl p-4 flex flex-col">
          <h3 className="text-sm font-semibold text-white flex items-center gap-2 mb-1">
            <ShieldCheck className="w-4 h-4 text-emerald-400" />
            Confidence Score Explanation
          </h3>
          <p className="text-[11px] font-mono text-slate-400 mb-3">
            {conf.formula}
          </p>
          <div className="space-y-3 flex-1">
            {breakdown.map((b) => {
              const pct = b.max_points > 0 ? (b.points / b.max_points) * 100 : 0;
              return (
                <div key={b.factor}>
                  <div className="flex items-center justify-between text-xs mb-1">
                    <span className="font-medium text-slate-200">{b.factor}</span>
                    <span className="font-mono font-bold text-cyan-300">
                      {b.points.toFixed(1)} / {b.max_points}
                    </span>
                  </div>
                  <div className="h-2 rounded-full bg-navy-950 overflow-hidden">
                    <div
                      className="h-full rounded-full bg-gradient-to-r from-cyan-500 to-emerald-400"
                      style={{ width: `${Math.min(100, pct)}%` }}
                    />
                  </div>
                  <div className="text-[11px] text-slate-400 mt-1">{b.detail}</div>
                </div>
              );
            })}
          </div>
        </div>
      </div>

      {/* Metric Comparison Chart & Table */}
      <div className="grid grid-cols-1 xl:grid-cols-2 gap-4">
        <div className="panel rounded-xl p-4">
          <h3 className="text-sm font-semibold text-white flex items-center gap-2 mb-1">
            <Activity className="w-4 h-4 text-amber-400" />
            Baseline vs Current (% of Expected)
          </h3>
          <p className="text-[11px] text-slate-400 mb-3">
            100% represents normal historical baseline
          </p>
          <div className="h-60 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={barData} margin={{ top: 8, right: 12, left: -10, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" vertical={false} />
                <XAxis dataKey="name" stroke="#64748b" tick={{ fontSize: 10 }} />
                <YAxis stroke="#64748b" tick={{ fontSize: 10 }} />
                <Tooltip
                  contentStyle={{
                    backgroundColor: '#090f1f',
                    borderColor: '#334155',
                    fontSize: '12px',
                  }}
                />
                <Legend wrapperStyle={{ fontSize: '11px' }} />
                <Bar dataKey="Baseline" fill="#334155" radius={[4, 4, 0, 0]} />
                <Bar dataKey="Current" fill="#fb7185" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="panel rounded-xl p-4 overflow-x-auto">
          <h3 className="text-sm font-semibold text-white mb-3">
            Metric Comparison Table
          </h3>
          <table className="w-full text-left text-xs border-collapse">
            <thead>
              <tr className="border-b border-slate-800 text-[10px] uppercase text-slate-400">
                <th className="py-2 pr-2">Metric</th>
                <th className="py-2 px-2">Baseline</th>
                <th className="py-2 px-2">Actual</th>
                <th className="py-2 px-2">Z-Score</th>
                <th className="py-2 pl-2 text-right">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70 font-mono">
              {comparisons.map((c) => (
                <tr key={c.metric}>
                  <td className="py-2 pr-2 font-sans text-slate-200">{c.label}</td>
                  <td className="py-2 px-2 text-slate-400">
                    {c.expected_value}
                    {c.unit}
                  </td>
                  <td className="py-2 px-2 text-white font-semibold">
                    {c.actual_value !== null ? `${c.actual_value}${c.unit}` : 'MISSING'}
                  </td>
                  <td className="py-2 px-2 text-slate-300">
                    {c.z_score !== null ? c.z_score.toFixed(1) : '—'}
                  </td>
                  <td className="py-2 pl-2 text-right">
                    <span
                      className={`px-1.5 py-0.5 rounded text-[10px] font-bold ${
                        c.status === 'ANOMALOUS'
                          ? 'bg-rose-500/20 text-rose-300'
                          : c.status === 'ELEVATED'
                          ? 'bg-amber-500/20 text-amber-300'
                          : c.status === 'MISSING'
                          ? 'bg-slate-700 text-slate-300'
                          : 'bg-emerald-500/15 text-emerald-300'
                      }`}
                    >
                      {c.status}
                    </span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* Investigation Timeline + Alternative Hypotheses */}
      <div className="grid grid-cols-1 xl:grid-cols-2 gap-4">
        <div className="panel rounded-xl p-4">
          <h3 className="text-sm font-semibold text-white flex items-center gap-2 mb-4">
            <Clock className="w-4 h-4 text-cyan-400" />
            Investigation Timeline
          </h3>
          <ol className="relative border-l border-slate-700 ml-2.5 space-y-4">
            {(diagnosis.investigation_timeline || []).map((item) => (
              <li key={item.step} className="ml-5">
                <span className="absolute -left-2.5 w-5 h-5 rounded-full bg-navy-900 border border-cyan-400/70 flex items-center justify-center text-[10px] font-mono font-bold text-cyan-300">
                  {item.step}
                </span>
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="text-xs font-bold text-white">{item.title}</div>
                  <div className="text-[10px] font-mono text-slate-500">
                    {formatDateTime(item.timestamp)}
                  </div>
                </div>
                <div className="text-[10px] text-cyan-300/80 font-medium mt-0.5">
                  {item.agent}
                </div>
                <p className="text-xs text-slate-300 mt-1">{item.detail}</p>
              </li>
            ))}
          </ol>
        </div>

        <div className="space-y-4">
          <div className="panel rounded-xl p-4">
            <h3 className="text-sm font-semibold text-white flex items-center gap-2 mb-3">
              <GitBranch className="w-4 h-4 text-violet-400" />
              Alternative Hypotheses Considered
            </h3>
            <div className="space-y-2.5">
              {(diagnosis.alternative_hypotheses || []).map((alt) => (
                <div
                  key={alt.id}
                  className="rounded-lg border border-slate-800 bg-navy-950/65 p-3"
                >
                  <div className="flex items-center justify-between gap-2">
                    <div className="text-xs font-semibold text-slate-100">
                      {alt.title}
                    </div>
                    <span className="font-mono text-[11px] text-slate-400">
                      {alt.likelihood_score}% match
                    </span>
                  </div>
                  <div className="text-[11px] text-slate-400 mt-1">
                    {alt.reason_less_likely}
                  </div>
                </div>
              ))}
            </div>
          </div>

          <div className="panel rounded-xl p-4 border border-emerald-500/25">
            <h3 className="text-sm font-semibold text-white flex items-center gap-2 mb-2">
              <Eye className="w-4 h-4 text-emerald-400" />
              Suggested Read-Only Next Checks
            </h3>
            <p className="text-[11px] text-slate-400 mb-2.5">
              Informational only — SmartOps AI performs zero automated changes or remediation.
            </p>
            <ul className="space-y-1.5 text-xs text-slate-200">
              {(diagnosis.read_only_next_checks || []).map((chk, idx) => (
                <li key={idx} className="flex items-start gap-2">
                  <CheckCircle2 className="w-3.5 h-3.5 text-emerald-400 shrink-0 mt-0.5" />
                  <span>{chk}</span>
                </li>
              ))}
            </ul>
          </div>
        </div>
      </div>

      {/* Agent Execution Results */}
      <div className="panel rounded-xl p-4">
        <h3 className="text-sm font-semibold text-white mb-3">
          Agent Execution Results
        </h3>
        <div className="grid grid-cols-1 md:grid-cols-5 gap-3">
          {(diagnosis.agent_results || []).map((a) => (
            <div
              key={a.id}
              className="rounded-lg border border-slate-800 bg-navy-950/70 p-3 text-xs"
            >
              <div className="font-bold text-white">{a.name}</div>
              <div className="text-[10px] font-mono text-emerald-400 mt-0.5 uppercase">
                {a.status} • {a.duration_ms}ms
              </div>
              <p className="text-[11px] text-slate-300 mt-1.5">{a.last_result}</p>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
