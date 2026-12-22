// Card tests: `node --test tests/*.mjs` – no npm dependencies.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import vm from "node:vm";

const SOURCE = readFileSync(
  new URL("../custom_components/gefahrenmelder/frontend/gefahrenmelder-card.js", import.meta.url), "utf8");

// ------------------------------------------------------------ minimal DOM stub
class FakeEl {
  constructor(tag = "div") {
    this.tagName = tag.toUpperCase();
    this.className = "";
    this._text = "";
    this.attributes = {};
    this.children = [];
    this.listeners = {};
    const props = {};
    this.style = { setProperty: (k, v) => (props[k] = v), getPropertyValue: (k) => props[k] || "", _props: props };
  }
  set textContent(v) { this._text = String(v); this.children = []; }
  get textContent() { return this._text + this.children.map((c) => c.textContent).join(""); }
  set innerHTML(v) { this.children = []; this._text = ""; }
  setAttribute(k, v) { this.attributes[k] = String(v); }
  getAttribute(k) { return this.attributes[k]; }
  addEventListener(type, fn) { (this.listeners[type] = this.listeners[type] || []).push(fn); }
  click() { (this.listeners.click || []).forEach((fn) => fn({})); }
  appendChild(c) { this.children.push(c); return c; }
  get firstChild() { return this.children[0] || null; }
  removeChild(c) { this.children = this.children.filter((x) => x !== c); return c; }
  matches(sel) {
    if (sel.startsWith(".")) return sel.slice(1).split(".").every((c) => this.className.split(" ").includes(c));
    return this.tagName === sel.toUpperCase();
  }
  querySelectorAll(sel) {
    const out = [];
    const walk = (n) => n.children.forEach((c) => { if (c.matches(sel)) out.push(c); walk(c); });
    walk(this);
    return out;
  }
  querySelector(sel) { return this.querySelectorAll(sel)[0] || null; }
}

function makeContext(extra = {}) {
  const registry = new Map();
  class HTMLElement {
    constructor() { this.dispatched = []; this.children = []; }
    attachShadow() { this.shadowRoot = new FakeEl("#shadow"); return this.shadowRoot; }
    dispatchEvent(ev) { this.dispatched.push(ev); return true; }
    appendChild(c) { this.children.push(c); return c; }
  }
  const ctx = {
    console: { info() {}, error(...a) { ctx.__errors.push(a); }, warn() {} },
    __errors: [],
    HTMLElement,
    CustomEvent: class { constructor(type, init) { this.type = type; this.detail = init && init.detail; } },
    customElements: {
      get: (t) => registry.get(t),
      define: (t, c) => { if (registry.has(t)) throw new Error(`already defined: ${t}`); registry.set(t, c); },
      whenDefined: () => new Promise(() => {}),
    },
    document: { createElement: (t) => { const C = registry.get(t); return C ? new C() : new FakeEl(t); } },
    setInterval: () => 1,
    clearInterval: () => {},
    Intl, Date, Math, JSON, Number, String, Object, Array, Promise, Error, RegExp, Set, parseFloat, isFinite,
    ...extra,
  };
  ctx.window = ctx;
  return vm.createContext(ctx);
}

function loadCard() {
  const ctx = makeContext({ module: { exports: {} } });
  vm.runInContext(SOURCE, ctx, { filename: "gefahrenmelder-card.js" });
  return ctx;
}

// ------------------------------------------------------------ data

const NOW = Date.parse("2026-12-16T12:00:00Z");
const ago = (min) => new Date(NOW - min * 60000).toISOString();

function msg(kind, level, title, extra = {}) {
  return { key: `${kind}:${title}`, category: "rauch", level, kind, title, detail: "", group: kind, unit: "Rauchmelder",
    area: title, since: null, due: null, due_format: "day", acknowledged: false, entity_id: null, ...extra };
}

const TILES = [
  { key: "rauch", label: "Rauch", icon: "mdi:smoke-detector", state: "info", value: "15 Melder ok", detail: "Tausch ab 01/2028" },
  { key: "batterien", label: "Batterien", icon: "mdi:battery", state: "warnung", value: "1 schwach", detail: "9 überwacht" },
];

function mkHass(messages, extra = {}) {
  const calls = [];
  return {
    calls,
    callService: (d, s, data) => calls.push([d, s, data]),
    entities: {
      "sensor.gefahrenmelder_status": { entity_id: "sensor.gefahrenmelder_status", platform: "gefahrenmelder", translation_key: "status" },
      "button.gefahrenmelder_quittieren": { entity_id: "button.gefahrenmelder_quittieren", platform: "gefahrenmelder", translation_key: "acknowledge" },
    },
    states: {
      "sensor.gefahrenmelder_status": { state: "ok", last_updated: "x", attributes: { messages, categories: TILES, ...extra } },
    },
  };
}

