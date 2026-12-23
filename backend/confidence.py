"""Evidence-based confidence scoring for SmartOps AI root cause diagnoses.

Formula (total 0–100 points):
  1. Metric Deviation Strength (0–25):
       Magnitude of the strongest anomalous signal relative to baseline z-score.
  2. Cross-Metric Correlation (0–25):
       Fraction of a hypothesis's expected metric signature confirmed as abnormal.
  3. Log & Event Corroboration (0–25):
       Number and severity of matching logs and system events supporting the hypothesis.
  4. Data Completeness & Freshness (0–15):
       Fraction of core telemetry signals present with valid numeric values.
  5. Hypothesis Separation (0–10):
       Margin separating the top hypothesis score from the runner-up hypothesis.

Uncertainty Gate:
  If data completeness < 0.50, or no anomalous metrics are observed, or total score < 40,
  the diagnosis is flagged as uncertain (is_uncertain = True).
"""

from __future__ import annotations

from typing import Any, Dict, List


WEIGHTS = {
    "metric_deviation": 25.0,
    "cross_metric_correlation": 25.0,
    "log_event_corroboration": 25.0,
    "data_completeness": 15.0,
    "hypothesis_separation": 10.0,
}

UNCERTAINTY_THRESHOLD = 40.0
MIN_COMPLETENESS_FOR_CONFIDENT = 0.50


def calculate_confidence(
    *,
    max_z_score: float,
    anomalous_metric_count: int,
    expected_signature_hits: int,
    expected_signature_total: int,
    matching_log_count: int,
    critical_log_count: int,
    matching_event_count: int,
    data_completeness: float,
    top_hypothesis_score: float,
    runner_up_score: float,
) -> Dict[str, Any]:
    """Compute a transparent, reproducible confidence score and breakdown."""
    clamped_completeness = max(0.0, min(1.0, float(data_completeness)))

    # 1. Metric deviation strength (0–25): z >= 8 saturates component.
    if anomalous_metric_count <= 0 or max_z_score <= 0:
        deviation_pts = 0.0
        deviation_reason = "No statistically significant metric deviations detected."
    else:
        norm_z = min(1.0, max(0.0, max_z_score / 8.0))
        deviation_pts = round(norm_z * WEIGHTS["metric_deviation"], 2)
        deviation_reason = (
            f"Peak deviation z-score of {max_z_score:.1f} across "
            f"{anomalous_metric_count} anomalous metric(s)."
        )

    # 2. Cross-metric correlation (0–25).
    if expected_signature_total <= 0:
        corr_pts = 0.0
        corr_reason = "No hypothesis signature defined for correlation."
    else:
        hit_ratio = max(0.0, min(1.0, expected_signature_hits / expected_signature_total))
        corr_pts = round(hit_ratio * WEIGHTS["cross_metric_correlation"], 2)
        corr_reason = (
            f"{expected_signature_hits}/{expected_signature_total} expected "
            "correlated signal(s) matched the hypothesis signature."
        )

    # 3. Log & event corroboration (0–25).
    weighted_evidence = (matching_log_count * 1.0) + (critical_log_count * 1.5) + (matching_event_count * 1.2)
    if weighted_evidence <= 0:
        log_pts = 0.0
        log_reason = "No corroborating log lines or system events found."
    else:
        log_ratio = min(1.0, weighted_evidence / 6.0)
        log_pts = round(log_ratio * WEIGHTS["log_event_corroboration"], 2)
        log_reason = (
            f"{matching_log_count} matching log(s) ({critical_log_count} error/critical) "
            f"and {matching_event_count} corroborating event(s)."
        )

    # 4. Data completeness (0–15).
    completeness_pts = round(clamped_completeness * WEIGHTS["data_completeness"], 2)
    completeness_reason = (
        f"{clamped_completeness * 100:.0f}% of core monitoring signals present and valid."
    )

    # 5. Hypothesis separation (0–10).
    margin = max(0.0, float(top_hypothesis_score) - float(runner_up_score))
    if top_hypothesis_score <= 0:
        sep_pts = 0.0
        sep_reason = "No dominant hypothesis could be established."
    else:
        sep_ratio = min(1.0, margin / 0.40)
        sep_pts = round(sep_ratio * WEIGHTS["hypothesis_separation"], 2)
        sep_reason = (
            f"Score margin of {margin:.2f} over the closest alternative hypothesis."
        )

    total = round(
        min(
            100.0,
            max(0.0, deviation_pts + corr_pts + log_pts + completeness_pts + sep_pts),
        ),
        1,
    )

    is_uncertain = (
        clamped_completeness < MIN_COMPLETENESS_FOR_CONFIDENT
        or anomalous_metric_count == 0
        or total < UNCERTAINTY_THRESHOLD
    )

    # Cap score if insufficient evidence gate trips so UI never overstates certainty.
    if clamped_completeness < MIN_COMPLETENESS_FOR_CONFIDENT and total > 49.0:
        total = 49.0

    if is_uncertain:
        level = "LOW (UNCERTAIN)"
    elif total >= 80.0:
        level = "HIGH"
    elif total >= 60.0:
        level = "MEDIUM-HIGH"
    else:
        level = "MEDIUM"

    uncertainty_reasons: List[str] = []
    if clamped_completeness < MIN_COMPLETENESS_FOR_CONFIDENT:
        uncertainty_reasons.append(
            f"Incomplete telemetry ({clamped_completeness * 100:.0f}% available; minimum 50% required)."
        )
    if anomalous_metric_count == 0:
        uncertainty_reasons.append("No anomalous metrics exceeded detection thresholds.")
    if matching_log_count == 0 and matching_event_count == 0:
        uncertainty_reasons.append("No corroborating logs or events were available.")
    if total < UNCERTAINTY_THRESHOLD:
        uncertainty_reasons.append(
            f"Combined evidence score ({total:.1f}%) is below the {UNCERTAINTY_THRESHOLD:.0f}% certainty floor."
        )

    formula = (
        "Confidence = Deviation(0-25) + Correlation(0-25) + "
        "Logs/Events(0-25) + Completeness(0-15) + Separation(0-10)"
    )

    return {
        "score": total,
        "level": level,
        "is_uncertain": is_uncertain,
        "formula": formula,
        "uncertainty_reasons": uncertainty_reasons,
        "breakdown": [
            {
                "factor": "Metric Deviation Strength",
                "points": deviation_pts,
                "max_points": WEIGHTS["metric_deviation"],
                "detail": deviation_reason,
            },
            {
                "factor": "Cross-Metric Correlation",
                "points": corr_pts,
                "max_points": WEIGHTS["cross_metric_correlation"],
                "detail": corr_reason,
            },
            {
                "factor": "Log & Event Corroboration",
                "points": log_pts,
                "max_points": WEIGHTS["log_event_corroboration"],
                "detail": log_reason,
            },
            {
                "factor": "Data Completeness",
                "points": completeness_pts,
                "max_points": WEIGHTS["data_completeness"],
                "detail": completeness_reason,
            },
            {
                "factor": "Hypothesis Separation",
                "points": sep_pts,
                "max_points": WEIGHTS["hypothesis_separation"],
                "detail": sep_reason,
            },
        ],
    }
