"""SmartOps AI — FastAPI Backend Server (Level 1: Detection & Root Cause Diagnosis).

Exposes REST APIs + optional WebSocket telemetry stream for the React dashboard.
Strictly READ-ONLY against monitored systems. Simulation controls mutate only the
internal telemetry simulator (marked SIMULATED DATA).
"""

from __future__ import annotations

import asyncio
import json
import os
import sqlite3
import threading
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Set

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from agents import AgentOrchestrator
from detector import AnomalyDetector, SKLEARN_AVAILABLE
from investigator import RootCauseInvestigator
from simulator import (
    METRIC_METADATA,
    ReadOnlyMonitoringAdapter,
    ReadOnlyViolationError,
    SCENARIO_DEFINITIONS,
    TelemetrySimulator,
)


def _utc_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class IncidentStore:
    """Lightweight SQLite store for incidents and diagnoses."""

    def __init__(self, db_path: Optional[str] = None) -> None:
        self._lock = threading.Lock()
        default_path = str(Path(__file__).resolve().parent / "smartops.db")
        self._db_path = db_path or os.getenv("SMARTOPS_DB_PATH", default_path)
        self._conn = sqlite3.connect(self._db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self) -> None:
        with self._lock:
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS incidents (
                    id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    severity TEXT NOT NULL,
                    affected_metric TEXT NOT NULL,
                    affected_component TEXT NOT NULL,
                    expected_value TEXT NOT NULL,
                    actual_value TEXT NOT NULL,
                    deviation TEXT NOT NULL,
                    timestamp TEXT NOT NULL,
                    status TEXT NOT NULL,
                    confidence_score REAL,
                    confidence_level TEXT,
                    payload_json TEXT NOT NULL,
                    diagnosis_json TEXT NOT NULL
                )
                """
            )
            self._conn.commit()

    def next_seq(self) -> int:
        with self._lock:
            row = self._conn.execute("SELECT COUNT(*) AS cnt FROM incidents").fetchone()
            return int(row["cnt"]) + 1 if row else 1

    def save(self, incident: Dict[str, Any], diagnosis: Dict[str, Any]) -> None:
        with self._lock:
            self._conn.execute(
                """
                INSERT OR REPLACE INTO incidents (
                    id, title, severity, affected_metric, affected_component,
                    expected_value, actual_value, deviation, timestamp, status,
                    confidence_score, confidence_level, payload_json, diagnosis_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    incident["id"],
                    incident["title"],
                    incident["severity"],
                    incident["affected_metric"],
                    incident["affected_component"],
                    incident["expected_value"],
                    incident["actual_value"],
                    incident["deviation"],
                    incident["timestamp"],
                    incident["status"],
                    incident.get("confidence_score"),
                    incident.get("confidence_level"),
                    json.dumps(incident),
                    json.dumps(diagnosis),
                ),
            )
            self._conn.commit()

    def list_incidents(self, limit: int = 50) -> List[Dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT payload_json FROM incidents ORDER BY timestamp DESC LIMIT ?",
                (limit,),
            ).fetchall()
            return [json.loads(r["payload_json"]) for r in rows]

    def get_incident(self, incident_id: str) -> Optional[Dict[str, Any]]:
        with self._lock:
            row = self._conn.execute(
                "SELECT payload_json FROM incidents WHERE id = ?",
                (incident_id,),
            ).fetchone()
            return json.loads(row["payload_json"]) if row else None

    def get_diagnosis(self, incident_id: str) -> Optional[Dict[str, Any]]:
        with self._lock:
            row = self._conn.execute(
                "SELECT diagnosis_json FROM incidents WHERE id = ?",
                (incident_id,),
            ).fetchone()
            return json.loads(row["diagnosis_json"]) if row else None

    def clear(self) -> None:
        with self._lock:
            self._conn.execute("DELETE FROM incidents")
            self._conn.commit()


# Core runtime objects
simulator = TelemetrySimulator(history_size=120, seed_points=30)
read_only_adapter = ReadOnlyMonitoringAdapter(simulator)
detector = AnomalyDetector()
investigator = RootCauseInvestigator()
orchestrator = AgentOrchestrator(read_only_adapter, detector, investigator)
incident_store = IncidentStore()

