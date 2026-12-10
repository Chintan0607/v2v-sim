# src/v2v_sim/ids/features.py
from collections import defaultdict, deque
from dataclasses import dataclass, field
import math
from pathlib import Path
from typing import Any
import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest, RandomForestClassifier
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

FEATURE_COLUMNS: list[str] = [
    "dx",
    "dy",
    "dspeed",
    "dt",
    "implied_speed",
    "speed_discrepancy",
    "msg_rate_tick",
    "inter_arrival_mean",
    "inter_arrival_std",
    "win_speed_std",
    "win_x_span",
]


@dataclass
class _SenderHistory:
    window_size: int = 10
    bsms: deque[dict[str, Any]] = field(init=False)
    inter_arrivals: deque[float] = field(init=False)

    def __post_init__(self) -> None:
        self.bsms = deque(maxlen=self.window_size)
        self.inter_arrivals = deque(maxlen=self.window_size)


class FeatureExtractor:
    """Computes windowed kinematic and beacon-rate features per sender_id."""

    def __init__(self, window_size: int = 10) -> None:
        self.window_size = window_size
        self._histories: dict[str, _SenderHistory] = defaultdict(
            lambda: _SenderHistory(window_size=self.window_size)
        )

    def reset(self) -> None:
        self._histories.clear()

    def transform_batch(self, bsms: list[dict[str, Any]]) -> list[dict[str, Any]]:
        tick_counts: dict[str, int] = defaultdict(int)
        for bsm in bsms:
            tick_counts[str(bsm["sender_id"])] += 1

        enriched: list[dict[str, Any]] = []
        for bsm in bsms:
            sid = str(bsm["sender_id"])
            ts = float(bsm["timestamp"])
            x = float(bsm["x"])
            y = float(bsm["y"])
            speed = float(bsm["speed"])
            rate_tick = int(bsm.get("msg_rate_tick", tick_counts[sid]))

            hist = self._histories[sid]
            prev = hist.bsms[-1] if hist.bsms else None

            if prev is not None:
                dt = max(ts - float(prev["timestamp"]), 1e-3)
                dx = x - float(prev["x"])
                dy = y - float(prev["y"])
                dspeed = speed - float(prev["speed"])
                dist = math.hypot(dx, dy)
                implied_speed = dist / dt
                hist.inter_arrivals.append(dt)
            else:
                dt = 0.0
                dx = 0.0
                dy = 0.0
                dspeed = 0.0
                implied_speed = speed

            speed_discrepancy = abs(implied_speed - speed)

            if hist.inter_arrivals:
                arr = np.asarray(hist.inter_arrivals, dtype=float)
                iat_mean = float(np.mean(arr))
                iat_std = float(np.std(arr)) if len(arr) > 1 else 0.0
            else:
                iat_mean = 0.0
                iat_std = 0.0

            if len(hist.bsms) >= 2:
                speeds = np.array([float(m["speed"]) for m in hist.bsms], dtype=float)
                xs = np.array([float(m["x"]) for m in hist.bsms], dtype=float)
                win_speed_std = float(np.std(speeds))
                win_x_span = float(np.max(xs) - np.min(xs))
            else:
                win_speed_std = 0.0
                win_x_span = 0.0

            hist.bsms.append(dict(bsm))

            enriched.append({
                **bsm,
                "dx": round(dx, 4),
                "dy": round(dy, 4),
                "dspeed": round(dspeed, 4),
                "dt": round(dt, 4),
                "implied_speed": round(implied_speed, 4),
                "speed_discrepancy": round(speed_discrepancy, 4),
                "msg_rate_tick": rate_tick,
                "inter_arrival_mean": round(iat_mean, 4),
                "inter_arrival_std": round(iat_std, 4),
                "win_speed_std": round(win_speed_std, 4),
                "win_x_span": round(win_x_span, 4),
            })

        return enriched

    def transform_dataframe(self, df: pd.DataFrame) -> pd.DataFrame:
        if df.empty:
            return df.copy()
        records = df.sort_values("timestamp", kind="mergesort").to_dict(orient="records")
        return pd.DataFrame(self.transform_batch(records))


