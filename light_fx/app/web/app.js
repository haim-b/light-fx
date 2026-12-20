"use strict";
// Light FX web UI. All URLs are relative so it works behind HA ingress.

const $ = (id) => document.getElementById(id);
const S = {
  groups: [], lights: [], engine: { running: {}, owner: {}, backends: {} }, presets: [],
  effects: [], palettes: [], external: [], sel: null, tab: "effects",
};
const QUICK = ["#ff0000", "#ff7a1a", "#ffd000", "#00ff40", "#00e0ff", "#0050ff", "#8000ff", "#ff00a0", "#ffffff", "#000000"];

// ------------------------------------------------------------------ api

async function api(method, path, body) {
  const res = await fetch(path, {
    method,
    headers: body ? { "Content-Type": "application/json" } : {},
    body: body ? JSON.stringify(body) : undefined,
  });
  let data = null;
  try { data = await res.json(); } catch (_) { /* not JSON */ }
  if (!res.ok && res.status !== 409) throw new Error((data && data.error) || res.statusText);
  return data;
}

function debounce(fn, ms) {
  let t;
  return (...a) => { clearTimeout(t); t = setTimeout(() => fn(...a), ms); };
}

// ------------------------------------------------------------------ websocket

function connect() {
  const url = new URL("ws", location.href);
  url.protocol = location.protocol === "https:" ? "wss:" : "ws:";
  const ws = new WebSocket(url);
  ws.onopen = () => { $("conn").textContent = "live"; $("conn").classList.add("ok"); };
  ws.onclose = () => {
    $("conn").textContent = "reconnecting…"; $("conn").classList.remove("ok");
    setTimeout(connect, 2000);
  };
  ws.onmessage = (ev) => {
    const msg = JSON.parse(ev.data);
    if (msg.type === "state") applyState(msg.data);
    else if (msg.type === "preview") drawPreview(msg.data);
    else if (msg.type === "stats") { S.engine = msg.data; renderStats(); }
  };
}

function applyState(d) {
  S.groups = d.groups; S.lights = d.lights; S.engine = d.engine; S.presets = d.presets;
  S.groupEntities = d.group_entities || [];
  if (!S.sel || !group()) S.sel = S.groups.length ? S.groups[0].id : null;
  render();
}

// ------------------------------------------------------------------ helpers

const group = () => S.groups.find((g) => g.id === S.sel);
const lightById = (id) => S.lights.find((l) => l.id === id);
const lightName = (id) => { const l = lightById(id); return l ? l.display_name : id.replace(/^[a-z0-9]+:/, ""); };
const effectMeta = (id) => S.effects.find((e) => e.id === id) || { uses: [], labels: {}, defaults: {} };
const runInfo = (gid) => S.engine.running[gid];
const isSlow = (id) => { const l = lightById(id); return !l || (l.extra && l.extra.speed) !== "fast"; };
const PLATFORMS = { mqtt: "Zigbee2MQTT", zha: "ZHA", yeelight: "Yeelight", hue: "Hue", wled: "WLED", esphome: "ESPHome",
  group: "HA group", tasmota: "Tasmota", deconz: "deCONZ", tuya: "Tuya" };
const platformLabel = (l) => { const p = (l.extra && l.extra.platform) || ""; return PLATFORMS[p] || p; };
const lightTags = (l) => [l.area, platformLabel(l), l.extra && l.extra.group ? "group" : "",
  l.extra && l.extra.speed === "fast" ? "fast" : "", l.online ? "" : "offline"].filter(Boolean).map(esc).join(" · ");
const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

function gradientCss(p, colors) {
  let stops = p.stops;
  if (!stops) {
    const [a, b, c] = colors;
    stops = { colors_1: [[0, a], [255, a]], colors_12: [[0, a], [127, a], [128, b], [255, b]],
      colors_123: [[0, a], [84, a], [85, b], [169, b], [170, c], [255, c]],
      colors_gradient: [[0, a], [85, b], [170, c], [255, a]],
      colors_12_fade: [[0, a], [128, b], [255, a]] }[p.id] || [[0, a], [255, a]];
  }
  return `linear-gradient(90deg, ${stops.map(([pos, col]) => `${col} ${(pos / 255 * 100).toFixed(1)}%`).join(", ")})`;
}

