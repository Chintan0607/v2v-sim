# src/v2v_sim/attacks/sybil.py
from typing import Any
from v2v_sim.attacks.base import AttackStrategy


class SybilAttack(AttackStrategy):
    name = "sybil"

    def __init__(self, num_ghosts: int = 4, spacing_m: float = 12.0, road_length: float = 1000.0) -> None:
        self.num_ghosts = num_ghosts
        self.spacing_m = spacing_m
        self.road_length = road_length

    def apply(self, context: dict[str, Any], bsms: list[dict[str, Any]]) -> list[dict[str, Any]]:
        attacker = context.get("attacker")
        now = context.get("timestamp", 0.0)
        road_len = float(context.get("road_length", self.road_length))
        if attacker is None:
            return bsms

        out = list(bsms)
        for g in range(1, self.num_ghosts + 1):
            out.append({
                "timestamp": now,
                "sender_id": f"SYBIL_{g:02d}",
                "x": round((float(attacker.x) + g * self.spacing_m) % road_len, 2),
                "y": float(attacker.y),
                "speed": round(float(attacker.speed), 2),
                "acceleration": 0.0,
                "heading": float(attacker.heading),
                "brake_status": 0,
                "rssi": -50.0,
                "attack_type": self.name,
                "is_attack": 1,
            })
        return out