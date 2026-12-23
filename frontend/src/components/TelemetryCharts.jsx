import React, { useMemo } from 'react';
import {
  ResponsiveContainer,
  AreaChart,
  Area,
  LineChart,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ReferenceLine,
  Legend,
} from 'recharts';

function CustomTooltip({ active, payload, label }) {
  if (!active || !payload?.length) return null;
  return (
    <div className="rounded-lg border border-slate-700 bg-navy-900/95 px-3 py-2 text-xs shadow-xl backdrop-blur">
      <div className="font-mono text-slate-400 mb-1.5">{label}</div>
      {payload.map((entry) => (
        <div key={entry.dataKey} className="flex items-center justify-between gap-4 py-0.5">
          <span className="flex items-center gap-1.5 text-slate-200">
            <span
              className="w-2 h-2 rounded-full"
              style={{ backgroundColor: entry.color }}
            />
            {entry.name}
          </span>
          <span className="font-mono font-semibold text-white">
            {Number(entry.value).toFixed(entry.dataKey === 'error_rate' ? 2 : 1)}
            {entry.dataKey === 'api_response_time' || entry.dataKey === 'network_latency'
              ? 'ms'
              : '%'}
          </span>
        </div>
      ))}
    </div>
  );
}

export default function TelemetryCharts({ history = [] }) {
  const chartData = useMemo(() => {
    return history.slice(-36).map((pt) => {
      const d = new Date(pt.timestamp);
      const t = Number.isNaN(d.getTime())
        ? ''
        : d.toLocaleTimeString([], { minute: '2-digit', second: '2-digit' });
      return {
        time: t,
        cpu_utilization: pt.metrics?.cpu_utilization ?? 0,
        memory_utilization: pt.metrics?.memory_utilization ?? 0,
        disk_utilization: pt.metrics?.disk_utilization ?? 0,
        api_response_time: pt.metrics?.api_response_time ?? 0,
        error_rate: pt.metrics?.error_rate ?? 0,
        network_latency: pt.metrics?.network_latency ?? 0,
      };
    });
  }, [history]);

  return (
    <div className="grid grid-cols-1 xl:grid-cols-2 gap-4">
      {/* Chart 1: Resource Utilization */}
      <div className="panel rounded-xl p-4">
        <div className="flex items-center justify-between mb-3">
          <div>
            <h3 className="text-sm font-semibold text-white">
              Infrastructure Utilization
            </h3>
            <p className="text-[11px] text-slate-400">
              CPU, Memory & Disk (%) • Warning line at 75%
            </p>
          </div>
          <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-navy-950 text-cyan-300 border border-slate-800">
            REAL-TIME
          </span>
        </div>
        <div className="h-60 w-full">
          <ResponsiveContainer width="100%" height="100%">
            <AreaChart data={chartData} margin={{ top: 8, right: 12, left: -16, bottom: 0 }}>
              <defs>
                <linearGradient id="cpuGrad" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="5%" stopColor="#22d3ee" stopOpacity={0.3} />
                  <stop offset="95%" stopColor="#22d3ee" stopOpacity={0.02} />
                </linearGradient>
                <linearGradient id="memGrad" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="5%" stopColor="#a78bfa" stopOpacity={0.25} />
                  <stop offset="95%" stopColor="#a78bfa" stopOpacity={0.02} />
                </linearGradient>
              </defs>
              <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" vertical={false} />
              <XAxis dataKey="time" stroke="#64748b" tick={{ fontSize: 10 }} minTickGap={22} />
              <YAxis domain={[0, 100]} stroke="#64748b" tick={{ fontSize: 10 }} />
              <Tooltip content={<CustomTooltip />} />
              <Legend wrapperStyle={{ fontSize: '11px', paddingTop: '6px' }} />
              <ReferenceLine y={75} stroke="#f59e0b" strokeDasharray="4 4" strokeOpacity={0.65} />
              <Area
                type="monotone"
                dataKey="cpu_utilization"
                name="CPU"
                stroke="#22d3ee"
                strokeWidth={2}
                fill="url(#cpuGrad)"
                isAnimationActive={false}
              />
              <Area
                type="monotone"
                dataKey="memory_utilization"
                name="Memory"
                stroke="#a78bfa"
                strokeWidth={2}
                fill="url(#memGrad)"
                isAnimationActive={false}
              />
              <Line
                type="monotone"
                dataKey="disk_utilization"
                name="Disk"
                stroke="#34d399"
                strokeWidth={1.75}
                dot={false}
                isAnimationActive={false}
              />
            </AreaChart>
          </ResponsiveContainer>
        </div>
      </div>

      {/* Chart 2: API Latency & Error Rate */}
      <div className="panel rounded-xl p-4">
        <div className="flex items-center justify-between mb-3">
          <div>
            <h3 className="text-sm font-semibold text-white">
              Service Latency & Error Rate
            </h3>
            <p className="text-[11px] text-slate-400">
              API Response Time (ms), Network Latency (ms) & Error Rate (%)
            </p>
          </div>
          <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-navy-950 text-amber-300 border border-slate-800">
            DUAL-AXIS
          </span>
        </div>
        <div className="h-60 w-full">
          <ResponsiveContainer width="100%" height="100%">
            <LineChart data={chartData} margin={{ top: 8, right: 6, left: -10, bottom: 0 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" vertical={false} />
              <XAxis dataKey="time" stroke="#64748b" tick={{ fontSize: 10 }} minTickGap={22} />
              <YAxis yAxisId="ms" stroke="#64748b" tick={{ fontSize: 10 }} />
              <YAxis yAxisId="pct" orientation="right" stroke="#fb7185" tick={{ fontSize: 10 }} />
              <Tooltip content={<CustomTooltip />} />
              <Legend wrapperStyle={{ fontSize: '11px', paddingTop: '6px' }} />
              <ReferenceLine yAxisId="ms" y={1200} stroke="#f43f5e" strokeDasharray="4 4" strokeOpacity={0.55} />
              <Line
                yAxisId="ms"
                type="monotone"
                dataKey="api_response_time"
                name="API Latency"
                stroke="#fbbf24"
                strokeWidth={2.2}
                dot={false}
                isAnimationActive={false}
              />
              <Line
                yAxisId="ms"
                type="monotone"
                dataKey="network_latency"
                name="Net Latency"
                stroke="#38bdf8"
                strokeWidth={1.6}
                dot={false}
                isAnimationActive={false}
              />
              <Line
                yAxisId="pct"
                type="monotone"
                dataKey="error_rate"
                name="Error Rate"
                stroke="#fb7185"
                strokeWidth={2}
                dot={false}
                isAnimationActive={false}
              />
            </LineChart>
          </ResponsiveContainer>
        </div>
      </div>
    </div>
  );
}
