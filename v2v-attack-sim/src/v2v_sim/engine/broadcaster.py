# src/v2v_sim/engine/broadcaster.py
import math
from v2v_sim.models.bsm import BSM
from v2v_sim.models.vehicle import Vehicle


class BSMBroadcaster:
    """Generates baseline Basic Safety Messages and models distance-based RSSI."""

    def __init__(self, comm_range: float = 300.0, ref_rssi_dbm: float = -45.0) -> None:
        self.comm_range = comm_range
        self.ref_rssi_dbm = ref_rssi_dbm

    def estimate_rssi(self, distance_m: float) -> float:
        d = max(distance_m, 1.0)
        # Log-distance path loss proxy (path-loss exponent ~ 2.2)
        rssi = self.ref_rssi_dbm - 22.0 * math.log10(d)
        return round(max(-110.0, min(-20.0, rssi)), 2)

    def build_tick_bsms(
        self,
        vehicles: dict[str, Vehicle],
        timestamp: float,
    ) -> list[dict]:
        veh_list = list(vehicles.values())
        bsms: list[dict] = []

        for v in veh_list:
            nearest_dist = self.comm_range * 0.25
            if len(veh_list) > 1:
                dists = [
                    math.hypot(v.x - other.x, v.y - other.y)
                    for other in veh_list
                    if other.vid != v.vid
                ]
                if dists:
                    nearest_dist = min(dists)

            msg = BSM(
                timestamp=timestamp,
                sender_id=v.vid,
                x=round(v.x, 2),
                y=round(v.y, 2),
                speed=round(v.speed, 2),
                acceleration=round(v.acceleration, 2),
                heading=v.heading,
                brake_status=v.brake_status,
                rssi=self.estimate_rssi(nearest_dist),
                attack_type="normal",
                is_attack=0,
            ).to_dict()
            bsms.append(msg)

        return bsms