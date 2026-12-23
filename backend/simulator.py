"""Realistic read-only telemetry simulator for SmartOps AI (SIMULATED DATA).

Generates continuous monitoring metrics, structured logs, and system events across
four demonstration scenarios:
  1. cpu_spike       — Runaway background compute job saturating API host CPU
  2. memory_leak     — Unbounded heap growth causing GC pauses in order-service
  3. db_bottleneck   — Lock contention & slow queries on pg-primary
  4. service_failure — Crashloop / upstream outage in payment-gateway

All consumer-facing monitoring access goes through ReadOnlyMonitoringAdapter,
which explicitly rejects any mutating/remediation operation.
"""

from __future__ import annotations

import random
import threading
import uuid
from collections import deque
from datetime import datetime, timedelta, timezone
from typing import Any, Deque, Dict, List, Optional


class ReadOnlyViolationError(PermissionError):
    """Raised if any code attempts a write, restart, or remediation action."""


METRIC_METADATA: Dict[str, Dict[str, Any]] = {
    "cpu_utilization": {
        "label": "CPU Utilization",
        "unit": "%",
        "baseline": 35.0,
        "std": 3.5,
        "min": 0.0,
        "max": 100.0,
    },
    "memory_utilization": {
        "label": "Memory Utilization",
        "unit": "%",
        "baseline": 52.0,
        "std": 2.8,
        "min": 0.0,
        "max": 100.0,
    },
    "disk_utilization": {
        "label": "Disk Utilization",
        "unit": "%",
        "baseline": 44.0,
        "std": 1.8,
        "min": 0.0,
        "max": 100.0,
    },
    "api_response_time": {
        "label": "API Response Time",
        "unit": "ms",
        "baseline": 200.0,
        "std": 22.0,
        "min": 10.0,
        "max": 10000.0,
    },
    "error_rate": {
        "label": "Error Rate",
        "unit": "%",
        "baseline": 0.4,
        "std": 0.14,
        "min": 0.0,
        "max": 100.0,
    },
    "network_latency": {
        "label": "Network Latency",
        "unit": "ms",
        "baseline": 28.0,
        "std": 4.2,
        "min": 1.0,
        "max": 5000.0,
    },
}

