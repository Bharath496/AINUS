"""Adaptive learning-path planner using an explicit prerequisite graph.

The planner only orders content supplied by an educator. It does not infer
ability, diagnose learning disorders or make high-stakes placement decisions.
"""
from __future__ import annotations

from collections import defaultdict, deque

LEARNING_PLANNER_VERSION = "ainus-prerequisite-planner-v1"


def build_learning_path(
    curriculum: list[dict],
    mastery: dict[str, float],
    *,
    target_skill: str | None = None,
    mastery_threshold: float = 0.75,
) -> dict:
    nodes = {}
    for item in curriculum:
        skill_id = str(item.get("skill_id", "")).strip()
        if not skill_id or skill_id in nodes:
            raise ValueError("Curriculum skill IDs must be unique and non-empty.")
        prerequisites = item.get("prerequisites", [])
        if not isinstance(prerequisites, list) or any(not isinstance(x, str) for x in prerequisites):
            raise ValueError(f"Invalid prerequisites for {skill_id}.")
        nodes[skill_id] = {
            "skill_id": skill_id,
            "title": str(item.get("title", skill_id))[:160],
            "prerequisites": prerequisites,
        }
    for skill_id, item in nodes.items():
        missing = set(item["prerequisites"]) - nodes.keys()
        if missing:
            raise ValueError(f"Unknown prerequisite(s) for {skill_id}: {sorted(missing)}")
    if target_skill and target_skill not in nodes:
        raise ValueError("Target skill is not present in the supplied curriculum.")

    indegree = {skill: 0 for skill in nodes}
    children = defaultdict(list)
    for skill, item in nodes.items():
        for prerequisite in item["prerequisites"]:
            indegree[skill] += 1
            children[prerequisite].append(skill)
    queue = deque(skill for skill, degree in indegree.items() if degree == 0)
    ordered = []
    while queue:
        skill = queue.popleft()
        ordered.append(skill)
        for child in children[skill]:
            indegree[child] -= 1
            if indegree[child] == 0:
                queue.append(child)
    if len(ordered) != len(nodes):
        raise ValueError("Curriculum prerequisite graph contains a cycle.")

    if target_skill:
        required = set()
        def include(skill):
            if skill not in required:
                required.add(skill)
                for prerequisite in nodes[skill]["prerequisites"]:
                    include(prerequisite)
        include(target_skill)
        ordered = [skill for skill in ordered if skill in required]

    path = []
    for skill in ordered:
        score = max(0.0, min(1.0, float(mastery.get(skill, 0.0))))
        missing_prerequisites = [
            prerequisite for prerequisite in nodes[skill]["prerequisites"]
            if float(mastery.get(prerequisite, 0.0)) < mastery_threshold
        ]
        if score >= mastery_threshold:
            status, action = "demonstrated", "Offer a transfer or extension activity."
        elif missing_prerequisites:
            status, action = "blocked_by_prerequisite", "Review prerequisite skills before advancing."
        elif score < 0.45:
            status, action = "needs_support", "Use a worked example and guided low-stakes practice."
        else:
            status, action = "developing", "Use spaced retrieval and mixed practice."
        path.append({
            **nodes[skill], "mastery_estimate": round(score, 3),
            "status": status, "next_action": action,
            "missing_prerequisites": missing_prerequisites,
        })
    next_skill = next((item for item in path if item["status"] != "demonstrated"), None)
    return {
        "engine_version": LEARNING_PLANNER_VERSION,
        "path": path,
        "recommended_next_skill": next_skill["skill_id"] if next_skill else None,
        "mastery_threshold": mastery_threshold,
        "educator_review_required": True,
        "notice": "Exploratory path based on educator-supplied prerequisites and heuristic mastery estimates.",
    }
