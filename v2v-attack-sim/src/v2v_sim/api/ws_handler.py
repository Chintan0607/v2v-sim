# src/v2v_sim/api/ws_handler.py
import asyncio
import json
from dataclasses import dataclass
from typing import Any
from fastapi import WebSocket, WebSocketDisconnect
from v2v_sim.engine.simulator import V2VSimulator
from v2v_sim.exporters.dataset import DatasetExporter
from v2v_sim.ids.live_detector import LiveMLDetector
from v2v_sim.ids.plausibility import PlausibilityChecker


@dataclass
class SimulationSession:
    sim: V2VSimulator
    checker: PlausibilityChecker
    ml_detector: LiveMLDetector
    exporter: DatasetExporter

    def _sync_checker_bounds(self, params: dict[str, Any] | None = None) -> None:
        source = params or self.sim.get_params()
        self.checker.set_speed_bounds(
            min_speed=float(source.get("min_speed", self.sim.config.min_speed)),
            max_speed=float(source.get("max_speed", self.sim.config.max_speed)),
        )

    @staticmethod
    def _build_attack_breakdown(bsms: list[dict[str, Any]]) -> list[dict[str, Any]]:
        buckets: dict[str, dict[str, Any]] = {}
        for msg in bsms:
            atk_type = str(msg.get("attack_type") or "normal")
            if atk_type not in buckets:
                buckets[atk_type] = {
                    "attack_type": atk_type,
                    "total": 0,
                    "ml_detected": 0,
                    "rule_detected": 0,
                }
            entry = buckets[atk_type]
            entry["total"] += 1
            if int(msg.get("ml_pred", 0)) == 1:
                entry["ml_detected"] += 1
            if float(msg.get("rule_anomaly_score", 0.0)) > 0.0:
                entry["rule_detected"] += 1

        return sorted(
            buckets.values(),
            key=lambda row: (row["attack_type"] == "normal", -row["total"], row["attack_type"]),
        )

    async def handle_command(self, ws: WebSocket, raw_text: str) -> None:
        cmd = json.loads(raw_text)
        action = cmd.get("action")

        if action == "toggle" and cmd.get("attack") in self.sim.enabled:
            self.sim.toggle_attack(cmd["attack"])
        elif action == "apply_preset" and cmd.get("preset"):
            applied = self.sim.apply_preset(cmd["preset"])
            self.checker.reset()
            self._sync_checker_bounds(applied.get("sim_params"))
            self.ml_detector.extractor.reset()
            await ws.send_text(json.dumps({"event": "preset_applied", **applied}))
        elif action == "switch_model" and cmd.get("model") in {"isolation_forest", "random_forest"}:
            self.ml_detector.switch_model(cmd["model"])
        elif action == "update_params":
            updated = self.sim.reconfigure(
                num_vehicles=cmd.get("num_vehicles"),
                num_attackers=cmd.get("num_attackers"),
                comm_range=cmd.get("comm_range"),
                min_speed=cmd.get("min_speed"),
                max_speed=cmd.get("max_speed"),
            )
            self.checker.reset()
            self._sync_checker_bounds(updated)
            self.ml_detector.extractor.reset()
            await ws.send_text(json.dumps({"event": "params_updated", "sim_params": updated}))
        elif action == "save_model":
            saved = self.ml_detector.save_current_model()
            await ws.send_text(json.dumps({
                "event": "model_saved",
                "path": str(saved) if saved else None,
            }))
        elif action == "reset_sim":
            self.sim.reset_simulation()
            self.checker.reset()
            self._sync_checker_bounds()
            self.ml_detector.extractor.reset()
            self.exporter.clear_buffer()
            await ws.send_text(json.dumps({"event": "sim_reset"}))
        elif action == "export":
            result = self.exporter.flush()
            await ws.send_text(json.dumps({"event": "exported", **result}))

    async def stream(self, ws: WebSocket) -> None:
        await ws.accept()
        self._sync_checker_bounds()
        try:
            while True:
                try:
                    raw = await asyncio.wait_for(ws.receive_text(), timeout=0.01)
                    await self.handle_command(ws, raw)
                except asyncio.TimeoutError:
                    pass

                self.sim.step_physics()
                raw_bsms = self.sim.generate_tick_bsms()
                checked_bsms, rule_alerts = self.checker.evaluate(raw_bsms)
                ml_bsms, ml_alerts = self.ml_detector.score_batch(checked_bsms)
                self.exporter.add_rows(ml_bsms)

                attack_count = sum(1 for m in ml_bsms if int(m.get("is_attack", 0)) == 1)
                ml_flagged_count = sum(1 for m in ml_bsms if int(m.get("ml_pred", 0)) == 1)
                combined_alerts = [*ml_alerts, *rule_alerts]
                breakdown = self._build_attack_breakdown(ml_bsms)

                await ws.send_text(json.dumps({
                    "vehicles": self.sim.serialize_vehicles(),
                    "bsms": ml_bsms[-40:],
                    "attacks": self.sim.enabled,
                    "active_preset": self.sim.active_preset,
                    "sim_params": self.sim.get_params(),
                    "alerts": combined_alerts[:10],
                    "attack_breakdown": breakdown,
                    "ml_status": self.ml_detector.status,
                    "ml_mode": self.ml_detector.mode,
                    "total_bsms_tick": len(ml_bsms),
                    "attack_bsms_tick": attack_count,
                    "ml_flagged_tick": ml_flagged_count,
                    "buffered_rows": self.exporter.buffered_count,
                }))
                await asyncio.sleep(self.sim.dt)
        except WebSocketDisconnect:
            pass