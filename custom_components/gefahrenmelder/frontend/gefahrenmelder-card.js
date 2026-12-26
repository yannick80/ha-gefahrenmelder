(function () {
"use strict";

// Gefahrenmelder card: shows sensor.gefahrenmelder_status (tiles + messages).
// Plain custom element, no build step, syntax <= ES2019 (Shelly wall displays).

const VERSION = "0.11.0";
const DOMAIN = "gefahrenmelder";

const SECTIONS = [
  { level: "alarm", title: "Alarm" },
  { level: "warnung", title: "Jetzt" },
  { level: "wartung", title: "Wartung" },
  { level: "demnaechst", title: "Demnächst" },
];
const GROUP_FROM = 3; // this many messages of one kind collapse into one row

const KIND_ICONS = {
  smoke: "mdi:smoke-detector-alert",
  gas: "mdi:gas-cylinder",
  carbon_monoxide: "mdi:molecule-co",
  moisture: "mdi:water-alert",
  replace: "mdi:smoke-detector-variant",
  smoke_test: "mdi:smoke-detector-variant",
  comm_test: "mdi:access-point-check",
  fault: "mdi:smoke-detector-variant-alert",
  overheated: "mdi:fire-alert",
  dirt: "mdi:smoke-detector-variant-alert",
  home_battery: "mdi:home-battery-outline",
  battery: "mdi:battery-10",
  supply: "mdi:printer-alert",
  offline: "mdi:lan-disconnect",
  fire: "mdi:fire-alert",
  temp_rise: "mdi:thermometer-chevron-up",
  heat: "mdi:thermometer-high",
  frost: "mdi:snowflake-thermometer",
  humid: "mdi:water-percent-alert",
  water_fault: "mdi:water-off",
  device_fault: "mdi:alert-decagram-outline",
  storm: "mdi:weather-lightning-rainy",
  update: "mdi:package-up",
  container_update: "mdi:docker",
  firmware_update: "mdi:chip",
};

// ------------------------------------------------------------ helpers (DOM-free)

function findEntity(hass, platformKey, fallback) {
  const entities = (hass && hass.entities) || {};
  for (const id of Object.keys(entities)) {
    const e = entities[id];
    if (e && e.platform === DOMAIN && e.translation_key === platformKey) return id;
  }
  return fallback;
}

function statusEntity(hass, config) {
  if (config && config.entity) return config.entity;
  return findEntity(hass, "status", "sensor.gefahrenmelder_status");
}

function pad(n) {
  return n < 10 ? "0" + n : String(n);
}

function parseDay(iso) {
  // "2027-06-01" → local midnight
  const p = String(iso).split("-");
  return new Date(Number(p[0]), Number(p[1]) - 1, Number(p[2]));
}

function duration(ms) {
  const min = Math.max(0, Math.floor(ms / 60000));
  if (min < 60) return min + " min";
  const h = Math.floor(min / 60);
  if (h < 48) return h + " h";
  return Math.floor(h / 24) + " Tage";
}

function when(message, now) {
  if (message.level === "alarm" || message.level === "warnung") {
    return message.since ? duration(now - new Date(message.since).getTime()) : "";
  }
  if (message.category === "updates" || message.category === "verbrauchsmaterial") return "";
  if (!message.due) return message.level === "wartung" ? "fällig" : "";
  const due = parseDay(message.due);
  const today = new Date(now);
  today.setHours(0, 0, 0, 0);
  if (message.level === "wartung" && due.getTime() <= today.getTime()) return "überfällig";
  if (message.due_format === "month") return pad(due.getMonth() + 1) + "/" + due.getFullYear();
  return pad(due.getDate()) + "." + pad(due.getMonth() + 1) + "." + due.getFullYear();
}

function rowsFor(messages) {
  // Keeps the order; kinds with GROUP_FROM or more messages become one group row
  const byKind = {};
  messages.forEach((m) => {
    (byKind[m.kind] = byKind[m.kind] || []).push(m);
  });
  const rows = [];
  const done = {};
  messages.forEach((m) => {
    const same = byKind[m.kind];
    if (same.length < GROUP_FROM) {
      rows.push({ type: "single", message: m });
      return;
    }
    if (done[m.kind]) return;
    done[m.kind] = true;
    rows.push({ type: "group", kind: m.kind, messages: same });
  });
  return rows;
}

function places(messages, max) {
  const out = [];
  messages.forEach((m) => {
    if (m.area && out.indexOf(m.area) < 0) out.push(m.area);
  });
  if (out.length <= max) return out.join(", ");
  return out.slice(0, max).join(", ") + " +" + (out.length - max);
}

function model(stateObj, now, filter) {
  const attrs = (stateObj && stateObj.attributes) || {};
  const messages = Array.isArray(attrs.messages) ? attrs.messages : [];
  const tiles = Array.isArray(attrs.categories) ? attrs.categories : [];
  const shown = filter ? messages.filter((m) => m.category === filter) : messages;
  const alarms = messages.filter((m) => m.level === "alarm");
  // Count rows as shown (a group of 14 tests is one hint), not single messages
  const open = rowsFor(messages.filter((m) => m.level === "warnung")).length +
    rowsFor(messages.filter((m) => m.level === "wartung")).length;
  let badge;
  if (alarms.length) {
    const acked = alarms.every((m) => m.acknowledged);
    badge = { cls: acked ? "warn" : "err", text: acked ? "Alarm quittiert" : "ALARM" };
  } else if (open) {
    badge = { cls: "warn", text: open === 1 ? "1 Hinweis" : open + " Hinweise" };
  } else {
    badge = { cls: "ok", text: "Alles ok" };
  }
  const sections = [];
  SECTIONS.forEach((s) => {
    const list = shown.filter((m) => m.level === s.level);
    if (list.length) sections.push({ level: s.level, title: s.title, rows: rowsFor(list) });
  });
  const acute = shown.some((m) => m.level !== "demnaechst");
  return { badge: badge, tiles: tiles, sections: sections, acute: acute, filter: filter, now: now };
}

function splitTiles(tiles, layout) {
  // Compact: only tiles with a warning or alarm stay big; the others become chips
  if (layout === "tiles") return { big: tiles, chips: [] };
  const big = tiles.filter((t) => t.state === "alarm" || t.state === "warnung");
  const chips = tiles.filter((t) => t.state !== "alarm" && t.state !== "warnung");
  return { big: big, chips: chips };
}

// The small layout: badge text, the most urgent hint, one icon per area concerned
const MINI_LEVELS = ["alarm", "warnung", "wartung"];
const MINI_ICONS = 6;

function miniModel(data) {
  const rows = [];
  const areas = [];
  MINI_LEVELS.forEach((level) => {
    data.sections.filter((s) => s.level === level).forEach((s) => {
      s.rows.forEach((r) => {
        rows.push(r);
        (r.type === "single" ? [r.message] : r.messages).forEach((m) => {
          if (areas.some((a) => a.key === m.category)) return;
          const tile = data.tiles.filter((t) => t.key === m.category)[0];
          areas.push({ key: m.category, level: level, icon: (tile && tile.icon) || "mdi:shield" });
        });
      });
    });
  });
  let line;
  if (rows.length) {
    const first = rows[0];
    line = first.type === "single" ? first.message.title
      : (first.messages[0].group || first.messages[0].title) + " (" + first.messages.length + ")";
  } else {
    line = data.tiles.length ? data.tiles.length + " Bereiche überwacht" : "Keine akuten Hinweise";
  }
  return { cls: data.badge.cls, title: data.badge.text, line: line, icons: areas.slice(0, MINI_ICONS), more: Math.max(0, rows.length - 1) };
}

function groupWhen(row, now) {
  const labels = row.messages.map((m) => when(m, now)).filter((x) => x);
  if (labels.indexOf("überfällig") >= 0) return "überfällig";
  return labels[0] || "";
}

// ------------------------------------------------------------ DOM

function el(tag, cls, text) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text !== undefined && text !== null) e.textContent = String(text);
  return e;
}

