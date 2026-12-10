# src/v2v_sim/engine/simulator.py
from dataclasses import asdict
import random
import time
from typing import Any
from v2v_sim.attacks.base import AttackStrategy
from v2v_sim.config import SimulationConfig
from v2v_sim.engine.broadcaster import BSMBroadcaster
from v2v_sim.engine.mobility import MobilityEngine
from v2v_sim.models.vehicle import Vehicle

SCENARIO_PRESETS: dict[str, dict[str, Any]] = {
    "baseline_highway": {
        "label": "Baseline Highway",
        "params": {
            "num_vehicles": 12,
            "num_attackers": 1,
            "comm_range": 300.0,
            "min_speed": 18.0,
            "max_speed": 30.0,
        },
        "attacks": {},
    },
    "highway_flood": {
        "label": "Highway Flood + Spoof",
        "params": {
            "num_vehicles": 16,
            "num_attackers": 2,
            "comm_range": 350.0,
            "min_speed": 16.0,
            "max_speed": 32.0,
        },
        "attacks": {"dos_flood": True, "pos_spoof": True},
    },
    "stealth_drift": {
        "label": "Stealth GPS Drift",
        "params": {
            "num_vehicles": 10,
            "num_attackers": 2,
            "comm_range": 250.0,
            "min_speed": 14.0,
            "max_speed": 26.0,
        },
        "attacks": {"gps_drift": True, "blackhole": True},
    },
    "majority_takeover": {
        "label": "51% Majority Takeover",
        "params": {
            "num_vehicles": 12,
            "num_attackers": 3,
            "comm_range": 300.0,
            "min_speed": 16.0,
            "max_speed": 28.0,
        },
        "attacks": {"majority_51": True},
    },
    "multi_attack": {
        "label": "Multi-Attack Storm",
        "params": {
            "num_vehicles": 14,
            "num_attackers": 3,
            "comm_range": 300.0,
            "min_speed": 15.0,
            "max_speed": 28.0,
        },
        "attacks": {"sybil": True, "pos_spoof": True, "dos_flood": True, "replay": True, "majority_51": True},
    },
}


