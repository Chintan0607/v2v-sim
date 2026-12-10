# src/v2v_sim/config.py
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
import yaml


@dataclass
class SimulationConfig:
    num_vehicles: int = 10
    dt: float = 0.1
    road_length: float = 1000.0
    comm_range: float = 300.0
    min_speed: float = 14.0
    max_speed: float = 28.0
    lanes: list[float] = field(default_factory=lambda: [50.0, 65.0])
    replay_buffer_max: int = 120


@dataclass
class PlausibilityConfig:
    max_implied_speed: float = 60.0
    max_msg_per_tick: int = 5
    max_speed_jump: float = 18.0


@dataclass
class MLIDSConfig:
    default_mode: str = "isolation_forest"
    window_size: int = 10
    warmup_rows: int = 120
    score_threshold: float = 0.5
    contamination: float = 0.1
    model_dir: str = "models_store"


@dataclass
class ExportConfig:
    csv_path: str = "data/exports/v2v_dataset.csv"
    parquet_path: str = "data/exports/v2v_dataset.parquet"


@dataclass
class AppConfig:
    simulation: SimulationConfig = field(default_factory=SimulationConfig)
    plausibility: PlausibilityConfig = field(default_factory=PlausibilityConfig)
    ml_ids: MLIDSConfig = field(default_factory=MLIDSConfig)
    export: ExportConfig = field(default_factory=ExportConfig)

    @classmethod
    def from_yaml(cls, path: Path | str) -> "AppConfig":
        cfg_path = Path(path)
        if not cfg_path.exists():
            return cls()
        raw: dict[str, Any] = yaml.safe_load(cfg_path.read_text(encoding="utf-8")) or {}
        return cls(
            simulation=SimulationConfig(**(raw.get("simulation") or {})),
            plausibility=PlausibilityConfig(**(raw.get("plausibility") or {})),
            ml_ids=MLIDSConfig(**(raw.get("ml_ids") or {})),
            export=ExportConfig(**(raw.get("export") or {})),
        )