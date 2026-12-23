const CATEGORIES = [
  { id: "system", icon: "⚙", ru: "Система и производительность", en: "System & Performance", descRu: "Оптимизация отклика системы, памяти и файловых операций.", descEn: "Optimize responsiveness, memory handling, and system behavior." },
  { id: "privacy", icon: "🔒", ru: "Конфиденциальность и телеметрия", en: "Privacy & Telemetry", descRu: "Отключение телеметрии, рекламного ID и фонового сбора данных.", descEn: "Disable telemetry, advertising ID, and background data collection." },
  { id: "ui-explorer", icon: "◫", ru: "Интерфейс и Проводник", en: "UI & File Manager", descRu: "Проводник, Finder, Dock, панель задач и персонализация.", descEn: "Explorer, Finder, Dock, taskbar, and personalization." },
  { id: "network", icon: "⇄", ru: "Сеть и Интернет", en: "Network & Internet", descRu: "DNS, файрвол и сетевые параметры.", descEn: "DNS, firewall, and network settings." },
  { id: "gaming", icon: "🎮", ru: "Игры и GPU", en: "Gaming & GPU", descRu: "Game Mode, оверлеи и приоритет GPU.", descEn: "Game Mode, overlays, and GPU priority." },
  { id: "services", icon: "☰", ru: "Службы и автозагрузка", en: "Services & Startup", descRu: "Фоновые службы и автозапуск.", descEn: "Background services and startup items." },
  { id: "power", icon: "⚡", ru: "Питание", en: "Power", descRu: "Схемы питания, гибернация и энергосбережение.", descEn: "Power plans, hibernation, and energy settings." },
  { id: "cleanup", icon: "🧹", ru: "Очистка и обслуживание", en: "Cleanup & Maintenance", descRu: "Временные файлы, кэши и журналы.", descEn: "Temporary files, caches, and logs." },
  { id: "security-update", icon: "🛡", ru: "Безопасность и обновления", en: "Security & Updates", descRu: "Файрвол, обновления и базовая защита.", descEn: "Firewall, updates, and baseline hardening." },
  { id: "tools", icon: "🛠", ru: "Инструменты и приложения", en: "Tools & Apps", descRu: "Сведения о ПК, пакеты и сервисные действия.", descEn: "PC info, packages, and maintenance actions." }
];

const PRESET_META = {
  safe: { icon: "🛡", risk: "safe" },
  gaming: { icon: "🎮", risk: "advanced" },
  dev: { icon: "⌨", risk: "safe" },
  privacy: { icon: "🔒", risk: "advanced" },
  minimal: { icon: "✦", risk: "advanced" }
};

let I18N = { ru: {}, en: {} };
let state = {
  lang: localStorage.getItem("st-lang") || "ru",
  theme: localStorage.getItem("st-theme") || "dark",
  osStyle: localStorage.getItem("st-os") || "auto",
  view: "presets",
  search: "",
  searchCurrentOnly: false,
  chip: "all",
  subchip: "all",
  subcategories: {},
  sidebarCategories: [],
  exclusiveGroups: [],
  sort: "default",
  hideNA: true,
  instantMode: localStorage.getItem("st-instant") === "1",
  autoBackup: localStorage.getItem("st-autobackup") !== "0",
  dryRun: localStorage.getItem("st-dryrun") === "1",
  os: "",
  hostOS: "",
  tweaks: [],
  presets: [],
  snapshots: [],
  sysinfo: {},
  pending: new Map(),
  expanded: new Set(),
  errors: {},
  logs: [],
  rebootNeeded: [],
  restartTargets: new Set(),
  lastBatchIds: [],
  scanning: false
};

const t = (key) => (I18N[state.lang] && I18N[state.lang][key]) || key;
const lt = (obj) => obj ? (obj[state.lang] || obj.en || obj.ru || "") : "";

function escapeHtml(value) {
  return String(value ?? "").replace(/[&<>"']/g, (ch) => ({
    "&": "&amp;",
    "<": "&lt;",
    ">": "&gt;",
    '"': "&quot;",
    "'": "&#39;"
  }[ch]));
}

function addLog(msg) {
  const now = new Date().toTimeString().slice(0, 8);
  state.logs.unshift("[" + now + "] " + msg);
}

function showToast(msg) {
  const stack = document.getElementById("toastStack");
  const el = document.createElement("div");
  el.className = "toast";
  el.textContent = msg;
  stack.appendChild(el);
  setTimeout(() => el.remove(), 4000);
}

function restartTarget(tw) {
  const spec = tw.requires_restart;
  if (spec && typeof spec === "object") {
    if (spec.needed) return spec.target || "reboot";
    return "";
  }
  if (typeof spec === "string" && spec && spec !== "false" && spec !== "none") return spec;
  if (spec === true || tw.requires_reboot) return "reboot";
  return "";
}

function restartLabel(target) {
  if (!target || target === "none") return "";
  if (target === "reboot") return t("needsRebootTag");
  if (target === "explorer") return t("restartExplorer");
  if (target === "dock") return t("restartDock");
  if (target === "finder") return t("restartFinder");
  if (target === "logoff" || target === "session") return t("restartLogoff");
  if (target === "systemuiserver") return t("restartSystemUIServer");
  return target;
}

function riskClass(risk) {
  if (risk === "experimental" || risk === "expert") return "experimental";
  return risk || "safe";
}

function riskLabel(risk) {
  if (risk === "experimental") return t("riskExperimental");
  if (risk === "expert") return t("riskExpert");
  if (risk === "advanced") return t("filterAdvanced");
  return t("filterSafe");
}

function subLabel(id) {
  const meta = state.subcategories[id];
  if (meta) return lt(meta);
  return id;
}

function sidebarCats() {
  if (state.sidebarCategories && state.sidebarCategories.length) {
    return state.sidebarCategories.map((cat) => {
      const fallback = CATEGORIES.find((c) => c.id === cat.id) || {};
      return {
        id: cat.id,
        icon: cat.icon || fallback.icon || "•",
        ru: (cat.name && cat.name.ru) || fallback.ru || cat.id,
        en: (cat.name && cat.name.en) || fallback.en || cat.id,
        descRu: fallback.descRu || "",
        descEn: fallback.descEn || ""
      };
    });
  }
  return CATEGORIES;
}

function visibleCategories() {
  return sidebarCats().filter((cat) => state.tweaks.some((tw) => tw.category === cat.id && (!state.hideNA || tw.compatible !== false)));
}

function controlType(tw) {
  return tw.control_type || tw.controlType || (tw.reversible === false ? "action" : "toggle");
}

function isAction(tw) {
  return controlType(tw) === "action";
}

async function api(path, opts) {
  const res = await fetch(path, opts);
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || res.statusText);
  return data;
}

function osQuery() {
  return state.os ? ("?os=" + encodeURIComponent(state.os)) : "";
}

async function loadLocales() {
  I18N.ru = await api("/locales/ru.json");
  I18N.en = await api("/locales/en.json");
}

