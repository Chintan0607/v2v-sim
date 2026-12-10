const ROAD_LENGTH = 1000.0;
const MAX_HISTORY = 120;
const wsProtocol = window.location.protocol === "https:" ? "wss:" : "ws:";
const wsUrl = `${wsProtocol}//${window.location.host}/ws`;

const statusEl = document.getElementById("ws-status");
const mlStatusEl = document.getElementById("ml-status");
const tickEl = document.getElementById("tick-counter");
const bufEl = document.getElementById("buf-counter");
const alertsEl = document.getElementById("alerts-list");
const breakdownTbodyEl = document.getElementById("breakdown-tbody");
const bsmTbodyEl = document.getElementById("bsm-tbody");
const exportBtn = document.getElementById("export-btn");
const resetSimBtn = document.getElementById("reset-sim-btn");
const saveModelBtn = document.getElementById("save-model-btn");
const statusMsgEl = document.getElementById("status-msg");

const vehInput = document.getElementById("param-vehicles");
const rangeInput = document.getElementById("param-range");
const minSpeedInput = document.getElementById("param-min-speed");
const maxSpeedInput = document.getElementById("param-max-speed");
const applyParamsBtn = document.getElementById("apply-params-btn");

const roadCanvas = document.getElementById("road-canvas");
const roadCtx = roadCanvas.getContext("2d");
const trendCanvas = document.getElementById("trend-canvas");
const trendCtx = trendCanvas.getContext("2d");

const presetButtons = Array.from(document.querySelectorAll(".preset-btn"));
const attackButtons = Array.from(document.querySelectorAll(".attack-btn"));
const modelButtons = Array.from(document.querySelectorAll(".model-btn"));

let socket = null;
let paramsDirty = false;
const history = {
  total: [],
  attack: [],
  ml: [],
};

[vehInput, rangeInput, minSpeedInput, maxSpeedInput].forEach((inp) => {
  inp.addEventListener("input", () => {
    paramsDirty = true;
  });
});

function connect() {
  socket = new WebSocket(wsUrl);

  socket.onopen = () => {
    statusEl.textContent = "Connected";
    statusEl.className = "badge badge-online";
  };

  socket.onclose = () => {
    statusEl.textContent = "Disconnected";
    statusEl.className = "badge badge-offline";
    setTimeout(connect, 1500);
  };

  socket.onmessage = (event) => {
    const data = JSON.parse(event.data);
    if (data.event === "exported") {
      const pqNote = data.parquet_exported ? " + Parquet" : "";
      statusMsgEl.textContent = `Exported ${data.rows} rows to CSV${pqNote}.`;
      return;
    }
    if (data.event === "model_saved") {
      statusMsgEl.textContent = data.path
        ? `Saved model to ${data.path}`
        : "Model not fitted yet; wait for warm-up to finish.";
      return;
    }
    if (data.event === "params_updated") {
      statusMsgEl.textContent = "Simulation parameters updated.";
      return;
    }
    if (data.event === "preset_applied") {
      statusMsgEl.textContent = `Applied preset: ${data.label}`;
      return;
    }
    if (data.event === "sim_reset") {
      history.total.length = 0;
      history.attack.length = 0;
      history.ml.length = 0;
      statusMsgEl.textContent = "Simulation reset.";
      return;
    }

    if (data.ml_status) mlStatusEl.textContent = data.ml_status;
    if (data.ml_mode) syncModelButtons(data.ml_mode);
    if (data.sim_params) syncParamsInputs(data.sim_params);
    syncPresetButtons(data.active_preset || null);

    const totalTick = Number(data.total_bsms_tick ?? 0);
    const atkTick = Number(data.attack_bsms_tick ?? 0);
    const mlTick = Number(data.ml_flagged_tick ?? 0);

    tickEl.textContent = `BSMs/tick: ${totalTick}`;
    bufEl.textContent = `Buffered: ${data.buffered_rows ?? 0}`;

    pushMetric(history.total, totalTick);
    pushMetric(history.attack, atkTick);
    pushMetric(history.ml, mlTick);

    syncAttackButtons(data.attacks || {});
    drawRoad(data.vehicles || [], data.bsms || []);
    drawTrendChart();
    renderBreakdown(data.attack_breakdown || []);
    renderAlerts(data.alerts || []);
    renderBsmTable(data.bsms || []);
  };
}

