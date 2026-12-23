# SmartOps AI — System Architecture

## 1. Design Goals (Level 1 MVP)

SmartOps AI satisfies **IITM FedEx SMART Center Hackathon — Level 1 (Detection & Root Cause Diagnosis)** with three strict engineering guarantees:

1. **Read-Only by Construction**: Monitoring access flows solely through `ReadOnlyMonitoringAdapter`. No shell execution, restart, config edit, or remediation methods exist against monitored infrastructure.
2. **Evidence-Grounded Diagnosis (No Hallucinated Scores)**: Anomaly detection is performed purely in Python (thresholds, Z-scores, rate-of-change, correlation, optional IsolationForest). Confidence scores are computed from a documented 5-factor formula summing to 100 points.
3. **Sequential Five-Agent Pipeline**: Five logically separate Python agent classes pass structured context sequentially and expose live execution telemetry to the frontend.

## 2. End-to-End Architecture

```
+-------------------------------------------------------------------------+
|                    React + Vite + Tailwind Dashboard                    |
|   Overview  |  Incidents  |  Root Cause Detail  |  Agents & Security    |
+--------------------------------+----------------------------------------+
                                 | REST (/api/*) + WebSocket (/ws/telemetry)
                                 v
+-------------------------------------------------------------------------+
|                        FastAPI Backend (main.py)                        |
|  SQLite IncidentStore (smartops.db)  |  CORS  |  Background Tick Loop   |
+--------------------------------+----------------------------------------+
                                 |
                                 v
+-------------------------------------------------------------------------+
|                 Sequential Agent Orchestrator (agents.py)               |
|                                                                         |
|  1. ObserverAgent      --> ReadOnlyMonitoringAdapter (read-only facade) |
|  2. DetectionAgent     --> AnomalyDetector (detector.py)                |
|  3. InvestigationAgent --> Metric/Log/Event/Topology Correlator         |
|  4. RootCauseAgent     --> RootCauseInvestigator (investigator.py)      |
|                            + confidence.py (5-factor scoring formula)   |
|                            + Optional Gemini API summary enrichment     |
|  5. ReportingAgent     --> Final IncidentDiagnosisReport + Timeline     |
+--------------------------------+----------------------------------------+
                                 | (strictly read-only calls)
                                 v
+-------------------------------------------------------------------------+
|             Telemetry Simulator (simulator.py — SIMULATED DATA)         |
|  6 Metrics: CPU, Memory, Disk, API Latency, Error Rate, Network Latency |
|  Scenarios: normal, cpu_spike, memory_leak, db_bottleneck, service_fail |
+-------------------------------------------------------------------------+
```

## 3. Data Flow

1. `TelemetrySimulator` produces continuous metric points, structured logs, and system events every 2 seconds.
2. When a scenario or `POST /api/demo/trigger` runs, the simulator transitions cleanly and generates spike samples + corroborating logs/events.
3. `AgentOrchestrator.run_pipeline()` executes all five agents in sequence, persisting the final incident and diagnosis report to SQLite.
4. Connected browsers receive real-time snapshots over WebSocket (`/ws/telemetry`) with automatic REST polling fallback (`/api/dashboard`).

## 4. Confidence Scoring Model

| Factor | Max Points | Signal |
|---|---:|---|
| Metric Deviation Strength | 25 | Peak absolute Z-score across anomalous metrics |
| Cross-Metric Correlation | 25 | Fraction of hypothesis metric signature confirmed |
| Log & Event Corroboration | 25 | Matching logs (weighted by ERROR/CRITICAL) and events |
| Data Completeness | 15 | Fraction of 6 core signals present and finite |
| Hypothesis Separation | 10 | Margin between top hypothesis and runner-up |

**Uncertainty Gate**: If data completeness < 50%, zero anomalies are detected, or total confidence < 40%, the diagnosis is explicitly marked `LOW (UNCERTAIN)`.

## 5. Read-Only Security Boundary

`ReadOnlyMonitoringAdapter` exposes only:
- `get_latest_metrics`
- `get_metrics_history`
- `get_baseline_stats`
- `get_logs`
- `get_events`
- `get_topology`
- `get_simulator_state`

Any attempt to invoke mutating actions through `execute_action(...)` raises `ReadOnlyViolationError`.