async function refreshData() {
  state.scanning = true;
  renderChrome();
  const meta = await api("/api/meta" + osQuery());
  state.hostOS = meta.host_os;
  if (!state.os) state.os = meta.preview || meta.host_os;
  state.subcategories = meta.subcategories || {};
  state.sidebarCategories = meta.sidebar_categories || [];
  state.exclusiveGroups = meta.exclusive_groups || [];
  const [tweaks, presets, snaps, sys] = await Promise.all([
    api("/api/tweaks?os=" + encodeURIComponent(state.os)),
    api("/api/presets?os=" + encodeURIComponent(state.os)),
    api("/api/snapshots"),
    api("/api/sysinfo")
  ]);
  state.tweaks = tweaks.tweaks || [];
  state.presets = presets.presets || [];
  state.snapshots = snaps.snapshots || [];
  state.sysinfo = sys;
  state.scanning = false;
  addLog("Loaded " + state.tweaks.length + " tweaks for " + state.os);
}

function tweakById(id) {
  return state.tweaks.find((x) => x.id === id);
}

function isPending(tw) {
  return state.pending.has(tw.id);
}

function effectiveOn(tw) {
  if (state.pending.has(tw.id)) return !!state.pending.get(tw.id);
  return !!tw.applied;
}

function conflictIds(id) {
  const out = new Set();
  const tw = tweakById(id);
  (tw && tw.conflicts_with ? tw.conflicts_with : []).forEach((x) => out.add(x));
  (state.exclusiveGroups || []).forEach((group) => {
    if ((group.tweak_ids || []).includes(id)) {
      group.tweak_ids.forEach((other) => { if (other !== id) out.add(other); });
    }
  });
  return Array.from(out);
}

function deselectConflicts(id) {
  conflictIds(id).forEach((otherId) => {
    const other = tweakById(otherId);
    if (!other) return;
    if (state.instantMode) return;
    if (other.applied || state.pending.get(otherId) === true) state.pending.set(otherId, false);
    else state.pending.delete(otherId);
  });
}

function queueChange(tw, nextVal) {
  if (!tw || tw.compatible === false) return;
  if ((tw.risk === "expert" || tw.risk === "experimental") && nextVal && !state.dryRun) {
    openModal(lt(tw.title), "<div class='tweak-desc'>" + escapeHtml(lt(tw.details) || lt(tw.description)) + "</div><div class='tweak-details-note' style='color:var(--exp-text)'>" + escapeHtml(t("experimentalWarn")) + "</div>",
      "<button class='btn' id='mCancel'>" + escapeHtml(t("cancel")) + "</button><button class='btn btn-danger' id='mConfirm'>" + escapeHtml(t("confirm")) + "</button>");
    document.getElementById("mCancel").onclick = closeModal;
    document.getElementById("mConfirm").onclick = () => { closeModal(); queueChangeConfirmed(tw, nextVal); };
    return;
  }
  queueChangeConfirmed(tw, nextVal);
}

function queueChangeConfirmed(tw, nextVal) {
  if (nextVal) deselectConflicts(tw.id);
  if (state.instantMode) {
    const restoreList = [];
    if (nextVal) conflictIds(tw.id).forEach((id) => { const other = tweakById(id); if (other && other.applied) restoreList.push(id); });
    openApplyModal(nextVal ? [tw.id] : [], nextVal ? restoreList : [tw.id], "instant");
    return;
  }
  if (!!tw.applied === !!nextVal) state.pending.delete(tw.id);
  else state.pending.set(tw.id, !!nextVal);
  renderAll();
}

function dryRunScript(applyList, restoreList) {
  const lines = ["#!/usr/bin/env bash", "# SuperTweaker dry-run preview"];
  applyList.forEach((id) => {
    const tw = tweakById(id);
    if (tw) lines.push("# APPLY " + id, tw.apply.command);
  });
  restoreList.forEach((id) => {
    const tw = tweakById(id);
    if (tw) lines.push("# RESTORE " + id, tw.restore.command);
  });
  return lines.join("\n");
}

function openApplyModal(applyList, restoreList, reason) {
  const userApply = applyList.filter((id) => { const tw = tweakById(id); return tw && !tw.requires_admin; });
  const adminApply = applyList.filter((id) => { const tw = tweakById(id); return tw && tw.requires_admin; });
  const rows = [];
  rows.push("<div class='badge badge-neutral'>" + escapeHtml(userApply.length + " " + t("userSession") + " • " + adminApply.length + " " + t("elevatedHelper") + " (" + helperLabel(state.os || resolvedOSStyle()) + ")") + "</div>");
  rows.push("<div class='tweak-desc'>" + escapeHtml(t("applySplitHint")) + "</div>");
  rows.push("<div class='tweak-title'>" + escapeHtml(t("userTweaks")) + " (" + userApply.length + ")</div>");
  userApply.forEach((id) => {
    const tw = tweakById(id);
    rows.push("<div class='op-row'><span class='op-kind'>user</span><span class='op-target'>" + escapeHtml(lt(tw.title)) + "</span></div><div class='code-box'>" + escapeHtml(tw.apply.command) + "</div>");
  });
  rows.push("<div class='tweak-title'>" + escapeHtml(t("adminTweaks")) + " (" + adminApply.length + ")</div>");
  adminApply.forEach((id) => {
    const tw = tweakById(id);
    rows.push("<div class='op-row'><span class='op-kind'>admin</span><span class='op-target'>" + escapeHtml(lt(tw.title)) + "</span></div><div class='code-box'>" + escapeHtml(tw.apply.command) + "</div>");
  });
  restoreList.forEach((id) => {
    const tw = tweakById(id);
    if (!tw) return;
    rows.push("<div class='op-row'><span class='op-kind'>restore</span><span class='op-target'>" + escapeHtml(lt(tw.title)) + "</span></div><div class='code-box'>" + escapeHtml(tw.restore.command) + "</div>");
  });
  openModal(t("commitQueue"), rows.join(""),
    "<button class='btn' id='mCopyDry'>" + escapeHtml(t("copyDryRun")) + "</button><button class='btn' id='mCancel'>" + escapeHtml(t("cancel")) + "</button><button class='btn btn-primary' id='mConfirm'>" + escapeHtml(t("commitQueue")) + "</button>");
  document.getElementById("mCancel").onclick = closeModal;
  document.getElementById("mCopyDry").onclick = async () => {
    try { await navigator.clipboard.writeText(dryRunScript(applyList, restoreList)); showToast(t("copiedDryRun")); }
    catch (err) { showToast(t("toastError")); }
  };
  document.getElementById("mConfirm").onclick = () => { closeModal(); applyIds(applyList, restoreList, reason); };
}

async function applyIds(applyList, restoreList, reason) {
  const payloadBase = { dry_run: state.dryRun, os: state.os, auto_backup: true, reason: reason || "batch" };
  let reports = [];
  let appliedIds = [];
  let restartTargets = [];
  let partial = false;
  if (applyList.length) {
    const res = await api("/api/apply", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ ...payloadBase, ids: applyList }) });
    reports = reports.concat(res.reports || []);
    appliedIds = res.applied_ids || [];
    restartTargets = res.restart_targets || [];
    partial = !!res.partial_failure;
  }
  if (restoreList.length) {
    const res = await api("/api/restore", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ ids: restoreList, dry_run: state.dryRun }) });
    reports = reports.concat(res.reports || []);
  }
  const failed = reports.filter((r) => !r.ok);
  reports.forEach((r) => {
    const detail = (r.apply && (r.apply.stderr || r.apply.error)) || r.message || "";
    addLog((r.ok ? "OK " : "FAIL ") + r.id + " exit=" + ((r.apply && r.apply.exit_code) ?? "") + " " + detail);
    if (!r.ok) state.errors[r.id] = detail || "failed";
    else delete state.errors[r.id];
  });
  state.lastBatchIds = appliedIds;
  if (!state.dryRun) {
    restartTargets.forEach((target) => state.restartTargets.add(target));
    applyList.forEach((id) => {
      const tw = tweakById(id);
      const target = tw && restartTarget(tw);
      if (target) {
        state.rebootNeeded.push(id);
        state.restartTargets.add(target);
      }
    });
  }
  await refreshData();
  if (state.dryRun) showToast(t("toastDryRun"));
  else if (failed.length) {
    showToast(t("toastError"));
    if (partial || appliedIds.length) offerRollback(appliedIds);
  } else showToast(reason === "instant" ? t("toastInstant") : t("toastApplied"));
  renderAll();
  if (!state.dryRun && state.restartTargets.size) promptRestarts();
}