function render(messages, config = {}) {
  const ctx = loadCard();
  ctx.Date = class extends Date { constructor(...a) { super(...(a.length ? a : [NOW])); } static now() { return NOW; } };
  const { GefahrenmelderCard } = ctx.module.exports;
  const card = new GefahrenmelderCard();
  card.setConfig(config);
  const hass = mkHass(messages);
  card.hass = hass;
  return { card, hass, ctx, root: card.shadowRoot };
}

const texts = (root, sel) => root.querySelectorAll(sel).map((e) => e.textContent);

// ------------------------------------------------------------ tests

test("version is set and the card registers once", () => {
  const ctx = loadCard();
  assert.match(ctx.module.exports.VERSION, /^\d+\.\d+\.\d+$/);
  assert.ok(ctx.customElements.get("gefahrenmelder-card"));
  assert.equal(ctx.window.customCards.filter((c) => c.type === "gefahrenmelder-card").length, 1);
});

test("status entity is found by platform and translation key, config wins", () => {
  const { statusEntity } = loadCard().module.exports;
  const hass = { entities: { "sensor.x_status": { platform: "gefahrenmelder", translation_key: "status" } } };
  assert.equal(statusEntity(hass, {}), "sensor.x_status");
  assert.equal(statusEntity(hass, { entity: "sensor.other" }), "sensor.other");
  assert.equal(statusEntity({ entities: {} }, {}), "sensor.gefahrenmelder_status");
});

test("when: durations, overdue, dates and months", () => {
  const { when } = loadCard().module.exports;
  assert.equal(when({ level: "warnung", since: ago(5) }, NOW), "5 min");
  assert.equal(when({ level: "alarm", since: ago(180) }, NOW), "3 h");
  assert.equal(when({ level: "warnung", since: ago(60 * 72) }, NOW), "3 Tage");
  assert.equal(when({ level: "wartung", due: "2026-11-29" }, NOW), "überfällig");
  assert.equal(when({ level: "wartung" }, NOW), "fällig");
  assert.equal(when({ level: "wartung", category: "updates" }, NOW), "");
  assert.equal(when({ level: "demnaechst", due: "2027-06-01" }, NOW), "01.06.2027");
  assert.equal(when({ level: "demnaechst", due: "2028-01-22", due_format: "month" }, NOW), "01/2028");
});

test("badge: all ok, hints, alarm and acknowledged alarm", () => {
  const { model } = loadCard().module.exports;
  const st = (messages) => ({ attributes: { messages, categories: [] } });
  assert.equal(model(st([]), NOW).badge.text, "Alles ok");
  assert.equal(model(st([msg("replace", "demnaechst", "A")]), NOW).badge.text, "Alles ok");
  assert.equal(model(st([msg("battery", "warnung", "A"), msg("smoke_test", "wartung", "B")]), NOW).badge.text, "2 Hinweise");
  assert.equal(model(st([msg("smoke", "alarm", "A")]), NOW).badge.cls, "err");
  assert.equal(model(st([msg("smoke", "alarm", "A", { acknowledged: true })]), NOW).badge.text, "Alarm quittiert");
});

test("the badge counts rows, a group counts once", () => {
  const { model } = loadCard().module.exports;
  const tests = ["A", "B", "C", "D"].map((r) => msg("smoke_test", "wartung", r));
  assert.equal(model({ attributes: { messages: tests, categories: [] } }, NOW).badge.text, "1 Hinweis");
});

test("three or more messages of one kind become one group row", () => {
  const { rowsFor } = loadCard().module.exports;
  const rows = rowsFor([msg("smoke_test", "wartung", "A"), msg("battery", "wartung", "X"),
    msg("smoke_test", "wartung", "B"), msg("smoke_test", "wartung", "C")]);
  assert.deepEqual(JSON.parse(JSON.stringify(rows.map((r) => r.type))), ["group", "single"]);
  assert.equal(rows[0].messages.length, 3);
});

