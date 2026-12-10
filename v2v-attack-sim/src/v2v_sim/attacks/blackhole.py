# src/v2v_sim/attacks/blackhole.py
import random
from typing import Any
from v2v_sim.attacks.base import AttackStrategy


class BlackholeAttack(AttackStrategy):
    name = "blackhole"

    def __init__(self, drop_probability: float = 0.65, seed: int = 42) -> None:
        self.drop_probability = drop_probability
        self._rng = random.Random(seed)

    def reset(self) -> None:
        self._rng = random.Random(42)

    def apply(self, context: dict[str, Any], bsms: list[dict[str, Any]]) -> list[dict[str, Any]]:
        attacker = context.get("attacker")
        if attacker is None:
            return bsms

        filtered: list[dict[str, Any]] = []
        for bsm in bsms:
            sender = bsm.get("sender_id")
            if sender != attacker.vid and bsm.get("attack_type") == "normal":
                if self._rng.random() < self.drop_probability:
                    # Drop message from network (simulating selective blackhole forwarding drop)
                    continue
            filtered.append(bsm)
        return filtered