function offerRollback(ids) {
  if (!ids || !ids.length) return;
  openModal(t("rollbackBatch"), "<div class='tweak-desc'>" + escapeHtml(t("rollbackBatchBody")) + "</div>",
    "<button class='btn' id='mCancel'>" + escapeHtml(t("cancel")) + "</button><button class='btn btn-danger' id='mConfirm'>" + escapeHtml(t("rollbackBatch")) + "</button>");
  document.getElementById("mCancel").onclick = closeModal;
  document.getElementById("mConfirm").onclick = async () => {
    closeModal();
    await api("/api/rollback", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ ids: ids, dry_run: state.dryRun }) });
    await refreshData();
    showToast(t("toastRestored"));
    renderAll();
  };
}

function promptRestarts() {
  const targets = Array.from(state.restartTargets);
  if (!targets.length) return;
  const needsConfirm = targets.some((x) => x === "logoff" || x === "reboot");
  openModal(t("restartTargetsTitle"), "<div class='tweak-desc'>" + escapeHtml(targets.map(restartLabel).join(", ")) + "</div>",
    "<button class='btn' id='mLater'>" + escapeHtml(t("rebootLater")) + "</button><button class='btn btn-primary' id='mRestart'>" + escapeHtml(t("restartNowTargets")) + "</button>");
  document.getElementById("mLater").onclick = closeModal;
  document.getElementById("mRestart").onclick = async () => {
    closeModal();
    await api("/api/restart", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ targets: targets, confirm: needsConfirm, dry_run: state.dryRun }) });
    state.restartTargets = new Set();
    state.rebootNeeded = [];
    renderAll();
  };
}

async function commitQueue() {
  const applyList = [];
  const restoreList = [];
  for (const [id, val] of state.pending.entries()) {
    if (val) applyList.push(id);
    else restoreList.push(id);
  }
  openApplyModal(applyList, restoreList, "batch");
}

function renderSidebar() {
  const sb = document.getElementById("sidebar");
  let html = `<button class="nav-item ${state.view === "presets" && !state.search ? "active" : ""}" data-nav="presets">
    <span class="nav-left"><span class="nav-icon">★</span><span class="nav-label">${escapeHtml(t("navPresets"))}</span></span>
    <span class="nav-badges"><span class="nav-count">${state.presets.length}</span></span>
  </button>`;
  html += `<div class="nav-group-label">${escapeHtml(t("groupTweaks"))}</div>`;
  for (const cat of visibleCategories()) {
    const list = state.tweaks.filter((tw) => tw.category === cat.id && (!state.hideNA || tw.compatible !== false));
    const pendCount = list.filter((tw) => state.pending.has(tw.id)).length;
    const isActive = state.view === cat.id && !state.search;
    html += `<button class="nav-item ${isActive ? "active" : ""}" data-nav="${escapeHtml(cat.id)}">
      <span class="nav-left"><span class="nav-icon">${escapeHtml(cat.icon)}</span><span class="nav-label" title="${escapeHtml(lt(cat))}">${escapeHtml(lt(cat))}</span></span>
      <span class="nav-badges">${pendCount ? `<span class="nav-pending">+${pendCount}</span>` : ""}<span class="nav-count">${list.length}</span></span>
    </button>`;
  }
  html += `<div class="sidebar-bottom">
    <button class="nav-item ${state.view === "backup" && !state.search ? "active" : ""}" data-nav="backup">
      <span class="nav-left"><span class="nav-icon">↺</span><span class="nav-label">${escapeHtml(t("navBackup"))}</span></span>
      <span class="nav-badges"><span class="nav-count">${state.snapshots.length}</span></span>
    </button>
    <button class="nav-item ${state.view === "settings" && !state.search ? "active" : ""}" data-nav="settings">
      <span class="nav-left"><span class="nav-icon">⚙</span><span class="nav-label">${escapeHtml(t("navSettings"))}</span></span>
    </button>
  </div>`;
  sb.innerHTML = html;
  sb.querySelectorAll("[data-nav]").forEach((btn) => {
    btn.onclick = () => {
      state.view = btn.getAttribute("data-nav");
      state.subchip = "all";
      state.search = "";
      document.getElementById("searchInput").value = "";
      renderAll();
    };
  });
}

function matchesSearch(tw, q) {
  const s = q.toLowerCase().trim();
  if (!s) return true;
  const sub = state.subcategories[tw.subcategory] || {};
  const catObj = sidebarCats().find((c) => c.id === tw.category) || {};
  const hay = [tw.id, tw.title && tw.title.ru, tw.title && tw.title.en, tw.name && tw.name.ru, tw.name && tw.name.en, tw.description.ru, tw.description.en, tw.apply && tw.apply.command, tw.restore && tw.restore.command, tw.category, tw.subcategory, sub.ru, sub.en, catObj.ru, catObj.en, tw.status_expected]
    .concat(tw.tags || [])
    .concat(tw.applies_to || [])
    .concat(tw.presets || [])
    .concat((tw.operations || []).map((o) => o.target + " " + (o.apply || "")))
    .join(" ")
    .toLowerCase();
  return hay.includes(s);
}

function filterTweaks(baseList) {
  let list = baseList.filter((tw) => (!state.hideNA || tw.compatible !== false) && matchesSearch(tw, state.search));
  if (state.chip === "safe" || state.chip === "advanced" || state.chip === "experimental") list = list.filter((tw) => tw.risk === state.chip);
  if (state.subchip && state.subchip !== "all") list = list.filter((tw) => tw.subcategory === state.subchip);
  if (state.chip === "reboot") list = list.filter((tw) => !!restartTarget(tw));
  if (state.chip === "applied") list = list.filter((tw) => tw.applied);
  if (state.chip === "pending") list = list.filter((tw) => state.pending.has(tw.id));
  const riskOrder = { safe: 0, advanced: 1, expert: 2, experimental: 2 };
  if (state.sort === "risk") list = list.slice().sort((a, b) => riskOrder[a.risk] - riskOrder[b.risk]);
  if (state.sort === "applied") list = list.slice().sort((a, b) => Number(b.applied) - Number(a.applied));
  if (state.sort === "alpha") list = list.slice().sort((a, b) => lt(a.title).localeCompare(lt(b.title)));
  return list;
}

function chipCount(baseList, id) {
  const visible = baseList.filter((tw) => (!state.hideNA || tw.compatible !== false) && matchesSearch(tw, state.search));
  if (id === "all") return visible.length;
  if (id === "safe" || id === "advanced" || id === "experimental") return visible.filter((tw) => tw.risk === id).length;
  if (id === "reboot") return visible.filter((tw) => !!restartTarget(tw)).length;
  if (id === "applied") return visible.filter((tw) => tw.applied).length;
  if (id === "pending") return visible.filter((tw) => state.pending.has(tw.id)).length;
  return visible.length;
}

