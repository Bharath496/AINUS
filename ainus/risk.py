"""Explainable early-risk screening from longitudinal entity observations.

The current implementation is a transparent statistical trend screen, not a
calibrated probability of future harm or failure.
"""
from __future__ import annotations

import math
from statistics import median


def assess_early_risk(history: list[dict], current: dict[str, float]) -> dict:
    if len(history) < 8:
        return {
            "status": "insufficient_history",
            "risk_band": "unknown",
            "risk_score": None,
            "horizon": None,
            "signals": [],
            "notice": "At least eight prior observations are required for this experimental trend screen.",
        }
    signals = []
    weighted = []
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
        if score >= 0.45:
            signals.append({
                "feature": feature, "baseline_median": round(center, 6),
                "robust_deviation": round(z, 4), "recent_trend": round(trend, 6),
                "screening_score": round(score, 4),
            })
    if not weighted:
        return {
            "status": "insufficient_feature_history", "risk_band": "unknown",
            "risk_score": None, "horizon": None, "signals": [],
            "notice": "No feature had sufficient valid history for assessment.",
        }
    score = round(max(weighted), 4)
    band = "elevated" if score >= 0.65 else "watch" if score >= 0.4 else "no_signal"
    return {
        "status": "screened", "risk_band": band, "risk_score": score,
        "horizon": "near-term pattern screening; no calibrated time-to-event estimate",
        "signals": sorted(signals, key=lambda item: item["screening_score"], reverse=True),
        "notice": "This is a statistical screening score, not a failure probability or diagnosis. Human review is required.",
    }
