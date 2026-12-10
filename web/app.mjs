import { commitApprovedDraft, prepareDraftFields } from "./timeline.mjs?v=7";

const byId = (id) => document.getElementById(id);
const STORAGE_KEY = "kiwi-care-log.v2.personal";
const SAVED_RECORD_KEYS = [
  STORAGE_KEY,
  "kiwi-care-log.v1.personal",
  "kiwi-care-log.v1.new",
  "kiwi-care-log.v1.correction",
  "kiwi-care-log.v1.unknown",
];
let timeline = [];
let proposal = null;
let pending = false;

function localDate() {
  const now = new Date();
  return [now.getFullYear(), String(now.getMonth() + 1).padStart(2, "0"), String(now.getDate()).padStart(2, "0")].join("-");
}

function readTimeline() {
  const records = JSON.parse(localStorage.getItem(STORAGE_KEY) ?? "[]");
  if (!Array.isArray(records)) throw new Error("The saved timeline is invalid.");
  return records;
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
    item.id = "entry-" + record.id;
    item.tabIndex = -1;
    const stamp = [dateLabel(record.day), record.time].filter(Boolean).join(" · ");
    item.append(node("div", "entry-date", stamp));
    item.append(node("div", "entry-title", entryTitle(record)));
    if (record.source) {
      const note = node("details", "entry-note", "");
      note.append(node("summary", "", "Saved note"));
      note.append(node("p", "entry-source", record.source));
      item.append(note);
    }
    list.append(item);
  }
  byId("record-count").textContent = timeline.length + (timeline.length === 1 ? " record" : " records");
  byId("empty-timeline").hidden = timeline.length > 0;
  byId("generate").disabled = timeline.length === 0;
  updateClearButton();
}

function updateClearButton() {
  byId("clear-records").hidden = !SAVED_RECORD_KEYS.some(key => localStorage.getItem(key) !== null);
}

async function clearSavedRecords() {
  if (pending || !window.confirm("Permanently delete all Kiwi Care Log records saved in this browser at this address?")) return;
  setPending(true);
  try {
    const removeRecords = () => {
      for (const key of SAVED_RECORD_KEYS) localStorage.removeItem(key);
      timeline = [];
      byId("note").value = "";
      clearDraft();
      clearAnswer();
      clearSummary();
      drawTimeline();
      notice("Saved records cleared.");
      byId("note").focus();
    };
    if (navigator.locks) {
      await navigator.locks.request(STORAGE_KEY, removeRecords);
    } else {
      removeRecords();
    }
  } catch {
    notice("Could not clear the saved records. Try again.", true);
  } finally {
    setPending(false);
  }
}

function clearAnswer() {
  byId("answer").hidden = true;
  byId("answer-text").textContent = "";
  byId("answer-sources").replaceChildren();
  byId("answer-sources").hidden = true;
}