function renderTweakCard(tw, showCatBadge) {
  const pend = isPending(tw);
  const on = effectiveOn(tw);
  const expanded = state.expanded.has(tw.id);
  const err = state.errors[tw.id];
  const action = isAction(tw);
  const stateCls = tw.compatible === false ? "state-na" : (err ? "state-error" : (pend ? "state-pending" : (tw.applied ? "state-applied" : "")));
  const statusText = tw.compatible === false ? t("statusNA") : (pend ? t("statusPending") : (tw.applied ? t("statusApplied") : t("statusDefault")));
  const statusCls = pend ? "pending" : (tw.applied ? "applied" : "");
  const catObj = sidebarCats().find((c) => c.id === tw.category);
  const target = restartTarget(tw);
  const ops = tw.operations && tw.operations.length ? tw.operations : [{ kind: "command", target: tw.id, before: "default", after: "applied", apply: tw.apply.command }];
  let controlHtml = "";
  if (action) {
    controlHtml = `<button class="btn" data-action="${escapeHtml(tw.id)}" ${tw.compatible === false ? "disabled" : ""}>${escapeHtml(t("runAction"))}</button>`;
  } else {
    controlHtml = `<label class="switch"><input type="checkbox" data-toggle="${escapeHtml(tw.id)}" ${on ? "checked" : ""} ${tw.compatible === false ? "disabled" : ""} /><span class="slider"></span></label>`;
  }
  const canRevert = tw.compatible !== false && (tw.applied || pend) && !action;
  const irreversible = tw.reversible === false;
  return `<div class="tweak-card ${stateCls} ${expanded ? "expanded" : ""}">
    <div class="tweak-main">
      <div class="tweak-info">
        <div class="tweak-title-row">
          <span class="tweak-title">${escapeHtml(lt(tw.title))}</span>
          <span class="badge badge-${riskClass(tw.risk)}">${escapeHtml(riskLabel(tw.risk))}</span>
          ${tw.one_shot ? `<span class="badge badge-advanced">${escapeHtml(t("oneshotTag"))}</span>` : ""}
          ${irreversible && !tw.one_shot ? `<span class="badge badge-advanced">${escapeHtml(t("irreversibleTag"))}</span>` : ""}
          ${target ? `<span class="badge badge-reboot">↻ ${escapeHtml(restartLabel(target))}</span>` : ""}
          ${tw.requires_admin ? `<span class="badge badge-neutral">🛡 ${escapeHtml(helperLabel(state.os || resolvedOSStyle()))}</span>` : `<span class="badge badge-neutral">${escapeHtml(t("userBadge"))}</span>`}
          ${tw.compatible === false ? `<span class="badge badge-neutral">[N/A] ${escapeHtml(tw.na_reason || "")}</span>` : ""}
          ${tw.subcategory ? `<span class="badge badge-neutral">${escapeHtml(subLabel(tw.subcategory))}</span>` : ""}
          ${showCatBadge && catObj ? `<span class="badge badge-neutral">${escapeHtml(catObj.icon)} ${escapeHtml(lt(catObj))}</span>` : ""}
        </div>
        <div class="tweak-desc">${escapeHtml(lt(tw.description))}</div>
        ${irreversible && !tw.one_shot ? `<div class="tweak-desc">${escapeHtml(t("storeRestoreHint"))}</div>` : ""}
        <div class="tweak-meta-row">
          <span class="status-dot ${statusCls}"><i></i>${escapeHtml(statusText)}</span>
          <button class="details-toggle" data-expand="${escapeHtml(tw.id)}">${expanded ? "▾ " + escapeHtml(t("hideChanges")) : "▸ " + escapeHtml(t("whatChanges"))} (${ops.length})</button>
        </div>
        ${err ? `<div class="error-inline"><span>⚠ ${escapeHtml(err)}</span><button class="btn btn-danger" data-retry="${escapeHtml(tw.id)}">${escapeHtml(t("retry"))}</button></div>` : ""}
      </div>
      <div class="tweak-controls">
        ${!action ? `<button class="revert-btn" data-revert="${escapeHtml(tw.id)}" title="${escapeHtml(t("revertTitle"))}" ${canRevert ? "" : "disabled"}>↺</button>` : ""}
        ${controlHtml}
      </div>
    </div>
    <div class="tweak-details">
      <div class="tweak-details-note">${escapeHtml(lt(tw.details) || lt(tw.description))}</div>
      ${(tw.risk === "expert" || tw.risk === "experimental") ? `<div class="tweak-details-note" style="color:var(--exp-text)">${escapeHtml(t("experimentalWarn"))}</div>` : ""}
      <div class="op-table">
        ${ops.map((o) => `<div class="op-row"><span class="op-kind">${escapeHtml(o.kind)}</span><span class="op-target">${escapeHtml(o.target)}</span><span class="op-diff">${escapeHtml(o.before || "")} → <span class="after">${escapeHtml(o.after || "")}</span></span></div>
        <div class="op-row"><span class="op-kind">CMD</span><span class="op-target">${escapeHtml(o.apply || tw.apply.command)}</span></div>`).join("")}
      </div>
    </div>
  </div>`;
}

function renderTweaksView(title, subtitle, baseList, showCatBadge) {
  const chips = [["all", t("filterAll")], ["safe", t("filterSafe")], ["advanced", t("filterAdvanced")], ["experimental", t("filterExperimental")], ["reboot", t("filterReboot")], ["applied", t("filterApplied")], ["pending", t("filterPending")]];
  const subIds = Array.from(new Set(baseList.map((tw) => tw.subcategory).filter(Boolean)));
  const filtered = filterTweaks(baseList);
  let html = `<div class="page-header"><div><div class="page-title">${escapeHtml(title)}</div><div class="page-subtitle">${escapeHtml(subtitle)}</div></div></div>
  <div class="toolbar"><div class="chips">${chips.map(([id, label]) => {
    const count = chipCount(baseList, id);
    const empty = count === 0 && id !== "all";
    return `<button class="chip ${state.chip === id ? "active" : ""} ${empty ? "empty" : ""}" data-chip="${id}">${escapeHtml(label)} (${count})</button>`;
  }).join("")}</div>
  <div class="toolbar-right">${state.search.trim() ? `<label><input type="checkbox" id="searchScopeCheck" ${state.searchCurrentOnly ? "checked" : ""} /> ${escapeHtml(t("searchCurrentOnly"))}</label>` : ""}<label><input type="checkbox" id="hideNaCheck" ${state.hideNA ? "checked" : ""} /> ${escapeHtml(t("hideNA"))}</label>
  <select class="select-input" id="sortSelect">
    <option value="default" ${state.sort === "default" ? "selected" : ""}>${escapeHtml(t("sortDefault"))}</option>
    <option value="risk" ${state.sort === "risk" ? "selected" : ""}>${escapeHtml(t("sortRisk"))}</option>
    <option value="applied" ${state.sort === "applied" ? "selected" : ""}>${escapeHtml(t("sortApplied"))}</option>
    <option value="alpha" ${state.sort === "alpha" ? "selected" : ""}>${escapeHtml(t("sortAlpha"))}</option>
  </select></div></div>
  ${subIds.length > 1 ? `<div class="toolbar"><div class="chips"><button class="chip ${state.subchip === "all" ? "active" : ""}" data-subchip="all">${escapeHtml(t("filterAll"))}</button>${subIds.map((id) => `<button class="chip ${state.subchip === id ? "active" : ""}" data-subchip="${escapeHtml(id)}">${escapeHtml(subLabel(id))}</button>`).join("")}</div></div>` : ""}`;
  if (!filtered.length) {
    html += `<div class="empty-state"><div style="font-size:24px;">⌕</div><h3>${escapeHtml(t("emptyTitle"))}</h3><p style="margin-bottom:14px;">${escapeHtml(t("emptyDesc"))}</p><button class="btn btn-primary" id="resetFiltersBtn">${escapeHtml(t("resetFilters"))}</button></div>`;
  } else {
    html += `<div class="tweak-list">${filtered.map((tw) => renderTweakCard(tw, showCatBadge)).join("")}</div>`;
  }
  return html;
}

