"""Root cause investigation and diagnosis engine for SmartOps AI.

Evaluates structured candidate hypotheses against observed telemetry deviations,
cross-metric correlations, logs, and system events. Scores confidence using the
documented formula in confidence.py.

Optionally enhances the root-cause narrative using Google Gemini API when
GEMINI_API_KEY is configured, while guaranteeing deterministic diagnosis works
with zero external API dependency.
"""

from __future__ import annotations

import json
import os
import urllib.request
from typing import Any, Dict, List, Optional

from confidence import calculate_confidence


HYPOTHESIS_LIBRARY: List[Dict[str, Any]] = [
    {
        "id": "cpu_process_saturation",
        "title": "CPU-Intensive Background Process Saturation",
        "affected_component": "api-node-03 / batch-worker",
        "expected_metrics": ["cpu_utilization", "api_response_time", "error_rate"],
        "primary_metric": "cpu_utilization",
        "stable_metrics": ["memory_utilization", "disk_utilization"],
        "log_keywords": ["cpu", "batch-worker", "throttling", "run queue", "pid=", "sla"],
        "event_keywords": ["CPU_THROTTLING", "LATENCY_SLO"],
        "what_happened": (
            "Compute utilization spiked sharply above baseline, exhausting available CPU cycles "
            "and forcing incoming API requests into execution queues."
        ),
        "where_it_happened": "Application host `api-node-03` running background job `batch-worker`.",
        "why_it_happened": (
            "A CPU-intensive background process saturated worker threads and triggered CFS CPU throttling, "
            "starving latency-sensitive API handlers while memory and disk stayed relatively stable."
        ),
        "root_cause": (
            "A runaway CPU-intensive background process (batch-worker) on api-node-03 saturated compute "
            "capacity, causing severe API response time degradation and elevated error rates."
        ),
        "read_only_checks": [
            "Inspect read-only process CPU profile / flamegraph on api-node-03 (pid=4821).",
            "Review batch-worker scheduler history for overlapping or unthrottled runs.",
            "Compare request queue depth and thread pool saturation before and after spike timestamp.",
        ],
    },
    {
        "id": "memory_leak_gc_thrashing",
        "title": "Memory Leak & Exhaustive GC Thrashing",
        "affected_component": "order-service-pod-7b",
        "expected_metrics": ["memory_utilization", "api_response_time", "error_rate"],
        "primary_metric": "memory_utilization",
        "stable_metrics": ["disk_utilization"],
        "log_keywords": ["heap", "gc", "memory", "leak", "eviction", "old-gen", "oom"],
        "event_keywords": ["OOM_RISK", "GC_OVERHEAD"],
        "what_happened": (
            "Memory utilization climbed persistently toward container ceiling, triggering repeated "
            "long Full GC pauses and sluggish API response times."
        ),
        "where_it_happened": "Container `order-service-pod-7b` within the order processing tier.",
        "why_it_happened": (
            "Unbounded object retention in an in-memory cache (`sessionInvoiceBuffer`) prevented heap "
            "reclamation, forcing frequent stop-the-world garbage collection cycles."
        ),
        "root_cause": (
            "An unbounded memory leak in order-service-pod-7b caused heap saturation and severe GC "
            "thrashing, degrading response latency and threatening an OOM kill."
        ),
        "read_only_checks": [
            "Collect a read-only heap histogram summary for order-service-pod-7b.",
            "Inspect cache cardinality metrics for sessionInvoiceBuffer over the past 24 hours.",
            "Check recent deployment diffs touching caching or buffer retention logic.",
        ],
    },
    {
        "id": "database_io_lock_bottleneck",
        "title": "Database I/O Bottleneck & Lock Contention",
        "affected_component": "pg-primary-db-01",
        "expected_metrics": ["disk_utilization", "api_response_time", "error_rate", "network_latency"],
        "primary_metric": "disk_utilization",
        "stable_metrics": [],
        "log_keywords": ["slow query", "sequential scan", "connection pool", "lock", "disk", "temp-file", "pg-primary"],
        "event_keywords": ["DB_LOCK", "CONNECTION_POOL"],
        "what_happened": (
            "Database disk utilization, API latency, and error rates surged together as client "
            "requests piled up waiting for PostgreSQL connections and relation locks."
        ),
        "where_it_happened": "Primary relational database `pg-primary-db-01` (table `shipments_ledger`).",
        "why_it_happened": (
            "Long-running unindexed sequential scans spilled temp files to disk and held locks, "
            "exhausting the 100-connection pool and blocking upstream API threads."
        ),
        "root_cause": (
            "Database bottleneck on pg-primary-db-01 driven by unindexed slow queries, disk I/O "
            "saturation, and connection pool exhaustion causing cascading API timeouts."
        ),
        "read_only_checks": [
            "Query read-only `pg_stat_activity` and `pg_locks` views for blocking PIDs.",
            "Review query execution plans (`EXPLAIN`, read-only) for sequential scans on shipments_ledger.",
            "Inspect disk IOPS latency and read queue depth metrics on pg-primary-db-01.",
        ],
    },
    {
        "id": "upstream_service_failure",
        "title": "Upstream Service Failure & Cascading Timeouts",
        "affected_component": "payment-gateway-v2",
        "expected_metrics": ["error_rate", "api_response_time", "network_latency"],
        "primary_metric": "error_rate",
        "stable_metrics": ["disk_utilization"],
        "log_keywords": ["503", "connection refused", "crashloop", "readiness probe", "circuit breaker", "exited"],
        "event_keywords": ["SERVICE_CRASHLOOP", "CIRCUIT_BREAKER"],
        "what_happened": (
            "HTTP 5xx error rates spiked dramatically alongside request timeouts while compute "
            "utilization dropped sharply below normal baseline."
        ),
        "where_it_happened": "Upstream dependency `payment-gateway-v2` behind `edge-gateway`.",
        "why_it_happened": (
            "Container readiness probes failed repeatedly and the process entered crashloop, causing "
            "connection refused errors and tripping the edge circuit breaker."
        ),
        "root_cause": (
            "Service outage in payment-gateway-v2 (crashloop / failed readiness probes) triggered "
            "cascading HTTP 503 errors, elevated network latency, and circuit breaker isolation."
        ),
        "read_only_checks": [
            "Inspect read-only container termination reason and last 100 startup logs for payment-gateway-v2.",
            "Verify recent release/config audit trail around payment-gateway-v2.",
            "Check upstream dependency reachability and TLS certificate expiry metadata.",
        ],
    },
]


