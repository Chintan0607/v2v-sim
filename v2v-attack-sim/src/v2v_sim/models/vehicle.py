# src/v2v_sim/models/vehicle.py
from dataclasses import dataclass
import math


@dataclass
class Vehicle:
    vid: str
    x: float
    y: float
    speed: float
    acceleration: float = 0.0
    heading: float = 0.0
    brake_status: int = 0
    is_attacker: bool = False

    def step(
        self,
        dt: float,
        road_length: float = 1000.0,
        min_speed: float = 5.0,
        max_speed: float = 35.0,
    ) -> None:
        prev_speed = self.speed
        self.speed = max(min_speed, min(max_speed, self.speed + self.acceleration * dt))
        self.acceleration = round((self.speed - prev_speed) / max(dt, 1e-6), 3)
        self.brake_status = 1 if self.acceleration < -1.5 else 0
        self.x = round((self.x + self.speed * math.cos(self.heading) * dt) % road_length, 4)