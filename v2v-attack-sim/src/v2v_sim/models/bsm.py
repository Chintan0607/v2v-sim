# src/v2v_sim/models/bsm.py
from dataclasses import asdict, dataclass


@dataclass
class BSM:
    timestamp: float
    sender_id: str
    x: float
    y: float
    speed: float
    acceleration: float = 0.0
    heading: float = 0.0
    brake_status: int = 0
    rssi: float = -55.0
    attack_type: str = "normal"
    is_attack: int = 0

    def to_dict(self) -> dict:
        return asdict(self)