class BaselineAnomalyDetector:
    """Unsupervised (IsolationForest) or supervised (RandomForest) BSM detector."""

    def __init__(
        self,
        mode: str = "isolation_forest",
        contamination: float = 0.1,
        random_state: int = 42,
        feature_cols: list[str] | None = None,
    ) -> None:
        if mode not in {"isolation_forest", "random_forest"}:
            raise ValueError(f"Unsupported mode: {mode}")
        self.mode = mode
        self.contamination = contamination
        self.random_state = random_state
        self.feature_cols = list(feature_cols) if feature_cols else list(FEATURE_COLUMNS)
        self.model: Any = None
        self._is_fitted = False

    def _build_X(self, df: pd.DataFrame) -> np.ndarray:
        missing = [c for c in self.feature_cols if c not in df.columns]
        if missing:
            raise ValueError(f"Missing required feature columns: {missing}")
        X = df[self.feature_cols].apply(pd.to_numeric, errors="coerce").fillna(0.0)
        return X.to_numpy(dtype=float)

    def fit(self, df: pd.DataFrame) -> "BaselineAnomalyDetector":
        X = self._build_X(df)
        if len(X) == 0:
            raise ValueError("Cannot fit detector on an empty DataFrame.")

        if self.mode == "isolation_forest":
            self.model = Pipeline([
                ("scaler", StandardScaler()),
                ("clf", IsolationForest(
                    contamination=self.contamination,
                    random_state=self.random_state,
                )),
            ])
            self.model.fit(X)
        else:
            if "is_attack" not in df.columns:
                raise ValueError("Supervised random_forest mode requires 'is_attack' column.")
            y = df["is_attack"].astype(int).to_numpy()
            self.model = RandomForestClassifier(
                n_estimators=100,
                random_state=self.random_state,
                n_jobs=-1,
            )
            self.model.fit(X, y)

        self._is_fitted = True
        return self

    def predict(self, df: pd.DataFrame) -> pd.DataFrame:
        if not self._is_fitted or self.model is None:
            raise RuntimeError("Detector must be fitted before calling predict().")

        out = df.copy()
        if out.empty:
            out["ml_pred"] = []
            out["ml_anomaly_score"] = []
            return out

        X = self._build_X(out)
        if self.mode == "isolation_forest":
            raw_pred = self.model.predict(X)
            preds = (raw_pred == -1).astype(int)
            raw_scores = -self.model.named_steps["clf"].decision_function(
                self.model.named_steps["scaler"].transform(X)
            )
            scores = np.clip(raw_scores, 0.0, 1.0)
        else:
            preds = self.model.predict(X).astype(int)
            proba = self.model.predict_proba(X)
            attack_idx = list(self.model.classes_).index(1) if 1 in self.model.classes_ else 0
            scores = proba[:, attack_idx]

        out["ml_pred"] = preds
        out["ml_anomaly_score"] = np.round(scores, 4)
        return out

    def save(self, path: Path | str) -> Path:
        out_path = Path(path)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        joblib.dump(
            {
                "mode": self.mode,
                "contamination": self.contamination,
                "random_state": self.random_state,
                "feature_cols": self.feature_cols,
                "model": self.model,
                "is_fitted": self._is_fitted,
            },
            out_path,
        )
        return out_path

    @classmethod
    def load(cls, path: Path | str) -> "BaselineAnomalyDetector":
        bundle = joblib.load(Path(path))
        obj = cls(
            mode=bundle["mode"],
            contamination=bundle.get("contamination", 0.1),
            random_state=bundle.get("random_state", 42),
            feature_cols=bundle.get("feature_cols", FEATURE_COLUMNS),
        )
        obj.model = bundle["model"]
        obj._is_fitted = bool(bundle.get("is_fitted", True))
        return obj