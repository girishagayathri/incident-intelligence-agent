"""Pure-Python anomaly detection engine for SmartOps AI.

Combines:
  1. Configurable static thresholds (warning & critical).
  2. Historical baseline comparison via Z-score deviation.
  3. Sudden rate-of-change spike detection (current vs recent baseline window).
  4. Cross-metric correlation analysis.
  5. Optional scikit-learn IsolationForest scoring when installed.

Does NOT rely on any LLM for anomaly detection.
"""

from __future__ import annotations

import math
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

try:
    from sklearn.ensemble import IsolationForest  # type: ignore
    import numpy as np  # type: ignore

    SKLEARN_AVAILABLE = True
except Exception:
    IsolationForest = None
    np = None
    SKLEARN_AVAILABLE = False

from simulator import METRIC_METADATA


DEFAULT_THRESHOLDS: Dict[str, Dict[str, float]] = {
    "cpu_utilization": {"warn": 75.0, "critical": 88.0, "low_warn": 19.0, "rate_ratio": 1.75},
    "memory_utilization": {"warn": 78.0, "critical": 88.0, "rate_ratio": 1.40},
    "disk_utilization": {"warn": 76.0, "critical": 85.0, "rate_ratio": 1.45},
    "api_response_time": {"warn": 650.0, "critical": 1200.0, "rate_ratio": 2.5},
    "error_rate": {"warn": 2.5, "critical": 5.0, "rate_ratio": 4.0},
    "network_latency": {"warn": 65.0, "critical": 120.0, "rate_ratio": 2.2},
}

SEVERITY_RANK = {"LOW": 1, "MEDIUM": 2, "HIGH": 3, "CRITICAL": 4}