function icon(name) {
  const i = el("ha-icon");
  i.setAttribute("icon", name);
  return i;
}

const STYLE = `
  ha-card { padding: 16px; }
  .head { display: flex; align-items: center; margin-bottom: 12px; }
  .head ha-icon { color: var(--secondary-text-color); margin-right: 10px; }
  .title { flex: 1; font-size: 20px; }
  .badge { font-size: 14px; padding: 3px 10px; border-radius: 12px; white-space: nowrap; }
  .badge.ok { color: var(--gm-ok); background: rgba(67, 160, 71, 0.15); }
  .badge.warn { color: var(--gm-warn); background: rgba(255, 166, 0, 0.15); }
  .badge.err { color: #fff; background: var(--gm-err); }
  .tiles { display: flex; flex-wrap: wrap; margin: 0 -4px; }
  .tile { box-sizing: border-box; width: calc(33.333% - 8px); margin: 4px; padding: 10px 12px;
    border-radius: 10px; background: rgba(127, 127, 127, 0.1); cursor: pointer; min-width: 0;
    border: 2px solid transparent; }
  .narrow .tile, .tiles.n2 .tile { width: calc(50% - 8px); }
  .tiles.n1 .tile { width: calc(100% - 8px); }
  .chips { display: flex; flex-wrap: wrap; margin: 4px -4px 0; }
  .chip { display: inline-flex; align-items: center; margin: 4px; padding: 4px 10px 4px 8px; border-radius: 16px;
    font-size: 13px; background: rgba(127, 127, 127, 0.1); cursor: pointer; border: 1px solid transparent; }
  .chip ha-icon { --mdc-icon-size: 16px; margin-right: 5px; }
  .chip.ok ha-icon { color: var(--gm-ok); }
  .chip.info ha-icon { color: var(--gm-info); }
  .chip.sel { border-color: var(--primary-color); }
  .chipinfo { font-size: 13px; color: var(--secondary-text-color); margin: 6px 2px 0; }
  .tile.sel { border-color: var(--primary-color); }
  .lbl { display: flex; align-items: center; font-size: 13px; color: var(--secondary-text-color); }
  .lbl ha-icon { --mdc-icon-size: 16px; margin-right: 6px; }
  .val { font-size: 17px; margin-top: 2px; }
  .val, .sub { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .sub { font-size: 12px; color: var(--secondary-text-color); }
  .tile.ok .lbl ha-icon { color: var(--gm-ok); }
  .tile.info .lbl ha-icon { color: var(--gm-info); }
  .tile.warnung { background: rgba(255, 166, 0, 0.16); }
  .tile.warnung .lbl, .tile.warnung .sub { color: var(--gm-warn); }
  .tile.alarm { background: var(--gm-err); color: #fff; }
  .tile.alarm .lbl, .tile.alarm .sub { color: #fff; }
  .sec { font-size: 14px; color: var(--secondary-text-color); margin: 16px 0 4px; }
  .row { display: flex; align-items: center; padding: 6px 0; cursor: pointer; }
  .row > ha-icon { flex: none; margin-right: 14px; }
  .txt { flex: 1; min-width: 0; }
  .t1 { font-size: 15px; }
  .t2 { font-size: 13px; color: var(--secondary-text-color); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .when { font-size: 14px; margin-left: 8px; white-space: nowrap; }
  .alarm > ha-icon, .alarm .when { color: var(--gm-err); }
  .warnung > ha-icon, .warnung .when { color: var(--gm-warn); }
  .wartung > ha-icon { color: var(--gm-info); }
  .demnaechst > ha-icon { color: var(--secondary-text-color); }
  .child { padding-left: 38px; }
  .ack { margin-left: 8px; font: inherit; font-size: 13px; border: 1px solid var(--gm-err); color: var(--gm-err);
    background: none; border-radius: 14px; padding: 3px 10px; cursor: pointer; }
  .acked { margin-left: 8px; font-size: 13px; color: var(--secondary-text-color); }
  .allok { display: flex; align-items: center; color: var(--secondary-text-color); font-size: 14px; margin-top: 14px; }
  .allok ha-icon { color: var(--gm-ok); margin-right: 10px; }
  .hint { color: var(--secondary-text-color); }
  ha-card.mini { box-sizing: border-box; height: 100%; padding: 10px 14px; display: flex; flex-direction: column;
    justify-content: center; overflow: hidden; cursor: pointer; -webkit-tap-highlight-color: transparent; }
  .mhead { display: flex; align-items: center; }
  .mhead ha-icon { --mdc-icon-size: 26px; flex: none; margin-right: 8px; color: var(--gm-ok); }
  .mtitle { min-width: 0; font-size: 18px; font-weight: 500; }
  .mtitle, .mline { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .mline { font-size: 13px; color: var(--secondary-text-color); margin-top: 4px; }
  .mfoot { display: flex; align-items: center; margin-top: 6px; }
  .mfoot ha-icon { --mdc-icon-size: 18px; flex: none; margin-right: 7px; color: var(--gm-info); }
  .mfoot ha-icon.alarm { color: var(--gm-err); }
  .mfoot ha-icon.warnung { color: var(--gm-warn); }
  .more { margin-left: auto; font-size: 12px; color: var(--secondary-text-color); white-space: nowrap; }
  .mini.warn .mhead ha-icon, .mini.warn .mtitle { color: var(--gm-warn); }
  ha-card.mini.err { background: var(--gm-err); color: #fff; }
  .mini.err .mhead ha-icon, .mini.err .mline, .mini.err .more, .mini.err .mfoot ha-icon { color: #fff; }
`;
// The small layout fills the grid cell it is given
const MINI_HOST = ":host { display: block; height: 100%; }";
// The details of the small layout: a sheet over the page with the full card in it.
// It hangs on document.body, so it needs its own solid background (themes may have glass cards).
const DIALOG_STYLE = `
  .backdrop { position: fixed; top: 0; left: 0; right: 0; bottom: 0; z-index: 1000; box-sizing: border-box;
    padding: 12px; display: flex; align-items: center; justify-content: center; background: rgba(0, 0, 0, 0.6); }
  .sheet { position: relative; box-sizing: border-box; width: 100%; max-width: 520px; max-height: 100%;
    overflow-y: auto; -webkit-overflow-scrolling: touch; border-radius: var(--ha-card-border-radius, 12px);
    background: var(--primary-background-color, #fafafa); color: var(--primary-text-color, #212121);
    font-family: var(--ha-font-family-body, Roboto, sans-serif); }
  .close { position: absolute; top: 8px; right: 8px; z-index: 1; width: 40px; height: 40px; padding: 0; border: 0;
    border-radius: 50%; display: flex; align-items: center; justify-content: center; cursor: pointer;
    background: rgba(127, 127, 127, 0.2); color: inherit; -webkit-tap-highlight-color: transparent; }
  gefahrenmelder-card { display: block; padding-top: 44px; }
`;

