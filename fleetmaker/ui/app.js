"use strict";
let S = null, tab = "fleet", lang = "en", search = "", version = "", stale = false, seenLog = null, naming = false;
const selIn = new Set(), selOut = new Set();
let sent = 0, lastChange = 0;  // numbers of the requests, to drop a poll answer that is older than a change
const view = document.getElementById("view");

const t = (key, args = {}) =>
  (I18N[lang][key] ?? I18N.en[key] ?? key).replace(/\{(\w+)\}/g, (_, n) => args[n] ?? "");

function h(tag, props = {}, ...kids) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) {
    if (k === "on") for (const [ev, fn] of Object.entries(v)) el.addEventListener(ev, fn);
    else if (v !== false && v != null) el[k] = v;
  }
  el.append(...kids.flat().filter(k => k != null && k !== false));
  return el;
}

async function api(path, body) {
  const opt = body === undefined ? {} : {
    method: "POST", body: JSON.stringify(body),
    headers: { "Content-Type": "application/json", "X-FleetMaker": "1" },
  };
  const no = ++sent;
  if (body !== undefined) lastChange = no;
  try {
    // A plain poll names the state the page already shows and gets an empty 204 if nothing changed.
    const r = await fetch(body === undefined ? `${path}?v=${version}` : path, opt);
    // A poll sent before a change may answer after it: its older state must not replace the newer one.
    if (body === undefined && no < lastChange) return;
    if (r.status === 204) { if (stale) render(false); return; }
    if (!r.ok) return;
    version = r.headers.get("X-State") || "";
    S = await r.json();
    if (path === "/api/kick" || path === "/api/invite") { selIn.clear(); selOut.clear(); }
    toasts();
    render(body !== undefined);
  } catch { /* the app was closed */ }
}

function toast(text, bad) {
  const el = h("div", { className: "toast" + (bad ? " bad" : "") }, text);
  document.getElementById("toasts").append(el);
  setTimeout(() => el.remove(), 5000);
}

function toasts() {
  const newest = S.log.length ? S.log[0].t : 0;
  if (seenLog !== null) {
    for (const e of S.log.filter(e => e.t > seenLog).slice(0, 4).reverse()) toast(t("log_" + e.key, e.args), e.key.endsWith("failed"));
  }
  seenLog = Math.max(seenLog ?? 0, newest);
}

// Portrait from the EVE image server over the pilot's initials, which stay visible if it cannot load.
function avatar(id, name = "") {
  const box = h("span", { className: "av" }, name.split(" ").map(w => w[0]).slice(0, 2).join("").toUpperCase());
  box.append(h("img", { alt: "", src: `https://images.evetech.net/characters/${id}/portrait?size=64`,
    on: { load: () => box.classList.add("has") } }));
  return box;
}
const key = name => S.settings.hotkeys[name] ? h("kbd", {}, S.settings.hotkeys[name]) : null;
const toggle = (set, id) => { set.has(id) ? set.delete(id) : set.add(id); render(true); };
const time = ts => new Date(ts * 1000).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
const act = name => () => api("/api/action", { name });
const stop = fn => e => { e.stopPropagation(); fn(); };
// Deleting and replacing ask first; the answer is the browser's own OK / Cancel window.
const sure = (key, args) => confirm(t(key, args));
const replaceOk = (list, name, old = "") => name.trim() === old || !list[name.trim()] || sure("confirm_replace", { name: name.trim() });

function banner(ok) {
  if (ok) {
    return h("div", { className: "leader" }, avatar(S.boss.id, S.boss.name),
      h("div", {}, h("div", { className: "mut" }, t("boss_auto")),
        h("h1", {}, S.boss.name, h("span", { className: "tag" }, t("boss")))),
      h("div", { className: "stat" },
        h("div", {}, h("b", {}, S.members.length), h("span", { className: "mut" }, t("in_fleet"))),
        h("div", {}, h("b", {}, S.suggested.length), h("span", { className: "mut" }, t("out"))),
        h("div", {}, h("b", {}, S.running), h("span", { className: "mut" }, t("clients")))),
      h("button", { className: "btn", title: "F5", on: { click: act("refresh") } }, t("refresh"), h("kbd", {}, "F5")));
  }
  // Not ready yet: show the three steps and the one button that moves things forward.
  const logged = S.chars.length > 0;
  const steps = [["setup_1", logged], ["setup_2", false], ["setup_3", false]];
  return h("div", { className: "leader setup" },
    h("div", {}, h("h1", {}, t("st_" + S.status)),
      h("div", { className: "steps" }, steps.map(([k, done], i) =>
        h("span", { className: done ? "done" : "" }, h("i", {}, done ? "✓" : i + 1), t(k))))),
    h("div", { className: "stat" },
      h("div", {}, h("b", {}, S.running), h("span", { className: "mut" }, t("clients")))),
    S.status === "no_client_id" ? h("button", { className: "btn amber", on: { click: () => { tab = "settings"; render(true); } } }, t("tab_settings"))
      : !logged ? h("button", { className: "btn amber", on: { click: () => api("/api/login", {}) } }, t("login"))
        : h("button", { className: "btn amber", on: { click: act("refresh") } }, t("refresh"), h("kbd", {}, "F5")));
}