class V2VSimulator:
    def __init__(
        self,
        attacks: dict[str, AttackStrategy],
        config: SimulationConfig | None = None,
        num_attackers: int = 2,
    ) -> None:
        self.config = config or SimulationConfig()
        self.dt = self.config.dt
        self.road_length = self.config.road_length
        self.num_attackers = max(1, min(max(1, self.config.num_vehicles - 1), int(num_attackers)))
        self.attacks = attacks
        self.enabled: dict[str, bool] = {name: False for name in attacks}
        self.active_preset: str | None = None
        self.replay_buffer: list[dict[str, Any]] = []
        self.vehicles: dict[str, Vehicle] = {}
        self.mobility = MobilityEngine(
            road_length=self.config.road_length,
            min_speed=self.config.min_speed,
            max_speed=self.config.max_speed,
        )
        self.broadcaster = BSMBroadcaster(comm_range=self.config.comm_range)
        self._init_vehicles()

    def _init_vehicles(self) -> None:
        lanes = self.config.lanes or [50.0, 65.0]
        spacing = self.road_length / max(self.config.num_vehicles, 1)
        attacker_cap = max(1, min(self.num_attackers, max(1, self.config.num_vehicles - 1)))
        self.vehicles.clear()

        for i in range(self.config.num_vehicles):
            vid = f"VEH_{i:02d}"
            self.vehicles[vid] = Vehicle(
                vid=vid,
                x=round(i * spacing, 2),
                y=lanes[i % len(lanes)],
                speed=round(random.uniform(self.config.min_speed, self.config.max_speed), 2),
                heading=90.0,
                is_attacker=(i < attacker_cap),
            )

    def reconfigure(
        self,
        num_vehicles: int | None = None,
        comm_range: float | None = None,
        min_speed: float | None = None,
        max_speed: float | None = None,
        num_attackers: int | None = None,
    ) -> dict[str, Any]:
        if num_vehicles is not None:
            self.config.num_vehicles = max(2, min(100, int(num_vehicles)))
        if num_attackers is not None:
            self.num_attackers = max(1, min(self.config.num_vehicles - 1, int(num_attackers)))
        else:
            self.num_attackers = max(1, min(self.config.num_vehicles - 1, self.num_attackers))
        if comm_range is not None:
            self.config.comm_range = max(20.0, min(2000.0, float(comm_range)))
        if min_speed is not None:
            self.config.min_speed = max(0.0, float(min_speed))
        if max_speed is not None:
            self.config.max_speed = max(self.config.min_speed + 0.5, float(max_speed))
        if self.config.min_speed > self.config.max_speed:
            self.config.min_speed = max(0.0, self.config.max_speed - 0.5)

        self.mobility.min_speed = self.config.min_speed
        self.mobility.max_speed = self.config.max_speed
        self.broadcaster.comm_range = self.config.comm_range
        self.replay_buffer.clear()
        self._init_vehicles()
        return self.get_params()

    def apply_preset(self, preset_name: str) -> dict[str, Any]:
        if preset_name not in SCENARIO_PRESETS:
            raise KeyError(f"Unknown preset: {preset_name}")
        preset = SCENARIO_PRESETS[preset_name]

        for name, strategy in self.attacks.items():
            desired = bool(preset.get("attacks", {}).get(name, False))
            self.enabled[name] = desired
            if not desired and hasattr(strategy, "reset"):
                strategy.reset()

        params = preset.get("params", {})
        self.reconfigure(
            num_vehicles=params.get("num_vehicles"),
            num_attackers=params.get("num_attackers"),
            comm_range=params.get("comm_range"),
            min_speed=params.get("min_speed"),
            max_speed=params.get("max_speed"),
        )
        self.active_preset = preset_name
        return {
            "preset": preset_name,
            "label": preset["label"],
            "sim_params": self.get_params(),
            "attacks": dict(self.enabled),
        }

    def get_params(self) -> dict[str, Any]:
        return {
            "num_vehicles": self.config.num_vehicles,
            "num_attackers": self.num_attackers,
            "comm_range": self.config.comm_range,
            "min_speed": self.config.min_speed,
            "max_speed": self.config.max_speed,
        }

    def reset_simulation(self) -> None:
        for name, strategy in self.attacks.items():
            self.enabled[name] = False
            if hasattr(strategy, "reset"):
                strategy.reset()
        self.active_preset = None
        self.replay_buffer.clear()
        self._init_vehicles()

    def toggle_attack(self, name: str) -> bool:
        if name not in self.enabled:
            raise KeyError(f"Unknown attack: {name}")
        self.enabled[name] = not self.enabled[name]
        self.active_preset = None
        strategy = self.attacks.get(name)
        if not self.enabled[name] and hasattr(strategy, "reset"):
            strategy.reset()
        return self.enabled[name]

    def get_attackers(self) -> list[Vehicle]:
        return [v for v in self.vehicles.values() if v.is_attacker]

    def get_attacker(self) -> Vehicle | None:
        attackers = self.get_attackers()
        return attackers[0] if attackers else None

    def step_physics(self) -> None:
        self.mobility.step(self.vehicles, self.dt)

    def generate_tick_bsms(self) -> list[dict[str, Any]]:
        now = time.time()
        bsms = self.broadcaster.build_tick_bsms(self.vehicles, timestamp=now)
        baseline_clean = [dict(m) for m in bsms]
        attackers = self.get_attackers()

        ctx: dict[str, Any] = {
            "timestamp": now,
            "attacker": attackers[0] if attackers else None,
            "attackers": attackers,
            "vehicles": self.vehicles,
            "replay_buffer": self.replay_buffer,
            "comm_range": self.config.comm_range,
            "road_length": self.road_length,
        }

        for name, strategy in self.attacks.items():
            if self.enabled.get(name):
                bsms = strategy.apply(ctx, bsms)

        self.replay_buffer.extend(baseline_clean)
        max_buf = self.config.replay_buffer_max
        if len(self.replay_buffer) > max_buf:
            self.replay_buffer = self.replay_buffer[-max_buf:]

        return bsms

    def serialize_vehicles(self) -> list[dict[str, Any]]:
        return [asdict(v) for v in self.vehicles.values()]