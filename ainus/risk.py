"""Explainable early-risk screening from longitudinal entity observations.

The current implementation is a transparent statistical trend screen, not a
calibrated probability of future harm or failure.
"""
from __future__ import annotations

import math
from statistics import median

RISK_SCREEN_VERSION = "ainus-risk-trend-screen-v1"


def assess_early_risk(history: list[dict], current: dict[str, float]) -> dict:
    if len(history) < 8:
        return {
            "status": "insufficient_history",
            "engine_version": RISK_SCREEN_VERSION,
            "risk_band": "unknown",
            "risk_score": None,
            "horizon": None,
            "signals": [],
            "notice": "At least eight prior observations are required for this experimental trend screen.",
        }
    signals = []
    weighted = []
    feature_scores = []
    for feature, value in current.items():
        values = [
            float(item[feature]) for item in history
            if feature in item and math.isfinite(float(item[feature]))
        ]
        if len(values) < 8 or not math.isfinite(float(value)):
            continue
        center = median(values)
        deviations = [abs(sample - center) for sample in values]
        mad = median(deviations)
        scale = max(1.4826 * mad, abs(center) * 1e-6, 1e-6)
        z = (float(value) - center) / scale
        recent = values[-min(5, len(values)):]
        previous = values[-min(10, len(values)):-min(5, len(values))]
        trend = (sum(recent) / len(recent)) - (sum(previous) / len(previous)) if previous else 0.0
        score = min(1.0, abs(z) / 6.0 * 0.7 + min(abs(trend) / scale, 3.0) / 3.0 * 0.3)
        weighted.append(score)
        feature_scores.append({"feature": feature, "score": score, "baseline_median": center})
        if score >= 0.45:
            signals.append({
                "feature": feature, "baseline_median": round(center, 6),
                "robust_deviation": round(z, 4), "recent_trend": round(trend, 6),
                "screening_score": round(score, 4),
            })
    if not weighted:
        return {
            "status": "insufficient_feature_history", "engine_version": RISK_SCREEN_VERSION,
            "risk_band": "unknown",
            "risk_score": None, "horizon": None, "signals": [],
            "notice": "No feature had sufficient valid history for assessment.",
        }
    score = round(max(weighted), 4)
    band = "elevated" if score >= 0.65 else "watch" if score >= 0.4 else "no_signal"
    counterfactuals = []
    for feature_item in feature_scores:
        alternative = max(
            (item["score"] for item in feature_scores if item["feature"] != feature_item["feature"]),
            default=0.0,
        )
        counterfactuals.append({
            "feature": feature_item["feature"],
            "scenario": "If this feature returned to its historical median",
            "current_screening_score": score,
            "hypothetical_screening_score": round(alternative, 4),
            "score_reduction": round(max(0.0, score - alternative), 4),
            "causal_claim": False,
        })
    return {
        "status": "screened", "engine_version": RISK_SCREEN_VERSION,
        "risk_band": band, "risk_score": score,
        "counterfactual_scenarios": sorted(counterfactuals, key=lambda item: item["score_reduction"], reverse=True),
        "horizon": "near-term pattern screening; no calibrated time-to-event estimate",
        "signals": sorted(signals, key=lambda item: item["screening_score"], reverse=True),
        "notice": "This is a statistical screening score, not a failure probability or diagnosis. Human review is required.",
    }
