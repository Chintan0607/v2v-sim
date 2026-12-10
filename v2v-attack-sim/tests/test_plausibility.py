# tests/test_plausibility.py
from v2v_sim.ids.plausibility import PlausibilityChecker


def test_plausibility_normal_vs_anomalies():
    checker = PlausibilityChecker(max_implied_speed=60.0, max_msg_per_tick=3, max_speed_jump=15.0)

    _, alerts0 = checker.evaluate([
        {"timestamp": 10.0, "sender_id": "VEH_01", "x": 100.0, "y": 50.0, "speed": 20.0}
    ])
    _, alerts1 = checker.evaluate([
        {"timestamp": 10.1, "sender_id": "VEH_01", "x": 102.0, "y": 50.0, "speed": 20.0}
    ])
    assert alerts0 == []
    assert alerts1 == []

    enriched_jump, alerts_jump = checker.evaluate([
        {"timestamp": 10.2, "sender_id": "VEH_01", "x": 130.0, "y": 50.0, "speed": 20.0}
    ])
    assert len(alerts_jump) == 1
    assert enriched_jump[0]["rule_anomaly_score"] == 1.0