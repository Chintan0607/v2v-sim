# src/v2v_sim/api/app.py
from pathlib import Path
from fastapi import FastAPI, WebSocket
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from v2v_sim.api.ws_handler import SimulationSession
from v2v_sim.attacks.blackhole import BlackholeAttack
from v2v_sim.attacks.dos_flood import DoSFloodAttack
from v2v_sim.attacks.gps_drift import GPSDriftAttack
from v2v_sim.attacks.majority_51 import Majority51Attack
from v2v_sim.attacks.pos_spoof import PositionSpoofAttack
from v2v_sim.attacks.replay import ReplayAttack
from v2v_sim.attacks.sybil import SybilAttack
from v2v_sim.config import AppConfig
from v2v_sim.engine.simulator import SCENARIO_PRESETS, V2VSimulator
from v2v_sim.exporters.dataset import DatasetExporter
from v2v_sim.ids.live_detector import LiveMLDetector
from v2v_sim.ids.plausibility import PlausibilityChecker

PROJECT_ROOT = Path(__file__).resolve().parents[3]
WEB_DIR = PROJECT_ROOT / "web"
CONFIG_PATH = PROJECT_ROOT / "config" / "sim_config.yaml"

app_cfg = AppConfig.from_yaml(CONFIG_PATH)

app = FastAPI(title="V2V Attack Simulator", version="0.2.0")
if WEB_DIR.exists():
    app.mount("/static", StaticFiles(directory=WEB_DIR), name="static")

sim = V2VSimulator(
    attacks={
        "sybil": SybilAttack(road_length=app_cfg.simulation.road_length),
        "pos_spoof": PositionSpoofAttack(road_length=app_cfg.simulation.road_length),
        "dos_flood": DoSFloodAttack(),
        "replay": ReplayAttack(),
        "gps_drift": GPSDriftAttack(road_length=app_cfg.simulation.road_length),
        "blackhole": BlackholeAttack(),
        "majority_51": Majority51Attack(
            road_length=app_cfg.simulation.road_length,
            comm_range=app_cfg.simulation.comm_range,
        ),
    },
    config=app_cfg.simulation,
    num_attackers=2,
)
checker = PlausibilityChecker(
    max_implied_speed=app_cfg.plausibility.max_implied_speed,
    max_msg_per_tick=app_cfg.plausibility.max_msg_per_tick,
    max_speed_jump=app_cfg.plausibility.max_speed_jump,
    expected_min_speed=app_cfg.simulation.min_speed,
)
checker.set_speed_bounds(app_cfg.simulation.min_speed, app_cfg.simulation.max_speed)

ml_detector = LiveMLDetector(
    mode=app_cfg.ml_ids.default_mode,
    window_size=app_cfg.ml_ids.window_size,
    warmup_rows=app_cfg.ml_ids.warmup_rows,
    score_threshold=app_cfg.ml_ids.score_threshold,
    contamination=app_cfg.ml_ids.contamination,
    model_dir=PROJECT_ROOT / app_cfg.ml_ids.model_dir,
)
exporter = DatasetExporter(
    csv_path=PROJECT_ROOT / app_cfg.export.csv_path,
    parquet_path=PROJECT_ROOT / app_cfg.export.parquet_path,
)
session = SimulationSession(
    sim=sim,
    checker=checker,
    ml_detector=ml_detector,
    exporter=exporter,
)


class AttackToggleRequest(BaseModel):
    attack: str


class PresetRequest(BaseModel):
    preset: str


class ModelSwitchRequest(BaseModel):
    model: str


class SimParamsRequest(BaseModel):
    num_vehicles: int | None = None
    num_attackers: int | None = None
    comm_range: float | None = None
    min_speed: float | None = None
    max_speed: float | None = None


@app.get("/")
async def index():
    return FileResponse(WEB_DIR / "index.html")


@app.get("/health")
async def health():
    return {
        "status": "ok",
        "vehicles": len(sim.vehicles),
        "attacks": sim.enabled,
        "active_preset": sim.active_preset,
        "sim_params": sim.get_params(),
        "ml_status": ml_detector.status,
        "buffered_rows": exporter.buffered_count,
    }


@app.post("/api/attacks/toggle")
async def api_toggle_attack(req: AttackToggleRequest):
    if req.attack not in sim.enabled:
        return {"error": f"Unknown attack '{req.attack}'"}
    new_state = sim.toggle_attack(req.attack)
    return {"attack": req.attack, "enabled": new_state, "attacks": sim.enabled}


@app.post("/api/preset")
async def api_apply_preset(req: PresetRequest):
    if req.preset not in SCENARIO_PRESETS:
        return {"error": f"Unknown preset '{req.preset}'"}
    applied = sim.apply_preset(req.preset)
    checker.reset()
    checker.set_speed_bounds(
        applied["sim_params"]["min_speed"],
        applied["sim_params"]["max_speed"],
    )
    ml_detector.extractor.reset()
    return applied


@app.post("/api/model/switch")
async def api_switch_model(req: ModelSwitchRequest):
    if req.model not in {"isolation_forest", "random_forest"}:
        return {"error": f"Unsupported model '{req.model}'"}
    ml_detector.switch_model(req.model)
    return {"ml_mode": ml_detector.mode, "ml_status": ml_detector.status}


@app.post("/api/params")
async def api_update_params(req: SimParamsRequest):
    updated = sim.reconfigure(
        num_vehicles=req.num_vehicles,
        num_attackers=req.num_attackers,
        comm_range=req.comm_range,
        min_speed=req.min_speed,
        max_speed=req.max_speed,
    )
    checker.reset()
    checker.set_speed_bounds(updated["min_speed"], updated["max_speed"])
    ml_detector.extractor.reset()
    return {"sim_params": updated}


@app.post("/api/export")
async def api_export():
    return exporter.flush()


@app.websocket("/ws")
async def websocket_endpoint(ws: WebSocket):
    await session.stream(ws)