class GefahrenmelderCard extends HTMLElement {
  static getStubConfig() {
    return {};
  }

  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._signature = "";
    this._filter = null;
    this._open = {};
    this._narrow = false;
  }

  setConfig(config) {
    if (config === null || config === undefined) config = {};
    if (typeof config !== "object") throw new Error("Invalid configuration");
    if (config.entity !== undefined && typeof config.entity !== "string") throw new Error("'entity' must be a string");
    if (config.layout !== undefined && ["compact", "tiles", "mini"].indexOf(config.layout) < 0) {
      throw new Error("'layout' must be compact, tiles or mini");
    }
    if (config.navigation_path !== undefined && typeof config.navigation_path !== "string") {
      throw new Error("'navigation_path' must be a string");
    }
    this._config = Object.assign({}, config);
    this._signature = "";
    if (this._hass) this._safeUpdate();
  }

  set hass(hass) {
    this._hass = hass;
    if (this._config) this._safeUpdate();
    if (this._dialogCard) this._dialogCard.hass = hass;
  }

  get hass() {
    return this._hass;
  }

  _mini() {
    return !!this._config && this._config.layout === "mini";
  }

  getCardSize() {
    return this._mini() ? 2 : 4 + (this._rowCount || 0);
  }

  getGridOptions() {
    // mini: as big as two tiles side by side
    if (this._mini()) return { columns: 6, rows: 2, min_columns: 3, min_rows: 2 };
    return { columns: 12, min_columns: 6, rows: "auto" };
  }

  connectedCallback() {
    this._timer = setInterval(() => {
      if (this._hass && this._config) this._safeUpdate();
    }, 30000);
    if (typeof ResizeObserver !== "undefined" && !this._ro) {
      this._ro = new ResizeObserver((entries) => {
        const narrow = entries[0].contentRect.width < 420;
        if (narrow !== this._narrow) {
          this._narrow = narrow;
          this._signature = "";
          this._safeUpdate();
        }
      });
      this._ro.observe(this);
    }
  }

  disconnectedCallback() {
    this._closeDetails();
    clearInterval(this._timer);
    if (this._ro) {
      this._ro.disconnect();
      this._ro = null;
    }
  }

  _safeUpdate() {
    try {
      this._update();
    } catch (e) {
      console.error("gefahrenmelder-card: render failed", e);
      this._showMessage("gefahrenmelder-card: " + ((e && e.message) || e));
    }
  }

  _update() {
    const now = Date.now();
    const id = statusEntity(this._hass, this._config);
    const stateObj = this._hass.states[id];
    if (!stateObj) {
      const sig = "missing:" + id;
      if (sig === this._signature) return;
      this._signature = sig;
      this._showMessage("Gefahrenmelder nicht gefunden (" + id + "). Ist die Integration eingerichtet?");
      return;
    }
    const data = model(stateObj, now, this._filter);
    const sig = JSON.stringify([stateObj.last_updated, stateObj.attributes.messages, stateObj.attributes.categories,
      this._filter, this._open, this._narrow, this._config, Math.floor(now / 60000)]);
    if (sig === this._signature) return;
    this._signature = sig;
    this._render(data);
  }

  _shell() {
    const root = this.shadowRoot;
    while (root.firstChild) root.removeChild(root.firstChild);
    const style = el("style");
    style.textContent = this._mini() ? STYLE + MINI_HOST : STYLE;
    root.appendChild(style);
    const card = el("ha-card", this._narrow ? "narrow" : "");
    card.style.setProperty("--gm-ok", "var(--success-color, #43a047)");
    card.style.setProperty("--gm-warn", "var(--warning-color, #ffa600)");
    card.style.setProperty("--gm-err", "var(--error-color, #db4437)");
    card.style.setProperty("--gm-info", "var(--info-color, #039be5)");
    root.appendChild(card);
    return card;
  }

  _showMessage(text) {
    const card = this._shell();
    card.appendChild(el("div", "hint", text));
  }

  _moreInfo(entityId) {
    if (!entityId) return;
    this.dispatchEvent(new CustomEvent("hass-more-info", { detail: { entityId: entityId }, bubbles: true, composed: true }));
  }

  _acknowledge() {
    const button = findEntity(this._hass, "acknowledge", "button.gefahrenmelder_quittieren");
    this._hass.callService("button", "press", { entity_id: button });
  }

  _navigate(path) {
    window.history.pushState(null, "", path);
    window.dispatchEvent(new CustomEvent("location-changed", { detail: { replace: false } }));
  }

  _closeDetails() {
    const dialog = this._dialog;
    if (!dialog) return;
    this._dialog = null;
    this._dialogCard = null;
    document.body.removeChild(dialog);
  }

  // mini has no room for the list: a tap shows the full card in a sheet over the page
  _openDetails() {
    if (this._dialog || !document.body) return;
    const host = el("div");
    const root = host.attachShadow({ mode: "open" });
    const style = el("style");
    style.textContent = DIALOG_STYLE;
    root.appendChild(style);
    const backdrop = el("div", "backdrop");
    const sheet = el("div", "sheet");
    const close = el("button", "close");
    close.setAttribute("aria-label", "Schließen");
    close.appendChild(icon("mdi:close"));
    sheet.appendChild(close);
    const full = document.createElement("gefahrenmelder-card");
    const config = { layout: "compact" };
    if (this._config.entity) config.entity = this._config.entity;
    if (this._config.title) config.title = this._config.title;
    full.setConfig(config);
    full.hass = this._hass;
    // The sheet is outside the dashboard, so its events never reach Home Assistant: pass them on
    full.addEventListener("hass-more-info", (ev) => {
      this._closeDetails();
      this._moreInfo(ev && ev.detail && ev.detail.entityId);
    });
    sheet.appendChild(full);
    sheet.addEventListener("click", (ev) => {
      if (ev && ev.stopPropagation) ev.stopPropagation();
    });
    close.addEventListener("click", () => this._closeDetails());
    backdrop.addEventListener("click", () => this._closeDetails());
    backdrop.appendChild(sheet);
    root.appendChild(backdrop);
    document.body.appendChild(host);
    this._dialog = host;
    this._dialogCard = full;
  }

  _renderMini(data) {
    const mini = miniModel(data);
    const card = this._shell();
    card.className = "mini " + mini.cls;
    const head = el("div", "mhead");
    head.appendChild(icon(mini.cls === "ok" ? "mdi:shield-check" : "mdi:shield-alert"));
    head.appendChild(el("span", "mtitle", mini.title));
    card.appendChild(head);
    card.appendChild(el("div", "mline", mini.line));
    if (mini.icons.length) {
      const foot = el("div", "mfoot");
      mini.icons.forEach((a) => {
        const i = icon(a.icon);
        i.className = a.level;
        foot.appendChild(i);
      });
      if (mini.more) foot.appendChild(el("span", "more", "+" + mini.more));
      card.appendChild(foot);
    }
    card.addEventListener("click", () => {
      if (this._config.navigation_path) this._navigate(this._config.navigation_path);
      else this._openDetails();
    });
    this._rowCount = 0;
  }

  _render(data) {
    if (this._mini()) {
      this._renderMini(data);
      return;
    }
    const card = this._shell();
    const head = el("div", "head");
    head.appendChild(icon(data.badge.cls === "err" ? "mdi:shield-alert" : "mdi:shield-home"));
    head.appendChild(el("span", "title", this._config.title || "Gefahrenmelder"));
    head.appendChild(el("span", "badge " + data.badge.cls, data.badge.text));
    card.appendChild(head);

    const split = splitTiles(data.tiles, this._config.layout);
    const toggle = (key) => {
      this._filter = this._filter === key ? null : key;
      this._signature = "";
      this._safeUpdate();
    };
    const tiles = el("div", "tiles" + (split.chips.length && split.big.length < 3 ? " n" + split.big.length : ""));
    split.big.forEach((t) => {
      const tile = el("div", "tile " + t.state + (this._filter === t.key ? " sel" : ""));
      const lbl = el("div", "lbl");
      lbl.appendChild(icon(t.icon || "mdi:shield"));
      lbl.appendChild(el("span", "", t.label));
      tile.appendChild(lbl);
      tile.appendChild(el("div", "val", t.value));
      tile.appendChild(el("div", "sub", t.detail));
      tile.addEventListener("click", () => toggle(t.key));
      tiles.appendChild(tile);
    });
    if (split.big.length) card.appendChild(tiles);
    if (split.chips.length) {
      const chips = el("div", "chips");
      split.chips.forEach((t) => {
        const chip = el("span", "chip " + t.state + (this._filter === t.key ? " sel" : ""));
        chip.appendChild(icon(t.icon || "mdi:shield"));
        chip.appendChild(el("span", "", t.label));
        chip.addEventListener("click", () => toggle(t.key));
        chips.appendChild(chip);
      });
      card.appendChild(chips);
      const chosen = split.chips.filter((t) => t.key === this._filter)[0];
      if (chosen) card.appendChild(el("div", "chipinfo", chosen.label + ": " + chosen.value + " · " + chosen.detail));
    }

    let rowCount = 0;
    data.sections.forEach((s) => {
      card.appendChild(el("div", "sec", s.title));
      s.rows.forEach((r) => {
        if (r.type === "single") {
          card.appendChild(this._row(r.message, data.now, false));
          rowCount += 1;
          return;
        }
        const key = s.level + ":" + r.kind;
        const first = r.messages[0];
        const row = el("div", "row " + s.level);
        row.appendChild(icon(KIND_ICONS[r.kind] || "mdi:alert-circle-outline"));
        const txt = el("div", "txt");
        txt.appendChild(el("div", "t1", first.group || first.title));
        txt.appendChild(el("div", "t2", r.messages.length + " " + (first.unit || "") + " · " + places(r.messages, 3)));
        row.appendChild(txt);
        row.appendChild(el("span", "when", groupWhen(r, data.now)));
        row.addEventListener("click", () => {
          this._open[key] = !this._open[key];
          this._signature = "";
          this._safeUpdate();
        });
        card.appendChild(row);
        rowCount += 1;
        if (this._open[key]) {
          r.messages.forEach((m) => {
            card.appendChild(this._row(m, data.now, true));
            rowCount += 1;
          });
        }
      });
    });
    this._rowCount = rowCount;

    if (!data.acute) {
      const ok = el("div", "allok");
      ok.appendChild(icon("mdi:check-circle-outline"));
      ok.appendChild(el("span", "", data.filter ? "Keine akuten Hinweise in diesem Bereich" : "Keine akuten Hinweise"));
      card.appendChild(ok);
    }
  }

  _row(m, now, child) {
    const row = el("div", "row " + m.level + (child ? " child" : ""));
    row.appendChild(icon(KIND_ICONS[m.kind] || "mdi:alert-circle-outline"));
    const txt = el("div", "txt");
    txt.appendChild(el("div", "t1", m.title));
    txt.appendChild(el("div", "t2", m.detail));
    row.appendChild(txt);
    row.appendChild(el("span", "when", when(m, now)));
    if (m.level === "alarm") {
      if (m.acknowledged) {
        row.appendChild(el("span", "acked", "quittiert"));
      } else {
        const b = el("button", "ack", "Quittieren");
        b.addEventListener("click", (ev) => {
          if (ev && ev.stopPropagation) ev.stopPropagation();
          this._acknowledge();
        });
        row.appendChild(b);
      }
    }
    row.addEventListener("click", () => this._moreInfo(m.entity_id));
    return row;
  }
}

if (!customElements.get("gefahrenmelder-card")) customElements.define("gefahrenmelder-card", GefahrenmelderCard);

window.customCards = window.customCards || [];
if (!window.customCards.some((c) => c.type === "gefahrenmelder-card")) {
  window.customCards.push({
    type: "gefahrenmelder-card",
    name: "Gefahrenmelder",
    description: "Rauch, Wasser, Hausakku, Batterien und Erreichbarkeit auf einen Blick",
    preview: true,
    documentationURL: "https://github.com/yannick80/ha-gefahrenmelder",
  });
}

console.info("%c gefahrenmelder-card %c " + VERSION + " ", "color:#fff;background:#555;font-weight:700", "color:#555;background:#eee");

// Test hook: only active when evaluated with a CommonJS-style `module` (node tests)
if (typeof module !== "undefined" && module && module.exports) {
  module.exports = {
    GefahrenmelderCard: GefahrenmelderCard,
    VERSION: VERSION,
    duration: duration,
    miniModel: miniModel,
    model: model,
    places: places,
    rowsFor: rowsFor,
    splitTiles: splitTiles,
    statusEntity: statusEntity,
    when: when,
  };
}
})();