// ------------------------------------------------------------------ render

function render() {
  renderGroupBar();
  const g = group();
  $("empty").classList.toggle("hidden", !!g);
  $("groupPanel").classList.toggle("hidden", !g);
  if (!g) { renderStats(); return; }
  renderHeader(g);
  renderControls(g);
  renderStrip(g);
  renderTab();
  renderStats();
}

function renderGroupBar() {
  const bar = $("groupBar");
  bar.innerHTML = "";
  for (const g of S.groups) {
    const r = runInfo(g.id);
    const b = document.createElement("button");
    b.className = "chip" + (g.id === S.sel ? " sel" : "");
    b.innerHTML = `<span class="dot ${r ? (r.preview_only ? "preview" : "on") : ""}"></span>${esc(g.name)}`;
    b.onclick = () => { S.sel = g.id; render(); };
    bar.appendChild(b);
  }
  const add = document.createElement("button");
  add.className = "chip add";
  add.textContent = "+ Group";
  add.onclick = openNewGroup;
  bar.appendChild(add);
}

function renderHeader(g) {
  const r = runInfo(g.id);
  $("gName").textContent = g.name;
  const eff = effectMeta(g.params.effect);
  const zigs = g.lights.filter(isSlow).length;
  const yls = g.lights.length - zigs;
  let meta = `${g.lights.length} light${g.lights.length === 1 ? "" : "s"}`;
  if (zigs && yls) meta += ` (${zigs} Zigbee/slow, ${yls} Wi-Fi/fast)`;
  meta += ` · ${eff.name || g.params.effect}`;
  if (r && !r.preview_only && r.zigbee_interval_ms) meta += ` · keyframe ${r.zigbee_interval_ms} ms`;
  $("gMeta").textContent = meta;
  $("power").classList.toggle("on", !!r);
  $("previewOnly").checked = !!(r && r.preview_only) || $("previewOnly").dataset.want === "1";
  const paused = r ? r.paused : [];
  const note = $("pausedNote");
  if (paused.length) {
    note.classList.remove("hidden");
    note.innerHTML = "Paused because someone else changed them: " +
      paused.map((l) => `<button class="icon-btn" data-resume="${esc(l)}">${esc(lightName(l))} ▶</button>`).join(" ");
    note.querySelectorAll("[data-resume]").forEach((b) => {
      b.onclick = () => api("POST", `api/groups/${g.id}/resume`, { light: b.dataset.resume });
    });
  } else if (zigs && yls) {
    note.classList.remove("hidden");
    note.textContent = "Mixed group: the Zigbee lights get fewer updates and glide between them, so they look smoother than the Wi-Fi lights.";
  } else note.classList.add("hidden");
}

function renderStrip(g) {
  const strip = $("strip");
  if (strip.dataset.key !== g.id + "|" + g.lights.join(",")) {
    strip.dataset.key = g.id + "|" + g.lights.join(",");
    strip.innerHTML = g.lights.map((l) => `<div class="bulb" data-l="${esc(l)}"><i></i><span>${esc(lightName(l))}</span></div>`).join("") ||
      '<span class="muted small">No lights in this group yet — add some on the Group tab.</span>';
  }
  const r = runInfo(g.id);
  strip.querySelectorAll(".bulb").forEach((el) => {
    const l = lightById(el.dataset.l);
    el.classList.toggle("offline", !l || !l.online);
    el.classList.toggle("paused", !!(r && r.paused.includes(el.dataset.l)));
    if (!r) el.querySelector("i").style.background = "#000";
  });
}

function drawPreview(frames) {
  const g = group();
  if (!g || !frames[g.id]) return;
  const dots = $("strip").querySelectorAll(".bulb i");
  frames[g.id].forEach((c, i) => {
    if (dots[i]) { dots[i].style.background = c; dots[i].style.boxShadow = `0 0 18px ${c}`; }
  });
}

