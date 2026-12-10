# tests/test_attacks.py
from dataclasses import dataclass
from v2v_sim.attacks.blackhole import BlackholeAttack
from v2v_sim.attacks.dos_flood import DoSFloodAttack
from v2v_sim.attacks.gps_drift import GPSDriftAttack
from v2v_sim.attacks.pos_spoof import PositionSpoofAttack
from v2v_sim.attacks.replay import ReplayAttack
from v2v_sim.attacks.sybil import SybilAttack


@dataclass
class DummyAttacker:
    vid: str = "VEH_00"
    x: float = 100.0
    y: float = 50.0
    speed: float = 20.0
    heading: float = 0.0


def sample_bsms() -> list[dict]:
    return [
        {
            "timestamp": 1700000000.0,
            "sender_id": "VEH_00",
            "x": 100.0,
            "y": 50.0,
            "speed": 20.0,
            "heading": 0.0,
            "attack_type": "normal",
            "is_attack": 0,
        },
        {
            "timestamp": 1700000000.0,
            "sender_id": "VEH_01",
            "x": 165.0,
            "y": 65.0,
            "speed": 22.0,
            "heading": 0.0,
            "attack_type": "normal",
            "is_attack": 0,
        },
    ]


def test_sybil_and_pos_spoof_and_gps_drift():
    ctx = {"timestamp": 1700000000.1, "attacker": DummyAttacker(), "road_length": 1000.0}

    sybil_res = SybilAttack(num_ghosts=2, spacing_m=10.0).apply(ctx, sample_bsms())
    assert len([m for m in sybil_res if m["attack_type"] == "sybil"]) == 2

    spoof = PositionSpoofAttack(offset_m=120.0, spoofed_speed=0.0)
    spoof_res = spoof.apply(ctx, sample_bsms())
    att = next(m for m in spoof_res if m["sender_id"] == "VEH_00")
    assert att["x"] == 220.0
    assert att["speed"] == 0.0
    assert att["is_attack"] == 1

    drift = GPSDriftAttack(drift_step_m=1.5)
    d1 = next(m for m in drift.apply(ctx, sample_bsms()) if m["sender_id"] == "VEH_00")
    d2 = next(m for m in drift.apply(ctx, sample_bsms()) if m["sender_id"] == "VEH_00")
    assert d1["x"] == 101.5
    assert d2["x"] == 103.0
    drift.reset()
    d3 = next(m for m in drift.apply(ctx, sample_bsms()) if m["sender_id"] == "VEH_00")
    assert d3["x"] == 101.5


def test_dos_replay_and_blackhole():
    ctx = {
        "timestamp": 1700000005.0,
        "attacker": DummyAttacker(),
        "replay_buffer": [
            {"timestamp": 100.0, "sender_id": "VEH_01", "x": 150.0, "y": 65.0, "speed": 20.0, "heading": 0.0}
            for _ in range(5)
        ],
    }

    flood_res = DoSFloodAttack(burst_count=6).apply(ctx, sample_bsms())
    assert len(flood_res) == len(sample_bsms()) + 6

    replay_res = ReplayAttack(min_buffer_size=2, burst_count=1).apply(ctx, sample_bsms())
    assert len([m for m in replay_res if m["attack_type"] == "replay"]) == 1

    bh_res = BlackholeAttack(drop_probability=1.0).apply(ctx, sample_bsms())
    assert all(m["sender_id"] != "VEH_01" for m in bh_res)