test("renders tiles, sections in level order and a group summary", () => {
  const messages = [
    msg("smoke_test", "wartung", "Flur", { group: "Funktionstest fällig" }),
    msg("smoke_test", "wartung", "Küche", { group: "Funktionstest fällig" }),
    msg("smoke_test", "wartung", "Bad", { group: "Funktionstest fällig" }),
    msg("battery", "warnung", "Dimmer", { category: "batterien", detail: "Batterie 4 %", since: ago(10) }),
    msg("replace", "demnaechst", "Keller", { due: "2027-05-18", due_format: "month" }),
  ];
  const { root } = render(messages);
  assert.deepEqual(texts(root, ".val"), ["1 schwach"]);
  assert.deepEqual(texts(root, ".chip"), ["Rauch"]);
  assert.deepEqual(texts(root, ".sec"), ["Jetzt", "Wartung", "Demnächst"]);
  assert.deepEqual(texts(root, ".badge"), ["2 Hinweise"]);
  const t2 = texts(root, ".t2");
  assert.ok(t2.includes("3 Rauchmelder · Flur, Küche, Bad"));
  assert.ok(texts(root, ".when").includes("05/2027"));
  assert.equal(root.querySelectorAll(".allok").length, 0);
});

test("a tile filters the list and a second tap clears the filter", () => {
  const messages = [msg("smoke_test", "wartung", "Flur"), msg("battery", "warnung", "Dimmer", { category: "batterien" })];
  const { root, card } = render(messages);
  root.querySelectorAll(".tile")[0].click();
  assert.deepEqual(texts(card.shadowRoot, ".sec"), ["Jetzt"]);
  card.shadowRoot.querySelectorAll(".tile")[0].click();
  assert.deepEqual(texts(card.shadowRoot, ".sec"), ["Jetzt", "Wartung"]);
});

test("alarm rows can be acknowledged through the button entity", () => {
  const { root, hass } = render([msg("smoke", "alarm", "Rauch: Küche", { since: ago(1) })]);
  const ack = root.querySelector(".ack");
  ack.click();
  assert.deepEqual(JSON.parse(JSON.stringify(hass.calls)), [["button", "press", { entity_id: "button.gefahrenmelder_quittieren" }]]);
  assert.deepEqual(texts(root, ".badge"), ["ALARM"]);
});

test("only upcoming work shows the all-ok line", () => {
  const { root } = render([msg("replace", "demnaechst", "Keller", { due: "2027-05-18", due_format: "month" })]);
  assert.deepEqual(texts(root, ".allok"), ["Keine akuten Hinweise"]);
});

test("texts are never parsed as HTML", () => {
  const { root } = render([msg("battery", "warnung", "<img src=x onerror=alert(1)>")]);
  assert.ok(texts(root, ".t1").includes("<img src=x onerror=alert(1)>"));
});

test("missing integration shows a hint instead of an empty card", () => {
  const ctx = loadCard();
  const { GefahrenmelderCard } = ctx.module.exports;
  const card = new GefahrenmelderCard();
  card.setConfig({});
  card.hass = { entities: {}, states: {} };
  assert.match(card.shadowRoot.querySelector(".hint").textContent, /nicht gefunden/);
});

test("bad config is rejected", () => {
  const { GefahrenmelderCard } = loadCard().module.exports;
  assert.throws(() => new GefahrenmelderCard().setConfig("x"));
  assert.throws(() => new GefahrenmelderCard().setConfig({ entity: 5 }));
});