function renderControls(g) {
  const p = g.params;
  const eff = effectMeta(p.effect);
  for (const key of ["brightness", "speed", "intensity"]) {
    const el = $(key);
    if (document.activeElement !== el) el.value = p[key];
    $(key + "Out").textContent = Math.round(p[key] / 255 * 100) + "%";
  }
  $("speedLabel").textContent = eff.labels.speed || "Speed";
  $("intensityLabel").textContent = eff.labels.intensity || "Intensity";
  document.querySelectorAll(".ctl[data-use]").forEach((el) => {
    const use = el.dataset.use;
    el.classList.toggle("hidden", use !== "brightness" && !eff.uses.includes(use));
  });
  [0, 1, 2].forEach((i) => { if (document.activeElement !== $("c" + i)) $("c" + i).value = p.colors[i]; });
  $("reverse").checked = p.reverse;
  $("mirror").checked = p.mirror;
}

function renderTab() {
  document.querySelectorAll(".tab").forEach((t) => t.classList.toggle("active", t.dataset.tab === S.tab));
  document.querySelectorAll(".tabpane").forEach((p) => p.classList.toggle("hidden", p.id !== "tab-" + S.tab));
  ({ effects: renderEffects, palettes: renderPalettes, presets: renderPresets, group: renderGroupTab, lights: renderLights })[S.tab]();
}

function renderEffects() {
  const g = group();
  const q = $("effectSearch").value.trim().toLowerCase();
  const list = $("effectList");
  const cats = {};
  for (const e of S.effects) {
    if (q && !e.name.toLowerCase().includes(q) && !e.category.toLowerCase().includes(q)) continue;
    (cats[e.category] = cats[e.category] || []).push(e);
  }
  list.innerHTML = Object.entries(cats).map(([cat, items]) =>
    `<div class="cat">${esc(cat)}</div>` + items.map((e) =>
      `<button class="item ${e.id === g.params.effect ? "sel" : ""}" data-e="${e.id}">
        <span>${esc(e.name)}</span>
        <span>${e.uniform ? '<span class="tag" title="All lights show the same color, sent as one Zigbee group command">synced</span>' : ""}
        ${e.uses.includes("palette") ? '<span class="tag">palette</span>' : ""}
        ${e.category === "White" ? '<span class="tag">CCT</span>' : ""}</span>
      </button>`).join("")).join("");
  list.querySelectorAll("[data-e]").forEach((b) => { b.onclick = () => pickEffect(b.dataset.e); });
  revealSelected(list, g.id + ":" + g.params.effect);
}

// When the selection changes from outside the list (another group, a preset), scroll
// the list box - not the page - so the selected entry is visible.
function revealSelected(list, key) {
  if (list.dataset.shown === key || !list.clientHeight) return; // hidden tab: try next render
  list.dataset.shown = key;
  const sel = list.querySelector(".sel");
  if (!sel) return;
  const box = list.getBoundingClientRect(), r = sel.getBoundingClientRect();
  if (r.top < box.top + 30 || r.bottom > box.bottom) {
    list.scrollTop += r.top - box.top - list.clientHeight / 3;
  }
}

function renderPalettes() {
  const g = group();
  const uses = effectMeta(g.params.effect).uses.includes("palette");
  $("paletteHint").textContent = uses ? "" : "The current effect does not use a palette.";
  const list = $("paletteList");
  const q = $("paletteSearch").value.trim().toLowerCase();
  const cats = {};
  for (const p of S.palettes) {
    if (q && !p.name.toLowerCase().includes(q)) continue;
    (cats[p.category || "Other"] = cats[p.category || "Other"] || []).push(p);
  }
  list.innerHTML = Object.entries(cats).map(([cat, items]) =>
    `<div class="cat">${esc(cat)}</div>` + items.map((p) =>
      `<button class="pal ${p.id === g.params.palette ? "sel" : ""}" data-p="${p.id}">
        <div class="grad" style="background:${gradientCss(p, g.params.colors)}"></div><span>${esc(p.name)}</span>
      </button>`).join("")).join("");
  list.querySelectorAll("[data-p]").forEach((b) => { b.onclick = () => setParams({ palette: b.dataset.p }); });
  revealSelected(list, g.id + ":" + g.params.palette);
}