function pushMetric(arr, val) {
  arr.push(val);
  if (arr.length > MAX_HISTORY) arr.shift();
}

function sendAction(payload) {
  if (socket && socket.readyState === WebSocket.OPEN) {
    socket.send(JSON.stringify(payload));
  }
}

function syncPresetButtons(activePreset) {
  for (const btn of presetButtons) {
    btn.classList.toggle("active", btn.dataset.preset === activePreset);
  }
}

function syncAttackButtons(attacks) {
  for (const btn of attackButtons) {
    const atk = btn.dataset.attack;
    const isOn = Boolean(attacks[atk]);
    btn.classList.toggle("active", isOn);
    btn.querySelector(".state-pill").textContent = isOn ? "ON" : "OFF";
  }
}

function syncModelButtons(activeMode) {
  for (const btn of modelButtons) {
    btn.classList.toggle("active", btn.dataset.model === activeMode);
  }
}

function syncParamsInputs(params) {
  if (!params || paramsDirty) return;
  if (params.num_vehicles !== undefined) vehInput.value = params.num_vehicles;
  if (params.comm_range !== undefined) rangeInput.value = params.comm_range;
  if (params.min_speed !== undefined) minSpeedInput.value = params.min_speed;
  if (params.max_speed !== undefined) maxSpeedInput.value = params.max_speed;
}

presetButtons.forEach((btn) => {
  btn.addEventListener("click", () => {
    paramsDirty = false;
    sendAction({ action: "apply_preset", preset: btn.dataset.preset });
  });
});

attackButtons.forEach((btn) => {
  btn.addEventListener("click", () =>
    sendAction({ action: "toggle", attack: btn.dataset.attack }),
  );
});

modelButtons.forEach((btn) => {
  btn.addEventListener("click", () =>
    sendAction({ action: "switch_model", model: btn.dataset.model }),
  );
});

applyParamsBtn.addEventListener("click", () => {
  paramsDirty = false;
  sendAction({
    action: "update_params",
    num_vehicles: Number(vehInput.value),
    comm_range: Number(rangeInput.value),
    min_speed: Number(minSpeedInput.value),
    max_speed: Number(maxSpeedInput.value),
  });
});

saveModelBtn.addEventListener("click", () =>
  sendAction({ action: "save_model" }),
);
exportBtn.addEventListener("click", () => sendAction({ action: "export" }));
resetSimBtn.addEventListener("click", () =>
  sendAction({ action: "reset_sim" }),
);

function mapX(x) {
  const pad = 30;
  return pad + ((x % ROAD_LENGTH) / ROAD_LENGTH) * (roadCanvas.width - pad * 2);
}

function mapY(y) {
  return Math.max(36, Math.min(roadCanvas.height - 36, y * 2.2));
}

function drawRoad(vehicles, bsms) {
  roadCtx.clearRect(0, 0, roadCanvas.width, roadCanvas.height);

  roadCtx.fillStyle = "#111827";
  roadCtx.fillRect(0, 72, roadCanvas.width, 100);

  roadCtx.strokeStyle = "#475569";
  roadCtx.setLineDash([14, 14]);
  roadCtx.beginPath();
  roadCtx.moveTo(0, 122);
  roadCtx.lineTo(roadCanvas.width, 122);
  roadCtx.stroke();
  roadCtx.setLineDash([]);

  for (const bsm of bsms) {
    const isAtk = Boolean(bsm.is_attack);
    const isMl = bsm.ml_pred === 1;
    if (!isAtk && !isMl) continue;

    const bx = mapX(bsm.x);
    const by = mapY(bsm.y);
    roadCtx.strokeStyle = isAtk ? "#f59e0b" : "#38bdf8";
    roadCtx.setLineDash([4, 3]);
    roadCtx.beginPath();
    roadCtx.arc(bx, by, isAtk ? 13 : 17, 0, Math.PI * 2);
    roadCtx.stroke();
    roadCtx.setLineDash([]);
  }

  for (const v of vehicles) {
    const vx = mapX(v.x);
    const vy = mapY(v.y);

    roadCtx.fillStyle = v.is_attacker ? "#ef4444" : "#3b82f6";
    roadCtx.beginPath();
    roadCtx.roundRect(vx - 14, vy - 7, 28, 14, 4);
    roadCtx.fill();

    roadCtx.fillStyle = "#f8fafc";
    roadCtx.font = "11px monospace";
    roadCtx.fillText(v.vid, vx - 18, vy - 12);
  }
}