class AnomalyDetector:
    """Statistical + threshold + correlation anomaly detector."""

    def __init__(self, thresholds: Optional[Dict[str, Dict[str, float]]] = None) -> None:
        self.thresholds = thresholds or DEFAULT_THRESHOLDS

    def _run_isolation_forest(
        self,
        history: List[Dict[str, Any]],
        current: Dict[str, Optional[float]],
    ) -> Optional[Dict[str, Any]]:
        if not SKLEARN_AVAILABLE or len(history) < 15:
            return None
        keys = list(METRIC_METADATA.keys())
        rows: List[List[float]] = []
        for point in history:
            m = point.get("metrics", {})
            if all(isinstance(m.get(k), (int, float)) and math.isfinite(m[k]) for k in keys):
                rows.append([float(m[k]) for k in keys])
        if len(rows) < 15 or any(
            not (isinstance(current.get(k), (int, float)) and math.isfinite(current[k])) for k in keys
        ):
            return None
        try:
            X = np.array(rows[:-1] if len(rows) > 16 else rows, dtype=float)
            x_now = np.array([[float(current[k]) for k in keys]], dtype=float)  # type: ignore[arg-type]
            clf = IsolationForest(contamination=0.08, random_state=42, n_estimators=60)
            clf.fit(X)
            pred = int(clf.predict(x_now)[0])
            score = float(clf.decision_function(x_now)[0])
            return {
                "enabled": True,
                "is_outlier": pred == -1,
                "decision_score": round(score, 4),
            }
        except Exception:
            return None

    def analyze(
        self,
        *,
        current_metrics: Dict[str, Any],
        baseline_stats: Dict[str, Dict[str, float]],
        history: Optional[List[Dict[str, Any]]] = None,
        timestamp: Optional[str] = None,
        incident_seq: int = 1,
    ) -> Dict[str, Any]:
        """Analyze current telemetry snapshot and produce an anomaly report."""
        ts = timestamp or datetime.now(timezone.utc).isoformat()
        total_expected = len(METRIC_METADATA)
        present_metrics: Dict[str, float] = {}
        missing_metrics: List[str] = []

        for key in METRIC_METADATA:
            raw = current_metrics.get(key)
            if isinstance(raw, (int, float)) and not isinstance(raw, bool) and math.isfinite(raw):
                present_metrics[key] = float(raw)
            else:
                missing_metrics.append(key)

        data_completeness = round(len(present_metrics) / total_expected, 3)

        anomalies: List[Dict[str, Any]] = []
        metric_comparisons: List[Dict[str, Any]] = []
        methods_used = {"threshold", "z_score", "rate_of_change"}

        for key, meta in METRIC_METADATA.items():
            base = baseline_stats.get(key, {"mean": meta["baseline"], "std": meta["std"]})
            expected = float(base.get("mean", meta["baseline"]))
            std = max(0.05, float(base.get("std", meta["std"])))
            thresh = self.thresholds[key]

            if key not in present_metrics:
                metric_comparisons.append(
                    {
                        "metric": key,
                        "label": meta["label"],
                        "unit": meta["unit"],
                        "expected_value": round(expected, 2),
                        "actual_value": None,
                        "delta": None,
                        "pct_change": None,
                        "z_score": None,
                        "status": "MISSING",
                        "severity": None,
                        "triggers": ["missing_data"],
                    }
                )
                continue

            actual = present_metrics[key]
            delta = actual - expected
            pct_change = (delta / expected * 100.0) if expected > 0 else 0.0
            z_score = delta / std
            ratio = (actual / expected) if expected > 0 else 1.0

            triggers: List[str] = []
            severity: Optional[str] = None

            if actual >= thresh["critical"]:
                triggers.append("critical_threshold")
                severity = "CRITICAL"
            elif actual >= thresh["warn"]:
                triggers.append("warning_threshold")
                severity = "HIGH"

            # Low-side CPU anomaly helps detect service crash / idle outage patterns
            if "low_warn" in thresh and actual <= thresh["low_warn"]:
                triggers.append("low_threshold_drop")
                if severity is None:
                    severity = "MEDIUM"

            if abs(z_score) >= 3.5:
                triggers.append("z_score_deviation")
                if severity is None:
                    severity = "HIGH" if abs(z_score) >= 5.0 else "MEDIUM"

            if ratio >= thresh["rate_ratio"] and delta > std * 2.5:
                triggers.append("sudden_spike")
                if severity is None:
                    severity = "MEDIUM"

            # Avoid tiny noisy error_rate false positives near zero
            if key == "error_rate" and actual < 1.2 and "critical_threshold" not in triggers:
                triggers = []
                severity = None

            status = "NORMAL"
            if severity in ("CRITICAL", "HIGH"):
                status = "ANOMALOUS"
            elif severity == "MEDIUM":
                status = "ELEVATED"

            comparison = {
                "metric": key,
                "label": meta["label"],
                "unit": meta["unit"],
                "expected_value": round(expected, 2),
                "actual_value": round(actual, 2),
                "delta": round(delta, 2),
                "pct_change": round(pct_change, 1),
                "z_score": round(z_score, 2),
                "status": status,
                "severity": severity,
                "triggers": triggers,
            }
            metric_comparisons.append(comparison)

            if severity is not None:
                anomalies.append(comparison)

        # Sort anomalies by severity then absolute z-score
        anomalies.sort(
            key=lambda a: (SEVERITY_RANK.get(a["severity"] or "LOW", 0), abs(a["z_score"] or 0)),
            reverse=True,
        )

        # Cross-metric correlation detection
        anomalous_keys = {a["metric"] for a in anomalies}
        correlations: List[Dict[str, str]] = []
        correlation_rules = [
            ("cpu_utilization", "api_response_time", "CPU saturation directly delaying API request processing."),
            ("memory_utilization", "api_response_time", "Heap pressure / GC stalls correlating with elevated API latency."),
            ("disk_utilization", "api_response_time", "Disk I/O saturation slowing database-backed API responses."),
            ("disk_utilization", "network_latency", "Database queue delays coinciding with elevated network round-trip times."),
            ("error_rate", "api_response_time", "Rising error rate coinciding with request timeouts/high latency."),
            ("error_rate", "network_latency", "Upstream failures coinciding with network latency spikes."),
        ]
        for a, b, note in correlation_rules:
            if a in anomalous_keys and b in anomalous_keys:
                correlations.append({"metric_a": a, "metric_b": b, "description": note})
                methods_used.add("correlation")

        # Optional scikit-learn IsolationForest validation
        iso_result = self._run_isolation_forest(history or [], present_metrics)
        if iso_result is not None:
            methods_used.add("isolation_forest")

        has_anomaly = len(anomalies) > 0
        incident_candidate: Optional[Dict[str, Any]] = None

        if has_anomaly:
            primary = anomalies[0]
            overall_sev = max(
                (a["severity"] or "LOW" for a in anomalies),
                key=lambda s: SEVERITY_RANK.get(s, 0),
            )
            title, component = self._classify_incident_header(anomalous_keys, present_metrics, primary)
            dev_sign = "+" if (primary["pct_change"] or 0) >= 0 else ""
            unit = primary["unit"]
            delta_sign = "+" if (primary["delta"] or 0) >= 0 else ""
            deviation_str = (
                f"{dev_sign}{primary['pct_change']:.1f}% "
                f"({delta_sign}{primary['delta']:.1f}{unit}, z={primary['z_score']:.1f})"
            )
            date_tag = ts[:4] if len(ts) >= 4 else "2026"
            incident_candidate = {
                "id": f"INC-{date_tag}-{incident_seq:03d}",
                "title": title,
                "severity": overall_sev,
                "affected_metric": primary["metric"],
                "affected_metric_label": primary["label"],
                "affected_metrics": [a["metric"] for a in anomalies],
                "affected_component": component,
                "expected_value": f"{primary['expected_value']}{unit}",
                "actual_value": f"{primary['actual_value']}{unit}",
                "expected_numeric": primary["expected_value"],
                "actual_numeric": primary["actual_value"],
                "deviation": deviation_str,
                "z_score": primary["z_score"],
                "timestamp": ts,
                "status": "INVESTIGATING",
                "detection_methods": sorted(methods_used),
            }

        max_z = max((abs(a["z_score"] or 0.0) for a in anomalies), default=0.0)

        return {
            "timestamp": ts,
            "has_anomaly": has_anomaly,
            "anomaly_count": len(anomalies),
            "critical_count": sum(1 for a in anomalies if a["severity"] == "CRITICAL"),
            "max_z_score": round(max_z, 2),
            "anomalies": anomalies,
            "correlations": correlations,
            "metric_comparisons": metric_comparisons,
            "missing_metrics": missing_metrics,
            "data_completeness": data_completeness,
            "detection_methods": sorted(methods_used),
            "isolation_forest": iso_result,
            "sklearn_available": SKLEARN_AVAILABLE,
            "incident_candidate": incident_candidate,
        }

    def _classify_incident_header(
        self,
        anomalous_keys: set[str],
        present: Dict[str, float],
        primary: Dict[str, Any],
    ) -> tuple[str, str]:
        cpu = present.get("cpu_utilization", 0.0)
        mem = present.get("memory_utilization", 0.0)
        disk = present.get("disk_utilization", 0.0)
        err = present.get("error_rate", 0.0)

        if err >= 15.0:
            return ("Critical Service Failure & Timeout Storm", "payment-gateway-v2")
        if disk >= 80.0 and "api_response_time" in anomalous_keys:
            return ("Database I/O Bottleneck & Lock Contention", "pg-primary-db-01")
        if mem >= 82.0 and mem > cpu:
            return ("Critical Memory Leak & GC Pressure", "order-service-pod-7b")
        if cpu >= 82.0:
            return ("Critical CPU Spike & Latency Degradation", "api-node-03 / batch-worker")
        return (
            f"Anomalous {primary['label']} Deviation",
            "cluster-prod-east",
        )
