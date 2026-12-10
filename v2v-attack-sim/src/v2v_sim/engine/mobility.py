# src/v2v_sim/engine/mobility.py
import random
from v2v_sim.models.vehicle import Vehicle


class MobilityEngine:
    """Updates longitudinal speed, acceleration, and road coordinates with safe car-following."""

    def __init__(
        self,
        road_length: float = 1000.0,
        min_speed: float = 14.0,
        max_speed: float = 28.0,
        safe_gap_m: float = 18.0,
    ) -> None:
        self.road_length = road_length
        self.min_speed = min_speed
        self.max_speed = max_speed
        self.safe_gap_m = safe_gap_m

    def step(self, vehicles: dict[str, Vehicle], dt: float) -> None:
        ordered = sorted(vehicles.values(), key=lambda v: v.x)
        count = len(ordered)

        for idx, veh in enumerate(ordered):
            target_accel = random.uniform(-1.2, 1.2)

            if count > 1:
                leader = ordered[(idx + 1) % count]
                gap = (leader.x - veh.x) % self.road_length
                if 0.0 < gap < self.safe_gap_m and veh.speed > leader.speed:
                    target_accel = -3.5

            veh.acceleration = target_accel
            veh.step(
                dt=dt,
                road_length=self.road_length,
                min_speed=self.min_speed,
                max_speed=self.max_speed,
            )