function fleetTab() {
  const ok = S.status === "ok";
  const inside = new Set(S.members.map(m => m.id));
  for (const id of selIn) if (!inside.has(id)) selIn.delete(id);
  const outside = new Set(S.suggested.map(p => p.id));
  for (const id of selOut) if (!outside.has(id)) selOut.delete(id);
  const free = S.suggested.filter(p => !p.pending);
  const group = S.groups[S.settings.hotkey_group] || [];
  const groupIn = group.filter(p => inside.has(p.id)).length;
  const layout = S.settings.layout;

  const tile = (cls, title, sub, action, on) => h("button", { className: "tile " + cls, disabled: !on, on: { click: act(action) } },
    h("b", {}, title), h("span", {}, sub), key(action));
  const quick = h("div", { className: "quick" },
    tile("red", t("kick_group"), group.length ? t("q_group", { g: S.settings.hotkey_group, n: groupIn }) : t("q_kick_none"), "kick_group", ok && groupIn > 0),
    tile("amber", t("q_back"), t("q_back_n", { n: S.back }), "invite_back", ok && S.back > 0),
    tile("", t("q_all"), t("q_all_n", { n: free.length }), "invite_all", ok && free.length > 0),
    tile("", t("q_layout"), layout || t("q_layout_none"), "apply_layout", ok && !!layout));

  const groupName = h("input", { type: "text", placeholder: t("group_name"), maxLength: 40 });
  const saveGroup = () => {
    if (groupName.value.trim() && replaceOk(S.groups, groupName.value)) { naming = false; api("/api/group", { name: groupName.value, ids: [...selIn] }); }
  };
  groupName.addEventListener("keydown", e => { if (e.key === "Enter") saveGroup(); });
  const members = h("div", { className: "card" },
    h("div", { className: "head" },
      h("h2", {}, t("members")), h("span", { className: "count" }, S.members.length),
      h("span", { className: "sp" }),
      Object.keys(S.groups).length > 0 && h("span", { className: "mut" }, t("select_label")),
      Object.entries(S.groups).map(([name, pilots]) => h("button", { className: "chip", on: { click: () => {
        for (const p of pilots) { if (inside.has(p.id)) selIn.add(p.id); else if (outside.has(p.id)) selOut.add(p.id); }
        render(true);
      } } }, name)),
      h("button", { className: "chip", on: { click: () => { S.members.forEach(m => m.boss || selIn.add(m.id)); render(true); } } }, t("select_all"))),
    selIn.size ? h("div", { className: "selbar" },
      h("b", {}, t("selected", { n: selIn.size })),
      naming ? [groupName, h("button", { className: "btn amber", on: { click: saveGroup } }, t("save")),
        h("button", { className: "btn", on: { click: () => { naming = false; render(true); } } }, t("cancel"))]
        : [h("span", { className: "sp" }),
          h("button", { className: "btn red", on: { click: () => api("/api/kick", { ids: [...selIn] }) } }, t("kick_selected")),
          h("button", { className: "btn", on: { click: () => { naming = true; render(true); document.querySelector(".selbar input").focus(); } } }, t("save_as_group")),
          h("button", { className: "btn", on: { click: () => { selIn.clear(); render(true); } } }, t("clear"))])
      : S.members.length > 1 && h("div", { className: "mut hint" }, t("select_hint")),
    h("div", { className: "rows" },
      S.members.length ? [...S.members].sort((a, b) => b.boss - a.boss || a.name.localeCompare(b.name)).map(m => h("div", {
        className: "row" + (m.boss ? " bossrow" : " pick") + (selIn.has(m.id) ? " sel" : ""),
        on: m.boss ? {} : { click: () => toggle(selIn, m.id) } },
        h("span", { className: "cb" }), avatar(m.id, m.name),
        h("span", { className: "n" }, m.name),
        h("span", { className: "s" }, `${m.ship} · ${m.system}`),
        m.boss && h("span", { className: "tag" }, t("boss")),
        m.role !== "squad_member" && h("span", { className: "pill" }, t("role_" + m.role)),
        !m.boss && h("button", { className: "mini", title: t("kick"), on: { click: stop(() => api("/api/kick", { ids: [m.id] })) } }, t("kick"))))
        : h("div", { className: "empty" }, t(ok ? "no_members" : "no_fleet_yet"))));

  const nameBox = h("input", { type: "text", placeholder: t("by_name"), style: "flex:1" });
  const byName = () => { if (nameBox.value.trim()) { api("/api/invite", { names: [nameBox.value] }); nameBox.value = ""; } };
  nameBox.addEventListener("keydown", e => { if (e.key === "Enter") byName(); });
  const suggested = h("div", { className: "card" },
    h("div", { className: "head" }, h("h2", {}, t("suggested")), h("span", { className: "count" }, S.suggested.length),
      h("span", { className: "sp" }),
      selOut.size > 0 && h("button", { className: "btn amber", disabled: !ok,
        on: { click: () => api("/api/invite", { ids: [...selOut] }) } }, t("invite_selected") + ` (${selOut.size})`)),
    h("div", { className: "rows", style: "max-height:300px" },
      S.suggested.length ? S.suggested.map(p => h("div", {
        className: "row pick" + (selOut.has(p.id) ? " sel" : ""), on: { click: () => toggle(selOut, p.id) } },
        h("span", { className: "cb" }), avatar(p.id, p.name), h("span", { className: "n" }, p.name),
        p.pending ? h("span", { className: "pill wait" }, t("waiting"))
          : h("button", { className: "mini show", disabled: !ok, on: { click: stop(() => api("/api/invite", { ids: [p.id] })) } }, t("invite"))))
        : h("div", { className: "empty" }, t("no_suggested"))),
    h("div", { className: "bar" }, nameBox, h("button", { className: "btn", disabled: !ok, style: "flex:none", on: { click: byName } }, t("invite"))),
    h("div", { className: "mut", style: "margin-top:10px" }, t("slot_hint")));

  const log = h("div", { className: "card", style: "flex:1" },
    h("div", { className: "head" }, h("h2", {}, t("activity"))),
    h("div", { className: "log" }, S.log.length ? S.log.map(e => h("div",
      { className: e.key.endsWith("failed") ? "bad" : "" }, h("i", {}, time(e.t)), t("log_" + e.key, e.args)))
      : h("div", { className: "empty" }, t("no_activity"))));

  return h("div", { className: "fleet" }, banner(ok), quick, members, h("div", { className: "col" }, suggested, log));
}

