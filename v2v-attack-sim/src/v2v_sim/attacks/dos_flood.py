# src/v2v_sim/attacks/dos_flood.py
from typing import Any
from v2v_sim.attacks.base import AttackStrategy


class DoSFloodAttack(AttackStrategy):
    name = "dos_flood"

    def __init__(self, burst_count: int = 25) -> None:
        self.burst_count = burst_count

    def apply(self, context: dict[str, Any], bsms: list[dict[str, Any]]) -> list[dict[str, Any]]:
        attacker = context.get("attacker")
        now = context.get("timestamp")
        if attacker is None:
            return bsms

        seed_msg = next(
            (msg for msg in bsms if msg.get("sender_id") == attacker.vid),
            None,
        )
        if seed_msg is None:
            return bsms

        out = list(bsms)
        for _ in range(self.burst_count):
            flood_msg = dict(seed_msg)
            if now is not None:
                flood_msg["timestamp"] = now
            flood_msg["attack_type"] = self.name
            flood_msg["is_attack"] = 1
            out.append(flood_msg)

        return out