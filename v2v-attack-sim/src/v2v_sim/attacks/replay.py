# src/v2v_sim/attacks/replay.py
from typing import Any
from v2v_sim.attacks.base import AttackStrategy


class ReplayAttack(AttackStrategy):
    name = "replay"

    def __init__(self, min_buffer_size: int = 15, burst_count: int = 2) -> None:
        self.min_buffer_size = min_buffer_size
        self.burst_count = burst_count

    def apply(self, context: dict[str, Any], bsms: list[dict[str, Any]]) -> list[dict[str, Any]]:
        replay_buffer: list[dict[str, Any]] = context.get("replay_buffer", [])
        now = context.get("timestamp")

        if len(replay_buffer) <= self.min_buffer_size:
            return bsms

        out = list(bsms)
        replayed_items = 0
        while replayed_items < self.burst_count and replay_buffer:
            stale = dict(replay_buffer.pop(0))
            if now is not None:
                stale["timestamp"] = now
            stale["attack_type"] = self.name
            stale["is_attack"] = 1
            out.append(stale)
            replayed_items += 1

        return out