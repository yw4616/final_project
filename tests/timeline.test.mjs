import { strict as assert } from "node:assert";
import test from "node:test";
import { commitApprovedDraft, prepareDraftFields } from "../web/timeline.mjs";

const yesterday = { id: "old", revision: 1, symptom: "vomiting", count: 1, day: "2026-12-06", time: "morning" };
const newer = { id: "newer", revision: 1, symptom: "appetite", count: null, day: "2026-12-07" };
const now = "2026-12-07T14:00:00.000Z";

test("today's negative update is appended and does not alter yesterday", () => {
  const input = [yesterday];
  const newNote = { action: "add", observation: { day: "2026-12-07", source: "No vomiting today." }, target_ids: [] };
  const result = commitApprovedDraft({
    proposal: newNote, previewRecords: input, latestRecords: input, newId: () => "today", now,
    values: { targetId: "", symptom: "vomiting", day: "2026-12-07", time: "", count: 0, absent: true },
  });
  assert.equal(input.length, 1);
  assert.deepEqual(result[0], yesterday);
  assert.equal(result[1].id, "today");
  assert.equal(result[1].absent, true);
});

test("an approved correction updates the target and preserves the newer note", () => {
  const input = [yesterday, newer];
  const correction = { action: "correct", observation: { source: "Actually, Kiwi vomited twice." }, target_ids: ["old"] };
  const result = commitApprovedDraft({
    proposal: correction, previewRecords: input, latestRecords: input, newId: () => "unneeded", now,
    values: { targetId: "old", symptom: "vomiting", day: "", time: "", count: 2, absent: false },
  });
  assert.equal(input[0].count, 1);
  assert.equal(result[0].count, 2);
  assert.equal(result[0].revision, 2);
  assert.equal(result[0].time, "morning");
  assert.deepEqual(result[1], newer);
});

test("an approval based on an old revision cannot replace the newer record", () => {
  const correction = { action: "correct", observation: { source: "Actually, Kiwi vomited twice." }, target_ids: ["old"] };
  assert.throws(() => commitApprovedDraft({
    proposal: correction, previewRecords: [yesterday], latestRecords: [{ ...yesterday, revision: 2 }],
    values: { targetId: "old", symptom: "vomiting", count: 2 }, now,
  }), /changed since preview/);
});

test("a date-only correction keeps the original count in preview and after approval", () => {
  const old = {
    ...yesterday, symptom: "diarrhea", absent: false,
    source: "Kiwi had diarrhea once yesterday.",
  };
  const proposed = {
    symptom: "diarrhea", day: "2026-12-07", time: null, count: null, absent: null,
    detail: null, swallowed_at_unknown: false, source: "Actually the diarreah happens today",
  };
  const oldRecords = [old, newer];
  const correction = { action: "correct", observation: proposed, target_ids: [old.id] };
  const fields = prepareDraftFields(proposed, old);
  assert.equal(fields.day, "2026-12-07");
  assert.equal(fields.count, 1);
  assert.equal(fields.time, "morning");
  assert.equal(old.day, "2026-12-06");
  const saved = commitApprovedDraft({
    proposal: correction, values: { ...fields, targetId: old.id },
    previewRecords: oldRecords, latestRecords: oldRecords, now,
  });
  assert.equal(saved.length, 2);
  assert.equal(saved[0].day, "2026-12-07");
  assert.equal(saved[0].count, 1);
  assert.equal(saved[0].source, old.source);
  assert.deepEqual(saved[1], newer);
});

test("moving an absence record keeps its absence without asking for a count", () => {
  const old = { ...yesterday, absent: true, count: 0 };
  const fields = prepareDraftFields({ symptom: old.symptom, day: "2026-12-07", absent: null }, old);
  assert.equal(fields.absent, true);
  assert.equal(fields.count, 0);
});
