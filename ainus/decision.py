def build_recommendation(risk, contributors, context):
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
    actions.append("A qualified person must verify findings and authorize any intervention.")
    return list(dict.fromkeys(actions))

def risk_level(score):
    if score>=.75: return "high"
    if score>=.45: return "moderate"
    return "low"
