import { strict as assert } from "node:assert";
import { readFileSync } from "node:fs";
import test from "node:test";

class Element {
  constructor() {
    this.value = "";
    this.textContent = "";
    this.hidden = false;
    this.disabled = false;
    this.dataset = {};
    this.listeners = new Map();
  }

  addEventListener(type, handle) {
    this.listeners.set(type, handle);
  }

  replaceChildren() {}
  add() {}
  focus() {}
}

test("fresh releases skip legacy records, keep Preview and Ask read-only, and clear only app data on approval", async () => {
  const html = readFileSync(new URL("../web/index.html", import.meta.url), "utf8");
  const elements = new Map(Array.from(html.matchAll(/ id="([^"]+)"/g), ([, id]) => [id, new Element()]));
  const preview = elements.get("preview");
  assert.match(html, /id="preview" disabled/);
  preview.disabled = true;
  const oldKeys = ["personal", "new", "correction", "unknown"].map(kind => "kiwi-care-log.v1." + kind);
  const storage = new Map(oldKeys.map(key => [key, JSON.stringify([{ id: "older-record" }])]));
  storage.set("unrelated-setting", "keep");
  const originalStorage = [...storage];
  let approveClear = false;
  let sent;
  let respond;
  globalThis.document = { getElementById: id => elements.get(id) };
  globalThis.window = { addEventListener() {}, confirm: () => approveClear };
  Object.defineProperty(globalThis, "localStorage", {
    configurable: true,
    value: {
      getItem: key => storage.get(key) ?? null,
      setItem: (key, value) => storage.set(key, value),
      removeItem: key => storage.delete(key),
    },
  });
  globalThis.Option = class {};
  globalThis.fetch = async (path, options) => {
    sent = { path, body: JSON.parse(options.body) };
    return new Promise(resolve => { respond = resolve; });
  };

  await import("../web/app.mjs");
  assert.equal(preview.disabled, false);
  assert.equal(elements.get("record-count").textContent, "0 records");
  assert.equal(elements.get("clear-records").hidden, false);
  const note = "my dog vomiting yesterday one time";
  elements.get("note").value = note;
  const finish = preview.listeners.get("click")();
  assert.equal(elements.get("message").textContent, "Preparing your draft…");
  assert.deepEqual(sent.body.records, []);
  assert.equal(sent.body.note, note);
  assert.equal(sent.path, "/api/propose");

  respond({
    ok: true,
    json: async () => ({
      action: "add", target_ids: [], engine: "built-in",
      observation: { symptom: "vomiting", day: "2026-12-06", count: 1, absent: false, source: note },
    }),
  });
  await finish;
  assert.equal(elements.get("draft").hidden, false);
  assert.equal(elements.get("count").value, 1);
  assert.equal(elements.get("day").value, "2026-12-06");
  assert.equal(preview.disabled, false);
  assert.deepEqual([...storage], originalStorage);

  const question = "When did Kiwi last vomit?";
  elements.get("note").value = question;
  const ending = elements.get("ask").listeners.get("click")();
  assert.equal(sent.path, "/api/timeline-question");
  assert.equal(sent.body.question, question);
  respond({
    ok: true,
    json: async () => ({ text: "There are no confirmed observations in your timeline yet.", record_ids: [], engine: "built-in" }),
  });
  await ending;
  assert.equal(elements.get("answer").hidden, false);
  assert.match(elements.get("answer-text").textContent, /no confirmed observations/);
  assert.deepEqual([...storage], originalStorage);

  const clear = elements.get("clear-records").listeners.get("click");
  await clear();
  assert.deepEqual([...storage], originalStorage);
  storage.set("kiwi-care-log.v2.personal", JSON.stringify([{ id: "newer-record" }]));
  approveClear = true;
  await clear();
  assert.deepEqual([...storage], [["unrelated-setting", "keep"]]);
  assert.equal(elements.get("record-count").textContent, "0 records");
  assert.equal(elements.get("clear-records").hidden, true);
  assert.equal(elements.get("answer").hidden, true);
});