function groupsTab() {
  const picked = [...selIn, ...selOut];
  const ok = S.status === "ok";
  const name = h("input", { type: "text", placeholder: t("group_name"), maxLength: 40 });
  return h("div", { className: "page" },
    h("div", { className: "card" },
      h("div", { className: "head" }, h("h2", {}, t("tab_groups"))),
      h("div", { className: "mut" }, t("groups_hint")),
      h("div", { className: "bar" }, name, h("button", { className: "btn red", disabled: !picked.length,
        on: { click: () => name.value.trim() && replaceOk(S.groups, name.value) && (api("/api/group", { name: name.value, ids: picked }), name.value = "") } },
        t("save_group", { n: picked.length })))),
    Object.keys(S.groups).length ? Object.entries(S.groups).map(([g, pilots]) => {
      const used = S.settings.hotkey_group === g;
      return h("div", { className: "card" + (used ? " used" : "") },
        h("div", { className: "head" }, h("h2", {}, g), h("span", { className: "count" }, pilots.length),
          used && h("span", { className: "pill" }, t("hotkey_group")),
          h("span", { className: "sp" }),
          h("button", { className: "btn red", disabled: !ok,
            on: { click: () => api("/api/kick", { ids: pilots.map(p => p.id) }) } }, t("kick_group"), used && key("kick_group")),
          h("button", { className: "btn amber", disabled: !ok,
            on: { click: () => api("/api/invite", { ids: pilots.map(p => p.id) }) } }, t("invite_group"), used && key("invite_back"))),
        h("div", { className: "chips" }, pilots.map(p => h("span", { className: "who" }, avatar(p.id, p.name), p.name))),
        h("div", { className: "bar left" },
          !used && h("button", { className: "btn", on: { click: () => api("/api/settings", { hotkey_group: g }) } }, t("use_hotkey")),
          h("button", { className: "btn ghost", on: { click: () => sure("confirm_delete", { name: g }) && api("/api/group", { name: g, ids: [] }) } }, t("delete"))));
    }) : h("div", { className: "empty" }, t("no_groups")));
}

// --- layout designer -------------------------------------------------------------------------------
let ed = null, dragging = false;
// Fleet limits of the game. A squad may hold up to the whole fleet.
const LIMITS = { pilots: 256, wings: 25, squads: 25 };
const FROM = "application/x-folder";  // drag data: the folder a dragged pilot comes from
const SEAT = "\u0000seat";            // ... or a seat of the layout, which is no folder
const closed = new Set(JSON.parse(localStorage.fmClosed || "[]"));  // folders shut in the pilot list
const FOLDER_ICON = '<svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round"><path d="M3 6.5A1.5 1.5 0 0 1 4.5 5h4.6l2 2.5h8.4A1.5 1.5 0 0 1 21 9v8.5a1.5 1.5 0 0 1-1.5 1.5h-15A1.5 1.5 0 0 1 3 17.5z"/></svg>';

function knownPilots() {
  const all = new Map();
  for (const list of [S.known, S.chars, S.members, S.suggested, S.history, ...Object.values(S.groups), ...Object.values(S.folders),
    ...Object.values(S.layouts).map(l => l.pilots)]) for (const p of list) all.set(p.id, p.name);
  if (ed) for (const [id, name] of ed.extra) all.set(id, name);
  return all;
}

function take(id) {
  if (ed.fc === id) ed.fc = null;
  for (const w of ed.wings) {
    if (w.wc === id) w.wc = null;
    for (const q of w.squads) {
      if (q.sc === id) q.sc = null;
      q.members = q.members.filter(m => m !== id);
    }
  }
}

function placedIds() {
  return [ed.fc, ...ed.wings.flatMap(w => [w.wc, ...w.squads.flatMap(q => [q.sc, ...q.members])])].filter(x => x != null);
}

function put(id, to) {
  take(id);
  if (to.kind === "pool") return true;
  if (placedIds().length >= LIMITS.pilots) { toast(t("ed_full", LIMITS), true); return false; }
  const squad = to.w != null && to.s != null ? ed.wings[to.w].squads[to.s] : null;
  if (to.kind === "fc") ed.fc = id;
  else if (to.kind === "wc") ed.wings[to.w].wc = id;
  else if (to.kind === "sc") { if (squad.sc != null) squad.members.push(squad.sc); squad.sc = id; }
  else if (to.kind === "m") squad.members.push(id);
  return true;
}

function openDesigner(name) {
  const l = S.layouts[name];
  ed = { old: name || "", name: name || "", fc: null, extra: new Map(), q: "", target: { w: 0, s: 0 },
    // At least one wing with one squad, also for a layout saved from a fleet that had none.
    wings: (l && l.squads.length ? l.squads : [1]).map(n => ({ wc: null, squads: Array.from({ length: Math.max(1, n) }, () => ({ sc: null, members: [] })) })) };
  for (const p of l ? l.pilots : []) {
    ed.extra.set(p.id, p.name);
    put(p.id, { kind: { fleet_commander: "fc", wing_commander: "wc", squad_commander: "sc" }[p.role] || "m", w: p.wing, s: p.squad });
  }
  ed.start = JSON.stringify(drawn());
  render(true);
}