SCENARIO_DEFINITIONS: Dict[str, Dict[str, Any]] = {
    "normal": {
        "name": "Normal Operations",
        "description": "Steady baseline production traffic with nominal resource utilization.",
        "primary_component": "cluster-prod-east",
        "targets": {
            "cpu_utilization": 35.0,
            "memory_utilization": 52.0,
            "disk_utilization": 44.0,
            "api_response_time": 200.0,
            "error_rate": 0.4,
            "network_latency": 28.0,
        },
        "noise": {
            "cpu_utilization": 3.0,
            "memory_utilization": 2.0,
            "disk_utilization": 1.2,
            "api_response_time": 20.0,
            "error_rate": 0.12,
            "network_latency": 3.5,
        },
    },
    "cpu_spike": {
        "name": "CPU Spike",
        "description": "Runaway batch compute process saturating CPU on api-node-03.",
        "primary_component": "api-node-03 / batch-worker",
        "targets": {
            "cpu_utilization": 96.0,
            "memory_utilization": 56.5,
            "disk_utilization": 45.2,
            "api_response_time": 2500.0,
            "error_rate": 4.9,
            "network_latency": 36.0,
        },
        "noise": {
            "cpu_utilization": 1.8,
            "memory_utilization": 1.8,
            "disk_utilization": 1.0,
            "api_response_time": 120.0,
            "error_rate": 0.45,
            "network_latency": 4.0,
        },
    },
    "memory_leak": {
        "name": "Memory Leak",
        "description": "Unbounded object retention causing heap pressure and GC pauses in order-service.",
        "primary_component": "order-service-pod-7b",
        "targets": {
            "cpu_utilization": 63.0,
            "memory_utilization": 94.5,
            "disk_utilization": 48.0,
            "api_response_time": 1420.0,
            "error_rate": 3.6,
            "network_latency": 34.0,
        },
        "noise": {
            "cpu_utilization": 3.0,
            "memory_utilization": 1.6,
            "disk_utilization": 1.0,
            "api_response_time": 90.0,
            "error_rate": 0.4,
            "network_latency": 3.5,
        },
    },
    "db_bottleneck": {
        "name": "Database Bottleneck",
        "description": "Long-running unindexed queries saturating disk I/O and pg-primary pool.",
        "primary_component": "pg-primary-db-01",
        "targets": {
            "cpu_utilization": 68.5,
            "memory_utilization": 66.0,
            "disk_utilization": 91.5,
            "api_response_time": 2180.0,
            "error_rate": 6.8,
            "network_latency": 98.0,
        },
        "noise": {
            "cpu_utilization": 3.2,
            "memory_utilization": 2.2,
            "disk_utilization": 1.8,
            "api_response_time": 130.0,
            "error_rate": 0.65,
            "network_latency": 9.0,
        },
    },
    "service_failure": {
        "name": "Service Failure",
        "description": "Upstream payment-gateway crashloop causing HTTP 503 storms and timeouts.",
        "primary_component": "payment-gateway-v2",
        "targets": {
            "cpu_utilization": 18.0,
            "memory_utilization": 41.0,
            "disk_utilization": 44.5,
            "api_response_time": 3400.0,
            "error_rate": 38.5,
            "network_latency": 195.0,
        },
        "noise": {
            "cpu_utilization": 2.5,
            "memory_utilization": 2.0,
            "disk_utilization": 1.0,
            "api_response_time": 180.0,
            "error_rate": 2.4,
            "network_latency": 15.0,
        },
    },
}

SERVICE_TOPOLOGY = [
    {"id": "edge-gateway", "name": "Edge API Gateway", "role": "ingress", "depends_on": ["api-node-03", "order-service-pod-7b", "payment-gateway-v2"]},
    {"id": "api-node-03", "name": "API Node 03 (batch-worker)", "role": "compute", "depends_on": ["pg-primary-db-01"]},
    {"id": "order-service-pod-7b", "name": "Order Service", "role": "microservice", "depends_on": ["pg-primary-db-01", "payment-gateway-v2"]},
    {"id": "payment-gateway-v2", "name": "Payment Gateway v2", "role": "external-proxy", "depends_on": []},
    {"id": "pg-primary-db-01", "name": "PostgreSQL Primary", "role": "database", "depends_on": []},
]


def _utc_iso(dt: Optional[datetime] = None) -> str:
    return (dt or datetime.now(timezone.utc)).isoformat()


