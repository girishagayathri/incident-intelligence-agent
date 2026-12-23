import React, { useMemo, useState } from 'react';
import { Search, ArrowRight, AlertTriangle } from 'lucide-react';
import {
  SeverityBadge,
  ConfidenceBadge,
  formatDateTime,
} from '../components/StatusBadges.jsx';

export default function IncidentsPage({ incidents = [], onSelectIncident, onTriggerDemo }) {
  const [query, setQuery] = useState('');
  const [severityFilter, setSeverityFilter] = useState('ALL');

  const filtered = useMemo(() => {
    return incidents.filter((inc) => {
      if (severityFilter !== 'ALL' && inc.severity !== severityFilter) return false;
      if (!query.trim()) return true;
      const q = query.toLowerCase();
      return (
        inc.id?.toLowerCase().includes(q) ||
        inc.title?.toLowerCase().includes(q) ||
        inc.affected_component?.toLowerCase().includes(q) ||
        inc.root_cause_summary?.toLowerCase().includes(q)
      );
    });
  }, [incidents, query, severityFilter]);

  return (
    <div className="space-y-4">
      <div className="panel rounded-xl p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h2 className="text-lg font-bold text-white flex items-center gap-2">
            <AlertTriangle className="w-5 h-5 text-amber-400" />
            Detected Incidents
          </h2>
          <p className="text-xs text-slate-400 mt-0.5">
            Every incident includes evidence-backed root cause diagnosis and confidence scoring.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div className="relative">
            <Search className="w-3.5 h-3.5 text-slate-500 absolute left-2.5 top-1/2 -translate-y-1/2" />
            <input
              type="text"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Search ID, title, component..."
              className="pl-8 pr-3 py-1.5 rounded-lg bg-navy-950 border border-slate-700/80 text-xs text-slate-200 placeholder-slate-500 focus:outline-none focus:border-cyan-500/50"
            />
          </div>
          {['ALL', 'CRITICAL', 'HIGH', 'MEDIUM'].map((sev) => (
            <button
              key={sev}
              onClick={() => setSeverityFilter(sev)}
              className={`px-2.5 py-1.5 rounded-lg text-[11px] font-semibold border transition ${
                severityFilter === sev
                  ? 'bg-cyan-500/15 text-cyan-300 border-cyan-500/40'
                  : 'bg-navy-950 text-slate-400 border-slate-800 hover:border-slate-600'
              }`}
            >
              {sev}
            </button>
          ))}
        </div>
      </div>

      <div className="panel rounded-xl overflow-hidden">
        {filtered.length === 0 ? (
          <div className="p-12 text-center">
            <p className="text-sm font-medium text-slate-300">
              No matching incidents found.
            </p>
            <p className="text-xs text-slate-500 mt-1 mb-4">
              Trigger a demo incident or switch to a fault scenario to observe automatic detection & RCA.
            </p>
            <button
              onClick={onTriggerDemo}
              className="px-4 py-2 rounded-lg bg-cyan-500 hover:bg-cyan-400 text-navy-950 text-xs font-bold"
            >
              Trigger Demo Incident
            </button>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left border-collapse text-xs">
              <thead>
                <tr className="border-b border-slate-800 bg-navy-950/70 text-[10px] uppercase tracking-wider text-slate-400">
                  <th className="py-3 px-4 font-semibold">Incident ID</th>
                  <th className="py-3 px-4 font-semibold">Severity</th>
                  <th className="py-3 px-4 font-semibold">Title</th>
                  <th className="py-3 px-4 font-semibold">Affected Component</th>
                  <th className="py-3 px-4 font-semibold">Detection Timestamp</th>
                  <th className="py-3 px-4 font-semibold">Status</th>
                  <th className="py-3 px-4 font-semibold">Confidence</th>
                  <th className="py-3 px-4 font-semibold text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70">
                {filtered.map((inc) => (
                  <tr
                    key={inc.id}
                    onClick={() => onSelectIncident(inc.id)}
                    className="hover:bg-navy-800/50 cursor-pointer transition-colors"
                  >
                    <td className="py-3 px-4 font-mono font-bold text-cyan-300 whitespace-nowrap">
                      {inc.id}
                    </td>
                    <td className="py-3 px-4 whitespace-nowrap">
                      <SeverityBadge severity={inc.severity} />
                    </td>
                    <td className="py-3 px-4">
                      <div className="font-semibold text-white">{inc.title}</div>
                      <div className="text-[11px] text-slate-400 font-mono mt-0.5">
                        {inc.expected_value} → {inc.actual_value} ({inc.deviation})
                      </div>
                    </td>
                    <td className="py-3 px-4 font-mono text-slate-300 whitespace-nowrap">
                      {inc.affected_component}
                    </td>
                    <td className="py-3 px-4 font-mono text-slate-400 whitespace-nowrap">
                      {formatDateTime(inc.timestamp)}
                    </td>
                    <td className="py-3 px-4 whitespace-nowrap">
                      <span
                        className={`inline-flex px-2 py-0.5 rounded-full text-[10px] font-semibold border ${
                          inc.status === 'DIAGNOSED'
                            ? 'bg-emerald-500/15 text-emerald-300 border-emerald-500/35'
                            : 'bg-amber-500/15 text-amber-300 border-amber-500/35'
                        }`}
                      >
                        {inc.status}
                      </span>
                    </td>
                    <td className="py-3 px-4 whitespace-nowrap">
                      <ConfidenceBadge
                        score={inc.confidence_score}
                        level={inc.confidence_level}
                      />
                    </td>
                    <td className="py-3 px-4 text-right whitespace-nowrap">
                      <span className="inline-flex items-center gap-1 text-cyan-300 font-medium">
                        Diagnose <ArrowRight className="w-3.5 h-3.5" />
                      </span>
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
}
