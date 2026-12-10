# src/v2v_sim/attacks/pos_spoof.py
from typing import Any
from v2v_sim.attacks.base import AttackStrategy


class PositionSpoofAttack(AttackStrategy):
    name = "pos_spoof"

    def __init__(
        self,
        offset_m: float = 120.0,
        spoofed_speed: float = 0.0,
        drift_per_tick_m: float = 0.0,
        road_length: float = 1000.0,
    ) -> None:
        self.offset_m = offset_m
        self.spoofed_speed = spoofed_speed
        self.drift_per_tick_m = drift_per_tick_m
        self.road_length = road_length
        self._accumulated_drift: float = 0.0

    def reset(self) -> None:
        self._accumulated_drift = 0.0

    def apply(self, context: dict[str, Any], bsms: list[dict[str, Any]]) -> list[dict[str, Any]]:
        attacker = context.get("attacker")
        road_len = float(context.get("road_length", self.road_length))
        if attacker is None:
            return bsms

        self._accumulated_drift += self.drift_per_tick_m
        total_offset = self.offset_m + self._accumulated_drift

        updated: list[dict[str, Any]] = []
        for bsm in bsms:
            if bsm.get("sender_id") == attacker.vid and bsm.get("attack_type") == "normal":
                spoofed = dict(bsm)
                spoofed["x"] = round((float(bsm["x"]) + total_offset) % road_len, 2)
                spoofed["speed"] = round(self.spoofed_speed, 2)
                spoofed["brake_status"] = 1 if self.spoofed_speed == 0.0 else int(bsm.get("brake_status", 0))
                spoofed["attack_type"] = self.name
                spoofed["is_attack"] = 1
                updated.append(spoofed)
            else:
                updated.append(bsm)

        return updated