class TelemetrySimulator:
    """In-memory simulator for metrics, logs, and events."""

    def __init__(self, history_size: int = 120, seed_points: int = 30) -> None:
        self._lock = threading.Lock()
        self._history_size = history_size
        self._scenario: str = "normal"
        self._running: bool = True
        self._tick_count: int = 0
        self._scenario_started_at: Optional[str] = None
        self._scenario_tick: int = 0

        self._history: Deque[Dict[str, Any]] = deque(maxlen=history_size)
        self._baseline_samples: Dict[str, Deque[float]] = {
            k: deque(maxlen=40) for k in METRIC_METADATA
        }
        self._logs: Deque[Dict[str, Any]] = deque(maxlen=100)
        self._events: Deque[Dict[str, Any]] = deque(maxlen=60)
        self._rng = random.Random(42)

        self._seed_normal_history(seed_points)

    def _clamp(self, metric: str, value: float) -> float:
        meta = METRIC_METADATA[metric]
        return round(max(meta["min"], min(meta["max"], value)), 2)

    def _seed_normal_history(self, count: int) -> None:
        now = datetime.now(timezone.utc)
        spec = SCENARIO_DEFINITIONS["normal"]
        for i in range(count, 0, -1):
            ts = now - timedelta(seconds=i * 2)
            values: Dict[str, float] = {}
            for key, target in spec["targets"].items():
                val = self._clamp(key, target + self._rng.gauss(0, spec["noise"][key]))
                values[key] = val
                self._baseline_samples[key].append(val)
            self._history.append(
                {
                    "timestamp": _utc_iso(ts),
                    "scenario": "normal",
                    "simulated": True,
                    "metrics": values,
                }
            )

        self._append_log(
            level="INFO",
            component="cluster-prod-east",
            message="Health check passed across 5 monitored services. Telemetry ingestion nominal.",
            tags=["health", "baseline"],
            timestamp=_utc_iso(now - timedelta(seconds=12)),
        )
        self._append_log(
            level="INFO",
            component="pg-primary-db-01",
            message="Query execution p95 at 42ms; connection pool usage 18/100.",
            tags=["database", "nominal"],
            timestamp=_utc_iso(now - timedelta(seconds=6)),
        )
        self._append_event(
            event_type="TELEMETRY_STREAM_STARTED",
            severity="INFO",
            component="smartops-observer",
            summary="Read-only monitoring simulator initialized (SIMULATED DATA).",
            timestamp=_utc_iso(now - timedelta(seconds=count * 2)),
        )

    def _append_log(
        self,
        *,
        level: str,
        component: str,
        message: str,
        tags: List[str],
        timestamp: Optional[str] = None,
    ) -> None:
        self._logs.append(
            {
                "id": f"LOG-{uuid.uuid4().hex[:8].upper()}",
                "timestamp": timestamp or _utc_iso(),
                "level": level,
                "component": component,
                "message": message,
                "tags": tags,
                "simulated": True,
            }
        )

    def _append_event(
        self,
        *,
        event_type: str,
        severity: str,
        component: str,
        summary: str,
        timestamp: Optional[str] = None,
    ) -> None:
        self._events.append(
            {
                "id": f"EVT-{uuid.uuid4().hex[:8].upper()}",
                "timestamp": timestamp or _utc_iso(),
                "event_type": event_type,
                "severity": severity,
                "component": component,
                "summary": summary,
                "simulated": True,
            }
        )

    def _emit_scenario_signals(self, scenario: str, immediate: bool = False) -> None:
        ts = _utc_iso()
        if scenario == "cpu_spike":
            self._append_log(
                level="WARN",
                component="api-node-03",
                message="Process batch-worker (pid=4821) consuming 92.4% CPU across 8 threads; run queue depth=29.",
                tags=["cpu", "process", "throttling"],
                timestamp=ts,
            )
            self._append_log(
                level="ERROR",
                component="edge-gateway",
                message="Upstream request latency exceeded SLA threshold (2500ms) waiting for api-node-03 worker.",
                tags=["latency", "cpu", "sla"],
                timestamp=ts,
            )
            self._append_log(
                level="INFO",
                component="api-node-03",
                message="Memory allocation stable at 56.5%; no OOM or disk I/O wait anomalies observed.",
                tags=["memory-stable", "cpu"],
                timestamp=ts,
            )
            if immediate:
                self._append_event(
                    event_type="CPU_THROTTLING_BURST",
                    severity="CRITICAL",
                    component="api-node-03 / batch-worker",
                    summary="CFS CPU quota throttling triggered by batch-worker cron job on api-node-03.",
                    timestamp=ts,
                )
                self._append_event(
                    event_type="LATENCY_SLO_BREACH",
                    severity="HIGH",
                    component="edge-gateway",
                    summary="API p95 response time spiked above 2000ms SLA boundary.",
                    timestamp=ts,
                )
        elif scenario == "memory_leak":
            self._append_log(
                level="WARN",
                component="order-service-pod-7b",
                message="Heap utilization climbed continuously to 94.2% (3.77Gi/4.0Gi); old-gen retained objects growing.",
                tags=["memory", "heap", "leak"],
                timestamp=ts,
            )
            self._append_log(
                level="ERROR",
                component="order-service-pod-7b",
                message="Full GC pause lasted 1180ms; 14 consecutive GC cycles reclaimed <2% heap space.",
                tags=["gc", "memory", "latency"],
                timestamp=ts,
            )
            self._append_log(
                level="ERROR",
                component="order-service-pod-7b",
                message="Cache map 'sessionInvoiceBuffer' reached 1.9M entries with zero eviction events.",
                tags=["memory", "cache", "leak"],
                timestamp=ts,
            )
            if immediate:
                self._append_event(
                    event_type="OOM_RISK_DETECTED",
                    severity="CRITICAL",
                    component="order-service-pod-7b",
                    summary="Container memory approaching cgroup limit (94%+); repeated Full GC stalls detected.",
                    timestamp=ts,
                )
                self._append_event(
                    event_type="GC_OVERHEAD_LIMIT",
                    severity="HIGH",
                    component="order-service-pod-7b",
                    summary="Garbage collection consuming >40% of thread time, elevating API response latency.",
                    timestamp=ts,
                )
        elif scenario == "db_bottleneck":
            self._append_log(
                level="ERROR",
                component="pg-primary-db-01",
                message="Slow query detected (duration=1940ms): sequential scan on shipments_ledger (18.4M rows).",
                tags=["database", "slow-query", "disk"],
                timestamp=ts,
            )
            self._append_log(
                level="ERROR",
                component="pg-primary-db-01",
                message="Connection pool exhausted (100/100 active); 46 client sessions waiting on relation lock.",
                tags=["database", "pool", "lock"],
                timestamp=ts,
            )
            self._append_log(
                level="WARN",
                component="pg-primary-db-01",
                message="Disk I/O utilization reached 91.5% with read queue saturation during temp-file spill.",
                tags=["disk", "io", "database"],
                timestamp=ts,
            )
            if immediate:
                self._append_event(
                    event_type="DB_LOCK_CONTENTION",
                    severity="CRITICAL",
                    component="pg-primary-db-01",
                    summary="Row/table lock wait storm triggered by unindexed analytical query on shipments_ledger.",
                    timestamp=ts,
                )
                self._append_event(
                    event_type="CONNECTION_POOL_EXHAUSTED",
                    severity="CRITICAL",
                    component="pg-primary-db-01",
                    summary="All 100 PostgreSQL connections saturated; upstream API calls queuing.",
                    timestamp=ts,
                )
        elif scenario == "service_failure":
            self._append_log(
                level="ERROR",
                component="payment-gateway-v2",
                message="HTTP 503 Service Unavailable rate surged to 38.5%; connection refused on port 8443.",
                tags=["service", "503", "outage"],
                timestamp=ts,
            )
            self._append_log(
                level="CRITICAL",
                component="payment-gateway-v2",
                message="Readiness probe failed 5 consecutive times; container exited with status 137 / crashloop.",
                tags=["crashloop", "healthcheck", "service"],
                timestamp=ts,
            )
            self._append_log(
                level="ERROR",
                component="edge-gateway",
                message="Circuit breaker OPEN for upstream payment-gateway-v2 after 312 consecutive timeouts.",
                tags=["timeout", "circuit-breaker", "network"],
                timestamp=ts,
            )
            if immediate:
                self._append_event(
                    event_type="SERVICE_CRASHLOOP",
                    severity="CRITICAL",
                    component="payment-gateway-v2",
                    summary="payment-gateway-v2 failing readiness probes; upstream requests timing out.",
                    timestamp=ts,
                )
                self._append_event(
                    event_type="CIRCUIT_BREAKER_OPEN",
                    severity="CRITICAL",
                    component="edge-gateway",
                    summary="Circuit breaker opened to isolate failing upstream payment-gateway-v2.",
                    timestamp=ts,
                )
        else:
            self._append_log(
                level="INFO",
                component="cluster-prod-east",
                message="All core metrics within baseline envelope. Error rate nominal at ~0.4%.",
                tags=["health", "baseline"],
                timestamp=ts,
            )

    def tick(self, force: bool = False) -> Dict[str, Any]:
        """Advance telemetry by one sample."""
        with self._lock:
            if not self._running and not force:
                return dict(self._history[-1])

            self._tick_count += 1
            if self._scenario != "normal":
                self._scenario_tick += 1

            spec = SCENARIO_DEFINITIONS[self._scenario]
            values: Dict[str, float] = {}
            for key, target in spec["targets"].items():
                jitter = self._rng.gauss(0, spec["noise"][key])
                # Slight progressive creep for memory leak so it looks realistic on charts
                if self._scenario == "memory_leak" and key == "memory_utilization":
                    creep = min(2.0, self._scenario_tick * 0.25)
                    val = self._clamp(key, target - 1.5 + creep + jitter * 0.5)
                else:
                    val = self._clamp(key, target + jitter)
                values[key] = val
                if self._scenario == "normal":
                    self._baseline_samples[key].append(val)

            point = {
                "timestamp": _utc_iso(),
                "scenario": self._scenario,
                "simulated": True,
                "metrics": values,
            }
            self._history.append(point)

            if self._scenario != "normal" and self._tick_count % 3 == 0:
                self._emit_scenario_signals(self._scenario, immediate=False)
            elif self._scenario == "normal" and self._tick_count % 8 == 0:
                self._emit_scenario_signals("normal", immediate=False)

            return point

    def set_scenario(self, scenario: str) -> Dict[str, Any]:
        """Switch simulator scenario and immediately emit representative telemetry & logs."""
        if scenario not in SCENARIO_DEFINITIONS:
            raise ValueError(
                f"Unknown scenario '{scenario}'. Valid: {', '.join(SCENARIO_DEFINITIONS.keys())}"
            )
        with self._lock:
            self._scenario = scenario
            self._scenario_tick = 0
            self._scenario_started_at = _utc_iso()
            self._running = True

        # Generate 3 immediate samples for a clear spike transition on the chart
        self._emit_scenario_signals(scenario, immediate=True)
        latest = None
        for _ in range(3):
            latest = self.tick(force=True)
        return {
            "scenario": scenario,
            "definition": SCENARIO_DEFINITIONS[scenario],
            "latest": latest,
        }

    def set_running(self, running: bool) -> Dict[str, Any]:
        with self._lock:
            self._running = bool(running)
            return {"running": self._running, "scenario": self._scenario}

    def reset(self) -> Dict[str, Any]:
        with self._lock:
            self._scenario = "normal"
            self._running = True
            self._tick_count = 0
            self._scenario_tick = 0
            self._scenario_started_at = None
            self._history.clear()
            self._logs.clear()
            self._events.clear()
            for q in self._baseline_samples.values():
                q.clear()
            self._seed_normal_history(30)
            return {"status": "reset", "scenario": "normal", "running": True}

    def get_metrics_history(self, limit: int = 60) -> List[Dict[str, Any]]:
        with self._lock:
            items = list(self._history)
            return items[-limit:]

    def get_baseline_stats(self) -> Dict[str, Dict[str, float]]:
        with self._lock:
            stats: Dict[str, Dict[str, float]] = {}
            for key, meta in METRIC_METADATA.items():
                samples = list(self._baseline_samples[key])
                if len(samples) >= 5:
                    mean = sum(samples) / len(samples)
                    variance = sum((x - mean) ** 2 for x in samples) / len(samples)
                    std = max(meta["std"] * 0.5, variance ** 0.5)
                else:
                    mean = meta["baseline"]
                    std = meta["std"]
                stats[key] = {
                    "mean": round(mean, 2),
                    "std": round(std, 2),
                    "sample_count": len(samples),
                    "unit": meta["unit"],
                    "label": meta["label"],
                }
            return stats

    def get_logs(self, limit: int = 30) -> List[Dict[str, Any]]:
        with self._lock:
            return list(self._logs)[-limit:]

    def get_events(self, limit: int = 20) -> List[Dict[str, Any]]:
        with self._lock:
            return list(self._events)[-limit:]

    def get_state(self) -> Dict[str, Any]:
        with self._lock:
            return {
                "scenario": self._scenario,
                "scenario_name": SCENARIO_DEFINITIONS[self._scenario]["name"],
                "scenario_description": SCENARIO_DEFINITIONS[self._scenario]["description"],
                "primary_component": SCENARIO_DEFINITIONS[self._scenario]["primary_component"],
                "running": self._running,
                "tick_count": self._tick_count,
                "scenario_started_at": self._scenario_started_at,
                "data_source": "SIMULATED DATA",
                "available_scenarios": [
                    {
                        "id": key,
                        "name": spec["name"],
                        "description": spec["description"],
                        "primary_component": spec["primary_component"],
                    }
                    for key, spec in SCENARIO_DEFINITIONS.items()
                ],
            }


