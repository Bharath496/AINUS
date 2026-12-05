def build_recommendation(risk, contributors, context, user_role="operator"):
    actions=[]
    if risk>=.75:
        actions.append("Request prompt inspection by an authorized maintenance professional.")
    elif risk>=.45:
        actions.append("Review the trend and schedule an asset-specific inspection.")
    else:
        actions.append("Continue monitoring; a low score does not guarantee asset health.")
    if "vibration" in contributors:
        actions.append("Inspect vibration trend, mounting and bearing condition using approved procedures.")
    if "temperature" in contributors:
        actions.append("Check temperature trend and cooling conditions against the asset manual.")
    window=context.get("organization",{}).get("maintenance_window")
    if window: actions.append(f"Consider the configured maintenance window: {window}.")
    role_guidance={
        "operator":"Operator view: record abnormal observations and notify the authorized maintenance team; do not attempt repairs.",
        "technician":"Technician view: compare readings with the asset manual and approved inspection checklist.",
        "maintenance_manager":"Maintenance manager view: review work-order priority, parts availability and planned downtime before scheduling.",
        "plant_manager":"Plant manager view: review production criticality, operational impact and escalation status with the maintenance lead."
    }
    actions.append(role_guidance.get(user_role,role_guidance["operator"]))
    actions.append("A qualified person must verify findings and authorize any intervention.")
    return list(dict.fromkeys(actions))

def risk_level(score):
    if score>=.75: return "high"
    if score>=.45: return "moderate"
    return "low"
