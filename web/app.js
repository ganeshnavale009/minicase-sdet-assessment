const state = { caseData: null, deleted: [], extraction: null, reporterTypes: [] };

const roleSelect = document.getElementById("role");
roleSelect.value = localStorage.getItem("minicase-token") || roleSelect.value;
roleSelect.addEventListener("change", () => {
  localStorage.setItem("minicase-token", roleSelect.value);
  loadCases();
});

async function api(method, path, body) {
  const res = await fetch(path, {
    method,
    headers: { "Content-Type": "application/json", Authorization: `Bearer ${roleSelect.value}` },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  const data = res.status === 204 ? null : await res.json();
  if (!res.ok) {
    const text = (data && data.errors || []).map(e => (e.field ? `${e.field}: ` : "") + e.message).join("; ");
    throw new Error(text || `Request failed (${res.status})`);
  }
  return data;
}

function reporterLabel(id) {
  const entry = state.reporterTypes.find(r => r.id === id);
  return entry ? entry.label : "";
}

async function loadCodelists() {
  state.reporterTypes = await api("GET", "/codelists/reporter_types");
  const select = document.getElementById("reporter_type");
  select.innerHTML = '<option value="">Select…</option>' +
    state.reporterTypes.map(r => `<option value="${r.id}">${r.label}</option>`).join("");
}

async function loadCases() {
  const list = await api("GET", "/cases");
  const body = document.querySelector("#case-list tbody");
  body.innerHTML = "";
  document.getElementById("no-cases").hidden = list.length > 0;
  for (const c of list) {
    const tr = document.createElement("tr");
    tr.dataset.caseId = c.case_id;
    tr.innerHTML = `<td>${c.case_id}</td><td>${c.receipt_date || ""}</td><td>${reporterLabel(c.reporter_type)}</td><td>${c.event_count}</td>`;
    tr.addEventListener("click", () => openCase(c.case_id));
    body.appendChild(tr);
  }
}

async function openCase(caseId) {
  state.caseData = await api("GET", `/cases/${caseId}`);
  state.deleted = [];
  document.querySelectorAll("#case-list tbody tr").forEach(tr => tr.classList.toggle("active", tr.dataset.caseId === caseId));
  renderCase();
  setMessage("");
}

function renderCase() {
  const c = state.caseData;
  document.getElementById("editor-empty").hidden = true;
  document.getElementById("editor").hidden = false;
  document.getElementById("case-id").textContent = c.case_id;
  document.getElementById("receipt_date").value = c.receipt_date || "";
  document.getElementById("reporter_type").value = c.reporter_type ?? "";
  document.getElementById("patient_age").value = c.patient_age ?? "";
  for (const badge of document.querySelectorAll(".conf[data-for]")) {
    const level = c.confidence[badge.dataset.for] || "";
    badge.textContent = level;
    badge.className = `conf ${level}`;
  }
  const body = document.querySelector("#events tbody");
  body.innerHTML = "";
  c.events.forEach(ev => body.appendChild(eventRow(ev)));
}

function eventRow(ev) {
  const tr = document.createElement("tr");
  tr.dataset.recordId = ev.record_id ?? "";
  const conf = ev.confidence ? Object.values(ev.confidence).includes("Low") ? "Low" : (ev.confidence.term || "") : "";
  tr.innerHTML = `
    <td><input type="text" aria-label="Reported Term" maxlength="500"></td>
    <td><input type="checkbox" aria-label="Serious"></td>
    <td><input type="date" aria-label="Onset Date"></td>
    <td><span class="conf ${conf}">${conf}</span></td>
    <td><button type="button" class="link">Delete</button></td>`;
  tr.querySelector('[aria-label="Reported Term"]').value = ev.term || "";
  tr.querySelector('[aria-label="Serious"]').checked = !!ev.serious;
  tr.querySelector('[aria-label="Onset Date"]').value = ev.onset_date || "";
  tr.querySelector("button").addEventListener("click", () => {
    if (tr.dataset.recordId) state.deleted.push(Number(tr.dataset.recordId));
    tr.remove();
  });
  return tr;
}

document.getElementById("add-event").addEventListener("click", () => {
  document.querySelector("#events tbody").appendChild(eventRow({ term: "", serious: false, onset_date: null }));
});

function readRow(tr) {
  return {
    record_id: tr.dataset.recordId ? Number(tr.dataset.recordId) : null,
    term: tr.querySelector('[aria-label="Reported Term"]').value,
    serious: tr.querySelector('[aria-label="Serious"]').checked,
    onset_date: tr.querySelector('[aria-label="Onset Date"]').value || null,
  };
}

function changedPayload() {
  const c = state.caseData;
  const payload = {};
  const ageText = document.getElementById("patient_age").value;
  const reporter = document.getElementById("reporter_type").value;
  const form = {
    receipt_date: document.getElementById("receipt_date").value || null,
    reporter_type: reporter ? Number(reporter) : null,
    patient_age: ageText === "" ? null : Number(ageText),
  };
  for (const [name, value] of Object.entries(form)) {
    if (value !== c[name]) payload[name] = value;
  }
  const events = [...document.querySelectorAll("#events tbody tr")].map(readRow).filter(row => {
    if (row.record_id === null) return true;
    const saved = c.events.find(e => e.record_id === row.record_id);
    return row.term !== (saved.term || "") || row.serious !== !!saved.serious || row.onset_date !== saved.onset_date;
  });
  if (events.length) payload.events = events;
  if (state.deleted.length) payload.deleted_record_ids = state.deleted;
  return payload;
}

document.getElementById("editor").addEventListener("submit", async e => {
  e.preventDefault();
  const payload = changedPayload();
  if (Object.keys(payload).length === 0) {
    setMessage("Nothing to save.");
    return;
  }
  try {
    state.caseData = await api("PATCH", `/cases/${state.caseData.case_id}`, payload);
    state.deleted = [];
    renderCase();
    setMessage("Saved.", "ok");
    loadCases();
  } catch (err) {
    setMessage(`Save failed: ${err.message}`, "error");
  }
});

function setMessage(text, kind = "") {
  const box = document.getElementById("message");
  box.textContent = text;
  box.className = kind;
}

document.getElementById("extract-btn").addEventListener("click", async () => {
  const out = document.getElementById("extract-result");
  try {
    state.extraction = await api("POST", "/extract", { text: document.getElementById("report-text").value });
    const f = state.extraction.fields;
    out.innerHTML = `<div class="extract-summary">
      Receipt date: ${f.receipt_date.value ?? "—"} (${f.receipt_date.confidence})<br>
      Reporter: ${f.reporter_type.label ?? "—"} (${f.reporter_type.confidence})<br>
      Age: ${f.patient_age.value ?? "—"} (${f.patient_age.confidence})<br>
      Events found: ${f.events.length}</div>`;
    document.getElementById("create-btn").disabled = false;
  } catch (err) {
    out.textContent = `Extraction failed: ${err.message}`;
  }
});

document.getElementById("create-btn").addEventListener("click", async () => {
  const created = await api("POST", "/cases", { extraction: state.extraction });
  document.getElementById("create-btn").disabled = true;
  document.getElementById("extract-result").textContent = `Created ${created.case_id}.`;
  await loadCases();
  openCase(created.case_id);
});

loadCodelists().then(loadCases).catch(err => setMessage(err.message, "error"));
