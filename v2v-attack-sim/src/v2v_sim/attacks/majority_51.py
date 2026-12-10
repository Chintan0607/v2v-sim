# src/v2v_sim/attacks/majority_51.py
import math
from typing import Any
from v2v_sim.attacks.base import AttackStrategy


class Majority51Attack(AttackStrategy):
    """Simulates a 51% majority-collusion attack across sender identities in range.

    When enabled, over 50% of active senders (combining physical vehicles and
    colluding majority nodes) broadcast coordinated anomalous kinematics (e.g.
    sudden hazard deceleration/stop) to overwhelm minority honest consensus.
    """

    name = "majority_51"

    def __init__(
        self,
        majority_ratio: float = 0.55,
        spoofed_speed: float = 1.0,
        road_length: float = 1000.0,
        comm_range: float = 300.0,
    ) -> None:
        self.majority_ratio = max(0.51, min(0.95, float(majority_ratio)))
        self.spoofed_speed = float(spoofed_speed)
        self.road_length = float(road_length)
        self.comm_range = float(comm_range)

    def _in_range(self, attacker: Any, sender_x: float, sender_y: float, comm_range: float, road_len: float) -> bool:
        if attacker is None:
            return True
        raw_dx = abs(float(attacker.x) - sender_x)
        wrapped_dx = min(raw_dx, road_len - raw_dx)
        dy = float(attacker.y) - sender_y
        return math.hypot(wrapped_dx, dy) <= comm_range

    def apply(self, context: dict[str, Any], bsms: list[dict[str, Any]]) -> list[dict[str, Any]]:
        attacker = context.get("attacker")
        now = context.get("timestamp", 0.0)
        road_len = float(context.get("road_length", self.road_length))
        comm_range = float(context.get("comm_range", self.comm_range))

        base_msgs = [dict(m) for m in bsms]
        in_range_indices = [
            idx
            for idx, m in enumerate(base_msgs)
            if m.get("attack_type") == "normal"
            and self._in_range(attacker, float(m["x"]), float(m["y"]), comm_range, road_len)
        ]
        if not in_range_indices:
            return base_msgs

        # If physical nodes in range are fewer than needed for a strict majority,
        # inject colluding majority nodes so majority control exceeds 50%.
        total_pool = len(in_range_indices)
        required_majority = max(1, math.floor(total_pool * self.majority_ratio) + 1)
        if required_majority * 2 <= total_pool:
            required_majority = (total_pool // 2) + 1

        colluding_indices = set(in_range_indices[:required_majority])
        updated: list[dict[str, Any]] = []

        for idx, msg in enumerate(base_msgs):
            if idx in colluding_indices:
                m_copy = dict(msg)
                m_copy["speed"] = round(self.spoofed_speed, 2)
                m_copy["acceleration"] = -6.5
                m_copy["brake_status"] = 1
                m_copy["attack_type"] = self.name
                m_copy["is_attack"] = 1
                updated.append(m_copy)
            else:
                updated.append(msg)

        # Guarantee strict >50% majority when small vehicle counts exist in range
        attack_in_pool = sum(1 for i in in_range_indices if i in colluding_indices)
        if attack_in_pool * 2 <= len(in_range_indices) and attacker is not None:
            needed = (len(in_range_indices) // 2) + 1 - attack_in_pool
            for c in range(1, max(1, needed) + 1):
                updated.append({
                    "timestamp": now,
                    "sender_id": f"MAJ51_{c:02d}",
                    "x": round(float(attacker.x), 2),
                    "y": float(attacker.y),
                    "speed": round(self.spoofed_speed, 2),
                    "acceleration": -6.5,
                    "heading": float(attacker.heading),
                    "brake_status": 1,
                    "rssi": -48.0,
                    "attack_type": self.name,
                    "is_attack": 1,
                })

        return updated