ws_clients: Set[WebSocket] = set()
_last_auto_incident_scenario: Optional[str] = None
_last_auto_incident_tick: int = -10


class ScenarioRequest(BaseModel):
    scenario: str = Field(
        ...,
        description="Scenario ID: normal, cpu_spike, memory_leak, db_bottleneck, or service_failure",
    )
    auto_investigate: bool = True


class SimulationControlRequest(BaseModel):
    action: str = Field(..., description="'start' or 'pause'")


class ResetRequest(BaseModel):
    clear_incidents: bool = Field(default=False)


def _compute_system_health(latest_metrics: Dict[str, Any], anomaly_report: Dict[str, Any]) -> Dict[str, Any]:
    if not latest_metrics:
        return {"status": "UNKNOWN", "score": 0, "color": "amber"}
    if anomaly_report["critical_count"] > 0:
        return {"status": "CRITICAL", "score": max(18, 52 - anomaly_report["critical_count"] * 12), "color": "red"}
    if anomaly_report["anomaly_count"] > 0:
        return {"status": "DEGRADED", "score": max(55, 82 - anomaly_report["anomaly_count"] * 8), "color": "amber"}
    return {"status": "HEALTHY", "score": 98, "color": "green"}


def _build_dashboard_payload() -> Dict[str, Any]:
    latest = read_only_adapter.get_latest_metrics()
    history = read_only_adapter.get_metrics_history(limit=40)
    baselines = read_only_adapter.get_baseline_stats()
    anomaly_report = detector.analyze(
        current_metrics=latest.get("metrics", {}),
        baseline_stats=baselines,
        history=history,
        timestamp=latest.get("timestamp"),
        incident_seq=incident_store.next_seq(),
    )
    incidents = incident_store.list_incidents(limit=25)
    critical_incidents = sum(1 for i in incidents if i.get("severity") == "CRITICAL")
    health = _compute_system_health(latest.get("metrics", {}), anomaly_report)

    return {
        "timestamp": _utc_iso(),
        "data_source": "SIMULATED DATA",
        "read_only": True,
        "security_posture": read_only_adapter.get_security_posture(),
        "system_health": health,
        "active_incident_count": len(incidents),
        "critical_anomaly_count": anomaly_report["critical_count"],
        "critical_incident_count": critical_incidents,
        "anomaly_count": anomaly_report["anomaly_count"],
        "latest_metrics": latest.get("metrics", {}),
        "metric_metadata": METRIC_METADATA,
        "baselines": baselines,
        "metric_comparisons": anomaly_report["metric_comparisons"],
        "metrics_history": history,
        "recent_incidents": incidents[:10],
        "recent_logs": read_only_adapter.get_logs(limit=15),
        "recent_events": read_only_adapter.get_events(limit=10),
        "topology": read_only_adapter.get_topology(),
        "agents": orchestrator.get_statuses(),
        "simulator": read_only_adapter.get_simulator_state(),
        "capabilities": {
            "sklearn_isolation_forest": SKLEARN_AVAILABLE,
            "gemini_api_configured": bool(os.getenv("GEMINI_API_KEY", "").strip()),
            "websocket_enabled": True,
            "persistence": "sqlite",
        },
    }


def _execute_investigation_and_persist() -> Dict[str, Any]:
    seq = incident_store.next_seq()
    result = orchestrator.run_pipeline(incident_seq=seq)
    if result["incident"] and result["diagnosis"]:
        incident_store.save(result["incident"], result["diagnosis"])
    return result


async def _broadcast_snapshot() -> None:
    if not ws_clients:
        return
    payload = _build_dashboard_payload()
    dead: List[WebSocket] = []
    for ws in list(ws_clients):
        try:
            await ws.send_json(payload)
        except Exception:
            dead.append(ws)
    for ws in dead:
        ws_clients.discard(ws)


async def _telemetry_loop() -> None:
    while True:
        await asyncio.sleep(2.0)
        try:
            state = simulator.get_state()
            if state["running"]:
                simulator.tick()
                await _broadcast_snapshot()
        except asyncio.CancelledError:
            break
        except Exception:
            continue


