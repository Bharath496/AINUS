from uuid import uuid4
from .decision import build_recommendation,risk_level
from .ml.engine import MLEngine
from .personalization import AssetProfileStore

class AINUSService:
    def __init__(self):
        self.ml=MLEngine()
        self.profiles=AssetProfileStore()

    def predict(self,observation):
        values=observation.model_dump()
        context=self.profiles.context(observation.organization_id,observation.asset_id)
        deviations=self.profiles.baseline_deviation(observation.organization_id,observation.asset_id,values)
        anomaly,fault=self.ml.predict(values)
        adaptive=min(max(deviations.values(),default=0.0)/6.0,1.0)
        risk=round(min(1.0,.55*fault+.30*anomaly+.15*adaptive),4)
        contributors=[name for name,value in sorted(deviations.items(),key=lambda item:item[1],reverse=True)[:2] if value>=1.5]
        if not contributors and anomaly>=.5: contributors=["temperature","vibration"]
        self.profiles.update(observation.organization_id,observation.asset_id,values)
        role=observation.user_role
        return {
            "observation_id":str(uuid4()),"anomaly_score":anomaly,"risk_level":risk_level(risk),
            "fault_probability":fault,
            "confidence_note":"Synthetic demo scores are not calibrated failure probabilities."+
                (" Asset baseline is warming up." if context["baseline_observations"]<20 else ""),
            "possible_contributors":contributors,
            "recommended_actions":build_recommendation(risk,contributors,context,role),
            "personalization":{"organization_id":observation.organization_id,"asset_id":observation.asset_id,
                "asset_baseline_observations_before_update":context["baseline_observations"],
                "baseline_status":context["personalization_status"],
                "organization_context":context["organization"],"asset_deviation_zscores":deviations,
                "user_context":{"user_id":observation.user_id,"role":role,"scope":"role-based presentation only"}},
            "requires_human_review":True,"risk_score":risk
        }
