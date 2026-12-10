# src/v2v_sim/ids/live_detector.py
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
import pandas as pd
from v2v_sim.ids.features import BaselineAnomalyDetector, FeatureExtractor


@dataclass
class LiveMLDetector:
    """Warms up or loads a persisted model, then scores live BSM batches."""

    mode: str = "isolation_forest"
    window_size: int = 10
    warmup_rows: int = 120
    score_threshold: float = 0.5
    contamination: float = 0.1
    model_dir: Path | str = "models_store"
    extractor: FeatureExtractor = field(init=False)
    detector: BaselineAnomalyDetector = field(init=False)
    _warmup_buffer: list[dict[str, Any]] = field(default_factory=list, init=False)
    _fitted: bool = field(default=False, init=False)

    def __post_init__(self) -> None:
        self.extractor = FeatureExtractor(window_size=self.window_size)
        self._init_or_load_detector(self.mode)

    def _model_file(self, mode: str) -> Path:
        return Path(self.model_dir) / f"{mode}.joblib"

    def _init_or_load_detector(self, mode: str) -> None:
        model_path = self._model_file(mode)
        if model_path.exists():
            self.detector = BaselineAnomalyDetector.load(model_path)
            self._fitted = self.detector._is_fitted
            self._warmup_buffer.clear()
        else:
            self.detector = BaselineAnomalyDetector(
                mode=mode,
                contamination=self.contamination,
            )
            self._fitted = False
            self._warmup_buffer.clear()

    @property
    def status(self) -> str:
        if self._fitted:
            return f"ML Ready ({self.mode})"
        return f"Warming up ({len(self._warmup_buffer)}/{self.warmup_rows})"

    def switch_model(self, mode: str) -> None:
        if mode not in {"isolation_forest", "random_forest"}:
            raise ValueError(f"Unsupported mode: {mode}")
        self.mode = mode
        self._init_or_load_detector(mode)

    def save_current_model(self) -> Path | None:
        if not self._fitted:
            return None
        return self.detector.save(self._model_file(self.mode))

    def score_batch(self, bsms: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[str]]:
        if not bsms:
            return [], []

        featured = self.extractor.transform_batch(bsms)
        alerts: list[str] = []

        if not self._fitted:
            self._warmup_buffer.extend(featured)
            if len(self._warmup_buffer) >= self.warmup_rows:
                df_train = pd.DataFrame(self._warmup_buffer)
                can_fit = True
                if self.mode == "random_forest" and (
                    "is_attack" not in df_train.columns or df_train["is_attack"].nunique() < 2
                ):
                    can_fit = False

                if can_fit:
                    self.detector.fit(df_train)
                    self._fitted = True
                    self._warmup_buffer.clear()

            for row in featured:
                row["ml_pred"] = 0
                row["ml_anomaly_score"] = 0.0
            return featured, alerts

        df_live = pd.DataFrame(featured)
        scored_df = self.detector.predict(df_live)
        scored_rows = scored_df.to_dict(orient="records")

        seen_senders: set[str] = set()
        for row in scored_rows:
            pred = int(row.get("ml_pred", 0))
            score = float(row.get("ml_anomaly_score", 0.0))
            sid = str(row.get("sender_id", "UNKNOWN"))
            if (pred == 1 or score >= self.score_threshold) and sid not in seen_senders:
                seen_senders.add(sid)
                alerts.append(
                    f"[ML {self.mode}] Anomaly on {sid} (score={score:.2f}, rate={row.get('msg_rate_tick', 1)})"
                )

        return scored_rows, alerts