function renderPresetsView() {
  return `<div class="page-header"><div><div class="page-title">${escapeHtml(t("presetsTitle"))}</div><div class="page-subtitle">${escapeHtml(t("presetsSub"))}</div></div></div>
  <div class="presets-grid">${state.presets.map((p) => {
    const meta = PRESET_META[p.id] || { icon: "★", risk: "safe" };
    const items = state.tweaks.filter((tw) => (p.ids || []).includes(tw.id));
    const appliedCount = items.filter((tw) => tw.applied).length;
    const needs = items.some((tw) => restartTarget(tw));
    const risk = items.reduce((acc, tw) => (riskClass(tw.risk) === "experimental" ? "experimental" : (tw.risk === "advanced" && acc === "safe" ? "advanced" : acc)), "safe");
    return `<div class="preset-card"><div class="preset-head"><div class="preset-icon-title"><div class="preset-icon">${escapeHtml(meta.icon)}</div><div>
      <div class="preset-name">${escapeHtml(lt(p.title))}</div>
      <div class="preset-meta"><span>${items.length} ${escapeHtml(t("tweaksCount"))}</span><span>• ${appliedCount}/${items.length} ${escapeHtml(t("appliedOf"))}</span></div>
    </div></div><span class="badge badge-${riskClass(risk)}">${escapeHtml(riskLabel(risk))}</span></div>
    <div class="tweak-desc" style="margin:0;">${escapeHtml(lt(p.description))}</div>
    <div class="preset-meta">${needs ? `<span class="badge badge-reboot">↻ ${escapeHtml(t("needsRebootTag"))}</span>` : `<span class="badge badge-safe">✓ OK</span>`}</div>
    <div class="preset-actions"><button class="btn" data-preset-preview="${escapeHtml(p.id)}">${escapeHtml(t("previewPreset"))}</button><button class="btn btn-primary" data-preset-apply="${escapeHtml(p.id)}">${escapeHtml(t("applyPreset"))}</button></div></div>`;
  }).join("")}</div>`;
}

function renderBackupView() {
  return `<div class="page-header"><div><div class="page-title">${escapeHtml(t("backupTitle"))}</div><div class="page-subtitle">${escapeHtml(t("backupSub"))}</div></div></div>
  <div class="backup-actions-bar"><div style="display:flex;flex-wrap:wrap;gap:8px;">
    <button class="btn btn-primary" id="createBackupBtn">+ ${escapeHtml(t("createBackup"))}</button>
    <button class="btn" id="exportProfileBtn">↗ ${escapeHtml(t("exportProfile"))}</button>
    <button class="btn" id="importProfileBtn">↙ ${escapeHtml(t("importProfile"))}</button>
  </div><button class="btn btn-danger" id="fullResetBtn">↺ ${escapeHtml(t("fullReset"))}</button></div>
  <div class="backup-list">${state.snapshots.map((s) => `<div class="backup-row"><div>
    <div class="backup-title">${escapeHtml(state.lang === "ru" ? s.name_ru : s.name_en)}${s.protected ? ` <span class="badge badge-safe">Baseline</span>` : ""}</div>
    <div class="backup-meta">${escapeHtml(new Date(s.created_at).toLocaleString())} • ${(s.tweak_ids || []).length} ${escapeHtml(t("tweaksCount"))}</div>
  </div><div style="display:flex;gap:8px;">
    <button class="btn" data-snap-diff="${escapeHtml(s.id)}">${escapeHtml(t("viewDiff"))}</button>
    <button class="btn btn-primary" data-snap-restore="${escapeHtml(s.id)}">${escapeHtml(t("restoreBtn"))}</button>
    ${!s.protected ? `<button class="btn" data-snap-del="${escapeHtml(s.id)}">${escapeHtml(t("deleteBtn"))}</button>` : ""}
  </div></div>`).join("")}</div>`;
}

function resolvedOSStyle() {
  if (state.osStyle && state.osStyle !== "auto") return state.osStyle;
  return state.os || state.hostOS || "linux";
}

function helperLabel(osName) {
  if (osName === "windows") return "UAC";
  if (osName === "macos") return "Touch ID / sudo";
  return "pkexec helper";
}

function setVisualOS(osName) {
  state.osStyle = osName;
  localStorage.setItem("st-os", osName);
  applyOSStyle();
}

function renderSettingsView() {
  const info = state.sysinfo || {};
  return `<div class="page-header"><div><div class="page-title">${escapeHtml(t("settingsTitle"))}</div><div class="page-subtitle">${escapeHtml(t("settingsSub"))}</div></div></div>
  <div class="sysinfo-grid">
    <div class="sysinfo-card"><b>OS</b>${escapeHtml(info.os || "")} ${escapeHtml(info.arch || "")}</div>
    <div class="sysinfo-card"><b>Host</b>${escapeHtml(info.hostname || "")}</div>
    <div class="sysinfo-card"><b>CPU</b>${escapeHtml(info.cpus || "")}</div>
    <div class="sysinfo-card"><b>${escapeHtml(t("sysinfoTitle"))}</b>${escapeHtml((info.details && (info.details.os_release || info.details.kernel || info.details.macos)) || info.admin_hint || "")}</div>
  </div>
  <div class="settings-card">
    <div class="settings-row"><div><div class="tweak-title">${escapeHtml(t("settingInstantTitle"))}</div><div class="tweak-desc" style="margin:2px 0 0;">${escapeHtml(t("settingInstantDesc"))}</div></div>
      <label class="switch"><input type="checkbox" id="instantModeSwitch" ${state.instantMode ? "checked" : ""} /><span class="slider"></span></label></div>
    <div class="settings-row"><div><div class="tweak-title">${escapeHtml(t("settingAutoBackupTitle"))}</div><div class="tweak-desc" style="margin:2px 0 0;">${escapeHtml(t("settingAutoBackupDesc"))}</div></div>
      <label class="switch"><input type="checkbox" id="autoBackupSwitch" ${state.autoBackup ? "checked" : ""} /><span class="slider"></span></label></div>
    <div class="settings-row"><div><div class="tweak-title">${escapeHtml(t("settingDryRunTitle"))}</div><div class="tweak-desc" style="margin:2px 0 0;">${escapeHtml(t("settingDryRunDesc"))}</div></div>
      <label class="switch"><input type="checkbox" id="dryRunSwitch" ${state.dryRun ? "checked" : ""} /><span class="slider"></span></label></div>
    <div class="settings-row"><div><div class="tweak-title">${escapeHtml(t("settingThemeTitle"))}</div><div class="tweak-desc" style="margin:2px 0 0;">${escapeHtml(t("settingThemeDesc"))}</div></div>
      <select class="select-input" id="themeSelect"><option value="dark">${escapeHtml(t("themeDark"))}</option><option value="light">${escapeHtml(t("themeLight"))}</option><option value="system">${escapeHtml(t("themeSystem"))}</option></select></div>
    <div class="settings-row"><div><div class="tweak-title">${escapeHtml(t("settingOSStyleTitle"))}</div><div class="tweak-desc" style="margin:2px 0 0;">${escapeHtml(t("settingOSStyleDesc"))}</div></div>
      <select class="select-input" id="osStyleSelect"><option value="auto">${escapeHtml(t("osStyleAuto"))}</option><option value="windows">Windows Fluent</option><option value="macos">macOS</option><option value="linux">Linux / Libadwaita</option></select></div>
    <div class="settings-row"><div><div class="tweak-title">${escapeHtml(t("settingOSTitle"))}</div><div class="tweak-desc" style="margin:2px 0 0;">${escapeHtml(t("settingOSDesc"))}</div></div>
      <select class="select-input os-select" id="osSelect"><option value="windows">Windows</option><option value="linux">Linux</option><option value="macos">macOS</option></select></div>
  </div>`;
}

