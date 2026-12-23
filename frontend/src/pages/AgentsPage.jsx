import React, { useState } from 'react';
import { ShieldCheck, Lock, CheckCircle2, XCircle } from 'lucide-react';
import AgentWorkflowPanel from '../components/AgentWorkflowPanel.jsx';
import { api } from '../services/api.js';

export default function AgentsPage({ dashboard }) {
  const [guardTest, setGuardTest] = useState(null);
  const [testing, setTesting] = useState(false);

  const handleTestReadOnly = async () => {
    setTesting(true);
    try {
      const res = await api.testReadOnlyGuard();
      setGuardTest(res);
    } catch (err) {
      setGuardTest({ blocked: true, message: err.message });
    } finally {
      setTesting(false);
    }
  };

  const agents = dashboard?.agents?.agents || [];
  const posture = dashboard?.security_posture || {};

  return (
    <div className="space-y-4">
      <AgentWorkflowPanel agentsState={dashboard?.agents} />

      {/* Structured Agent Outputs */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        {agents.map((a) => (
          <div key={a.id} className="panel rounded-xl p-4 space-y-2">
            <div className="flex items-center justify-between gap-2">
              <div>
                <h4 className="text-sm font-bold text-white">{a.name}</h4>
                <div className="text-[11px] text-cyan-300/80">{a.role}</div>
              </div>
              <span className="font-mono text-[10px] px-2 py-0.5 rounded bg-navy-950 border border-slate-700 text-slate-300 uppercase">
                {a.status} • {a.duration_ms}ms
              </span>
            </div>
            <p className="text-xs text-slate-300">{a.last_result}</p>
            <pre className="rounded-lg bg-navy-950 border border-slate-800 p-2.5 text-[11px] font-mono text-cyan-200/90 overflow-x-auto">
              {JSON.stringify(a.output_summary || {}, null, 2)}
            </pre>
          </div>
        ))}
      </div>

      {/* Read-Only Security Verification Panel */}
      <div className="panel rounded-xl p-5 border border-emerald-500/30">
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
          <div className="space-y-1">
            <h3 className="text-base font-bold text-white flex items-center gap-2">
              <ShieldCheck className="w-5 h-5 text-emerald-400" />
              Read-Only Security Enforcement
            </h3>
            <p className="text-xs text-slate-400">
              SmartOps AI Level 1 enforces strict read-only telemetry access. All mutating, restart, shell, and auto-remediation operations are blocked in code.
            </p>
          </div>
          <button
            onClick={handleTestReadOnly}
            disabled={testing}
            className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-emerald-500/15 hover:bg-emerald-500/25 text-emerald-200 border border-emerald-500/40 text-xs font-bold transition shrink-0"
          >
            <Lock className="w-3.5 h-3.5" />
            {testing ? 'Testing Guard…' : 'Test Blocked Restart Action'}
          </button>
        </div>

        {guardTest && (
          <div className="mt-3 rounded-lg bg-navy-950 border border-emerald-500/40 p-3 text-xs font-mono text-emerald-300">
            {guardTest.blocked ? '✔ GUARD VERIFIED: ' : '✖ UNEXPECTED: '}
            {guardTest.message}
          </div>
        )}

        <div className="grid grid-cols-1 md:grid-cols-2 gap-4 mt-4 text-xs">
          <div className="rounded-lg bg-navy-950/75 border border-slate-800 p-3">
            <div className="text-[10px] font-bold uppercase tracking-wider text-emerald-400 mb-2">
              Allowed Operations (Read-Only)
            </div>
            <ul className="space-y-1 font-mono text-[11px] text-slate-300">
              {(posture.allowed_operations || []).map((op) => (
                <li key={op} className="flex items-center gap-2">
                  <CheckCircle2 className="w-3 h-3 text-emerald-400" /> {op}
                </li>
              ))}
            </ul>
          </div>

          <div className="rounded-lg bg-navy-950/75 border border-slate-800 p-3">
            <div className="text-[10px] font-bold uppercase tracking-wider text-rose-400 mb-2">
              Prohibited Operations (Blocked)
            </div>
            <ul className="space-y-1 font-mono text-[11px] text-slate-300">
              {(posture.blocked_operations || []).map((op) => (
                <li key={op} className="flex items-center gap-2">
                  <XCircle className="w-3 h-3 text-rose-400" /> {op}
                </li>
              ))}
            </ul>
          </div>
        </div>
      </div>
    </div>
  );
}
