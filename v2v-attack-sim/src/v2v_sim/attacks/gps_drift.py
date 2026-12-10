# src/v2v_sim/attacks/gps_drift.py
from typing import Any
from v2v_sim.attacks.base import AttackStrategy


class GPSDriftAttack(AttackStrategy):
    name = "gps_drift"

    def __init__(self, drift_step_m: float = 0.6, road_length: float = 1000.0) -> None:
        self.drift_step_m = drift_step_m
        self.road_length = road_length
        self._drift_offset: float = 0.0

    def reset(self) -> None:
        self._drift_offset = 0.0

    def apply(self, context: dict[str, Any], bsms: list[dict[str, Any]]) -> list[dict[str, Any]]:
        attacker = context.get("attacker")
        road_len = float(context.get("road_length", self.road_length))
        if attacker is None:
            return bsms

        self._drift_offset += self.drift_step_m
        updated: list[dict[str, Any]] = []
        for bsm in bsms:
            if bsm.get("sender_id") == attacker.vid and bsm.get("attack_type") == "normal":
                drifted = dict(bsm)
                drifted["x"] = round((float(bsm["x"]) + self._drift_offset) % road_len, 2)
                drifted["attack_type"] = self.name
                drifted["is_attack"] = 1
                updated.append(drifted)
            else:
                updated.append(bsm)
        return updated