test("syntax stays within ES2019", () => {
  for (const re of [/\?\./, /\?\?/, /\|\|=|&&=/, /\.at\(/, /replaceAll/, /replaceChildren/, /\(\?<[=!]/, /\bgap:/]) {
    assert.ok(!re.test(SOURCE), `forbidden: ${re}`);
  }
});

test("compact: calm areas become chips, troubled ones stay tiles", () => {
  const { root } = render([msg("battery", "warnung", "Dimmer", { category: "batterien" })]);
  assert.deepEqual(texts(root, ".lbl"), ["Batterien"]);
  assert.deepEqual(texts(root, ".chip"), ["Rauch"]);
  assert.equal(root.querySelector(".tiles").className, "tiles n1");
});

test("compact: a chip shows its line and filters, a second tap clears it", () => {
  const { root, card } = render([msg("battery", "warnung", "Dimmer", { category: "batterien" })]);
  root.querySelector(".chip").click();
  assert.deepEqual(texts(card.shadowRoot, ".chipinfo"), ["Rauch: 15 Melder ok · Tausch ab 01/2028"]);
  assert.deepEqual(texts(card.shadowRoot, ".sec"), []);
  card.shadowRoot.querySelector(".chip").click();
  assert.deepEqual(texts(card.shadowRoot, ".chipinfo"), []);
});

test("layout: tiles keeps every area as a tile", () => {
  const { root } = render([], { layout: "tiles" });
  assert.deepEqual(texts(root, ".lbl"), ["Rauch", "Batterien"]);
  assert.equal(root.querySelectorAll(".chip").length, 0);
  assert.throws(() => render([], { layout: "big" }));
});

test("mini: all ok shows the shield, the badge text and how many areas are watched", () => {
  const { root, card } = render([msg("replace", "demnaechst", "Flur", { due: "2027-04-02" })], { layout: "mini" });
  const box = root.querySelector("ha-card");
  assert.equal(box.className, "mini ok");
  assert.deepEqual(texts(root, ".mtitle"), ["Alles ok"]);
  assert.deepEqual(texts(root, ".mline"), ["2 Bereiche überwacht"]);
  assert.equal(root.querySelectorAll(".mfoot").length, 0);
  assert.equal(root.querySelectorAll(".tile").length + root.querySelectorAll(".chip").length + root.querySelectorAll(".row").length, 0);
  assert.equal(root.querySelector(".mhead").children[0].getAttribute("icon"), "mdi:shield-check");
  assert.deepEqual({ ...card.getGridOptions() }, { columns: 6, rows: 2, min_columns: 3, min_rows: 2 });
});

test("mini: hints show the most urgent one, the areas concerned and how many more", () => {
  const { root } = render([
    msg("update", "wartung", "Core", { category: "updates" }),
    msg("battery", "warnung", "Dimmer", { category: "batterien" }),
    msg("offline", "warnung", "Kamera", { category: "batterien" }),
    msg("smoke_test", "wartung", "Flur"), msg("smoke_test", "wartung", "Bad"), msg("smoke_test", "wartung", "Büro"),
  ], { layout: "mini" });
  assert.equal(root.querySelector("ha-card").className, "mini warn");
  assert.deepEqual(texts(root, ".mtitle"), ["4 Hinweise"]);
  assert.deepEqual(texts(root, ".mline"), ["Dimmer"]);
  assert.deepEqual(texts(root, ".more"), ["+3"]);
  // One icon per area with a hint, the more urgent level first; an area without a tile gets the neutral icon
  const icons = root.querySelector(".mfoot").querySelectorAll("ha-icon");
  assert.deepEqual(icons.map((i) => [i.getAttribute("icon"), i.className]),
    [["mdi:battery", "warnung"], ["mdi:shield", "wartung"], ["mdi:smoke-detector", "wartung"]]);
});

test("mini: a group of the same kind is one line with its count", () => {
  const { root } = render([msg("smoke_test", "wartung", "Flur", { group: "Funktionstest fällig" }),
    msg("smoke_test", "wartung", "Bad"), msg("smoke_test", "wartung", "Büro")], { layout: "mini" });
  assert.deepEqual(texts(root, ".mline"), ["Funktionstest fällig (3)"]);
  assert.deepEqual(texts(root, ".more"), []);
});

test("mini: an alarm fills the card until it is acknowledged", () => {
  const open = render([msg("smoke", "alarm", "Rauch: Küche"), msg("battery", "warnung", "Dimmer")], { layout: "mini" });
  assert.equal(open.root.querySelector("ha-card").className, "mini err");
  assert.deepEqual(texts(open.root, ".mtitle"), ["ALARM"]);
  assert.deepEqual(texts(open.root, ".mline"), ["Rauch: Küche"]);
  assert.equal(open.root.querySelector(".mhead").children[0].getAttribute("icon"), "mdi:shield-alert");
  const acked = render([msg("smoke", "alarm", "Rauch: Küche", { acknowledged: true })], { layout: "mini" });
  assert.equal(acked.root.querySelector("ha-card").className, "mini warn");
});

test("mini: a tap opens the status sensor, or the page given in navigation_path", () => {
  const plain = render([], { layout: "mini" });
  plain.root.querySelector("ha-card").click();
  assert.equal(plain.card.dispatched[0].type, "hass-more-info");
  assert.equal(plain.card.dispatched[0].detail.entityId, "sensor.gefahrenmelder_status");

  const nav = render([], { layout: "mini", navigation_path: "/dashboard-test/sicherheit" });
  const pushed = [];
  const events = [];
  nav.ctx.history = { pushState: (a, b, path) => pushed.push(path) };
  nav.ctx.dispatchEvent = (ev) => events.push(ev.type);
  nav.root.querySelector("ha-card").click();
  assert.deepEqual(pushed, ["/dashboard-test/sicherheit"]);
  assert.deepEqual(events, ["location-changed"]);
  assert.equal(nav.card.dispatched.length, 0);
  assert.throws(() => render([], { navigation_path: 5 }));
});

test("the other layouts keep their size and need no mini parts", () => {
  const { root, card } = render([msg("battery", "warnung", "Dimmer", { category: "batterien" })]);
  assert.equal(root.querySelectorAll(".mhead").length, 0);
  assert.deepEqual({ ...card.getGridOptions() }, { columns: 12, min_columns: 6, rows: "auto" });
});