@asynccontextmanager
async def lifespan(_app: FastAPI):
    # Run initial baseline observer pass so agent workflow starts populated
    orchestrator.run_pipeline(incident_seq=incident_store.next_seq())
    task = asyncio.create_task(_telemetry_loop())
    try:
        yield
    finally:
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass


app = FastAPI(
    title="SmartOps AI API",
    description="Level 1 MVP — Observe. Investigate. Diagnose. (Strictly READ-ONLY)",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["*"],
)


@app.get("/api/health")
def get_health() -> Dict[str, Any]:
    return {
        "status": "ok",
        "service": "SmartOps AI",
        "tagline": "Observe. Investigate. Diagnose.",
        "level": "Level 1 — Detection & Root Cause Diagnosis",
        "read_only": True,
        "data_source": "SIMULATED DATA",
        "sklearn_available": SKLEARN_AVAILABLE,
        "gemini_configured": bool(os.getenv("GEMINI_API_KEY", "").strip()),
        "timestamp": _utc_iso(),
    }


@app.get("/api/security/status")
def get_security_status() -> Dict[str, Any]:
    return read_only_adapter.get_security_posture()


@app.get("/api/dashboard")
def get_dashboard() -> Dict[str, Any]:
    return _build_dashboard_payload()


@app.get("/api/metrics")
def get_metrics(limit: int = 60) -> Dict[str, Any]:
    bounded = max(1, min(120, limit))
    history = read_only_adapter.get_metrics_history(limit=bounded)
    return {
        "data_source": "SIMULATED DATA",
        "read_only": True,
        "latest": history[-1] if history else None,
        "baselines": read_only_adapter.get_baseline_stats(),
        "metadata": METRIC_METADATA,
        "history": history,
        "logs": read_only_adapter.get_logs(limit=25),
        "events": read_only_adapter.get_events(limit=15),
        "simulator": read_only_adapter.get_simulator_state(),
    }


@app.get("/api/incidents")
def list_incidents(limit: int = 50) -> Dict[str, Any]:
    bounded = max(1, min(200, limit))
    items = incident_store.list_incidents(limit=bounded)
    return {
        "count": len(items),
        "data_source": "SIMULATED DATA",
        "read_only": True,
        "incidents": items,
    }


@app.get("/api/incidents/{incident_id}")
def get_incident(incident_id: str) -> Dict[str, Any]:
    inc = incident_store.get_incident(incident_id)
    if not inc:
        raise HTTPException(status_code=404, detail=f"Incident '{incident_id}' not found.")
    return inc


@app.get("/api/incidents/{incident_id}/diagnosis")
def get_incident_diagnosis(incident_id: str) -> Dict[str, Any]:
    inc = incident_store.get_incident(incident_id)
    diag = incident_store.get_diagnosis(incident_id)
    if not inc or not diag:
        raise HTTPException(status_code=404, detail=f"Diagnosis for incident '{incident_id}' not found.")
    return {
        "incident": inc,
        "diagnosis": diag,
        "read_only": True,
        "data_source": "SIMULATED DATA",
    }


@app.get("/api/agents/status")
def get_agents_status() -> Dict[str, Any]:
    return orchestrator.get_statuses()


@app.post("/api/demo/trigger")
async def trigger_demo_incident() -> Dict[str, Any]:
    """One-click Level 1 demonstration: CPU spike -> detect -> 5 agents -> RCA -> report."""
    simulator.set_scenario("cpu_spike")
    result = _execute_investigation_and_persist()
    await _broadcast_snapshot()
    return {
        "status": "completed",
        "scenario": "cpu_spike",
        "data_source": "SIMULATED DATA",
        "read_only": True,
        "incident": result["incident"],
        "diagnosis": result["diagnosis"],
        "agent_statuses": result["agent_statuses"],
    }