function drawn() {
  const pilots = [];
  if (ed.fc != null) pilots.push({ id: ed.fc, role: "fleet_commander", wing: 0, squad: 0 });
  ed.wings.forEach((w, wi) => {
    if (w.wc != null) pilots.push({ id: w.wc, role: "wing_commander", wing: wi, squad: 0 });
    w.squads.forEach((q, si) => {
      if (q.sc != null) pilots.push({ id: q.sc, role: "squad_commander", wing: wi, squad: si });
      for (const m of q.members) pilots.push({ id: m, role: "squad_member", wing: wi, squad: si });
    });
  });
  return { do: "set", name: ed.name.trim(), old: ed.old, squads: ed.wings.map(w => w.squads.length), pilots };
}

function saveDesigner() {
  if (!ed.name.trim()) { document.getElementById("edname").focus(); return; }
  if (!replaceOk(S.layouts, ed.name, ed.old)) return;
  const body = drawn();
  ed = null;
  api("/api/layout", body);
}

function designer() {
  const names = knownPilots();
  const placed = new Set(placedIds());
  const zone = (to, cls, ...kids) => h("div", { className: "zone " + cls, on: {
    dragover: e => { e.preventDefault(); e.currentTarget.classList.add("over"); },
    dragleave: e => e.currentTarget.classList.remove("over"),
    drop: e => {
      e.preventDefault(); e.stopPropagation();
      const data = e.dataTransfer.getData("text/plain");
      dragging = false;
      if (data.startsWith("g:")) addFolder(data.slice(2), to);
      else if (Number(data)) { put(Number(data), to); render(true); }
    } } }, ...kids);
  // A whole folder lands in one squad: the one it is dropped on, or the marked one after a click.
  const addFolder = (g, to) => {
    if (to.kind === "pool") return;
    const w = to.w ?? ed.target.w, s = to.s ?? (to.w != null ? 0 : ed.target.s);
    const free = (S.folders[g] || []).filter(p => !placed.has(p.id));
    const added = free.findIndex(p => !put(p.id, { kind: "m", w, s }));
    toast(t("ed_folder_added", { name: g, n: added < 0 ? free.length : added }));
    render(true);
  };
  const chip = (id, inPool, folder = SEAT) => h("span", { className: "who drag", draggable: true, title: t(inPool ? "ed_click_add" : "ed_drag"), on: {
    dragstart: e => { dragging = true; e.dataTransfer.setData("text/plain", String(id)); e.dataTransfer.setData(FROM, folder); e.dataTransfer.effectAllowed = "move"; },
    dragend: () => { dragging = false; },
    click: () => { if (inPool) { put(id, { kind: "m", ...ed.target }); render(true); } } } },
    avatar(id, names.get(id) || ""), names.get(id) || `#${id}`,
    !inPool && h("button", { className: "x", title: t("remove"), on: { click: stop(() => { take(id); render(true); }) } }, "×"));
  // The pilot list as folders that open and close. A pilot dropped on a folder moves into it; "" is "no folder".
  const fold = (f, title, pilots, open) => h("div", { className: "fold" + (open ? "" : " shut"), on: {
    dragover: e => { e.preventDefault(); e.stopPropagation(); e.currentTarget.classList.add("over"); },
    dragleave: e => e.currentTarget.classList.remove("over"),
    drop: e => {
      e.preventDefault(); e.stopPropagation();
      const id = Number(e.dataTransfer.getData("text/plain")), from = e.dataTransfer.getData(FROM);
      dragging = false;
      if (!id) return;
      take(id);
      if (from === f) render(true); else api("/api/folder", { do: "move", id, from, to: f });
    } } }, title, open && h("div", { className: "chips" }, pilots.length ? pilots.map(id => chip(id, true, f))
      : h("span", { className: "ph" }, t(f ? "ed_fold_empty" : "ed_pool_empty"))));
  const toggle = f => { if (!closed.delete(f)) closed.add(f); localStorage.fmClosed = JSON.stringify([...closed]); render(true); };
  const folderName = h("input", { type: "text", placeholder: t("folder_new"), maxLength: 40, style: "flex:1" });
  const addNewFolder = () => { const n = folderName.value.trim(); if (n && !S.folders[n]) { api("/api/folder", { name: n, ids: [] }); folderName.value = ""; } };
  folderName.addEventListener("keydown", e => { if (e.key === "Enter") addNewFolder(); });
  const newFolder = h("div", { className: "bar" }, folderName, h("button", { className: "btn", style: "flex:none", on: { click: addNewFolder } }, "+"));
  const tree = list => {
    const free = new Set(list.map(([id]) => id)), filed = new Set();
    const folds = Object.entries(S.folders).map(([f, pilots]) => {
      const mine = pilots.map(p => p.id).filter(id => free.has(id));
      for (const id of mine) filed.add(id);
      const open = !closed.has(f) || (ed.q && mine.length > 0);
      if (ed.renaming === f) {
        const box = h("input", { type: "text", id: "foldname", value: f, maxLength: 40, style: "flex:1" });
        const rename = () => { const n = box.value.trim(); ed.renaming = null; if (n && (n === f || !S.folders[n])) api("/api/folder", { name: n, old: f, ids: pilots.map(p => p.id) }); else render(true); };
        box.addEventListener("keydown", e => { if (e.key === "Enter") rename(); if (e.key === "Escape") { ed.renaming = null; render(true); } });
        return fold(f, h("div", { className: "bar" }, box,
          h("button", { className: "btn", style: "flex:none", on: { click: rename } }, t("save")),
          h("button", { className: "btn ghost", style: "flex:none", on: { click: () => {
            if (!sure("confirm_delete", { name: f })) return;
            ed.renaming = null; api("/api/folder", { name: f, ids: null });
          } } }, t("delete"))), mine, open);
      }
      return fold(f, h("div", { className: "who drag folder", draggable: true, title: t("ed_folder_tip"), on: {
        dragstart: e => { dragging = true; e.dataTransfer.setData("text/plain", "g:" + f); e.dataTransfer.effectAllowed = "move"; },
        dragend: () => { dragging = false; },
        click: () => toggle(f) } },
        h("span", { className: "caret" }, "▸"), h("span", { className: "fi", innerHTML: FOLDER_ICON }), f,
        h("span", { className: "count" }, mine.length), h("span", { className: "sp" }),
        h("button", { className: "x", title: t("ed_folder_edit"), on: { click: stop(() => { ed.renaming = f; render(true); document.getElementById("foldname").select(); }) } }, "✎"),
        h("button", { className: "x", title: t("ed_folder_add"), on: { click: stop(() => addFolder(f, ed.target)) } }, "+")), mine, open);
    });
    return [newFolder, ...folds, fold("", h("div", { className: "seat-label" }, t("ed_no_folder")), list.map(([id]) => id).filter(id => !filed.has(id)), true)];
  };
  const seat = (to, id, label) => zone(to, "seat", h("span", { className: "seat-label" }, label),
    id != null ? chip(id) : h("span", { className: "ph" }, t("ed_drop_one")));
  const fixTarget = () => {
    const w = Math.min(ed.target.w, ed.wings.length - 1);
    ed.target = { w, s: Math.min(ed.target.s, ed.wings[w].squads.length - 1) };
  };

  const search = h("input", { type: "text", id: "edq", value: ed.q, placeholder: t("search"),
    on: { input: e => { ed.q = e.target.value; render(true); const q = document.getElementById("edq"); q.focus(); q.setSelectionRange(q.value.length, q.value.length); } } });
  const add = h("input", { type: "text", placeholder: t("ed_add_name"), style: "flex:1" });
  const addByName = async () => {
    const wanted = add.value.trim();
    if (!wanted) return;
    add.value = "";
    await api("/api/find", { names: [wanted] });
    if (!ed) return;
    for (const p of S.found || []) ed.extra.set(p.id, p.name);
    if (!(S.found || []).length) toast(t("ed_not_found", { name: wanted }), true);
    render(true);
  };
  add.addEventListener("keydown", e => { if (e.key === "Enter") addByName(); });
  const pool = [...names].filter(([id, n]) => !placed.has(id) && n.toLowerCase().includes(ed.q.toLowerCase()))
    .sort((a, b) => a[1].localeCompare(b[1]));

  const nameBox = h("input", { type: "text", id: "edname", value: ed.name, placeholder: t("layout_name"), maxLength: 40,
    on: { input: e => { ed.name = e.target.value; } } });

  return h("div", { className: "designer" },
    h("div", { className: "card dtop" },
      h("h2", {}, t("ed_title")), nameBox, h("span", { className: "count" }, `${placed.size} / ${LIMITS.pilots}`),
      h("span", { className: "sp" }),
      h("button", { className: "btn", disabled: ed.wings.length >= LIMITS.wings, on: { click: () => { ed.wings.push({ wc: null, squads: [{ sc: null, members: [] }] }); render(true); } } }, "+ " + t("ed_add_wing")),
      h("button", { className: "btn", on: { click: () => { ed = null; render(true); } } }, t("cancel")),
      h("button", { className: "btn red", on: { click: saveDesigner } }, t("save"))),
    h("div", { className: "dmain" },
      h("div", { className: "dwings" },
        h("div", { className: "mut" }, t("ed_hint"), " ", t("ed_limits", LIMITS)),
        seat({ kind: "fc" }, ed.fc, t("role_fleet_commander")),
        h("div", { className: "wings" }, ed.wings.map((w, wi) => h("div", { className: "card wing" },
          h("div", { className: "head" }, h("h2", {}, t("ed_wing", { n: wi + 1 })), h("span", { className: "sp" }),
            ed.wings.length > 1 && h("button", { className: "x", title: t("delete"),
              on: { click: () => { ed.wings.splice(wi, 1); fixTarget(); render(true); } } }, "×")),
          seat({ kind: "wc", w: wi }, w.wc, t("role_wing_commander")),
          w.squads.map((q, si) => {
            const on = ed.target.w === wi && ed.target.s === si;
            return h("div", { className: "squad" + (on ? " target" : ""), on: { click: () => { ed.target = { w: wi, s: si }; render(true); } } },
              h("div", { className: "head" }, h("b", {}, t("ed_squad", { n: si + 1 })),
                h("span", { className: "count" }, q.members.length + (q.sc != null ? 1 : 0)),
                on && h("span", { className: "pill" }, t("ed_target")), h("span", { className: "sp" }),
                w.squads.length > 1 && h("button", { className: "x", title: t("delete"),
                  on: { click: stop(() => { w.squads.splice(si, 1); fixTarget(); render(true); }) } }, "×")),
              seat({ kind: "sc", w: wi, s: si }, q.sc, t("role_squad_commander")),
              zone({ kind: "m", w: wi, s: si }, "many", q.members.length ? q.members.map(m => chip(m))
                : h("span", { className: "ph" }, t("ed_drop_many"))));
          }),
          h("button", { className: "btn ghost", disabled: w.squads.length >= LIMITS.squads, on: { click: () => { w.squads.push({ sc: null, members: [] }); render(true); } } }, "+ " + t("ed_add_squad")))))),
      zone({ kind: "pool" }, "card pool",
        h("div", { className: "head" }, h("h2", {}, t("ed_pool")), h("span", { className: "count" }, pool.length)),
        h("div", { className: "mut" }, t("ed_pool_hint")),
        search,
        h("div", { className: "bar" }, add, h("button", { className: "btn", style: "flex:none", on: { click: addByName } }, "+")),
        h("div", { className: "rows poolrows" }, tree(pool)))));
}

