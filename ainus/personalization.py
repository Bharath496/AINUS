"""Privacy-conscious organization and per-asset context for the MVP."""
from collections import defaultdict, deque
from statistics import mean, pstdev

class AssetProfileStore:
    def __init__(self, window=200):
        self._history = defaultdict(lambda: deque(maxlen=window))
        self._organization = {"demo-factory":{"production_criticality":"high",
            "maintenance_window":"planned downtime","policy":"operator review required"}}

    def update(self, organization_id, asset_id, values):
        self._history[(organization_id,asset_id)].append(values)

    def context(self, organization_id, asset_id):
        history = list(self._history[(organization_id,asset_id)])
        org = self._organization.get(organization_id, {
            "production_criticality":"unknown","maintenance_window":"not configured",
            "policy":"operator review required"})
        metrics = {}
        for key in ("temperature","vibration","pressure","current"):
            values = [float(row[key]) for row in history]
            metrics[key] = {"count":len(values),
                "mean":round(mean(values),3) if values else None,
                "std":round(pstdev(values),3) if len(values)>1 else None}
        return {"organization":org,"asset_baseline":metrics,
            "baseline_observations":len(history),
            "personalization_status":"warming_up" if len(history)<20 else "active"}

    def baseline_deviation(self, organization_id, asset_id, values):
        context = self.context(organization_id,asset_id)
        result = {}
        for key, stats in context["asset_baseline"].items():
            if stats["count"]>=10 and stats["std"] and stats["std"]>1e-8:
                result[key] = abs(values[key]-stats["mean"])/stats["std"]
            else:
                result[key] = 0.0
        return result