function openModal(title, bodyHtml, footerHtml) {
  document.getElementById("modalTitle").textContent = title;
  document.getElementById("modalBody").innerHTML = bodyHtml;
  document.getElementById("modalFooter").innerHTML = footerHtml;
  document.getElementById("modalBackdrop").classList.add("open");
}
function closeModal() { document.getElementById("modalBackdrop").classList.remove("open"); }

function confirmPresetApply(presetId) {
  const p = state.presets.find((x) => x.id === presetId);
  openModal(t("applyPreset") + " — " + lt(p.title),
    `<div class="tweak-desc">${escapeHtml(lt(p.description))}</div>
     <label class="check-item"><input type="checkbox" id="presetBackupCheck" checked disabled /> ${escapeHtml(t("settingAutoBackupTitle"))}</label>`,
    `<button class="btn" id="mCancel">${escapeHtml(t("cancel"))}</button><button class="btn btn-primary" id="mConfirm">${escapeHtml(t("applyPreset"))}</button>`);
  document.getElementById("mCancel").onclick = closeModal;
  document.getElementById("mConfirm").onclick = () => {
    const ids = (p.ids || []).filter((id) => { const tw = tweakById(id); return tw && !tw.applied; });
    closeModal();
    openApplyModal(ids, [], "preset");
  };
}

function openPresetPreviewModal(presetId) {
  const p = state.presets.find((x) => x.id === presetId);
  const items = state.tweaks.filter((tw) => (p.ids || []).includes(tw.id));
  const body = items.map((tw) => `<label class="check-item"><input type="checkbox" data-preset-item="${escapeHtml(tw.id)}" checked /><div>
    <div style="font-weight:600;">${escapeHtml(lt(tw.title))} <span class="badge badge-${riskClass(tw.risk)}">${escapeHtml(riskLabel(tw.risk))}</span></div>
    <div style="font-size:12px;color:var(--text-secondary);">${escapeHtml(lt(tw.description))}</div></div></label>`).join("");
  openModal(lt(p.title) + " — " + t("previewPreset"), body, `<button class="btn" id="mCancel">${escapeHtml(t("cancel"))}</button><button class="btn btn-primary" id="mQueuePreset">${escapeHtml(t("addSelectedToQueue"))}</button>`);
  document.getElementById("mCancel").onclick = closeModal;
  document.getElementById("mQueuePreset").onclick = () => {
    document.querySelectorAll("[data-preset-item]:checked").forEach((cb) => {
      const tw = tweakById(cb.getAttribute("data-preset-item"));
      if (tw && !tw.applied) {
        deselectConflicts(tw.id);
        state.pending.set(tw.id, true);
      }
    });
    closeModal();
    showToast(t("toastPresetQueued"));
    renderAll();
  };
}

function openQueueDiffModal() {
  const applyList = [];
  const restoreList = [];
  for (const [id, val] of state.pending.entries()) {
    if (val) applyList.push(id); else restoreList.push(id);
  }
  openApplyModal(applyList, restoreList, "batch");
}