function layoutsTab() {
  if (ed) return designer();
  const name = h("input", { type: "text", placeholder: t("layout_name"), maxLength: 40 });
  const ok = S.status === "ok";
  return h("div", { className: "page" },
    h("div", { className: "card" },
      h("div", { className: "head" }, h("h2", {}, t("tab_layouts")), h("span", { className: "sp" }),
        h("button", { className: "btn amber", on: { click: () => openDesigner("") } }, "+ " + t("ed_new"))),
      h("div", { className: "mut" }, t("layouts_hint")),
      h("div", { className: "bar" }, name, h("button", { className: "btn red", disabled: !ok,
        on: { click: () => name.value.trim() && replaceOk(S.layouts, name.value) && (api("/api/layout", { name: name.value, do: "save" }), name.value = "") } },
        t("save_layout")))),
    Object.keys(S.layouts).length ? Object.entries(S.layouts).map(([n, l]) => {
      const used = S.settings.layout === n;
      return h("div", { className: "card" + (used ? " used" : "") },
        h("div", { className: "head" }, h("h2", {}, n),
          h("span", { className: "mut" }, t("layout_info", { n: l.pilots.length, w: l.squads.length, s: l.squads.reduce((a, b) => a + b, 0) })),
          used && h("span", { className: "pill" }, t("layout_active")),
          h("span", { className: "sp" }),
          h("button", { className: "btn amber", disabled: !ok,
            on: { click: () => api("/api/layout", { name: n, do: "apply" }) } }, t("apply_layout"), used && key("apply_layout"))),
        h("div", { className: "chips" }, l.pilots.slice(0, 40).map(p => h("span", { className: "who" }, avatar(p.id, p.name), p.name))),
        h("div", { className: "bar left" },
          h("button", { className: "btn", on: { click: () => openDesigner(n) } }, t("ed_edit")),
          h("button", { className: "btn", on: { click: () => api("/api/settings", { layout: used ? "" : n }) } },
            t(used ? "layout_off" : "layout_on")),
          h("button", { className: "btn ghost", on: { click: () => sure("confirm_delete", { name: n }) && api("/api/layout", { name: n, do: "delete" }) } }, t("delete"))));
    }) : h("div", { className: "empty" }, t("no_layouts")));
}

