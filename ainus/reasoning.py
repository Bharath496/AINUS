"""Evidence-linked, human-reviewed recommendation engine for AINUS.

Recommendations are deterministic decision-support candidates. They are never
automatic diagnoses, work orders, learner placement decisions or machine actions.
"""
from __future__ import annotations

from dataclasses import dataclass

REASONING_ENGINE_VERSION = "ainus-evidence-reasoner-v1"


@dataclass(frozen=True)
class Recommendation:
    code: str
    title: str
    rationale: str
    action: str
    priority: str
    evidence: tuple[str, ...]
    confidence: str = "experimental"


def build_recommendations(
    *,
    entity_type: str,
    domain: str,
    assessments: dict,
    context: dict | None = None,
    feedback: dict | None = None,
) -> dict:
    context = context or {}
    feedback = feedback or {}
    candidates: list[Recommendation] = []
    anomalous = [
        (name, item) for name, item in assessments.items()
        if isinstance(item, dict) and item.get("anomalous") is True
    ]
    high_deviation = sorted(
        anomalous,
        key=lambda pair: abs(float(pair[1].get("robust_z", pair[1].get("deviation", 0)))),
        reverse=True,
    )
    if high_deviation:
        candidates.append(Recommendation(
            code="investigate_deviation",
            title="Investigate an unusual change",
            rationale="This entity differs materially from its own learned baseline.",
            action="Review the recent observations and verify the underlying cause before acting.",
            priority="high",
            evidence=tuple(
                f"{name}: {item.get('robust_z', item.get('deviation', 'n/a'))}"
                for name, item in high_deviation[:3]
            ),
        ))
    if context.get("baseline_samples", 0) < 5:
        candidates.append(Recommendation(
            code="collect_baseline",
            title="Build a reliable baseline",
            rationale="There is not yet enough history to make a stable personalized comparison.",
            action="Continue collecting quality-checked observations; avoid strong conclusions until the baseline matures.",
            priority="normal",
            evidence=(f"baseline_samples={context.get('baseline_samples', 0)}",),
        ))
    if domain == "learning":
        mastery = float(context.get("mastery_estimate", 0.5))
        if mastery < 0.45:
            candidates.append(Recommendation(
                code="guided_practice",
                title="Revisit prerequisite knowledge",
                rationale="Recent attempts suggest this skill may need additional support.",
                action="Offer a short worked example followed by low-stakes guided practice.",
                priority="high",
                evidence=(f"mastery_estimate={mastery:.3f}",),
            ))
        elif mastery < 0.75:
            candidates.append(Recommendation(
                code="spaced_practice",
                title="Strengthen retention",
                rationale="The skill appears to be developing but is not yet consistently demonstrated.",
                action="Use spaced retrieval and mixed-difficulty practice before advancing.",
                priority="normal",
                evidence=(f"mastery_estimate={mastery:.3f}",),
            ))
        else:
            candidates.append(Recommendation(
                code="extension_task",
                title="Apply the skill in a new context",
                rationale="Recent attempts indicate stronger performance on this skill.",
                action="Offer a more challenging application task and check transfer to a new problem type.",
                priority="normal",
                evidence=(f"mastery_estimate={mastery:.3f}",),
            ))
    if feedback.get("negative_count", 0) > feedback.get("positive_count", 0):
        candidates.append(Recommendation(
            code="review_previous_guidance",
            title="Review previous recommendations",
            rationale="More previous recommendations were rejected or marked unhelpful than confirmed.",
            action="Ask an authorized reviewer to inspect context and correct the recommendation rules.",
            priority="high",
            evidence=(
                f"positive_feedback={feedback.get('positive_count', 0)}",
                f"negative_feedback={feedback.get('negative_count', 0)}",
            ),
        ))
    if not candidates:
        candidates.append(Recommendation(
            code="continue_observation",
            title="Continue observing",
            rationale="No sufficiently strong, actionable deviation was identified in the supplied evidence.",
            action="Continue monitoring and reassess when more quality observations are available.",
            priority="low",
            evidence=("no_actionable_deviation_detected",),
        ))
    # Feedback is used as a review signal, never as an automatic truth label.
    serialized = [
        {
            "code": item.code, "title": item.title, "rationale": item.rationale,
            "action": item.action, "priority": item.priority,
            "evidence": list(item.evidence), "confidence": item.confidence,
            "human_review_required": True,
        }
        for item in candidates
    ]
    return {
        "engine_version": REASONING_ENGINE_VERSION,
        "entity_type": entity_type,
        "domain": domain,
        "recommendations": serialized,
        "feedback_used_as_training_label": False,
        "notice": "Experimental decision support. Verify context and obtain human approval before acting.",
    }