function drawSeries(series, color, maxVal, left, top, width, height) {
  if (series.length < 2) return;
  trendCtx.strokeStyle = color;
  trendCtx.lineWidth = 2;
  trendCtx.beginPath();
  series.forEach((val, idx) => {
    const x = left + (idx / Math.max(MAX_HISTORY - 1, 1)) * width;
    const ratio = Math.min(1, Math.max(0, val / maxVal));
    const y = top + height - ratio * height;
    if (idx === 0) trendCtx.moveTo(x, y);
    else trendCtx.lineTo(x, y);
  });
  trendCtx.stroke();
}

function drawTrendChart() {
  trendCtx.clearRect(0, 0, trendCanvas.width, trendCanvas.height);
  trendCtx.fillStyle = "#090d16";
  trendCtx.fillRect(0, 0, trendCanvas.width, trendCanvas.height);

  const left = 44;
  const top = 16;
  const width = trendCanvas.width - left - 18;
  const height = trendCanvas.height - top - 24;

  trendCtx.strokeStyle = "#1e293b";
  trendCtx.lineWidth = 1;
  for (let i = 0; i <= 4; i++) {
    const gy = top + (i / 4) * height;
    trendCtx.beginPath();
    trendCtx.moveTo(left, gy);
    trendCtx.lineTo(left + width, gy);
    trendCtx.stroke();
  }

  const maxObserved = Math.max(
    10,
    ...history.total,
    ...history.attack,
    ...history.ml,
  );

  trendCtx.fillStyle = "#94a3b8";
  trendCtx.font = "11px monospace";
  trendCtx.fillText(String(maxObserved), 8, top + 8);
  trendCtx.fillText("0", 22, top + height);

  drawSeries(history.total, "#22c55e", maxObserved, left, top, width, height);
  drawSeries(history.attack, "#f59e0b", maxObserved, left, top, width, height);
  drawSeries(history.ml, "#38bdf8", maxObserved, left, top, width, height);
}

function renderBreakdown(rows) {
  if (!rows.length) {
    breakdownTbodyEl.innerHTML = `<tr><td colspan="4" class="muted">No BSMs in current tick.</td></tr>`;
    return;
  }
  breakdownTbodyEl.innerHTML = rows
    .map((r) => {
      const isAtkRow = r.attack_type !== "normal";
      const cls = isAtkRow ? ` class="row-attack"` : "";
      return `<tr${cls}>
        <td>${escapeHtml(String(r.attack_type))}</td>
        <td>${r.total ?? 0}</td>
        <td>${r.ml_detected ?? 0}</td>
        <td>${r.rule_detected ?? 0}</td>
      </tr>`;
    })
    .join("");
}

function renderAlerts(alerts) {
  if (!alerts.length) {
    alertsEl.innerHTML = `<li class="empty">No active anomalies.</li>`;
    return;
  }
  alertsEl.innerHTML = alerts.map((a) => `<li>${escapeHtml(a)}</li>`).join("");
}

function renderBsmTable(bsms) {
  const recent = bsms.slice(-25).reverse();
  bsmTbodyEl.innerHTML = recent
    .map((b) => {
      const isAtk = Boolean(b.is_attack);
      const isMl = b.ml_pred === 1;
      const classes = [isAtk ? "row-attack" : "", isMl ? "row-ml" : ""]
        .filter(Boolean)
        .join(" ");
      const clsAttr = classes ? ` class="${classes}"` : "";
      const mlScore = Number(b.ml_anomaly_score ?? 0).toFixed(2);
      const rssi = Number(b.rssi ?? -55).toFixed(1);
      return `<tr${clsAttr}>
        <td>${escapeHtml(String(b.sender_id))}</td>
        <td>${Number(b.x).toFixed(1)}</td>
        <td>${Number(b.y).toFixed(1)}</td>
        <td>${Number(b.speed).toFixed(1)}</td>
        <td>${rssi}</td>
        <td>${escapeHtml(String(b.attack_type))}</td>
        <td>${b.msg_rate_tick ?? 1}</td>
        <td>${mlScore}</td>
      </tr>`;
    })
    .join("");
}

function escapeHtml(str) {
  return str
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

drawTrendChart();
connect();
