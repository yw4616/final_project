import { commitApprovedDraft } from "./timeline.mjs";

const byId = (id) => document.getElementById(id);
const demos = {
  new: { text: "Kiwi did not vomit today.", seed: "new", mode: "demo" },
  correction: { text: "Actually, Kiwi had diarrhea twice yesterday, not once.", seed: "correction", mode: "auto" },
  unknown: { text: "Kiwi vomited a wipe this morning, but I don't know when he swallowed it.", seed: null, mode: "demo" },
};
let workspace = "personal";
let timeline = [];
let proposal = null;
let pending = false;
let workspaceVersion = 0;

function localDate(offset = 0) {
  const now = new Date();
  now.setDate(now.getDate() + offset);
  return [now.getFullYear(), String(now.getMonth() + 1).padStart(2, "0"), String(now.getDate()).padStart(2, "0")].join("-");
}

function storageKey() {
  return "kiwi-care-log.v1." + workspace;
}

function seedExample(kind) {
  const record = (id, daysAgo, symptom, count, source) => ({
    id, day: localDate(-daysAgo), time: null, symptom, count, absent: false, detail: null,
    swallowed_at_unknown: false, source, revision: 1, saved_at: new Date().toISOString(),
  });
  if (kind === "new") return [record("sample-vomit", 1, "vomiting", 1, "Kiwi vomited once yesterday.")];
  if (kind === "correction") {
    return [
      record("sample-diarrhea", 1, "diarrhea", 1, "Kiwi had diarrhea once yesterday."),
      record("sample-appetite", 0, "appetite", null, "Kiwi ate normally today."),
    ];
  }
  return [];
}

function readTimeline() {
  const raw = localStorage.getItem(storageKey());
  if (raw === null) return workspace === "personal" ? [] : seedExample(demos[workspace].seed);
  return JSON.parse(raw);
}

function dateLabel(day) {
  if (!day) return "Date unknown";
  const value = new Date(day + "T12:00:00");
  if (Number.isNaN(value.getTime())) return "Date unknown";
  return new Intl.DateTimeFormat("en", { month: "short", day: "numeric", year: "numeric" }).format(value);
}

function capitalize(text) {
  return text.charAt(0).toUpperCase() + text.slice(1);
}

function entryTitle(record) {
  if (record.absent) return "No " + record.symptom;
  const count = record.count === null ? "" : " · " + record.count + (record.count === 1 ? " episode" : " episodes");
  return capitalize(record.symptom) + count;
}

function node(tag, cssClass, text) {
  const element = document.createElement(tag);
  element.className = cssClass;
  element.textContent = text;
  return element;
}

function notice(text = "", error = false, id = "message") {
  const status = byId(id);
  status.textContent = text;
  status.dataset.error = String(error);
  status.hidden = !text;
}

function drawTimeline() {
  const list = byId("timeline");
  const sorted = [...timeline].sort((left, right) => (
    (right.day || "").localeCompare(left.day || "") || right.saved_at.localeCompare(left.saved_at)
  ));
  list.replaceChildren();
  for (const record of sorted) {
    const item = node("li", "entry", "");
    const stamp = [dateLabel(record.day), record.time].filter(Boolean).join(" · ");
    item.append(node("div", "entry-date", stamp));
    item.append(node("div", "entry-title", entryTitle(record)));
    item.append(node("p", "entry-source", record.source));
    list.append(item);
  }
  byId("record-count").textContent = timeline.length + (timeline.length === 1 ? " record" : " records");
  byId("empty-timeline").hidden = timeline.length > 0;
  byId("generate").disabled = timeline.length === 0;
}

function clearSummary() {
  byId("summary-result").hidden = true;
  byId("summary-text").textContent = "";
  byId("copy").textContent = "Copy summary";
  notice("", false, "summary-error");
}

function clearDraft() {
  proposal = null;
  byId("draft").hidden = true;
}

function loadWorkspace(next, loadSample = false) {
  workspaceVersion += 1;
  workspace = next;
  pending = false;
  byId("preview").disabled = false;
  clearDraft();
  clearSummary();
  notice();
  try {
    timeline = readTimeline();
  } catch {
    timeline = [];
    notice("This browser’s storage could not be read.", true);
  }
  byId("note").value = loadSample ? demos[next].text : "";
  byId("return-home").hidden = next === "personal";
  byId("storage-label").hidden = next !== "personal";
  byId("demo-label").hidden = next === "personal";
  for (const button of document.querySelectorAll("[data-demo]")) {
    button.setAttribute("aria-pressed", String(button.dataset.demo === next));
  }
  drawTimeline();
}

async function request(path, body) {
  const response = await fetch(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!response.ok) throw new Error("Request failed");
  return response.json();
}

function displayDraft() {
  const item = proposal.observation;
  byId("draft-heading").textContent = proposal.action === "correct" ? "Review correction" : "Review new observation";
  byId("symptom").value = item.symptom;
  byId("day").value = item.day || "";
  byId("time").value = item.time || "";
  byId("count").value = item.count ?? "";
  byId("absent").checked = item.absent;
  const needsTarget = proposal.action === "correct";
  const target = byId("target");
  const targets = timeline.filter(record => proposal.target_ids.includes(record.id));
  target.replaceChildren(new Option(targets.length ? "Choose an existing record" : "No matching record found", ""));
  for (const record of targets) {
    target.add(new Option(dateLabel(record.day) + " · " + entryTitle(record) + " — " + record.source.slice(0, 95), record.id));
  }
  if (targets.length === 1) target.value = targets[0].id;
  byId("target-wrap").hidden = !needsTarget;
  byId("draft-explanation").textContent = needsTarget
    ? "Check the old record and what will change before confirming."
    : "Review the details before adding this to your timeline.";
  byId("approve").disabled = needsTarget && !target.value;
  const detail = [item.detail, item.swallowed_at_unknown ? "Time of swallowing is unknown." : ""].filter(Boolean).join(" ");
  byId("draft-detail").textContent = detail;
  byId("draft-detail").hidden = !detail;
  byId("draft").hidden = false;
}