let step = 0;
function guide() {
  const box = document.getElementById("guide");
  if (S.settings.onboarded) { box.replaceChildren(); step = 0; return; }
  const go = n => () => { step = n; render(true); };
  const nav = (last) => h("div", { className: "bar" },
    h("button", { className: "btn", on: { click: go(step - 1) } }, t("back")),
    last ? h("button", { className: "btn red", on: { click: () => api("/api/settings", { onboarded: true }) } }, t("start"))
      : h("button", { className: "btn red", on: { click: go(step + 1) } }, t("next")));
  const cards = (keys, mark) => h("div", { className: "points" }, keys.map((k, i) =>
    h("div", { className: "point" }, h("span", { className: "badge" + (mark ? " warn-badge" : "") }, mark || i + 1),
      h("div", {}, h("b", {}, t(k + "_t")), h("p", {}, t(k))))));
  const pages = [
    () => [h("h1", {}, "Choose your language"), h("p", { className: "lead" }, "Выберите язык · 选择语言"),
      h("div", { className: "bar" }, [["en", "English"], ["ru", "Русский"], ["zh", "中文"]].map(([code, label]) =>
        h("button", { className: "btn big", on: { click: async () => { step = 1; await api("/api/settings", { lang: code }); } } }, label)))],
    () => [h("h1", {}, t("g_how_title")), h("p", { className: "lead" }, t("g_how_lead")),
      cards(["g_how_1", "g_how_2", "g_how_3", "g_how_4", "g_how_5"]), nav()],
    () => [h("h1", {}, t("g_rules_title")), h("p", { className: "lead" }, t("g_rules_lead")),
      cards(["g_rule_1", "g_rule_2", "g_rule_3", "g_rule_4", "g_rule_5"], "!"), nav()],
    () => [h("h1", {}, t("g_login_title")), h("p", { className: "lead" }, t("g_login_text")),
      S.status === "no_client_id" && h("div", { className: "field" }, h("label", {}, t("client_id")),
        h("input", { type: "text", style: "flex:1", on: { change: e => api("/api/settings", { client_id: e.target.value }) } })),
      h("div", { className: "rows", style: "max-height:230px;margin:6px 0" }, S.chars.length ? S.chars.map(c =>
        h("div", { className: "row" }, avatar(c.id, c.name), h("span", { className: "n" }, c.name), h("span", { className: "pill" }, t("logged_in"))))
        : h("div", { className: "empty" }, t("g_login_none"))),
      h("div", { className: "bar" }, h("button", { className: "btn amber", disabled: S.status === "no_client_id",
        on: { click: () => api("/api/login", {}) } }, "+ " + t(S.chars.length ? "login_more" : "login"))),
      nav()],
    () => [h("h1", {}, t("g_done_title")), h("p", { className: "lead" }, t("g_done_lead")),
      h("div", { className: "keys" }, ["kick_group", "invite_back", "invite_all", "apply_layout"].map(name =>
        h("div", {}, hotkeyBox(name), h("span", {}, t("hk_" + name),
          S.hotkeys_failed.includes(name) && h("span", { className: "warn" }, " " + t("hotkey_failed")),
          hotkeyWarn(name) && h("span", { className: "warn" }, " " + t(hotkeyWarn(name))))))),
      cards(["g_done_1", "g_done_3", "g_done_4"]), nav(true)],
  ];
  box.replaceChildren(h("div", { className: "shade" }, h("div", { className: "wizard" },
    h("aside", {},
      h("div", { className: "logo" }, "Pochven", h("b", {}, "FleetMaker")),
      h("ol", {}, ["g_s1", "g_s2", "g_s3", "g_s4", "g_s5"].map((k, i) => h("li", {
        className: i === step ? "on" : i < step ? "done" : "" }, h("span", {}, i < step ? "✓" : i + 1), step ? t(k) : I18N.en[k]))),
      h("div", { className: "mut" }, t("g_side"))),
    h("section", {}, pages[step]()))));
}

