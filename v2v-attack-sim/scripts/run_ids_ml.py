# scripts/run_ids_ml.py
from pathlib import Path
import pandas as pd
from sklearn.metrics import classification_report
from v2v_sim.ids.features import BaselineAnomalyDetector, FeatureExtractor

csv_path = Path("data/exports/v2v_dataset.csv")
if not csv_path.exists():
    raise FileNotFoundError(
        f"Missing {csv_path}. Run the simulator, toggle attacks, and click 'Export Dataset CSV' first."
    )

raw_df = pd.read_csv(csv_path)
extractor = FeatureExtractor(window_size=10)
feat_df = extractor.transform_dataframe(raw_df)

# Unsupervised baseline (no labels needed at inference)
iso = BaselineAnomalyDetector(mode="isolation_forest", contamination=0.1)
iso.fit(feat_df)
scored_iso = iso.predict(feat_df)
print("Isolation Forest predicted anomalies:", int(scored_iso["ml_pred"].sum()))

# Supervised baseline (uses ground-truth is_attack column from simulator logs)
if "is_attack" in feat_df.columns and feat_df["is_attack"].nunique() > 1:
    rf = BaselineAnomalyDetector(mode="random_forest")
    rf.fit(feat_df)
    scored_rf = rf.predict(feat_df)
    print("\nRandom Forest Report:")
    print(classification_report(scored_rf["is_attack"], scored_rf["ml_pred"], digits=3))
else:
    print("Skipped Random Forest: need both normal (0) and attack (1) rows in exported CSV.")