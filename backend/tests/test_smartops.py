"""Essential automated verification suite for SmartOps AI Level 1 MVP."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from agents import AgentOrchestrator
from confidence import calculate_confidence
from detector import AnomalyDetector
from investigator import RootCauseInvestigator
from simulator import (
    ReadOnlyMonitoringAdapter,
    ReadOnlyViolationError,
    TelemetrySimulator,
)


def _baseline():
    return {
        "cpu_utilization": {"mean": 35.0, "std": 3.5},
        "memory_utilization": {"mean": 52.0, "std": 2.8},
        "disk_utilization": {"mean": 44.0, "std": 1.8},
        "api_response_time": {"mean": 200.0, "std": 22.0},
        "error_rate": {"mean": 0.4, "std": 0.14},
        "network_latency": {"mean": 28.0, "std": 4.2},
    }


def test_cpu_anomaly_detection():
    detector = AnomalyDetector()
    report = detector.analyze(
        current_metrics={
            "cpu_utilization": 96.0,
            "memory_utilization": 55.0,
            "disk_utilization": 45.0,
            "api_response_time": 2500.0,
            "error_rate": 4.8,
            "network_latency": 32.0,
        },
        baseline_stats=_baseline(),
        incident_seq=1,
    )
    assert report["has_anomaly"] is True
    assert report["critical_count"] >= 2
    cand = report["incident_candidate"]
    assert cand is not None
    assert cand["id"].startswith("INC-")
    assert cand["severity"] == "CRITICAL"
    assert "CPU" in cand["title"]
    assert any(c["metric_a"] == "cpu_utilization" and c["metric_b"] == "api_response_time" for c in report["correlations"])


def test_memory_anomaly_detection():
    detector = AnomalyDetector()
    report = detector.analyze(
        current_metrics={
            "cpu_utilization": 62.0,
            "memory_utilization": 94.5,
            "disk_utilization": 47.0,
            "api_response_time": 1400.0,
            "error_rate": 3.5,
            "network_latency": 33.0,
        },
        baseline_stats=_baseline(),
        incident_seq=2,
    )
    assert report["has_anomaly"] is True
    cand = report["incident_candidate"]
    assert cand is not None
    assert "Memory" in cand["title"]
    assert "memory_utilization" in cand["affected_metrics"]


def test_incident_generation_and_root_cause_diagnosis_pipeline():
    sim = TelemetrySimulator(seed_points=30)
    adapter = ReadOnlyMonitoringAdapter(sim)
    detector = AnomalyDetector()
    investigator = RootCauseInvestigator()
    orchestrator = AgentOrchestrator(adapter, detector, investigator)

    sim.set_scenario("cpu_spike")
    result = orchestrator.run_pipeline(incident_seq=1)

    assert len(result["agent_statuses"]) == 5
    assert all(a["status"] == "completed" for a in result["agent_statuses"])

    inc = result["incident"]
    diag = result["diagnosis"]
    assert inc is not None
    assert diag is not None
    assert inc["read_only"] is True
    assert inc["severity"] == "CRITICAL"
    assert diag["primary_hypothesis_id"] == "cpu_process_saturation"
    assert diag["confidence"]["score"] >= 70.0
    assert diag["confidence"]["is_uncertain"] is False
    assert len(diag["supporting_evidence"]) >= 4
    assert len(diag["alternative_hypotheses"]) >= 2
    assert len(diag["investigation_timeline"]) == 5


def test_all_four_scenarios_diagnose_accurately():
    expected_map = {
        "cpu_spike": "cpu_process_saturation",
        "memory_leak": "memory_leak_gc_thrashing",
        "db_bottleneck": "database_io_lock_bottleneck",
        "service_failure": "upstream_service_failure",
    }
    for scenario, expected_hyp in expected_map.items():
        sim = TelemetrySimulator(seed_points=30)
        adapter = ReadOnlyMonitoringAdapter(sim)
        orch = AgentOrchestrator(adapter, AnomalyDetector(), RootCauseInvestigator())
        sim.set_scenario(scenario)
        res = orch.run_pipeline(incident_seq=1)
        assert res["diagnosis"] is not None, f"Missing diagnosis for {scenario}"
        assert res["diagnosis"]["primary_hypothesis_id"] == expected_hyp, (
            f"Scenario {scenario} expected {expected_hyp}, got {res['diagnosis']['primary_hypothesis_id']}"
        )


def test_confidence_calculation_formula_and_uncertainty_gate():
    strong = calculate_confidence(
        max_z_score=12.0,
        anomalous_metric_count=3,
        expected_signature_hits=3,
        expected_signature_total=3,
        matching_log_count=3,
        critical_log_count=2,
        matching_event_count=2,
        data_completeness=1.0,
        top_hypothesis_score=0.92,
        runner_up_score=0.25,
    )
    assert strong["score"] >= 90.0
    assert strong["is_uncertain"] is False
    assert len(strong["breakdown"]) == 5
    assert sum(b["max_points"] for b in strong["breakdown"]) == 100.0

    weak = calculate_confidence(
        max_z_score=1.2,
        anomalous_metric_count=1,
        expected_signature_hits=0,
        expected_signature_total=3,
        matching_log_count=0,
        critical_log_count=0,
        matching_event_count=0,
        data_completeness=0.33,
        top_hypothesis_score=0.15,
        runner_up_score=0.12,
    )
    assert weak["is_uncertain"] is True
    assert weak["score"] < 50.0
    assert len(weak["uncertainty_reasons"]) >= 1


def test_missing_data_handling():
    detector = AnomalyDetector()
    report = detector.analyze(
        current_metrics={
            "cpu_utilization": 92.0,
            "memory_utilization": None,
            "disk_utilization": "bad-value",
        },
        baseline_stats=_baseline(),
        incident_seq=9,
    )
    assert report["data_completeness"] < 0.5
    assert len(report["missing_metrics"]) == 5
    assert report["has_anomaly"] is True

    investigator = RootCauseInvestigator()
    diag = investigator.diagnose(
        incident=report["incident_candidate"],
        anomaly_report=report,
        logs=[],
        events=[],
    )
    assert diag["confidence"]["is_uncertain"] is True
    assert "Uncertain" in diag["root_cause"]


def test_read_only_integration_restrictions():
    sim = TelemetrySimulator(seed_points=10)
    adapter = ReadOnlyMonitoringAdapter(sim)

    assert adapter.READ_ONLY is True
    posture = adapter.get_security_posture()
    assert posture["write_access_enabled"] is False
    assert posture["auto_remediation_enabled"] is False
    assert posture["shell_execution_enabled"] is False

    for forbidden in ("restart_service", "execute_shell", "modify_config", "auto_remediate"):
        with pytest.raises(ReadOnlyViolationError):
            adapter.execute_action(forbidden)