function renderPresets() {
  const list = $("presetList");
  list.innerHTML = S.presets.length ? S.presets.map((p) => {
    const names = Object.keys(p.groups).map((gid) => (S.groups.find((g) => g.id === gid) || { name: gid }).name);
    return `<div class="item"><span>${esc(p.name)} <span class="muted small">${esc(names.join(", "))}</span></span>
      <span class="row"><button class="btn" data-play="${esc(p.name)}">Play</button>
      <button class="icon-btn" data-del="${esc(p.name)}" title="Delete">✕</button></span></div>`;
  }).join("") : '<p class="muted small">No presets yet.</p>';
  list.querySelectorAll("[data-play]").forEach((b) => { b.onclick = () => api("POST", `api/presets/${encodeURIComponent(b.dataset.play)}/play`); });
  list.querySelectorAll("[data-del]").forEach((b) => {
    b.onclick = () => { if (confirm(`Delete preset "${b.dataset.del}"?`)) api("DELETE", `api/presets/${encodeURIComponent(b.dataset.del)}`); };
  });
  $("presetGroups").innerHTML = S.groups.map((g) =>
    `<label class="check"><input type="checkbox" value="${g.id}" ${g.id === S.sel || runInfo(g.id) ? "checked" : ""}> ${esc(g.name)}</label>`).join("");
}

function renderGroupTab() {
  const g = group();
  if (document.activeElement !== $("groupNameEdit")) $("groupNameEdit").value = g.name;
  const ol = $("memberList");
  ol.innerHTML = g.lights.map((l, i) => {
    const li = lightById(l);
    return `<li draggable="true" data-i="${i}"><span class="idx">${i + 1}</span>
      <span class="nm">${esc(lightName(l))} <span class="muted small">${li ? lightTags(li) : "missing"}</span></span>
      <button class="icon-btn" data-up="${i}" title="Move up">↑</button>
      <button class="icon-btn" data-down="${i}" title="Move down">↓</button>
      <button class="icon-btn" data-rm="${i}" title="Remove">✕</button></li>`;
  }).join("") || '<li class="muted small">No lights yet.</li>';
  const move = (from, to) => {
    if (to < 0 || to >= g.lights.length) return;
    const ls = g.lights.slice(); const [x] = ls.splice(from, 1); ls.splice(to, 0, x);
    saveMembers(ls);
  };
  ol.querySelectorAll("[data-up]").forEach((b) => { b.onclick = () => move(+b.dataset.up, +b.dataset.up - 1); });
  ol.querySelectorAll("[data-down]").forEach((b) => { b.onclick = () => move(+b.dataset.down, +b.dataset.down + 1); });
  ol.querySelectorAll("[data-rm]").forEach((b) => { b.onclick = () => saveMembers(g.lights.filter((_, i) => i !== +b.dataset.rm)); });
  let dragFrom = null;
  ol.querySelectorAll("li[draggable]").forEach((li) => {
    li.ondragstart = () => { dragFrom = +li.dataset.i; li.classList.add("drag"); };
    li.ondragend = () => li.classList.remove("drag");
    li.ondragover = (e) => e.preventDefault();
    li.ondrop = (e) => { e.preventDefault(); if (dragFrom !== null) move(dragFrom, +li.dataset.i); dragFrom = null; };
  });

  const others = S.lights.filter((l) => !g.lights.includes(l.id) && !l.hidden);
  $("addList").innerHTML = others.map((l) =>
    `<label class="check"><input type="checkbox" data-add="${esc(l.id)}"> ${esc(l.display_name)}
      <span class="muted small">${lightTags(l)}</span></label>`).join("") ||
    '<span class="muted small">All known lights are in this group.</span>';
  $("addList").querySelectorAll("[data-add]").forEach((c) => {
    c.onchange = () => { if (c.checked) saveMembers([...g.lights, c.dataset.add]); };
  });

  const sel = $("importSel");
  sel.innerHTML = '<option value="">Import lights from an HA area or group…</option>' +
    S.external.map((x, i) => `<option value="${i}">${esc(x.name)} (${x.lights.length})</option>`).join("");

  const sync = $("syncSel");
  const cur = g.sync_entity || "";
  sync.innerHTML = '<option value="">Automatic (an HA light group with exactly these lights)</option>' +
    '<option value="none">Never — always send to each light</option>' +
    (S.groupEntities || []).map((x) => `<option value="${esc(x.entity_id)}">${esc(x.name)} (${esc(x.entity_id)})</option>`).join("");
  if (cur && cur !== "none" && !(S.groupEntities || []).some((x) => x.entity_id === cur)) {
    sync.innerHTML += `<option value="${esc(cur)}">${esc(cur)}</option>`;
  }
  if (document.activeElement !== sync) sync.value = cur;
  $("syncNote").textContent = g.sync_target
    ? `Frames where every Zigbee light shows the same color go to ${g.sync_target} as one command, so the lights change together.`
    : "No group light in use: same-color frames are sent to each light separately.";
}