class ReadOnlyMonitoringAdapter:
    """Strictly read-only facade over monitored system telemetry.

    Enforces SmartOps AI Level 1 compliance: observation and retrieval ONLY.
    No restarts, shell execution, config edits, or remediation actions exist.
    """

    READ_ONLY = True
    ALLOWED_OPERATIONS = (
        "get_latest_metrics",
        "get_metrics_history",
        "get_baseline_stats",
        "get_logs",
        "get_events",
        "get_topology",
        "get_simulator_state",
    )
    PROHIBITED_OPERATIONS = (
        "restart_service",
        "execute_shell",
        "modify_config",
        "auto_remediate",
        "scale_deployment",
        "write_external_system",
    )

    def __init__(self, simulator: TelemetrySimulator) -> None:
        self._simulator = simulator

    def get_latest_metrics(self) -> Dict[str, Any]:
        history = self._simulator.get_metrics_history(limit=1)
        return history[-1] if history else {"timestamp": _utc_iso(), "scenario": "normal", "simulated": True, "metrics": {}}

    def get_metrics_history(self, limit: int = 60) -> List[Dict[str, Any]]:
        return self._simulator.get_metrics_history(limit=limit)

    def get_baseline_stats(self) -> Dict[str, Dict[str, float]]:
        return self._simulator.get_baseline_stats()

    def get_logs(self, limit: int = 30) -> List[Dict[str, Any]]:
        return self._simulator.get_logs(limit=limit)

    def get_events(self, limit: int = 20) -> List[Dict[str, Any]]:
        return self._simulator.get_events(limit=limit)

    def get_topology(self) -> List[Dict[str, Any]]:
        return list(SERVICE_TOPOLOGY)

    def get_simulator_state(self) -> Dict[str, Any]:
        return self._simulator.get_state()

    def execute_action(self, action_name: str, *_args: Any, **_kwargs: Any) -> None:
        """Explicit security guard blocking any mutating/remediation call."""
        raise ReadOnlyViolationError(
            f"BLOCKED: Operation '{action_name}' is prohibited. "
            "SmartOps AI operates in strictly READ-ONLY mode against monitored systems."
        )

    def get_security_posture(self) -> Dict[str, Any]:
        return {
            "mode": "READ-ONLY",
            "write_access_enabled": False,
            "auto_remediation_enabled": False,
            "shell_execution_enabled": False,
            "allowed_operations": list(self.ALLOWED_OPERATIONS),
            "blocked_operations": list(self.PROHIBITED_OPERATIONS),
        }