function renderContent() {
  const c = document.getElementById("content");
  if (state.search.trim()) {
    const scoped = state.searchCurrentOnly && sidebarCats().some((cat) => cat.id === state.view)
      ? state.tweaks.filter((tw) => tw.category === state.view)
      : state.tweaks;
    c.innerHTML = renderTweaksView(t("searchResultsTitle"), t("searchResultsSub"), scoped, true);
  }
  else if (state.view === "presets") c.innerHTML = renderPresetsView();
  else if (state.view === "backup") c.innerHTML = renderBackupView();
  else if (state.view === "settings") c.innerHTML = renderSettingsView();
  else {
    const cats = sidebarCats();
    const cat = cats.find((x) => x.id === state.view) || cats[0];
    c.innerHTML = renderTweaksView(lt(cat), state.lang === "ru" ? cat.descRu : cat.descEn, state.tweaks.filter((tw) => tw.category === cat.id), false);
  }

  c.querySelectorAll("[data-chip]").forEach((btn) => btn.onclick = () => { state.chip = btn.getAttribute("data-chip"); renderAll(); });
  c.querySelectorAll("[data-subchip]").forEach((btn) => btn.onclick = () => { state.subchip = btn.getAttribute("data-subchip"); renderAll(); });
  const hideNa = document.getElementById("hideNaCheck");
  if (hideNa) hideNa.onchange = () => { state.hideNA = hideNa.checked; renderAll(); };
  const searchScope = document.getElementById("searchScopeCheck");
  if (searchScope) searchScope.onchange = () => { state.searchCurrentOnly = searchScope.checked; renderAll(); };
  const sortSel = document.getElementById("sortSelect");
  if (sortSel) sortSel.onchange = () => { state.sort = sortSel.value; renderAll(); };
  const resetBtn = document.getElementById("resetFiltersBtn");
  if (resetBtn) resetBtn.onclick = () => { state.chip = "all"; state.subchip = "all"; state.search = ""; document.getElementById("searchInput").value = ""; renderAll(); };
  c.querySelectorAll("[data-expand]").forEach((btn) => btn.onclick = () => {
    const id = btn.getAttribute("data-expand");
    if (state.expanded.has(id)) state.expanded.delete(id); else state.expanded.add(id);
    renderAll();
  });
  c.querySelectorAll("[data-toggle]").forEach((inp) => inp.onchange = () => queueChange(tweakById(inp.getAttribute("data-toggle")), inp.checked));
  c.querySelectorAll("[data-revert]").forEach((btn) => btn.onclick = () => {
    const tw = tweakById(btn.getAttribute("data-revert"));
    if (state.pending.has(tw.id)) state.pending.delete(tw.id);
    else if (tw.applied) queueChange(tw, false);
    renderAll();
  });
  c.querySelectorAll("[data-action]").forEach((btn) => btn.onclick = () => openApplyModal([btn.getAttribute("data-action")], [], "action"));
  c.querySelectorAll("[data-retry]").forEach((btn) => btn.onclick = () => openApplyModal([btn.getAttribute("data-retry")], [], "retry"));
  c.querySelectorAll("[data-preset-preview]").forEach((btn) => btn.onclick = () => openPresetPreviewModal(btn.getAttribute("data-preset-preview")));
  c.querySelectorAll("[data-preset-apply]").forEach((btn) => btn.onclick = () => confirmPresetApply(btn.getAttribute("data-preset-apply")));

  const createSnap = document.getElementById("createBackupBtn");
  if (createSnap) createSnap.onclick = async () => { await api("/api/snapshots", { method: "POST" }); await refreshData(); showToast(t("toastBackupCreated")); renderAll(); };
  const expBtn = document.getElementById("exportProfileBtn");
  if (expBtn) expBtn.onclick = async () => {
    const payload = await api("/api/export");
    openModal(t("exportProfile"), `<div class="code-box">${escapeHtml(JSON.stringify(payload, null, 2))}</div>`, `<button class="btn btn-primary" id="mClose">${escapeHtml(t("close"))}</button>`);
    document.getElementById("mClose").onclick = closeModal;
  };
  const impBtn = document.getElementById("importProfileBtn");
  if (impBtn) impBtn.onclick = () => {
    openModal(t("importProfile"), `<textarea id="importBox" class="code-box" style="width:100%;min-height:160px;"></textarea>`, `<button class="btn" id="mCancel">${escapeHtml(t("cancel"))}</button><button class="btn btn-primary" id="mConfirm">${escapeHtml(t("confirm"))}</button>`);
    document.getElementById("mCancel").onclick = closeModal;
    document.getElementById("mConfirm").onclick = () => {
      let payload;
      try { payload = JSON.parse(document.getElementById("importBox").value); }
      catch (err) { showToast(t("toastError")); return; }
      const ids = payload.appliedTweaks || [];
      const rows = ids.map((id) => {
        const tw = tweakById(id);
        return `<div class="op-row"><span class="op-kind">import</span><span class="op-target">${escapeHtml(tw ? lt(tw.title) : id)}</span></div>`;
      }).join("") || `<div class="tweak-desc">${escapeHtml(t("emptyTitle"))}</div>`;
      openModal(t("importProfile") + " — " + t("previewPreset"), rows, `<button class="btn" id="mCancel">${escapeHtml(t("cancel"))}</button><button class="btn btn-primary" id="mImportNow">${escapeHtml(t("confirm"))}</button>`);
      document.getElementById("mCancel").onclick = closeModal;
      document.getElementById("mImportNow").onclick = async () => {
        await api("/api/import", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ appliedTweaks: ids, dry_run: state.dryRun, os: state.os }) });
        closeModal(); await refreshData(); renderAll();
      };
    };
  };
  const fullReset = document.getElementById("fullResetBtn");
  if (fullReset) fullReset.onclick = () => {
    openModal(t("fullResetTitle"), `<div class="tweak-desc">${escapeHtml(t("fullResetBody"))}</div>`, `<button class="btn" id="mCancel">${escapeHtml(t("cancel"))}</button><button class="btn btn-danger" id="mConfirm">${escapeHtml(t("confirm"))}</button>`);
    document.getElementById("mCancel").onclick = closeModal;
    document.getElementById("mConfirm").onclick = async () => {
      await api("/api/snapshots/restore", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ id: "baseline", dry_run: state.dryRun }) });
      closeModal(); await refreshData(); showToast(t("toastRestored")); renderAll();
    };
  };
  c.querySelectorAll("[data-snap-diff]").forEach((btn) => btn.onclick = () => {
    const s = state.snapshots.find((x) => x.id === btn.getAttribute("data-snap-diff"));
    openModal((state.lang === "ru" ? s.name_ru : s.name_en) + " — " + t("viewDiff"), `<div class="code-box">${escapeHtml((s.tweak_ids || []).join("\n") || "Baseline")}</div>`, `<button class="btn btn-primary" id="mClose">${escapeHtml(t("close"))}</button>`);
    document.getElementById("mClose").onclick = closeModal;
  });
  c.querySelectorAll("[data-snap-restore]").forEach((btn) => btn.onclick = () => {
    const s = state.snapshots.find((x) => x.id === btn.getAttribute("data-snap-restore"));
    openModal(t("restoreConfirmTitle"), `<div class="tweak-desc">${escapeHtml(t("restoreConfirmBody"))}</div>`, `<button class="btn" id="mCancel">${escapeHtml(t("cancel"))}</button><button class="btn btn-primary" id="mConfirm">${escapeHtml(t("restoreBtn"))}</button>`);
    document.getElementById("mCancel").onclick = closeModal;
    document.getElementById("mConfirm").onclick = async () => {
      await api("/api/snapshots/restore", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ id: s.id, dry_run: state.dryRun }) });
      closeModal(); await refreshData(); showToast(t("toastRestored")); renderAll();
    };
  });
  c.querySelectorAll("[data-snap-del]").forEach((btn) => btn.onclick = async () => {
    await api("/api/snapshots/delete", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ id: btn.getAttribute("data-snap-del") }) });
    await refreshData(); renderAll();
  });

  const instSw = document.getElementById("instantModeSwitch");
  if (instSw) instSw.onchange = () => { state.instantMode = instSw.checked; localStorage.setItem("st-instant", state.instantMode ? "1" : "0"); };
  const abSw = document.getElementById("autoBackupSwitch");
  if (abSw) abSw.onchange = () => { state.autoBackup = abSw.checked; localStorage.setItem("st-autobackup", state.autoBackup ? "1" : "0"); };
  const drSw = document.getElementById("dryRunSwitch");
  if (drSw) drSw.onchange = () => { state.dryRun = drSw.checked; localStorage.setItem("st-dryrun", state.dryRun ? "1" : "0"); };
  const themeSelect = document.getElementById("themeSelect");
  if (themeSelect) { themeSelect.value = state.theme; themeSelect.onchange = () => setTheme(themeSelect.value); }
  const osStyleSelect = document.getElementById("osStyleSelect");
  if (osStyleSelect) { osStyleSelect.value = state.osStyle; osStyleSelect.onchange = () => { state.osStyle = osStyleSelect.value; localStorage.setItem("st-os", state.osStyle); applyOSStyle(); renderAll(); }; }
  const osSelect = document.getElementById("osSelect");
  if (osSelect) { osSelect.value = state.os; osSelect.onchange = async () => { state.os = osSelect.value; state.view = "presets"; await refreshData(); renderAll(); }; }
}

function applyTheme() {
  let theme = state.theme;
  if (theme === "system") theme = window.matchMedia("(prefers-color-scheme: light)").matches ? "light" : "dark";
  document.documentElement.setAttribute("data-theme", theme);
}
function applyOSStyle() {
  document.documentElement.setAttribute("data-os", resolvedOSStyle());
}
function setTheme(theme) {
  state.theme = theme;
  localStorage.setItem("st-theme", theme);
  applyTheme();
  renderAll();
}