function renderLights() {
  const list = $("lightList");
  list.innerHTML = S.lights.map((l) => {
    const owner = S.engine.owner[l.id];
    const og = owner && S.groups.find((g) => g.id === owner);
    return `<div class="item${l.hidden ? " muted" : ""}"><span><b>${esc(l.display_name)}</b><br>
      <span class="muted small">${lightTags(l)}${l.model ? " · " + esc(l.model) : ""} · ${esc(l.address)}
      ${l.display_name !== l.ha_name ? " · HA name: " + esc(l.ha_name) : ""}${og ? " · driven by " + esc(og.name) : ""}</span></span>
      <span class="row">${l.hidden ? '<span class="tag">hidden in HA</span>' : ""}<span class="tag">${l.online ? "online" : "unavailable"}</span>
      <button class="icon-btn" data-rename="${esc(l.id)}">Rename</button></span></div>`;
  }).join("") || '<p class="muted small">No color lights found yet. The add-on reads them from Home Assistant; check its log if this stays empty.</p>';
  list.querySelectorAll("[data-rename]").forEach((b) => {
    b.onclick = () => {
      const name = prompt("Display name (empty to reset)", lightName(b.dataset.rename));
      if (name !== null) api("POST", "api/lights/rename", { id: b.dataset.rename, name });
    };
  });
}

function renderStats() {
  const b = S.engine.backends || {};
  const parts = [];
  const h = b.ha;
  if (h) parts.push(`${h.connected ? "Home Assistant" : "Home Assistant (disconnected)"} · ${h.lights} lights · ` +
    `${h.calls_per_s} calls/s (Zigbee limit ${h.limit}/s) · queue ${h.queued} · latency ${h.latency_ms} ms` +
    (h.errors ? ` · ${h.errors} errors` : ""));
  $("stats").textContent = parts.join("   |   ");
}

// ------------------------------------------------------------------ actions

async function play(gid, params, force = false) {
  const preview = $("previewOnly").checked;
  const res = await api("POST", `api/groups/${gid}/play`, { params, preview, force });
  if (res && res.conflicts) {
    if (confirm(`${res.conflict_names.join(", ")} is already using some of these lights. Stop it and continue?`)) {
      return play(gid, params, true);
    }
  }
}

function pickEffect(id) {
  const g = group();
  const params = { effect: id, ...effectMeta(id).defaults };
  Object.assign(g.params, params);
  if (runInfo(g.id)) api("PATCH", `api/groups/${g.id}/params`, params);
  else play(g.id, params);
  render();
}

let pendingParams = {};
const flushParams = debounce((gid) => {
  const params = pendingParams;
  pendingParams = {};
  api("PATCH", `api/groups/${gid}/params`, params);
}, 120);
function setParams(p) {
  const g = group();
  Object.assign(g.params, p);
  pendingParams = { ...pendingParams, ...p };
  flushParams(g.id);
  renderControls(g);
  if (S.tab === "palettes") renderPalettes();
}

async function saveMembers(lights) {
  const g = group();
  g.lights = lights;
  render();
  await api("PUT", `api/groups/${g.id}`, { lights });
}