function historyTab() {
  const box = h("input", { type: "text", placeholder: t("search"), value: search,
    on: { input: e => { search = e.target.value; render(true); document.getElementById("q").focus(); } } });
  box.id = "q";
  const inside = new Set(S.members.map(m => m.id));
  const rows = S.history.filter(p => p.name.toLowerCase().includes(search.toLowerCase()))
    .sort((a, b) => b.last - a.last);
  return h("div", { className: "page" }, h("div", { className: "card" },
    h("div", { className: "head" }, h("h2", {}, t("tab_history")), h("span", { className: "mut" }, t("history_hint")),
      h("span", { className: "sp" }), box,
      h("button", { className: "btn", on: { click: () => sure("confirm_clear_history") && api("/api/history_clear", {}) } }, t("clear_history"))),
    h("div", { className: "rows" }, rows.length ? rows.map(p => h("div", { className: "row" },
      avatar(p.id, p.name), h("span", { className: "n" }, p.name),
      h("span", { className: "s" }, `${t("last_seen")}: ${new Date(p.last * 1000).toLocaleString()}`),
      h("span", { className: "s" }, `${t("times")}: ${p.times}`),
      inside.has(p.id) ? h("span", { className: "pill" }, t("role_squad_member"))
        : h("button", { className: "btn", disabled: S.status !== "ok",
          on: { click: () => api("/api/invite", { ids: [p.id] }) } }, t("invite"))))
      : h("div", { className: "empty" }, t("no_history")))));
}

// Hotkeys that work but get in the way: a letter alone or with Shift is taken from every program (game chat
// included), Ctrl+Alt is AltGr on many keyboards (Ctrl+Alt+L also catches "ł"), numpad keys need NumLock on.
function hotkeyWarn(name) {
  const k = S.settings.hotkeys[name] || "";
  if (/^(Shift\+)?[A-Z0-9]$/i.test(k)) return "hotkey_bare";
  if (/^Ctrl\+Alt\+(Shift\+)?[A-Z0-9]$/i.test(k)) return "hotkey_altgr";
  if (/Numpad\d$/i.test(k)) return "hotkey_numlock";
  return null;
}

// Click the field, then press a key combination or a mouse button (middle, back, forward).
function hotkeyBox(name) {
  const mods = e => [e.ctrlKey && "Ctrl", e.altKey && "Alt", e.shiftKey && "Shift"].filter(Boolean);
  const save = (e, combo) => { e.target.blur(); api("/api/settings", { hotkeys: { [name]: combo } }); };
  const quiet = e => { if (e.button > 0) e.preventDefault(); };
  return h("input", { type: "text", readOnly: true, className: "hk", value: S.settings.hotkeys[name], placeholder: t("press_keys"), on: {
    keydown: e => {
      e.preventDefault();
      if (["Control", "Alt", "Shift", "Meta"].includes(e.key)) return;
      if (["Backspace", "Delete"].includes(e.key)) return save(e, "");
      const k = e.code.replace(/^Key|^Digit/, "");
      if (/^([A-Z0-9]|F\d{1,2}|Numpad\d)$/.test(k)) save(e, [...mods(e), k].join("+"));
    },
    mousedown: e => {
      if (e.button === 0 || document.activeElement !== e.target) return;
      e.preventDefault();
      const button = { 1: "Mouse3", 3: "Mouse4", 4: "Mouse5" }[e.button];
      if (button) save(e, [...mods(e), button].join("+"));
    },
    mouseup: quiet, auxclick: quiet, contextmenu: e => e.preventDefault(),
  } });
}

