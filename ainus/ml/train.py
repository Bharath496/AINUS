"""Train reproducible demonstration models on generated data."""
import argparse
from pathlib import Path
import joblib
import numpy as np
from sklearn.ensemble import IsolationForest, RandomForestClassifier

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--output",default="artifacts")
    args=parser.parse_args()
    rng=np.random.default_rng(42)
    normal=np.column_stack([rng.normal(65,4,3000),rng.normal(.3,.07,3000),
        rng.normal(5.4,.35,3000),rng.normal(10.5,1,3000),rng.uniform(0,8000,3000)])
    faulty=np.column_stack([rng.normal(82,9,600),rng.normal(.75,.22,600),
        rng.normal(4.8,.6,600),rng.normal(13.5,2,600),rng.uniform(0,10000,600)])
    x=np.vstack([normal,faulty]); y=np.r_[np.zeros(len(normal)),np.ones(len(faulty))]
    model={"anomaly":IsolationForest(n_estimators=200,contamination=.04,random_state=42).fit(normal),
        "fault":RandomForestClassifier(n_estimators=200,class_weight="balanced",random_state=42).fit(x,y),
        "features":["temperature","vibration","pressure","current","operating_hours"],
        "data_notice":"Synthetic demonstration data; not validated for industrial use."}
    output=Path(args.output); output.mkdir(parents=True,exist_ok=True)
    joblib.dump(model,output/"ainus_demo_models.joblib")
    print(f"Saved demo models to {output.resolve()}")

if __name__=="__main__": main()
