 # scripts/train_ids.py
from pathlib import Path
import pandas as pd
from sklearn.metrics import classification_report, f1_score, precision_score, recall_score
from sklearn.model_selection import train_test_split
from v2v_sim.ids.features import BaselineAnomalyDetector, FeatureExtractor


def main() -> None:
    csv_path = Path("data/exports/v2v_dataset.csv")
    if not csv_path.exists():
        raise FileNotFoundError(
            f"Missing {csv_path}. Start the server, toggle attacks on, and click 'Export Dataset' first."
        )

    raw_df = pd.read_csv(csv_path)
    if raw_df.empty:
        raise ValueError("Exported dataset is empty.")

    extractor = FeatureExtractor(window_size=10)
    feat_df = extractor.transform_dataframe(raw_df)

    # 1. Unsupervised IsolationForest
    iso = BaselineAnomalyDetector(mode="isolation_forest", contamination=0.1)
    iso.fit(feat_df)
    iso_pred = iso.predict(feat_df)
    iso_path = iso.save(Path("models_store/isolation_forest.joblib"))
    print(f"Saved Isolation Forest -> {iso_path} (flagged={int(iso_pred['ml_pred'].sum())})")

    if "is_attack" in feat_df.columns and feat_df["is_attack"].nunique() > 1:
        y_true = feat_df["is_attack"].astype(int)
        print(
            f"IsoForest vs ground truth -> P={precision_score(y_true, iso_pred['ml_pred'], zero_division=0):.3f} "
            f"R={recall_score(y_true, iso_pred['ml_pred'], zero_division=0):.3f} "
            f"F1={f1_score(y_true, iso_pred['ml_pred'], zero_division=0):.3f}"
        )

        # 2. Supervised RandomForest with train/test split
        train_df, test_df = train_test_split(
            feat_df,
            test_size=0.25,
            random_state=42,
            stratify=y_true,
        )
        rf = BaselineAnomalyDetector(mode="random_forest")
        rf.fit(train_df)
        test_scored = rf.predict(test_df)

        # Refit on full dataset before saving live model
        rf_full = BaselineAnomalyDetector(mode="random_forest").fit(feat_df)
        rf_path = rf_full.save(Path("models_store/random_forest.joblib"))
        print(f"\nSaved Random Forest -> {rf_path}\nTest Set Classification Report:")
        print(classification_report(test_scored["is_attack"].astype(int), test_scored["ml_pred"], digits=3))
    else:
        print("Skipped Random Forest: dataset needs both normal (0) and attack (1) samples.")


if __name__ == "__main__":
    main()