function settingsTab() {
  const set = (k, v) => api("/api/settings", { [k]: v });
  const select = (k, options) => h("select", { on: { change: e => set(k, e.target.value) } },
    options.map(([v, label]) => h("option", { value: v, selected: S.settings[k] === v }, label)));
  return h("div", { className: "page" },
    h("div", { className: "card" },
      h("div", { className: "head" }, h("h2", {}, t("characters")), h("span", { className: "sp" }),
        h("button", { className: "btn red", disabled: S.status === "no_client_id",
          on: { click: () => api("/api/login", {}) } }, "+ " + t("login"))),
      h("div", { className: "mut", style: "margin-bottom:10px" }, t("characters_hint")),
      h("div", { className: "rows" }, S.chars.length ? S.chars.map(c => h("div", { className: "row" }, avatar(c.id, c.name),
        h("span", { className: "n" }, c.name), c.expired && h("span", { className: "warn" }, t("expired")),
        S.boss && S.boss.id === c.id && h("span", { className: "tag" }, t("boss")),
        h("button", { className: "btn ghost", on: { click: () => sure("confirm_remove", { name: c.name }) && api("/api/logout", { id: c.id }) } }, t("remove"))))
        : h("div", { className: "empty" }, t("g_login_none")))),
    h("div", { className: "card" },
      h("div", { className: "head" }, h("h2", {}, t("hotkeys"))),
      h("div", { className: "mut" }, t("hotkeys_hint")),
      ["kick_group", "invite_back", "invite_all", "apply_layout"].map(name => h("div", { className: "field" },
        h("label", {}, t("hk_" + name)), hotkeyBox(name),
        S.hotkeys_failed.includes(name) && h("span", { className: "warn" }, t("hotkey_failed")),
        hotkeyWarn(name) && h("span", { className: "warn" }, t(hotkeyWarn(name))))),
      h("div", { className: "field" }, h("label", {}, t("hotkey_group")),
        select("hotkey_group", [["", t("none")], ...Object.keys(S.groups).map(g => [g, g])]))),
    h("div", { className: "card" },
      h("div", { className: "head" }, h("h2", {}, t("app"))),
      h("div", { className: "field" }, h("label", {}, t("boss_position")),
        select("boss_position", [["wing", t("pos_wing")], ["squad", t("pos_squad")], ["none", t("pos_none")]])),
      h("div", { className: "field" }, h("label", {}, t("layout_active")),
        select("layout", [["", t("none")], ...Object.keys(S.layouts).map(g => [g, g])])),
      h("div", { className: "field" }, h("label", {}, t("client_id")),
        h("input", { type: "text", value: S.settings.client_id, style: "flex:1",
          on: { change: e => set("client_id", e.target.value) } })),
      h("div", { className: "mut" }, t("bg_hint")),
      h("div", { className: "bar left" },
        h("button", { className: "btn ghost", on: { click: () => api("/api/quit", {}) } }, t("quit")))));
}

function render(force) {
  if (!S) return;
  // A background update must not wipe a field the user is typing in; it is retried on the next poll.
  // An empty field only keeps its focus, so the lists go on updating while the cursor waits there.
  const active = document.activeElement;
  const typing = active.tagName === "SELECT" || (active.tagName === "INPUT" && (active.value || active.readOnly));
  if (!force && (dragging || typing)) { stale = true; return; }
  stale = false;
  const refocus = active.tagName === "INPUT" && view.contains(active) ? active.placeholder : null;
  lang = I18N[S.settings.lang] ? S.settings.lang
    : ({ ru: "ru", zh: "zh" })[navigator.language.slice(0, 2)] || "en";
  document.documentElement.lang = lang;
  document.querySelectorAll("[data-i18n]").forEach(el => { el.textContent = t(el.dataset.i18n); });
  document.querySelectorAll("[data-tab]").forEach(el => el.classList.toggle("on", el.dataset.tab === tab));
  document.querySelectorAll("[data-lang]").forEach(el => el.classList.toggle("on", el.dataset.lang === lang));
  // Names typed but not sent yet; a field empties itself when it is sent.
  const boxes = () => [...view.querySelectorAll("input[type=text][placeholder]:not([id]):not([readonly])")];
  const typed = new Map(boxes().map(el => [el.placeholder, el.value]));
  const scroll = [...view.querySelectorAll(".rows, .log")].map(el => el.scrollTop);
  view.replaceChildren({ fleet: fleetTab, groups: groupsTab, layouts: layoutsTab, history: historyTab,
    settings: settingsTab }[tab]());
  for (const el of boxes()) el.value ||= typed.get(el.placeholder) || "";
  view.querySelectorAll(".rows, .log").forEach((el, i) => { el.scrollTop = scroll[i] || 0; });
  if (refocus && !force) view.querySelector(`input[placeholder="${CSS.escape(refocus)}"]`)?.focus();
  guide();
}

document.querySelectorAll("[data-tab]").forEach(el =>
  el.addEventListener("click", () => {
    if (ed && JSON.stringify(drawn()) !== ed.start && !sure("confirm_discard")) return;
    tab = el.dataset.tab; naming = false; ed = null; render(true);
  }));
document.querySelectorAll("[data-lang]").forEach(el =>
  el.addEventListener("click", () => api("/api/settings", { lang: el.dataset.lang })));
document.getElementById("help").addEventListener("click", () => api("/api/settings", { onboarded: false }));
document.addEventListener("keydown", e => { if (e.key === "F5") { e.preventDefault(); api("/api/action", { name: "refresh" }); } });
// Poll every 2 s while the window is visible, and only every 30 s while it is minimised or covered.
let timer;
function poll() {
  clearTimeout(timer);
  timer = setTimeout(async () => { await api("/api/state"); poll(); }, document.hidden ? 30000 : 2000);
}
document.addEventListener("visibilitychange", () => { if (!document.hidden) api("/api/state"); poll(); });
api("/api/state");
poll();
