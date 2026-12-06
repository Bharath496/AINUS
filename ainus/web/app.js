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

async function postIntel(path, payload) {
  const response = await fetch("/api/intelligence/" + path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) });
  const result = await response.json();
  if (!response.ok) throw new Error(result.detail || "Request failed: " + response.status);
  return result;
}
async function grantLabConsent(type, id, purpose) {
  return postIntel("consent", { organization_id: "ainus-synthetic-lab", entity_type: type, entity_id: id, purpose, policy_version: "AINUS-DEMO-ONLY-v1", granted: true, recorded_by: "synthetic-demo-runner" });
}
async function runPersonalDemo() {
  const id = "synthetic-person-01";
  await grantLabConsent("individual", id, "personalization");
  await postIntel("profiles", { organization_id: "ainus-synthetic-lab", entity_type: "individual", entity_id: id, display_name: "Synthetic demo individual", attributes: { data_source: "generated_demo" } });
  let result;
  for (let day = 1; day <= 6; day += 1) result = await postIntel("assess", { organization_id: "ainus-synthetic-lab", entity_type: "individual", entity_id: id, domain: "personal", observation_id: "personal-demo-day-" + day, observed_at: "2026-11-" + String(day).padStart(2, "0") + "T12:00:00Z", features: { focus_minutes: 45 + (day % 2), activity_score: 0.5 + (day % 2) * 0.02 }, context: { source: "synthetic_demo" } });
  result = await postIntel("assess", { organization_id: "ainus-synthetic-lab", entity_type: "individual", entity_id: id, domain: "personal", observation_id: "personal-demo-deviation", observed_at: "2026-11-07T12:00:00Z", features: { focus_minutes: 110, activity_score: 0.52 }, context: { source: "synthetic_demo" } });
  return { entity: id, assessment: result.observation, recommendations: result.recommendation_engine.recommendations };
}
async function runRiskDemo() {
  const id = "synthetic-risk-subject-01";
  await grantLabConsent("individual", id, "risk_assessment");
  let result;
  for (let day = 1; day <= 8; day += 1) result = await postIntel("assess", { organization_id: "ainus-synthetic-lab", entity_type: "individual", entity_id: id, domain: "risk", observation_id: "risk-demo-day-" + day, observed_at: "2026-11-" + String(day).padStart(2, "0") + "T12:00:00Z", features: { routine_variance: 0.1 + (day % 2) * 0.01, service_load: 20 + (day % 2) }, context: { source: "synthetic_demo" } });
  result = await postIntel("assess", { organization_id: "ainus-synthetic-lab", entity_type: "individual", entity_id: id, domain: "risk", observation_id: "risk-demo-change", observed_at: "2026-11-09T12:00:00Z", features: { routine_variance: 0.95, service_load: 23 }, context: { source: "synthetic_demo" } });
  return { subject: id, early_risk: result.early_risk, recommendations: result.recommendation_engine.recommendations };
}
async function runAnomalyDemo() {
  const id = "synthetic-asset-01";
  await postIntel("profiles", { organization_id: "ainus-synthetic-lab", entity_type: "asset", entity_id: id, display_name: "Synthetic demo motor", attributes: { data_source: "generated_demo" } });
  let result;
  for (let day = 1; day <= 6; day += 1) result = await postIntel("assess", { organization_id: "ainus-synthetic-lab", entity_type: "asset", entity_id: id, domain: "anomaly", observation_id: "asset-demo-day-" + day, observed_at: "2026-10-" + String(day).padStart(2, "0") + "T12:00:00Z", features: { vibration_mm_s: 2.1 + (day % 2) * 0.05, temperature_c: 64 + (day % 2) }, context: { source: "synthetic_demo" } });
  result = await postIntel("assess", { organization_id: "ainus-synthetic-lab", entity_type: "asset", entity_id: id, domain: "anomaly", observation_id: "asset-demo-spike", observed_at: "2026-10-07T12:00:00Z", features: { vibration_mm_s: 9.5, temperature_c: 66 }, context: { source: "synthetic_demo" } });
  return { asset: id, personalized_anomaly_assessment: result.observation, recommendations: result.recommendation_engine.recommendations };
}

async function runLearningDemo() {
  const id = "synthetic-learner-01";
  await grantLabConsent("learner", id, "learning_analytics");
  for (const correct of [false, true, true, true, true]) await postIntel("learning/attempts", { organization_id: "ainus-synthetic-lab", learner_id: id, skill_id: "fractions", correct, difficulty: 0.55, duration_seconds: 90 });
  const response = await fetch("/api/intelligence/learning/path", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ organization_id: "ainus-synthetic-lab", learner_id: id, target_skill: "rates", curriculum: [{ skill_id: "fractions", title: "Fractions", prerequisites: [] }, { skill_id: "ratios", title: "Ratios", prerequisites: ["fractions"] }, { skill_id: "rates", title: "Rates", prerequisites: ["ratios"] }] }) });
  const result = await response.json();
  if (!response.ok) throw new Error(result.detail || "Learning path failed");
  return result;
}
async function runLab(runner, label) {
  const buttons = ["demo-personal", "demo-risk", "demo-learning", "demo-anomaly"].map((id) => $(id));
  buttons.forEach((button) => { button.disabled = true; });
  $("lab-output").textContent = label + ": running synthetic scenario…";
  try { $("lab-output").textContent = JSON.stringify(await runner(), null, 2); await loadIntelligenceSummary(); }
  catch (error) { $("lab-output").textContent = label + " failed: " + error.message; }
  finally { buttons.forEach((button) => { button.disabled = false; }); }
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
  $("demo-personal").addEventListener("click", () => runLab(runPersonalDemo, "Personal intelligence"));
  $("demo-risk").addEventListener("click", () => runLab(runRiskDemo, "Early-risk screening"));
  $("demo-learning").addEventListener("click", () => runLab(runLearningDemo, "Adaptive learning"));
  $("demo-anomaly").addEventListener("click", () => runLab(runAnomalyDemo, "Personalized anomaly detection"));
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