class RootCauseInvestigator:
    """Performs deterministic evidence-based RCA with optional Gemini narrative enrichment."""

    def __init__(self) -> None:
        self._gemini_key = os.getenv("GEMINI_API_KEY", "").strip()

    def _score_hypothesis(
        self,
        hyp: Dict[str, Any],
        anomaly_report: Dict[str, Any],
        logs: List[Dict[str, Any]],
        events: List[Dict[str, Any]],
    ) -> Dict[str, Any]:
        comparisons_by_key = {c["metric"]: c for c in anomaly_report.get("metric_comparisons", [])}
        anomalous_keys = {a["metric"] for a in anomaly_report.get("anomalies", [])}

        expected_metrics = hyp["expected_metrics"]
        sig_hits = [m for m in expected_metrics if m in anomalous_keys]
        sig_ratio = len(sig_hits) / max(1, len(expected_metrics))

        # Primary metric bonus makes hypothesis selection sharp and accurate
        primary_comp = comparisons_by_key.get(hyp["primary_metric"], {})
        primary_status = primary_comp.get("status", "NORMAL")
        primary_bonus = 0.25 if primary_status in ("ANOMALOUS", "ELEVATED") else 0.0
        primary_z = abs(primary_comp.get("z_score") or 0.0)
        if primary_z >= 6.0:
            primary_bonus += 0.15

        # Match logs & events strictly against hypothesis keywords
        matched_logs: List[Dict[str, Any]] = []
        critical_logs = 0
        for log in logs:
            hay = f"{log.get('component', '')} {log.get('message', '')} {' '.join(log.get('tags', []))}".lower()
            if any(kw in hay for kw in hyp["log_keywords"]):
                matched_logs.append(log)
                if log.get("level") in ("ERROR", "CRITICAL"):
                    critical_logs += 1

        matched_events: List[Dict[str, Any]] = []
        for evt in events:
            hay = f"{evt.get('event_type', '')} {evt.get('component', '')} {evt.get('summary', '')}".upper()
            if any(kw.upper() in hay for kw in hyp["event_keywords"]):
                matched_events.append(evt)

        log_score = min(1.0, (len(matched_logs) + len(matched_events) * 1.5) / 5.0)
        # Disconfirming penalty if an expected stable metric is actually severely anomalous
        penalty = 0.0
        for sm in hyp.get("stable_metrics", []):
            if sm in anomalous_keys:
                penalty += 0.12

        # CPU outage signature check: service failure shows LOW CPU rather than high CPU
        if hyp["id"] == "cpu_process_saturation" and (primary_comp.get("actual_value") or 0) < 30.0:
            penalty += 0.45
            primary_bonus = 0.0
        if hyp["id"] == "memory_leak_gc_thrashing" and (primary_comp.get("actual_value") or 0) < 70.0:
            penalty += 0.30
            primary_bonus = 0.0
        if hyp["id"] == "database_io_lock_bottleneck" and (primary_comp.get("actual_value") or 0) < 65.0:
            penalty += 0.30
            primary_bonus = 0.0

        raw_score = max(0.0, (0.45 * sig_ratio) + (0.35 * log_score) + primary_bonus - penalty)

        return {
            "hypothesis": hyp,
            "score": round(raw_score, 3),
            "signature_hits": sig_hits,
            "signature_total": len(expected_metrics),
            "matched_logs": matched_logs,
            "critical_log_count": critical_logs,
            "matched_events": matched_events,
        }

    def _build_supporting_evidence(
        self,
        best: Dict[str, Any],
        anomaly_report: Dict[str, Any],
    ) -> List[Dict[str, Any]]:
        hyp = best["hypothesis"]
        comparisons = {c["metric"]: c for c in anomaly_report.get("metric_comparisons", [])}
        evidence: List[Dict[str, Any]] = []

        # 1. Anomalous metrics supporting the hypothesis
        for key in best["signature_hits"]:
            c = comparisons.get(key)
            if not c or c.get("actual_value") is None:
                continue
            evidence.append(
                {
                    "type": "metric",
                    "strength": "strong" if c.get("severity") == "CRITICAL" else "moderate",
                    "title": f"{c['label']} deviated sharply",
                    "detail": (
                        f"{c['label']} moved from baseline {c['expected_value']}{c['unit']} "
                        f"to {c['actual_value']}{c['unit']} ({c['pct_change']:+.1f}%, z={c['z_score']:.1f})."
                    ),
                }
            )

        # 2. Stable metrics that narrow down the root cause
        for key in hyp.get("stable_metrics", []):
            c = comparisons.get(key)
            if c and c.get("status") == "NORMAL" and c.get("actual_value") is not None:
                evidence.append(
                    {
                        "type": "metric",
                        "strength": "supporting",
                        "title": f"{c['label']} remained stable",
                        "detail": (
                            f"{c['label']} stayed within baseline envelope "
                            f"({c['actual_value']}{c['unit']} vs expected {c['expected_value']}{c['unit']}), "
                            "narrowing alternative causes."
                        ),
                    }
                )

        # 3. Correlated metric pairs
        for corr in anomaly_report.get("correlations", [])[:3]:
            evidence.append(
                {
                    "type": "correlation",
                    "strength": "strong",
                    "title": f"Correlated signals: {corr['metric_a']} ↔ {corr['metric_b']}",
                    "detail": corr["description"],
                }
            )

        # 4. Unique matching logs (latest 3)
        seen_msgs = set()
        for log in reversed(best["matched_logs"]):
            msg = log.get("message", "")
            if msg in seen_msgs:
                continue
            seen_msgs.add(msg)
            evidence.append(
                {
                    "type": "log",
                    "strength": "strong" if log.get("level") in ("ERROR", "CRITICAL") else "moderate",
                    "title": f"[{log.get('level')}] {log.get('component')}",
                    "detail": msg,
                }
            )
            if len(seen_msgs) >= 3:
                break

        # 5. Matching events (latest 2)
        seen_evts = set()
        for evt in reversed(best["matched_events"]):
            summary = evt.get("summary", "")
            if summary in seen_evts:
                continue
            seen_evts.add(summary)
            evidence.append(
                {
                    "type": "event",
                    "strength": "strong" if evt.get("severity") == "CRITICAL" else "moderate",
                    "title": f"Event: {evt.get('event_type')}",
                    "detail": f"{evt.get('component')}: {summary}",
                }
            )
            if len(seen_evts) >= 2:
                break

        return evidence

    def _try_gemini_enrichment(
        self,
        *,
        incident: Dict[str, Any],
        diagnosis: Dict[str, Any],
    ) -> Optional[str]:
        """Optional Gemini API summary refinement when GEMINI_API_KEY is present."""
        if not self._gemini_key:
            return None
        try:
            url = (
                "https://generativelanguage.googleapis.com/v1beta/models/"
                f"gemini-2.0-flash:generateContent?key={self._gemini_key}"
            )
            prompt = (
                "You are SmartOps AI (READ-ONLY SRE analyst). Write a crisp 2-sentence executive "
                "root cause summary grounded strictly in these facts (do not suggest automated actions):\n"
                f"Incident: {incident.get('title')} ({incident.get('severity')})\n"
                f"Root Cause: {diagnosis.get('root_cause')}\n"
                f"Confidence: {diagnosis.get('confidence', {}).get('score')}%\n"
                f"Evidence: {[e['detail'] for e in diagnosis.get('supporting_evidence', [])[:4]]}"
            )
            payload = json.dumps(
                {"contents": [{"parts": [{"text": prompt}]}]}
            ).encode("utf-8")
            req = urllib.request.Request(
                url,
                data=payload,
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=6) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                return (
                    data["candidates"][0]["content"]["parts"][0]["text"].strip()
                )
        except Exception:
            return None

    def diagnose(
        self,
        *,
        incident: Dict[str, Any],
        anomaly_report: Dict[str, Any],
        logs: List[Dict[str, Any]],
        events: List[Dict[str, Any]],
    ) -> Dict[str, Any]:
        """Produce a complete root cause diagnosis with quantified confidence."""
        scored = [
            self._score_hypothesis(h, anomaly_report, logs, events)
            for h in HYPOTHESIS_LIBRARY
        ]
        scored.sort(key=lambda s: s["score"], reverse=True)

        best = scored[0]
        runner_up = scored[1] if len(scored) > 1 else {"score": 0.0}
        hyp = best["hypothesis"]

        confidence = calculate_confidence(
            max_z_score=anomaly_report.get("max_z_score", 0.0),
            anomalous_metric_count=anomaly_report.get("anomaly_count", 0),
            expected_signature_hits=len(best["signature_hits"]),
            expected_signature_total=best["signature_total"],
            matching_log_count=len(best["matched_logs"]),
            critical_log_count=best["critical_log_count"],
            matching_event_count=len(best["matched_events"]),
            data_completeness=anomaly_report.get("data_completeness", 0.0),
            top_hypothesis_score=best["score"],
            runner_up_score=runner_up["score"],
        )

        supporting_evidence = self._build_supporting_evidence(best, anomaly_report)

        if confidence["is_uncertain"]:
            what_happened = (
                "An abnormality was observed or requested for investigation, but available "
                "evidence is insufficient for a high-certainty root cause classification."
            )
            where_it_happened = incident.get("affected_component", "unknown-component")
            why_it_happened = (
                "Insufficient telemetry completeness, missing corroborating logs, or weak "
                "metric deviation prevented definitive attribution."
            )
            root_cause = (
                "Uncertain root cause — insufficient corroborating evidence to confirm a "
                f"single failure mode (leading candidate: {hyp['title']})."
            )
        else:
            what_happened = hyp["what_happened"]
            where_it_happened = hyp["where_it_happened"]
            why_it_happened = hyp["why_it_happened"]
            root_cause = hyp["root_cause"]

        alternatives: List[Dict[str, Any]] = []
        for candidate in scored[1:]:
            ch = candidate["hypothesis"]
            if candidate["score"] <= 0.02:
                reason = "Telemetry signature and logs did not align with this failure mode."
            elif len(candidate["matched_logs"]) == 0:
                reason = "No matching logs/events found; weaker cross-metric signature than top cause."
            else:
                reason = (
                    f"Partial overlap ({len(candidate['signature_hits'])}/{candidate['signature_total']} "
                    f"metrics), but lower overall evidence alignment than {hyp['title']}."
                )
            alternatives.append(
                {
                    "id": ch["id"],
                    "title": ch["title"],
                    "affected_component": ch["affected_component"],
                    "likelihood_score": round(min(99.0, candidate["score"] * 100.0), 1),
                    "reason_less_likely": reason,
                }
            )

        result = {
            "incident_id": incident["id"],
            "what_happened": what_happened,
            "where_it_happened": where_it_happened,
            "why_it_happened": why_it_happened,
            "root_cause": root_cause,
            "primary_hypothesis_id": hyp["id"],
            "primary_hypothesis_title": hyp["title"],
            "affected_component": hyp["affected_component"] if not confidence["is_uncertain"] else incident.get("affected_component", "unknown"),
            "supporting_evidence": supporting_evidence,
            "alternative_hypotheses": alternatives,
            "confidence": confidence,
            "metric_comparisons": anomaly_report.get("metric_comparisons", []),
            "correlations": anomaly_report.get("correlations", []),
            "read_only_next_checks": hyp["read_only_checks"],
            "analysis_mode": "deterministic",
            "ai_summary": None,
            "read_only_verified": True,
        }

        ai_summary = self._try_gemini_enrichment(incident=incident, diagnosis=result)
        if ai_summary:
            result["ai_summary"] = ai_summary
            result["analysis_mode"] = "gemini+deterministic"

        return result
