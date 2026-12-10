# tests/test_features.py
from pathlib import Path
import pandas as pd
from v2v_sim.ids.features import BaselineAnomalyDetector, FeatureExtractor


def _synthetic_df() -> pd.DataFrame:
    rows = []
    for i in range(40):
        is_atk = 1 if i >= 30 else 0
        x = 100.0 + i * 2.0 + (150.0 if is_atk else 0.0)
        speed = 0.0 if is_atk else 20.0
        rows.append({
            "timestamp": 100.0 + i * 0.1,
            "sender_id": "VEH_00",
            "x": x,
            "y": 50.0,
            "speed": speed,
            "is_attack": is_atk,
        })
    return pd.DataFrame(rows)


def test_feature_extraction_and_detectors(tmp_path: Path):
    df = _synthetic_df()
    extractor = FeatureExtractor(window_size=5)
    feat = extractor.transform_dataframe(df)
    assert "implied_speed" in feat.columns
    assert "win_speed_std" in feat.columns

    iso = BaselineAnomalyDetector(mode="isolation_forest", contamination=0.2).fit(feat)
    iso_scored = iso.predict(feat)
    assert "ml_pred" in iso_scored.columns

    rf = BaselineAnomalyDetector(mode="random_forest", random_state=42).fit(feat)
    rf_path = rf.save(tmp_path / "rf.joblib")
    reloaded = BaselineAnomalyDetector.load(rf_path)
    rf_scored = reloaded.predict(feat)
    assert len(rf_scored) == len(feat)