@app.post("/api/simulation/scenario")
async def set_simulation_scenario(req: ScenarioRequest) -> Dict[str, Any]:
    if req.scenario not in SCENARIO_DEFINITIONS:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid scenario '{req.scenario}'. Valid options: {list(SCENARIO_DEFINITIONS.keys())}",
        )
    sim_res = simulator.set_scenario(req.scenario)
    pipeline_result: Optional[Dict[str, Any]] = None
    if req.auto_investigate:
        pipeline_result = _execute_investigation_and_persist()
    await _broadcast_snapshot()
    return {
        "status": "scenario_applied",
        "scenario": req.scenario,
        "data_source": "SIMULATED DATA",
        "read_only": True,
        "simulator": sim_res["definition"],
        "incident": pipeline_result["incident"] if pipeline_result else None,
        "diagnosis": pipeline_result["diagnosis"] if pipeline_result else None,
        "agent_statuses": pipeline_result["agent_statuses"] if pipeline_result else orchestrator.get_statuses()["agents"],
    }


@app.post("/api/simulation/control")
async def control_simulation(req: SimulationControlRequest) -> Dict[str, Any]:
    action = req.action.strip().lower()
    if action == "start":
        res = simulator.set_running(True)
    elif action == "pause":
        res = simulator.set_running(False)
    else:
        raise HTTPException(status_code=400, detail="Action must be 'start' or 'pause'.")
    await _broadcast_snapshot()
    return res


@app.post("/api/simulation/reset")
async def reset_simulation(req: Optional[ResetRequest] = None) -> Dict[str, Any]:
    sim_res = simulator.reset()
    if req and req.clear_incidents:
        incident_store.clear()
    pipeline_result = orchestrator.run_pipeline(incident_seq=incident_store.next_seq())
    await _broadcast_snapshot()
    return {
        "status": "reset",
        "data_source": "SIMULATED DATA",
        "read_only": True,
        "simulator": sim_res,
        "incidents_cleared": bool(req and req.clear_incidents),
        "agent_statuses": pipeline_result["agent_statuses"],
    }


@app.post("/api/security/test-readonly")
def test_readonly_guard() -> Dict[str, Any]:
    """Demonstrates that mutating operations against monitored systems are blocked."""
    try:
        read_only_adapter.execute_action("restart_service", target="api-node-03")
        return {"blocked": False}
    except ReadOnlyViolationError as exc:
        return {"blocked": True, "message": str(exc), "mode": "READ-ONLY"}


@app.websocket("/ws/telemetry")
async def websocket_telemetry(ws: WebSocket) -> None:
    await ws.accept()
    ws_clients.add(ws)
    try:
        await ws.send_json(_build_dashboard_payload())
        while True:
            # Keep socket alive; client may send lightweight ping text
            await ws.receive_text()
    except WebSocketDisconnect:
        ws_clients.discard(ws)
    except Exception:
        ws_clients.discard(ws)


# Optional single-URL hosting: serve built React SPA if frontend/dist is present.
def _resolve_frontend_dist() -> Optional[Path]:
    env_dir = os.getenv("FRONTEND_DIST_DIR", "").strip()
    candidates = [
        Path(env_dir) if env_dir else None,
        Path(__file__).resolve().parent / "static",
        Path(__file__).resolve().parent.parent / "frontend" / "dist",
    ]
    for path in candidates:
        if path and (path / "index.html").is_file():
            return path.resolve()
    return None


FRONTEND_DIST = _resolve_frontend_dist()

if FRONTEND_DIST is not None:
    assets_dir = FRONTEND_DIST / "assets"
    if assets_dir.is_dir():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    def serve_spa(full_path: str):
        if full_path.startswith("api/") or full_path == "api" or full_path.startswith("ws/"):
            raise HTTPException(status_code=404, detail="API endpoint not found.")
        candidate = (FRONTEND_DIST / full_path).resolve()
        if (
            full_path
            and str(candidate).startswith(str(FRONTEND_DIST))
            and candidate.is_file()
        ):
            return FileResponse(str(candidate))
        return FileResponse(str(FRONTEND_DIST / "index.html"))


if __name__ == "__main__":
    import uvicorn

    port = int(os.getenv("PORT", "8000"))
    uvicorn.run("main:app", host="0.0.0.0", port=port, reload=True)
