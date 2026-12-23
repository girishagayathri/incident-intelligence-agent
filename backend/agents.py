"""Five-agent sequential investigation pipeline for SmartOps AI.

Each agent performs concrete, auditable data processing over shared context:
  1. ObserverAgent       — Collects read-only metrics, logs, events, and topology.
  2. DetectionAgent      — Runs statistical/threshold/correlation anomaly detection.
  3. InvestigationAgent  — Correlates abnormal signals with relevant logs & events.
  4. RootCauseAgent      — Scores hypotheses & computes evidence-based confidence.
  5. ReportingAgent      — Assembles the final structured incident diagnosis report.
"""

from __future__ import annotations

import time
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from detector import AnomalyDetector
from investigator import RootCauseInvestigator
from simulator import ReadOnlyMonitoringAdapter


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _agent_status_record(
    *,
    agent_id: str,
    name: str,
    role: str,
    status: str = "idle",
    current_task: str = "Awaiting telemetry cycle",
    last_result: str = "Not yet executed",
    duration_ms: float = 0.0,
    updated_at: Optional[str] = None,
    output_summary: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    return {
        "id": agent_id,
        "name": name,
        "role": role,
        "status": status,
        "current_task": current_task,
        "last_result": last_result,
        "duration_ms": round(duration_ms, 2),
        "updated_at": updated_at or _now_iso(),
        "output_summary": output_summary or {},
    }


class ObserverAgent:
    id = "observer"
    name = "Observer Agent"
    role = "Telemetry & Signal Collection (READ-ONLY)"

    def run(self, adapter: ReadOnlyMonitoringAdapter, context: Dict[str, Any]) -> Dict[str, Any]:
        t0 = time.perf_counter()
        latest = adapter.get_latest_metrics()
        history = adapter.get_metrics_history(limit=60)
        baselines = adapter.get_baseline_stats()
        logs = adapter.get_logs(limit=25)
        events = adapter.get_events(limit=15)
        topology = adapter.get_topology()

        error_logs = sum(1 for l in logs if l.get("level") in ("ERROR", "CRITICAL"))
        duration = (time.perf_counter() - t0) * 1000.0

        context["observation"] = {
            "latest": latest,
            "history": history,
            "baselines": baselines,
            "logs": logs,
            "events": events,
            "topology": topology,
            "collected_at": _now_iso(),
        }
        summary = {
            "metrics_collected": len(latest.get("metrics", {})),
            "history_points": len(history),
            "logs_collected": len(logs),
            "error_logs": error_logs,
            "events_collected": len(events),
            "services_observed": len(topology),
            "read_only": adapter.READ_ONLY,
        }
        return _agent_status_record(
            agent_id=self.id,
            name=self.name,
            role=self.role,
            status="completed",
            current_task="Streaming read-only telemetry",
            last_result=(
                f"Collected {summary['metrics_collected']} live metrics, {summary['logs_collected']} logs "
                f"({error_logs} error/critical), and {summary['events_collected']} events."
            ),
            duration_ms=duration,
            output_summary=summary,
        )


class DetectionAgent:
    id = "detection"
    name = "Detection Agent"
    role = "Statistical & Threshold Anomaly Detection"

    def run(self, detector: AnomalyDetector, context: Dict[str, Any], incident_seq: int) -> Dict[str, Any]:
        t0 = time.perf_counter()
        obs = context["observation"]
        report = detector.analyze(
            current_metrics=obs["latest"].get("metrics", {}),
            baseline_stats=obs["baselines"],
            history=obs["history"],
            timestamp=obs["latest"].get("timestamp"),
            incident_seq=incident_seq,
        )
        context["anomaly_report"] = report
        duration = (time.perf_counter() - t0) * 1000.0

        if report["has_anomaly"]:
            cand = report["incident_candidate"]
            msg = (
                f"Detected {report['anomaly_count']} abnormal metric(s) "
                f"[{cand['severity']}]: {cand['title']} (peak z={report['max_z_score']:.1f})."
            )
            status = "completed"
        else:
            msg = (
                f"No anomalies detected across {len(report['metric_comparisons']) - len(report['missing_metrics'])} "
                "metrics. System operating within baseline."
            )
            status = "completed"

        summary = {
            "has_anomaly": report["has_anomaly"],
            "anomaly_count": report["anomaly_count"],
            "critical_count": report["critical_count"],
            "max_z_score": report["max_z_score"],
            "methods": report["detection_methods"],
            "data_completeness": report["data_completeness"],
        }
        return _agent_status_record(
            agent_id=self.id,
            name=self.name,
            role=self.role,
            status=status,
            current_task="Evaluated baseline thresholds & z-scores",
            last_result=msg,
            duration_ms=duration,
            output_summary=summary,
        )


class InvestigationAgent:
    id = "investigation"
    name = "Investigation Agent"
    role = "Evidence & Log Correlation"

    def run(self, context: Dict[str, Any]) -> Dict[str, Any]:
        t0 = time.perf_counter()
        obs = context["observation"]
        report = context["anomaly_report"]

        if not report["has_anomaly"]:
            duration = (time.perf_counter() - t0) * 1000.0
            context["investigation"] = {
                "correlated_logs": [],
                "correlated_events": [],
                "metric_correlations": [],
                "impacted_services": [],
            }
            return _agent_status_record(
                agent_id=self.id,
                name=self.name,
                role=self.role,
                status="skipped",
                current_task="Standby — no active anomaly",
                last_result="Skipped deep investigation because all telemetry signals are nominal.",
                duration_ms=duration,
                output_summary={"correlated_logs": 0, "correlated_events": 0},
            )

        candidate = report["incident_candidate"]
        target_component = candidate["affected_component"].split("/")[0].strip().lower()
        anomalous_tokens = {m.split("_")[0] for m in candidate.get("affected_metrics", [])}

        # Filter logs that are ERROR/CRITICAL/WARN or reference affected component/metric
        correlated_logs = []
        for log in obs["logs"]:
            comp = log.get("component", "").lower()
            text = f"{comp} {log.get('message', '')} {' '.join(log.get('tags', []))}".lower()
            if (
                log.get("level") in ("ERROR", "CRITICAL", "WARN")
                or target_component in comp
                or any(tok in text for tok in anomalous_tokens)
            ):
                correlated_logs.append(log)

        correlated_events = [
            evt for evt in obs["events"]
            if evt.get("severity") in ("CRITICAL", "HIGH", "WARN")
            or target_component in evt.get("component", "").lower()
        ]

        # Map upstream/downstream blast radius from topology
        impacted_services = set()
        for node in obs["topology"]:
            if target_component in node["id"].lower() or any(target_component in d.lower() for d in node.get("depends_on", [])):
                impacted_services.add(node["id"])

        context["investigation"] = {
            "correlated_logs": correlated_logs[-15:],
            "correlated_events": correlated_events[-10:],
            "metric_correlations": report.get("correlations", []),
            "impacted_services": sorted(impacted_services),
        }
        duration = (time.perf_counter() - t0) * 1000.0

        summary = {
            "correlated_logs": len(context["investigation"]["correlated_logs"]),
            "correlated_events": len(context["investigation"]["correlated_events"]),
            "metric_correlations": len(report.get("correlations", [])),
            "impacted_services": sorted(impacted_services),
        }
        return _agent_status_record(
            agent_id=self.id,
            name=self.name,
            role=self.role,
            status="completed",
            current_task="Correlated logs, events & metric pairs",
            last_result=(
                f"Correlated {summary['correlated_logs']} logs, {summary['correlated_events']} events, "
                f"and {summary['metric_correlations']} metric pair(s) across {len(impacted_services)} service(s)."
            ),
            duration_ms=duration,
            output_summary=summary,
        )


class RootCauseAgent:
    id = "root_cause"
    name = "Root Cause Analysis Agent"
    role = "Hypothesis Scoring & Confidence Engine"

    def run(self, investigator: RootCauseInvestigator, context: Dict[str, Any]) -> Dict[str, Any]:
        t0 = time.perf_counter()
        report = context["anomaly_report"]

        if not report["has_anomaly"]:
            duration = (time.perf_counter() - t0) * 1000.0
            context["diagnosis"] = None
            return _agent_status_record(
                agent_id=self.id,
                name=self.name,
                role=self.role,
                status="skipped",
                current_task="Standby — awaiting anomaly report",
                last_result="No incident required root cause evaluation.",
                duration_ms=duration,
                output_summary={},
            )

        inv = context["investigation"]
        incident = report["incident_candidate"]
        diagnosis = investigator.diagnose(
            incident=incident,
            anomaly_report=report,
            logs=inv["correlated_logs"] or context["observation"]["logs"],
            events=inv["correlated_events"] or context["observation"]["events"],
        )
        context["diagnosis"] = diagnosis
        duration = (time.perf_counter() - t0) * 1000.0

        conf = diagnosis["confidence"]
        summary = {
            "primary_hypothesis": diagnosis["primary_hypothesis_title"],
            "confidence_score": conf["score"],
            "confidence_level": conf["level"],
            "is_uncertain": conf["is_uncertain"],
            "evidence_count": len(diagnosis["supporting_evidence"]),
            "analysis_mode": diagnosis["analysis_mode"],
        }
        return _agent_status_record(
            agent_id=self.id,
            name=self.name,
            role=self.role,
            status="completed",
            current_task="Ranked hypotheses & scored evidence confidence",
            last_result=(
                f"Identified '{diagnosis['primary_hypothesis_title']}' with "
                f"{conf['score']:.1f}% confidence ({conf['level']})."
            ),
            duration_ms=duration,
            output_summary=summary,
        )


class ReportingAgent:
    id = "reporting"
    name = "Reporting Agent"
    role = "Diagnosis Report & Audit Timeline"

    def run(self, context: Dict[str, Any], agent_trail: List[Dict[str, Any]]) -> Dict[str, Any]:
        t0 = time.perf_counter()
        report = context["anomaly_report"]

        if not report["has_anomaly"] or not context.get("diagnosis"):
            duration = (time.perf_counter() - t0) * 1000.0
            context["final_incident"] = None
            return _agent_status_record(
                agent_id=self.id,
                name=self.name,
                role=self.role,
                status="skipped",
                current_task="Standby — system healthy",
                last_result="No incident report generated while system metrics are nominal.",
                duration_ms=duration,
                output_summary={"report_generated": False},
            )

        incident = dict(report["incident_candidate"])
        diagnosis = dict(context["diagnosis"])
        now_iso = _now_iso()

        timeline = [
            {
                "step": 1,
                "agent": "Observer Agent",
                "timestamp": context["observation"]["collected_at"],
                "title": "Telemetry Snapshot Captured",
                "detail": agent_trail[0]["last_result"],
            },
            {
                "step": 2,
                "agent": "Detection Agent",
                "timestamp": report["timestamp"],
                "title": f"Anomaly Detected ({incident['severity']})",
                "detail": agent_trail[1]["last_result"],
            },
            {
                "step": 3,
                "agent": "Investigation Agent",
                "timestamp": agent_trail[2]["updated_at"],
                "title": "Evidence & Logs Correlated",
                "detail": agent_trail[2]["last_result"],
            },
            {
                "step": 4,
                "agent": "Root Cause Analysis Agent",
                "timestamp": agent_trail[3]["updated_at"],
                "title": f"Root Cause Scored ({diagnosis['confidence']['score']:.1f}%)",
                "detail": agent_trail[3]["last_result"],
            },
            {
                "step": 5,
                "agent": "Reporting Agent",
                "timestamp": now_iso,
                "title": "Read-Only Diagnosis Report Published",
                "detail": (
                    f"Incident {incident['id']} finalized with {len(diagnosis['supporting_evidence'])} "
                    f"supporting evidence items. No automated system changes performed."
                ),
            },
        ]

        diagnosis["investigation_timeline"] = timeline
        diagnosis["agent_results"] = list(agent_trail)
        diagnosis["generated_at"] = now_iso
        diagnosis["impacted_services"] = context["investigation"].get("impacted_services", [])
        diagnosis["correlated_logs"] = context["investigation"].get("correlated_logs", [])[-8:]
        diagnosis["correlated_events"] = context["investigation"].get("correlated_events", [])[-6:]
        diagnosis["data_completeness"] = report.get("data_completeness", 1.0)
        diagnosis["isolation_forest"] = report.get("isolation_forest")

        incident["status"] = "DIAGNOSED" if not diagnosis["confidence"]["is_uncertain"] else "UNCERTAIN"
        incident["confidence_score"] = diagnosis["confidence"]["score"]
        incident["confidence_level"] = diagnosis["confidence"]["level"]
        incident["root_cause_summary"] = diagnosis["root_cause"]
        incident["diagnosis_mode"] = diagnosis["analysis_mode"]
        incident["evidence_count"] = len(diagnosis["supporting_evidence"])
        incident["read_only"] = True

        duration = (time.perf_counter() - t0) * 1000.0
        final_agent_record = _agent_status_record(
            agent_id=self.id,
            name=self.name,
            role=self.role,
            status="completed",
            current_task="Published incident diagnosis report",
            last_result=(
                f"Published diagnosis report for {incident['id']} "
                f"({diagnosis['confidence']['score']:.1f}% confidence, READ-ONLY)."
            ),
            duration_ms=duration,
            output_summary={
                "report_generated": True,
                "incident_id": incident["id"],
                "confidence_score": diagnosis["confidence"]["score"],
                "evidence_count": len(diagnosis["supporting_evidence"]),
            },
        )
        diagnosis["agent_results"].append(final_agent_record)

        context["final_incident"] = incident
        context["diagnosis"] = diagnosis
        return final_agent_record


class AgentOrchestrator:
    """Sequential orchestrator running the 5 SmartOps AI agents."""

    def __init__(
        self,
        adapter: ReadOnlyMonitoringAdapter,
        detector: AnomalyDetector,
        investigator: RootCauseInvestigator,
    ) -> None:
        self.adapter = adapter
        self.detector = detector
        self.investigator = investigator
        self.observer_agent = ObserverAgent()
        self.detection_agent = DetectionAgent()
        self.investigation_agent = InvestigationAgent()
        self.root_cause_agent = RootCauseAgent()
        self.reporting_agent = ReportingAgent()

        self.last_run_at: Optional[str] = None
        self.last_incident_id: Optional[str] = None
        self.run_count: int = 0
        self._statuses: List[Dict[str, Any]] = [
            _agent_status_record(agent_id="observer", name="Observer Agent", role=ObserverAgent.role),
            _agent_status_record(agent_id="detection", name="Detection Agent", role=DetectionAgent.role),
            _agent_status_record(agent_id="investigation", name="Investigation Agent", role=InvestigationAgent.role),
            _agent_status_record(agent_id="root_cause", name="Root Cause Analysis Agent", role=RootCauseAgent.role),
            _agent_status_record(agent_id="reporting", name="Reporting Agent", role=ReportingAgent.role),
        ]

    def run_pipeline(self, incident_seq: int) -> Dict[str, Any]:
        context: Dict[str, Any] = {}
        trail: List[Dict[str, Any]] = []

        r1 = self.observer_agent.run(self.adapter, context)
        trail.append(r1)

        r2 = self.detection_agent.run(self.detector, context, incident_seq=incident_seq)
        trail.append(r2)

        r3 = self.investigation_agent.run(context)
        trail.append(r3)

        r4 = self.root_cause_agent.run(self.investigator, context)
        trail.append(r4)

        r5 = self.reporting_agent.run(context, trail)
        trail.append(r5)

        self._statuses = trail
        self.last_run_at = _now_iso()
        self.run_count += 1
        final_inc = context.get("final_incident")
        if final_inc:
            self.last_incident_id = final_inc["id"]

        return {
            "incident": final_inc,
            "diagnosis": context.get("diagnosis") if final_inc else None,
            "anomaly_report": context.get("anomaly_report"),
            "agent_statuses": trail,
            "last_run_at": self.last_run_at,
        }

    def get_statuses(self) -> Dict[str, Any]:
        return {
            "pipeline_mode": "sequential",
            "run_count": self.run_count,
            "last_run_at": self.last_run_at,
            "last_incident_id": self.last_incident_id,
            "read_only": True,
            "agents": self._statuses,
        }