async function preview() {
  if (pending) return;
  const note = byId("note").value.trim();
  if (!note) {
    notice("Enter an observation first.", true);
    byId("note").focus();
    return;
  }
  clearDraft();
  const version = workspaceVersion;
  pending = true;
  byId("preview").disabled = true;
  notice("Preparing your draft…");
  try {
    timeline = readTimeline();
    const records = timeline;
    drawTimeline();
    const draft = await request("/api/propose", {
      note, today: localDate(), records, mode: demos[workspace]?.mode ?? "auto",
    });
    if (version !== workspaceVersion) return;
    if (note !== byId("note").value.trim()) {
      notice("The observation changed during preview. Preview again.", true);
      return;
    }
    if (records !== timeline) {
      notice("The timeline changed during preview. Preview again.", true);
      return;
    }
    proposal = draft;
    displayDraft();
    const engineMessages = {
      model: "Draft prepared with Vertex AI Gemini.",
      "built-in fallback": "Gemini was unavailable. This draft used the built-in parser.",
      "built-in": workspace === "correction" ? "Vertex AI is not configured. This draft used the built-in parser." : "",
    };
    notice(engineMessages[draft.engine] || "");
    byId("symptom").focus();
  } catch {
    if (version === workspaceVersion) notice("Could not prepare the draft. Your timeline is unchanged. Try again.", true);
  } finally {
    if (version === workspaceVersion) {
      pending = false;
      byId("preview").disabled = false;
    }
  }
}

function applyConfirmed() {
  const symptom = byId("symptom").value.trim();
  if (!symptom || !byId("day").checkValidity() || !byId("count").checkValidity()) {
    throw new Error("Check the observation, date, and episode count before saving.");
  }
  const absent = byId("absent").checked;
  const countText = byId("count").value;
  const values = {
    targetId: byId("target").value,
    symptom,
    day: byId("day").value,
    time: byId("time").value.trim(),
    absent,
    count: absent ? 0 : countText === "" ? null : Number(countText),
  };
  const isCorrection = proposal.action === "correct";
  const updated = commitApprovedDraft({
    proposal, values, previewRecords: timeline, latestRecords: readTimeline(),
    newId: () => crypto.randomUUID(), now: new Date().toISOString(),
  });
  localStorage.setItem(storageKey(), JSON.stringify(updated));
  timeline = updated;
  clearDraft();
  clearSummary();
  byId("note").value = "";
  drawTimeline();
  notice(isCorrection ? "Correction saved." : "Observation saved.");
}

async function confirm() {
  if (!proposal || byId("approve").disabled) return;
  const approvedProposal = proposal;
  const key = storageKey();
  byId("approve").disabled = true;
  try {
    const save = () => {
      if (proposal === approvedProposal && storageKey() === key) applyConfirmed();
    };
    if (navigator.locks) {
      await navigator.locks.request(key, save);
    } else {
      save();
    }
  } catch (error) {
    notice(error.message || "Could not save this record.", true);
    if (proposal === approvedProposal) byId("approve").disabled = false;
  }
}

async function generate() {
  const pet = byId("pet").value.trim();
  if (!pet) {
    notice("Enter your pet’s name first.", true, "summary-error");
    return;
  }
  clearSummary();
  const version = workspaceVersion;
  const records = timeline;
  byId("generate").disabled = true;
  try {
    const result = await request("/api/summary", { pet, records });
    if (version !== workspaceVersion || records !== timeline || pet !== byId("pet").value.trim()) return;
    byId("summary-text").textContent = result.text;
    byId("summary-result").hidden = false;
    byId("summary-text").focus();
  } catch {
    if (version === workspaceVersion) notice("Could not generate the summary. Try again.", true, "summary-error");
  } finally {
    if (version === workspaceVersion) byId("generate").disabled = timeline.length === 0;
  }
}

async function copy() {
  try {
    await navigator.clipboard.writeText(byId("summary-text").textContent);
    byId("copy").textContent = "Copied";
  } catch {
    notice("Select and copy the summary text manually.", true, "summary-error");
  }
}

for (const button of document.querySelectorAll("[data-demo]")) {
  button.addEventListener("click", () => loadWorkspace(button.dataset.demo, true));
}
byId("return-home").addEventListener("click", () => loadWorkspace("personal"));
byId("preview").addEventListener("click", preview);
byId("note").addEventListener("input", clearDraft);
byId("discard").addEventListener("click", clearDraft);
byId("approve").addEventListener("click", confirm);
byId("target").addEventListener("change", () => { byId("approve").disabled = !byId("target").value; });
byId("absent").addEventListener("change", () => { if (byId("absent").checked) byId("count").value = "0"; });
byId("generate").addEventListener("click", generate);
byId("copy").addEventListener("click", copy);
byId("pet").addEventListener("input", clearSummary);
window.addEventListener("storage", (event) => {
  if (event.key === storageKey()) {
    if (proposal) {
      notice("The timeline changed in another tab. Preview again before confirming.", true);
      clearDraft();
    }
    timeline = readTimeline();
    clearSummary();
    drawTimeline();
  }
});
loadWorkspace("personal");
