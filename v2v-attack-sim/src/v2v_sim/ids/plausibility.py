# src/v2v_sim/ids/plausibility.py
from dataclasses import dataclass
from typing import Any


@dataclass
class PlausibilityChecker:
    max_implied_speed: float = 60.0
    max_msg_per_tick: int = 5
    max_speed_jump: float = 18.0
    consensus_ratio_threshold: float = 0.50
    consensus_speed_floor: float = 4.0
    expected_min_speed: float = 14.0

    def __post_init__(self) -> None:
        self.last_seen: dict[str, dict[str, Any]] = {}

    def reset(self) -> None:
        self.last_seen.clear()

    def set_speed_bounds(self, min_speed: float, max_speed: float) -> None:
        self.expected_min_speed = max(0.0, float(min_speed))
        # Scale consensus floor slightly below expected min speed so low-speed drops stand out
        self.consensus_speed_floor = max(2.0, min(6.0, self.expected_min_speed * 0.35))

    def evaluate(self, bsms: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[str]]:
        alerts: list[str] = []
        counts: dict[str, int] = {}
        enriched: list[dict[str, Any]] = []

        # Majority-consensus check across distinct senders in the current tick
        latest_by_sender: dict[str, dict[str, Any]] = {}
        for bsm in bsms:
            sid = str(bsm["sender_id"])
            counts[sid] = counts.get(sid, 0) + 1
            latest_by_sender[sid] = bsm

        majority_drop_senders: set[str] = set()
        total_senders = len(latest_by_sender)
        if total_senders >= 3:
            low_speed_senders = {
                sid
                for sid, msg in latest_by_sender.items()
                if float(msg.get("speed", 0.0)) <= self.consensus_speed_floor
            }
            ratio = len(low_speed_senders) / total_senders
            if ratio > self.consensus_ratio_threshold:
                majority_drop_senders = low_speed_senders
                alerts.append(
                    f"Majority-51 speed drop consensus ({len(low_speed_senders)}/{total_senders} senders <= {self.consensus_speed_floor:.1f} m/s)"
                )

        for bsm in bsms:
            sid = str(bsm["sender_id"])
            score = 0.0

            prev = self.last_seen.get(sid)
            if prev is not None:
                dt = max(float(bsm["timestamp"]) - float(prev["timestamp"]), 1e-3)
                implied_speed = abs(float(bsm["x"]) - float(prev["x"])) / dt
                speed_delta = abs(float(bsm["speed"]) - float(prev["speed"]))

                if self.max_implied_speed < implied_speed < 500.0:
                    score = 1.0
                    alerts.append(f"Kinematic jump from {sid} ({implied_speed:.1f} m/s)")
                elif speed_delta > self.max_speed_jump:
                    score = max(score, 0.75)
                    alerts.append(f"Speed delta spike from {sid} ({speed_delta:.1f} m/s)")

            if counts[sid] > self.max_msg_per_tick:
                score = 1.0
                if counts[sid] == self.max_msg_per_tick + 1:
                    alerts.append(f"Flood threshold exceeded by {sid}")

            if sid in majority_drop_senders:
                score = max(score, 0.85)

            self.last_seen[sid] = bsm
            enriched.append({
                **bsm,
                "msg_rate_tick": counts[sid],
                "rule_anomaly_score": round(score, 4),
            })

        return enriched, alerts