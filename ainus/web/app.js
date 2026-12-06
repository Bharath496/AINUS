const rows = new Map();
let eventCount = 0;
let highCount = 0;
let source;

const $ = (id) => document.getElementById(id);
const esc = (value) =>
  String(value).replace(/[&<>"']/g, (character) =>
    ({
      "&": "&amp;",
      "<": "&lt;",
      ">": "&gt;",
      '"': "&quot;",
      "'": "&#39;",
    })[character],
  );

function renderRows() {
  $("rows").innerHTML = [...rows.values()]
    .map(({ o, p }) => {
      const level = p.risk_level;
      return `<tr>
        <td class="asset">${esc(o.asset_id)}</td>
        <td>${Number(o.temperature).toFixed(1)} °C</td>
        <td>${Number(o.vibration).toFixed(3)}</td>
        <td>${Number(o.pressure).toFixed(2)}</td>
        <td><span class="pill ${level}">${level.toUpperCase()}</span></td>
        <td>${Number(p.risk_score).toFixed(2)}</td>
      </tr>`;
    })
    .join("");
}

function renderAssessment(observation, prediction) {
  $("assessment").innerHTML = `<div class="assessment-grid">
    <div>
      <h3>${esc(observation.asset_id)} · ${prediction.risk_level.toUpperCase()} RISK</h3>
      <p>${esc(prediction.confidence_note)}</p>
      <p><b>Possible contributors:</b> ${esc(prediction.possible_contributors.join(", ") || "No strong deviation identified")}</p>
      <p><b>Personalization:</b> ${esc(prediction.personalization.baseline_status)} · ${prediction.personalization.asset_baseline_observations_before_update} baseline observations</p>
      <p><b>View:</b> ${esc(prediction.personalization.user_context.role.replaceAll("_", " "))}</p>
    </div>
    <div>
      <h3>Suggested review steps</h3>
      <ul>${prediction.recommended_actions.map((action) => `<li>${esc(action)}</li>`).join("")}</ul>
    </div>
  </div>`;
}

function connectStream() {
  if (source) source.close();
  const role = $("role-select").value;
  source = new EventSource(`/api/events?user_role=${encodeURIComponent(role)}`);
  source.onmessage = ({ data }) => {
    const item = JSON.parse(data);
    const observation = item.observation;
    const prediction = item.prediction;
    rows.set(observation.asset_id, { o: observation, p: prediction });
    eventCount += 1;
    if (prediction.risk_level === "high") highCount += 1;
    $("event-count").textContent = eventCount;
    $("high-count").textContent = highCount;
    renderRows();
    renderAssessment(observation, prediction);
  };
  source.onerror = () => {
    $("connection").textContent = "Reconnecting…";
  };
  $("connection").textContent = `Demo stream · ${role.replaceAll("_", " ")} view`;
}

async function start() {
  try {
    const [health, assets] = await Promise.all([
      fetch("/api/health").then((response) => response.json()),
      fetch("/api/assets").then((response) => response.json()),
    ]);
    $("asset-count").textContent = assets.assets.length;
    $("connection").textContent =
      health.status === "ok" ? "Demo stream connected" : "Service unavailable";
  } catch (error) {
    $("connection").textContent = "Connection unavailable";
    return;
  }

  $("role-select").addEventListener("change", connectStream);
  connectStream();
}

start();