function setPending(active) {
  pending = active;
  byId("preview").disabled = active;
  byId("ask").disabled = active;
  byId("clear-records").disabled = active;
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

function loadTimeline() {
  try {
    timeline = readTimeline();
    drawTimeline();
  } catch {
    notice("This browser’s timeline could not be read.", true);
  }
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

function displayDraftFields() {
  const targetId = byId("target").value;
  const requiresTarget = proposal.action === "correct";
  const existing = requiresTarget ? timeline.find(record => record.id === targetId) : undefined;
  const blocked = requiresTarget && !existing;
  const fields = prepareDraftFields(proposal.observation, existing);
  byId("symptom").value = fields.symptom;
  byId("day").value = fields.day || "";
  byId("time").value = fields.time || "";
  byId("count").value = fields.count ?? "";
  byId("absent").checked = fields.absent;
  for (const id of ["symptom", "day", "time", "count", "absent", "approve"]) {
    byId(id).disabled = blocked;
  }
  const details = [fields.detail, fields.swallowed_at_unknown ? "Time of swallowing is unknown." : ""];
  const detail = details.filter(Boolean).join(" ");
  byId("draft-detail").textContent = detail;
  byId("draft-detail").hidden = !detail;
}

function displayDraft() {
  const requiresTarget = proposal.action === "correct";
  byId("draft-heading").textContent = requiresTarget ? "Review correction" : "Review new observation";
  const target = byId("target");
  const targets = timeline.filter(record => proposal.target_ids.includes(record.id));
  target.replaceChildren(new Option(targets.length ? "Choose an existing record" : "No matching record found", ""));
  for (const record of targets) {
    target.add(new Option(dateLabel(record.day) + " · " + entryTitle(record) + (record.time ? " · " + record.time : ""), record.id));
  }
  if (targets.length === 1) target.value = targets[0].id;
  byId("target-wrap").hidden = !requiresTarget;
  let explanation = "Review the details before adding this to your timeline.";
  if (requiresTarget) {
    explanation = targets.length
      ? "Choose or check the saved record. Details you did not change carry over."
      : "Include the symptom and, if you know it, the original date to find the saved record.";
  }
  byId("add-separately").hidden = !proposal.can_add_separately;
  if (proposal.can_add_separately) {
    explanation = "This symptom already has a different episode count for that date. Check the record to update, or treat this as a new observation.";
  }
  byId("draft-explanation").textContent = explanation;
  displayDraftFields();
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
  clearAnswer();
  setPending(true);
  notice("Preparing your draft…");
  try {
    timeline = readTimeline();
    const records = timeline;
    drawTimeline();
    const draft = await request("/api/propose", {
      note, today: localDate(), records,
    });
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
      "built-in": "Draft prepared with the built-in parser.",
    };
    notice(engineMessages[draft.engine] || "");
    byId(byId("symptom").disabled ? "target" : "symptom").focus();
  } catch {
    notice("Could not prepare the draft. Try again.", true);
  } finally {
    setPending(false);
  }
}

async function askTimeline() {
  if (pending) return;
  const question = byId("note").value.trim();
  if (!question) {
    notice("Enter a question about your timeline first.", true);
    byId("note").focus();
    return;
  }
  clearDraft();
  clearAnswer();
  setPending(true);
  notice("Checking your confirmed timeline…");
  try {
    timeline = readTimeline();
    const records = timeline;
    drawTimeline();
    const answer = await request("/api/timeline-question", { question, today: localDate(), records });
    if (records !== timeline || question !== byId("note").value.trim()) {
      notice("The question or timeline changed. Ask again.", true);
      return;
    }
    byId("answer-text").textContent = answer.text;
    const sources = byId("answer-sources");
    for (const id of answer.record_ids) {
      const record = records.find(entry => entry.id === id);
      if (!record) continue;
      const button = node("button", "quiet", dateLabel(record.day) + " · " + entryTitle(record));
      button.type = "button";
      button.addEventListener("click", () => byId("entry-" + id)?.focus());
      sources.append(button);
    }
    sources.hidden = sources.childElementCount === 0;
    byId("answer").hidden = false;
    const engineMessages = {
      model: "Question interpreted with Vertex AI Gemini.",
      "built-in fallback": "Gemini was unavailable. The answer used the built-in search.",
    };
    notice(engineMessages[answer.engine] || "");
  } catch {
    notice("Could not answer the timeline question. Try again.", true);
  } finally {
    setPending(false);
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
  localStorage.setItem(STORAGE_KEY, JSON.stringify(updated));
  timeline = updated;
  clearDraft();
  clearAnswer();
  clearSummary();
  byId("note").value = "";
  drawTimeline();
  notice(isCorrection ? "Correction saved." : "Observation saved.");
}

async function confirm() {
  if (!proposal || byId("approve").disabled) return;
  const approvedProposal = proposal;
  byId("approve").disabled = true;
  try {
    const save = () => {
      if (proposal === approvedProposal) applyConfirmed();
    };
    if (navigator.locks) {
      await navigator.locks.request(STORAGE_KEY, save);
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
  const records = timeline;
  byId("generate").disabled = true;
  try {
    const result = await request("/api/summary", { pet, records });
    if (records !== timeline || pet !== byId("pet").value.trim()) return;
    byId("summary-text").textContent = result.text;
    byId("summary-result").hidden = false;
    byId("summary-text").focus();
  } catch {
    notice("Could not generate the summary. Try again.", true, "summary-error");
  } finally {
    byId("generate").disabled = timeline.length === 0;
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

byId("preview").addEventListener("click", preview);
byId("ask").addEventListener("click", askTimeline);
byId("clear-records").addEventListener("click", clearSavedRecords);
byId("note").addEventListener("input", () => {
  clearDraft();
  clearAnswer();
});
byId("discard").addEventListener("click", clearDraft);
byId("add-separately").addEventListener("click", () => {
  if (!proposal?.can_add_separately) return;
  proposal = { ...proposal, action: "add", target_ids: [], can_add_separately: false };
  displayDraft();
  byId("symptom").focus();
});
byId("approve").addEventListener("click", confirm);
byId("target").addEventListener("change", displayDraftFields);
byId("absent").addEventListener("change", () => { if (byId("absent").checked) byId("count").value = "0"; });
byId("generate").addEventListener("click", generate);
byId("copy").addEventListener("click", copy);
byId("pet").addEventListener("input", clearSummary);
window.addEventListener("storage", (event) => {
  if (event.key === STORAGE_KEY || event.key === null) {
    if (proposal) {
      notice("The timeline changed in another tab. Preview again before confirming.", true);
      clearDraft();
    }
    clearAnswer();
    clearSummary();
    loadTimeline();
  } else if (SAVED_RECORD_KEYS.includes(event.key)) {
    updateClearButton();
  }
});
notice();
setPending(false);
loadTimeline();
