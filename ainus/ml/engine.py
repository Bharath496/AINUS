import numpy as np
from sklearn.ensemble import IsolationForest, RandomForestClassifier

FEATURES = ["temperature","vibration","pressure","current","operating_hours"]

class MLEngine:
    """Synthetic demo ensemble. Retrain and validate on representative plant data."""
    def __init__(self):
        self.anomaly = IsolationForest(n_estimators=120, contamination=.04, random_state=42)
        self.fault = RandomForestClassifier(n_estimators=160,max_depth=8,random_state=42,class_weight="balanced")
        self._fit_demo()
        self.ready = True

    def _fit_demo(self):
        rng = np.random.default_rng(42)
        normal = np.column_stack([rng.normal(65,4,900),rng.normal(.30,.07,900),
            rng.normal(5.4,.35,900),rng.normal(10.5,1,900),rng.uniform(0,8000,900)])
        faulty = np.column_stack([rng.normal(82,9,180),rng.normal(.75,.22,180),
            rng.normal(4.8,.6,180),rng.normal(13.5,2,180),rng.uniform(0,10000,180)])
        x = np.vstack([normal,faulty])
        y = np.r_[np.zeros(len(normal)),np.ones(len(faulty))]
        self.anomaly.fit(normal)
        self.fault.fit(x,y)

    def predict(self, values):
        vector = np.array([[values[name] for name in FEATURES]],dtype=float)
        raw = float(self.anomaly.decision_function(vector)[0])
        anomaly_score = float(np.clip(1/(1+np.exp(5*raw)),0,1))
        fault_probability = float(self.fault.predict_proba(vector)[0][1])
        return round(anomaly_score,4),round(fault_probability,4)
