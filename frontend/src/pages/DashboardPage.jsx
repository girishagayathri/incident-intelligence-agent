import React from 'react';
import {
  Cpu,
  MemoryStick,
  Gauge,
  AlertOctagon,
  HardDrive,
  Network,
  AlertTriangle,
  ArrowRight,
  Terminal,
  Activity,
} from 'lucide-react';
import MetricCard from '../components/MetricCard.jsx';
import TelemetryCharts from '../components/TelemetryCharts.jsx';
import AgentWorkflowPanel from '../components/AgentWorkflowPanel.jsx';
import {
  SeverityBadge,
  ConfidenceBadge,
  HealthBadge,
  formatTime,
} from '../components/StatusBadges.jsx';

export default function DashboardPage({
  dashboard,
  onSelectIncident,
  onOpenIncidents,
  onOpenAgents,
}) {
  if (!dashboard) {
    return (
      <div className="panel rounded-xl p-10 text-center text-slate-400">
        Connecting to SmartOps AI telemetry stream…
      </div>
    );
  }

  const metrics = dashboard.latest_metrics || {};
  const baselines = dashboard.baselines || {};
  const comparisons = Object.fromEntries(
    (dashboard.metric_comparisons || []).map((c) => [c.metric, c])
  );
  const recentIncidents = dashboard.recent_incidents || [];
  const recentLogs = dashboard.recent_logs || [];
  const health = dashboard.system_health || { status: 'UNKNOWN', score: 0 };

  return (
    <div className="space-y-4">
      {/* Top Status KPI Summary Bar */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <div className="panel rounded-xl p-4 flex items-center justify-between">
          <div>
            <div className="text-xs font-medium text-slate-400">
              Overall System Health
            </div>
            <div className="mt-2 flex items-center gap-3">
              <HealthBadge status={health.status} />
              <span className="font-mono text-sm text-slate-300">
                Score {health.score}/100
              </span>
            </div>
          </div>
          <Activity className="w-8 h-8 text-cyan-400/50" />
        </div>

        <div className="panel rounded-xl p-4 flex items-center justify-between">
          <div>
            <div className="text-xs font-medium text-slate-400">
              Recorded Incidents
            </div>
            <div className="mt-1.5 flex items-baseline gap-2">
              <span className="text-3xl font-extrabold font-mono text-white">
                {dashboard.active_incident_count ?? 0}
              </span>
              <span className="text-xs text-slate-400">diagnosed in store</span>
            </div>
          </div>
          <AlertTriangle className="w-8 h-8 text-amber-400/55" />
        </div>

        <div
          className={`panel rounded-xl p-4 flex items-center justify-between ${
            (dashboard.critical_anomaly_count || 0) > 0
              ? 'border-rose-500/50 glow-red'
              : ''
          }`}
        >
          <div>
            <div className="text-xs font-medium text-slate-400">
              Live Critical Anomalies
            </div>
            <div className="mt-1.5 flex items-baseline gap-2">
              <span
                className={`text-3xl font-extrabold font-mono ${
                  (dashboard.critical_anomaly_count || 0) > 0
                    ? 'text-rose-400'
                    : 'text-emerald-400'
                }`}
              >
                {dashboard.critical_anomaly_count ?? 0}
              </span>
              <span className="text-xs text-slate-400">
                ({dashboard.anomaly_count ?? 0} total anomalous signals)
              </span>
            </div>
          </div>
          <AlertOctagon
            className={`w-8 h-8 ${
              (dashboard.critical_anomaly_count || 0) > 0
                ? 'text-rose-400'
                : 'text-emerald-400/50'
            }`}
          />
        </div>
      </div>

      {/* 4 Primary Metric Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4">
        <MetricCard
          label="CPU Utilization"
          value={metrics.cpu_utilization}
          unit="%"
          baseline={baselines.cpu_utilization?.mean}
          comparison={comparisons.cpu_utilization}
          icon={Cpu}
          accentColor="cyan"
          maxScale={100}
        />
        <MetricCard
          label="Memory Utilization"
          value={metrics.memory_utilization}
          unit="%"
          baseline={baselines.memory_utilization?.mean}
          comparison={comparisons.memory_utilization}
          icon={MemoryStick}
          accentColor="purple"
          maxScale={100}
        />
        <MetricCard
          label="API Response Time"
          value={metrics.api_response_time}
          unit="ms"
          baseline={baselines.api_response_time?.mean}
          comparison={comparisons.api_response_time}
          icon={Gauge}
          accentColor="amber"
          maxScale={3600}
        />
        <MetricCard
          label="Error Rate"
          value={metrics.error_rate}
          unit="%"
          baseline={baselines.error_rate?.mean}
          comparison={comparisons.error_rate}
          icon={AlertOctagon}
          accentColor="rose"
          maxScale={45}
        />
      </div>

      {/* Secondary Signal Strip: Disk & Network */}
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
        <MetricCard
          label="Disk Utilization"
          value={metrics.disk_utilization}
          unit="%"
          baseline={baselines.disk_utilization?.mean}
          comparison={comparisons.disk_utilization}
          icon={HardDrive}
          accentColor="emerald"
          maxScale={100}
        />
        <MetricCard
          label="Network Latency"
          value={metrics.network_latency}
          unit="ms"
          baseline={baselines.network_latency?.mean}
          comparison={comparisons.network_latency}
          icon={Network}
          accentColor="cyan"
          maxScale={250}
        />
      </div>

      {/* Real-time Telemetry Charts */}
      <TelemetryCharts history={dashboard.metrics_history || []} />

      {/* Five-Agent Workflow Status */}
      <AgentWorkflowPanel
        agentsState={dashboard.agents}
        compact
        onOpenAgents={onOpenAgents}
      />

      {/* Recent Incidents + Live Logs */}
      <div className="grid grid-cols-1 xl:grid-cols-5 gap-4">
        {/* Recent Incidents */}
        <div className="xl:col-span-3 panel rounded-xl p-4">
          <div className="flex items-center justify-between mb-3">
            <div>
              <h3 className="text-sm font-semibold text-white">Recent Incidents</h3>
              <p className="text-[11px] text-slate-400">
                Click any incident to inspect full Root Cause Diagnosis & evidence
              </p>
            </div>
            <button
              onClick={onOpenIncidents}
              className="text-xs font-medium text-cyan-300 hover:text-cyan-200 flex items-center gap-1"
            >
              View all <ArrowRight className="w-3.5 h-3.5" />
            </button>
          </div>

          {recentIncidents.length === 0 ? (
            <div className="rounded-lg border border-dashed border-slate-700/80 bg-navy-950/50 p-8 text-center">
              <p className="text-sm text-slate-300 font-medium">
                No incidents recorded yet
              </p>
              <p className="text-xs text-slate-500 mt-1">
                Click <span className="text-cyan-300 font-semibold">TRIGGER DEMO INCIDENT</span> above to run the full end-to-end detection & root cause diagnosis pipeline.
              </p>
            </div>
          ) : (
            <div className="space-y-2">
              {recentIncidents.slice(0, 5).map((inc) => (
                <button
                  key={inc.id}
                  onClick={() => onSelectIncident(inc.id)}
                  className="w-full text-left rounded-lg border border-slate-800/90 hover:border-cyan-500/40 bg-navy-950/60 hover:bg-navy-800/60 p-3 transition"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <span className="font-mono text-xs font-bold text-cyan-300">
                        {inc.id}
                      </span>
                      <SeverityBadge severity={inc.severity} />
                      <span className="text-xs font-semibold text-white">
                        {inc.title}
                      </span>
                    </div>
                    <ConfidenceBadge
                      score={inc.confidence_score}
                      level={inc.confidence_level}
                    />
                  </div>
                  <div className="mt-1.5 flex flex-wrap items-center justify-between gap-2 text-[11px] text-slate-400">
                    <span>
                      Component:{' '}
                      <span className="font-mono text-slate-300">
                        {inc.affected_component}
                      </span>{' '}
                      • {inc.expected_value} →{' '}
                      <span className="text-rose-300 font-mono font-semibold">
                        {inc.actual_value}
                      </span>
                    </span>
                    <span className="font-mono">{formatTime(inc.timestamp)}</span>
                  </div>
                </button>
              ))}
            </div>
          )}
        </div>

        {/* Live Telemetry Log Stream */}
        <div className="xl:col-span-2 panel rounded-xl p-4 flex flex-col">
          <div className="flex items-center justify-between mb-3">
            <div className="flex items-center gap-2">
              <Terminal className="w-4 h-4 text-cyan-400" />
              <h3 className="text-sm font-semibold text-white">
                Observed Log Stream
              </h3>
            </div>
            <span className="text-[10px] font-mono text-slate-500">
              READ-ONLY TAIL
            </span>
          </div>
          <div className="space-y-1.5 overflow-y-auto max-h-72 pr-1 font-mono text-[11px]">
            {[...recentLogs].reverse().map((log) => {
              const lvlCls =
                log.level === 'CRITICAL'
                  ? 'text-rose-400'
                  : log.level === 'ERROR'
                  ? 'text-orange-400'
                  : log.level === 'WARN'
                  ? 'text-amber-300'
                  : 'text-emerald-400';
              return (
                <div
                  key={log.id}
                  className="rounded border border-slate-800/70 bg-navy-950/75 px-2.5 py-2 leading-snug"
                >
                  <div className="flex items-center justify-between gap-2 text-[10px] mb-0.5">
                    <span className={`font-bold ${lvlCls}`}>
                      [{log.level}] {log.component}
                    </span>
                    <span className="text-slate-500">
                      {formatTime(log.timestamp)}
                    </span>
                  </div>
                  <div className="text-slate-300">{log.message}</div>
                </div>
              );
            })}
          </div>
        </div>
      </div>
    </div>
  );
}
