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

function renderStorageStatus(health) {
  const sync = health.cloud_sync || {
    total: health.stored_sensor_events,
    synced: 0,
    pending: health.stored_sensor_events,
    failed: 0,
  };
  if (!health.cloud_storage_configured) {
    $("cloud-sync").textContent = "LOCAL";
    $("cloud-sync-note").textContent =
      sync.pending + " waiting · cloud not configured";
    return;
  }
  $("cloud-sync").textContent = sync.synced + " / " + sync.total;
  $("cloud-sync-note").textContent =
    sync.pending + " pending · " + sync.failed + " failed";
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

async function loadIntelligenceSummary() {
  try {
    const response = await fetch("/api/intelligence/summary");
    if (!response.ok) throw new Error("Intelligence summary unavailable");
    const result = await response.json();
    $("intel-profiles").textContent = result.profiles;
    $("intel-observations").textContent = result.observations;
    $("intel-skills").textContent = result.learner_skill_records;
    $("intel-edges").textContent = result.relationship_edges;
    $("intel-status").textContent = "Shared intelligence APIs online · " + result.mode.replaceAll("_", " ") + " · " + result.domains.length + " connected domains defined.";
  } catch (error) {
    $("intel-status").textContent = "Intelligence status unavailable: " + error.message;
  }
}

async function start() {
  try {
    const [health, assets] = await Promise.all([
      fetch("/api/health").then((response) => response.json()),
      fetch("/api/assets").then((response) => response.json()),
    ]);
    $("asset-count").textContent = assets.assets.length;
    $("stored-count").textContent = health.stored_sensor_events;
    await loadIntelligenceSummary();
    renderStorageStatus(health);
    if (!health.ingestion_enabled) {
      $("csv-import").disabled = true;
      $("import-status").textContent = "CSV ingestion is disabled outside explicit local demo mode.";
    }
    $("connection").textContent =
      health.status === "ok" ? "Demo stream connected" : "Service unavailable";
  } catch (error) {
    $("connection").textContent = "Connection unavailable";
    return;
  }

  $("role-select").addEventListener("change", connectStream);
  $("csv-import").addEventListener("click", importCsv);
  connectStream();
}

start();


async function importCsv() {
  const file = $("csv-file").files[0];
  if (!file) {
    $("import-status").textContent = "Choose a CSV file first.";
    return;
  }
  const button = $("csv-import");
  button.disabled = true;
  $("import-status").textContent = "Uploading and validating rows…";
  try {
    const response = await fetch(`/api/ingest/csv?filename=${encodeURIComponent(file.name)}`, {
      method: "POST",
      headers: { "Content-Type": "text/csv" },
      body: await file.text(),
    });
    const result = await response.json();
    if (!response.ok) throw new Error(result.detail || "Import failed");
    $("import-status").textContent =
      `Import complete: ${result.accepted_rows} stored, ${result.duplicate_rows} duplicates, ${result.rejected_rows} rejected (of ${result.total_rows}).`;
    const health = await fetch("/api/health").then((item) => item.json());
    $("stored-count").textContent = health.stored_sensor_events;
    renderStorageStatus(health);
    $("import-status").textContent += ` Total stored events: ${health.stored_sensor_events}.`;
  } catch (error) {
    $("import-status").textContent = `Import error: ${error.message}`;
  } finally {
    button.disabled = false;
  }
}