function renderChrome() {
  const si = document.getElementById("searchInput");
  si.placeholder = t("searchPlaceholder");
  document.getElementById("searchKbd").style.display = state.search ? "none" : "block";
  document.getElementById("searchClear").style.display = state.search ? "block" : "none";
  document.getElementById("langRu").classList.toggle("active", state.lang === "ru");
  document.getElementById("langEn").classList.toggle("active", state.lang === "en");
  document.getElementById("themeToggle").textContent = document.documentElement.getAttribute("data-theme") === "dark" ? "☾" : "☀";
  const details = (state.sysinfo && state.sysinfo.details) || {};
  const osLabel = details.os_release || details.macos || details.windows || (state.os || state.hostOS || "");
  document.getElementById("osPill").textContent = (osLabel + " " + ((state.sysinfo && state.sysinfo.arch) || "")).trim();
  document.documentElement.lang = state.lang;
  applyOSStyle();
  const visualOS = resolvedOSStyle();
  document.getElementById("osWin").classList.toggle("active", visualOS === "windows");
  document.getElementById("osMac").classList.toggle("active", visualOS === "macos");
  document.getElementById("osLin").classList.toggle("active", visualOS === "linux");
  const helper = document.getElementById("helperBadge");
  helper.textContent = "🛡 " + helperLabel(visualOS);
  helper.title = t("helperHint");

  const rb = document.getElementById("rebootBanner");
  const targets = Array.from(state.restartTargets);
  rb.classList.toggle("visible", targets.length > 0);
  if (targets.length > 0) {
    document.getElementById("rebootBannerText").textContent = "↻ " + t("restartBannerPrefix") + " " + targets.map(restartLabel).join(", ");
    const actionsEl = document.getElementById("rebootActions");
    actionsEl.innerHTML = targets.map((k) => `<button class="btn btn-primary" data-restart-target="${escapeHtml(k)}">↻ ${escapeHtml(restartLabel(k))}</button>`).join("") +
      `<button class="btn" id="rebootLaterBtn">${escapeHtml(t("rebootLater"))}</button>`;
    actionsEl.querySelectorAll("[data-restart-target]").forEach((btn) => {
      btn.onclick = async () => {
        const target = btn.getAttribute("data-restart-target");
        const needsConfirm = target === "logoff" || target === "reboot";
        await api("/api/restart", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ targets: [target], confirm: needsConfirm, dry_run: state.dryRun }) });
        state.restartTargets.delete(target);
        addLog("Restart target handled: " + target);
        renderAll();
      };
    });
    document.getElementById("rebootLaterBtn").onclick = () => { state.rebootNeeded = []; state.restartTargets = new Set(); renderAll(); };
  }

  const ab = document.getElementById("applyBar");
  const pCount = state.pending.size;
  ab.classList.toggle("visible", pCount > 0 && !state.instantMode);
  let uCnt = 0;
  let aCnt = 0;
  for (const id of state.pending.keys()) {
    const tw = tweakById(id);
    if (tw && tw.requires_admin) aCnt++; else uCnt++;
  }
  document.getElementById("applyCountBadge").textContent = "+" + pCount;
  document.getElementById("applySummaryText").textContent = t("applySummary") + ": " + pCount + " (" + uCnt + " " + t("userSession") + " • " + aCnt + " " + helperLabel(visualOS) + ")" + (state.dryRun ? " • Dry-Run" : "");
  document.getElementById("previewQueueBtn").textContent = t("previewQueue");
  document.getElementById("discardQueueBtn").textContent = t("discardQueue");
  document.getElementById("commitQueueBtn").textContent = t("commitQueue") + " (" + pCount + ")";

  const appliedTotal = state.tweaks.filter((x) => x.applied).length;
  document.getElementById("statusReady").textContent = state.scanning ? t("statusScanning") : t("statusReady");
  document.getElementById("statusStats").textContent = state.tweaks.length + " " + t("tweaksCount") + " • " + appliedTotal + " " + t("appliedOf");
  document.getElementById("statusBackup").textContent = t("lastBackup") + ": " + (state.snapshots[0] ? new Date(state.snapshots[0].created_at).toLocaleString() : "—");
  document.getElementById("openLogBtn").textContent = t("openLog");
}

function renderAll() {
  applyTheme();
  applyOSStyle();
  renderChrome();
  renderSidebar();
  renderContent();
}

document.getElementById("langRu").onclick = () => { state.lang = "ru"; localStorage.setItem("st-lang", "ru"); renderAll(); };
document.getElementById("langEn").onclick = () => { state.lang = "en"; localStorage.setItem("st-lang", "en"); renderAll(); };
document.getElementById("themeToggle").onclick = () => setTheme(document.documentElement.getAttribute("data-theme") === "dark" ? "light" : "dark");
let searchTimer = 0;
document.getElementById("searchInput").addEventListener("input", (e) => {
  const value = e.target.value;
  clearTimeout(searchTimer);
  searchTimer = setTimeout(() => { state.search = value; renderAll(); }, 20);
});
document.querySelectorAll("[data-set-os]").forEach((btn) => {
  btn.onclick = async () => {
    const osName = btn.getAttribute("data-set-os");
    setVisualOS(osName);
    state.os = osName;
    state.view = "presets";
    await refreshData();
    renderAll();
  };
});
document.getElementById("helperBadge").onclick = () => showToast(t("helperHint"));
document.getElementById("searchClear").onclick = () => { state.search = ""; document.getElementById("searchInput").value = ""; renderAll(); };
document.getElementById("previewQueueBtn").onclick = openQueueDiffModal;
document.getElementById("discardQueueBtn").onclick = () => { state.pending.clear(); showToast(t("toastDiscarded")); renderAll(); };
document.getElementById("commitQueueBtn").onclick = () => commitQueue();
if (document.getElementById("rebootNowBtn")) document.getElementById("rebootNowBtn").onclick = () => promptRestarts();
if (document.getElementById("rebootLaterBtn")) document.getElementById("rebootLaterBtn").onclick = () => { state.rebootNeeded = []; state.restartTargets = new Set(); renderAll(); };
document.getElementById("modalCloseBtn").onclick = closeModal;
document.getElementById("modalBackdrop").onclick = (e) => { if (e.target.id === "modalBackdrop") closeModal(); };
document.getElementById("openLogBtn").onclick = () => {
  openModal(t("openLog"), `<div class="code-box">${escapeHtml(state.logs.join("\n"))}</div>`, `<button class="btn btn-primary" id="mClose">${escapeHtml(t("close"))}</button>`);
  document.getElementById("mClose").onclick = closeModal;
};
window.addEventListener("keydown", (e) => {
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") { e.preventDefault(); document.getElementById("searchInput").focus(); }
  else if (e.key === "/" && document.activeElement !== document.getElementById("searchInput") && document.activeElement.tagName !== "TEXTAREA" && document.activeElement.tagName !== "INPUT") {
    e.preventDefault();
    document.getElementById("searchInput").focus();
  }
  else if (e.key === "Escape") {
    if (document.getElementById("modalBackdrop").classList.contains("open")) closeModal();
    else if (state.search) { state.search = ""; document.getElementById("searchInput").value = ""; renderAll(); }
  } else if ((e.ctrlKey || e.metaKey) && e.key === "Enter" && state.pending.size > 0) commitQueue();
  else if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "z" && state.pending.size > 0) {
    const last = Array.from(state.pending.keys()).pop();
    state.pending.delete(last);
    renderAll();
  } else if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "b") {
    api("/api/snapshots", { method: "POST" }).then(refreshData).then(() => { showToast(t("toastBackupCreated")); renderAll(); });
  }
});

(async function boot() {
  await loadLocales();
  applyTheme();
  await refreshData();
  renderAll();
})();