function openNewGroup() {
  $("newGroupName").value = "";
  $("newGroupLights").innerHTML = S.lights.filter((l) => !l.hidden).map((l) =>
    `<label class="check"><input type="checkbox" value="${esc(l.id)}"> ${esc(l.display_name)}
      <span class="muted small">${lightTags(l)}</span></label>`).join("");
  $("newGroupDlg").showModal();
}

// ------------------------------------------------------------------ wiring

function wire() {
  $("master").oninput = debounce(() => api("POST", "api/master", { value: +$("master").value }), 100);
  $("stopAll").onclick = () => api("POST", "api/stop");
  $("power").onclick = () => {
    const g = group();
    if (runInfo(g.id)) api("POST", `api/groups/${g.id}/stop`);
    else play(g.id, null);
  };
  $("previewOnly").onchange = () => {
    $("previewOnly").dataset.want = $("previewOnly").checked ? "1" : "0";
    const g = group();
    if (runInfo(g.id)) play(g.id, null, false);
  };
  for (const key of ["brightness", "speed", "intensity"]) {
    $(key).oninput = () => setParams({ [key]: +$(key).value });
  }
  [0, 1, 2].forEach((i) => {
    $("c" + i).oninput = () => {
      const cols = group().params.colors.slice(); cols[i] = $("c" + i).value; setParams({ colors: cols });
    };
  });
  let lastColor = 0;
  [0, 1, 2].forEach((i) => $("c" + i).addEventListener("focus", () => { lastColor = i; }));
  $("quick").innerHTML = QUICK.map((c) => `<button style="background:${c}" data-c="${c}" title="${c}"></button>`).join("");
  $("quick").querySelectorAll("[data-c]").forEach((b) => {
    b.onclick = () => { const cols = group().params.colors.slice(); cols[lastColor] = b.dataset.c; setParams({ colors: cols }); };
  });
  $("reverse").onchange = () => setParams({ reverse: $("reverse").checked });
  $("mirror").onchange = () => setParams({ mirror: $("mirror").checked });
  document.querySelectorAll(".tab").forEach((t) => {
    t.onclick = async () => {
      S.tab = t.dataset.tab;
      if (S.tab === "group") { try { S.external = await api("GET", "api/external_groups"); } catch (_) { S.external = []; } }
      renderTab();
    };
  });
  $("effectSearch").oninput = renderEffects;
  $("paletteSearch").oninput = renderPalettes;
  $("presetSave").onclick = async () => {
    const name = $("presetName").value.trim();
    const groups = [...$("presetGroups").querySelectorAll("input:checked")].map((c) => c.value);
    if (!name || !groups.length) { alert("Give the preset a name and pick at least one group."); return; }
    await api("POST", "api/presets", { name, groups });
    $("presetName").value = "";
  };
  $("groupRename").onclick = () => api("PUT", `api/groups/${S.sel}`, { name: $("groupNameEdit").value });
  $("importBtn").onclick = () => {
    const x = S.external[+$("importSel").value];
    if (!x) return;
    const g = group();
    saveMembers([...g.lights, ...x.lights.filter((l) => !g.lights.includes(l))]);
  };
  $("syncSel").onchange = () => api("PUT", `api/groups/${S.sel}`, { sync_entity: $("syncSel").value });
  $("groupNew").onclick = openNewGroup;
  $("emptyNew").onclick = openNewGroup;
  $("groupDelete").onclick = async () => {
    const g = group();
    if (confirm(`Delete group "${g.name}"? Its lights go back to how they were.`)) {
      await api("DELETE", `api/groups/${g.id}`);
      S.sel = null;
    }
  };
  $("newGroupDlg").addEventListener("close", async () => {
    if ($("newGroupDlg").returnValue !== "ok") return;
    const name = $("newGroupName").value.trim();
    const lights = [...$("newGroupLights").querySelectorAll("input:checked")].map((c) => c.value);
    if (!name) return;
    const g = await api("POST", "api/groups", { name, lights });
    S.sel = g.id;
    S.tab = "group";
  });
}

async function init() {
  wire();
  [S.effects, S.palettes] = await Promise.all([api("GET", "api/effects"), api("GET", "api/palettes")]);
  applyState(await api("GET", "api/state"));
  connect();
}

init().catch((e) => { $("conn").textContent = "error: " + e.message; });
