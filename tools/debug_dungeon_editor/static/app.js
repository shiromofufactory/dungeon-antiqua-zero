import { History, addStep, moveListItem, newId, clone, stepRanges, stepLabel, setBattleFlag, setBackground } from "./model.js";

const byId = (id) => document.getElementById(id);
const escapeHtml = (value) => String(value).replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">", "&gt;").replaceAll('"', "&quot;");
let token = new URL(location.href).searchParams.get("token") || "";
let history, catalogs, battlesById, saving = false, navigationUrl = null, pendingEdit = false;
let validationRevision = 0, validationTimer, issueCount = 0;
let listDrag = null;
const state = () => history.value;
const dungeon = () => state().data.dungeons.find((entry) => entry.id === state().dungeonId);
const step = () => dungeon()?.steps.find((entry) => entry.id === state().stepId);
const fieldWarpTarget = "@field";
const labels = { random_encounter: "ランダムエンカウント", chaos_cave: "混沌の洞窟", treasure: "宝箱", event_battle: "イベント戦闘", healing_spring: "回復の泉", simple_event: "簡易イベント", warp: "ワープ", dead_end: "行き止まり" };

async function api(path, data) {
  const response = await fetch(`api/${path}`, {
    method: data === undefined ? "GET" : "POST",
    headers: { "X-Dungeon-Editor-Token": token, "Content-Type": "application/json" },
    body: data === undefined ? undefined : JSON.stringify({ data }),
  });
  const payload = await response.json();
  if (!response.ok) throw new Error(payload.error || "通信に失敗しました。");
  return payload;
}

function optionList(options, selected) {
  return options.map(([value, text]) => `<option value="${escapeHtml(value)}" ${String(value) === String(selected) ? "selected" : ""}>${escapeHtml(text)}</option>`).join("");
}
function selectField(field, label, options, selected) {
  return `<label>${label}<select data-field="${field}">${optionList(options, selected)}</select></label>`;
}
function numberField(field, label, value, min, max) {
  return `<label>${label}<input data-field="${field}" type="number" min="${min}" max="${escapeHtml(max)}" value="${escapeHtml(value)}"></label>`;
}
function catalogOptions(name) { return catalogs[name].map((entry) => [entry.key, `${entry.name} (${entry.key})`]); }
function battleLabel(id) {
  const rawNote = battlesById.get(id)?.note;
  const note = typeof rawNote === "string" ? rawNote.trim() : "";
  return note ? `${id}（${note}）` : id;
}
function simpleEventLabel(id) {
  const event = catalogs.simple_events?.find((candidate) => candidate.id === id);
  return event?.name ? `${event.name}（${id}）` : id;
}
function flagOptions(selected) {
  const flags = catalogs.flags.map((flag) => [flag.flag_id, flag.note ? `${flag.flag_id} — ${flag.note}` : flag.flag_id]);
  if (selected && !flags.some(([id]) => id === selected)) flags.push([selected, `${selected}（未登録）`]);
  return flags;
}
function backgroundField(dungeon) {
  const selected = dungeon.background_id ?? catalogs.default_background_id;
  const options = catalogs.background_ids.map((id) => [
    id, id.slice("background/".length) + (id === catalogs.default_background_id ? "（既定）" : ""),
  ]);
  if (!catalogs.background_ids.includes(selected)) options.push([selected, `${selected}（未登録）`]);
  return selectField("background_id", "探索中の背景", options, selected);
}
function summary(entry, steps, ranges) {
  if (entry.type === "random_encounter") return `${entry.count}回 · LV ${entry.encounter.monster_level === "dynamic" ? "変動" : entry.encounter.monster_level} · 危険度${entry.encounter.danger === "high" ? "高" : "低"}`;
  if (entry.type === "chaos_cave") return `${entry.count}回 · LV ${entry.monster_level}`;
  if (entry.type === "event_battle") return battleLabel(entry.battle_id) + (entry.flag_id ? ` · フラグ: ${entry.flag_id}` : "");
  if (entry.type === "dead_end") return "ここから先は進めません";
  if (entry.type === "healing_spring") return "パーティのHP・MP全快";
  if (entry.type === "simple_event") return simpleEventLabel(entry.event_id);
  if (entry.type === "warp") {
    const range = ranges[steps.findIndex((candidate) => candidate.id === entry.target_step_id)];
    const number = range && range.first + (entry.target_battle ?? 1) - 1;
    const target = entry.target_step_id === fieldWarpTarget ? "フィールド"
      : range && range.first <= number && number <= range.last ? `ステップ ${number}` : "移動先未設定";
    return entry.flag_id ? `${target} · ${entry.flag_id}` : target;
  }
  return entry.contents.type === "gold" ? `${entry.contents.amount} Gold` : entry.contents.item_key;
}
function detail(entry, steps, ranges) {
  let html = "";
  if (entry.type === "random_encounter") {
    const e = entry.encounter;
    html = numberField("count", "戦闘回数", entry.count, 1, 9999)
      + selectField("monster_level", "モンスターレベル", [...Array.from({length:9}, (_,i) => [i+1,i+1]), ["dynamic","変動"]], e.monster_level)
      + selectField("danger", "危険度", [["low","低"],["high","高"]], e.danger)
      + selectField("polarity", "傾向", [["yang","陽"],["neutral","中立"],["yin","陰"]], e.polarity);
    for (const [key,label] of [["allow_demons","悪魔出現"],["allow_humans","人間出現"],["allow_giants","巨人出現"],["allow_large_animals","大型動物出現"]]) {
      html += selectField(key, label, [[false,"なし"],[true,"あり"]], e[key]);
    }
    html += selectField("escape_disabled", "逃走不可", [[false, "OFF"], [true, "ON"]], e.escape_disabled ?? false);
  } else if (entry.type === "chaos_cave") {
    html = numberField("count", "繰り返し回数", entry.count, 1, 9999)
      + selectField("monster_level", "モンスターレベル", [[7, 7], [8, 8], [9, 9]], entry.monster_level)
      + selectField("escape_disabled", "逃走不可", [[false, "OFF"], [true, "ON"]], entry.escape_disabled ?? false);
  } else if (entry.type === "treasure") {
    html = selectField("contents_type", "中身", [["gold","Gold"],["item","アイテム"]], entry.contents.type);
    html += entry.contents.type === "gold" ? numberField("amount", "金額", entry.contents.amount, 1, 999999)
      : selectField("item_key", "アイテム（1個）", catalogOptions("items"), entry.contents.item_key);
  } else if (entry.type === "event_battle") {
    html = selectField("battle_id", "バトルID", [["", "選択してください"], ...catalogs.battle_ids.map((id) => [id, battleLabel(id)])], entry.battle_id);
    html += selectField("flag_id", "勝利フラグ（任意）", [["", "未指定"], ...flagOptions(entry.flag_id)], entry.flag_id ?? "");
    html += '<p class="hint">勝利時にフラグをONにします。既にONの場合は戦闘を回避します。</p>';
  } else if (entry.type === "healing_spring") {
    html = '<p class="hint">パーティのHP・MPを全快します。</p>';
  } else if (entry.type === "simple_event") {
    const events = (catalogs.simple_events || []).map(({id}) => [id, simpleEventLabel(id)]);
    if (entry.event_id && !events.some(([id]) => id === entry.event_id)) events.push([entry.event_id, `${entry.event_id}（未登録）`]);
    html = selectField("event_id", "簡易イベント", [["", "選択してください"], ...events], entry.event_id);
  } else if (entry.type === "warp") {
    const targets = steps.flatMap((candidate, index) => candidate.id === entry.id ? []
      : [[candidate.id, `${stepLabel(ranges[index])}. ${labels[candidate.type]}`]]);
    targets.unshift([fieldWarpTarget, "フィールド"]);
    if (entry.target_step_id && !targets.some(([id]) => id === entry.target_step_id)) {
      targets.push([entry.target_step_id, `${entry.target_step_id}（無効な移動先）`]);
    }
    html = selectField("flag_id", "利用条件フラグ", [["", "選択してください"], ...flagOptions(entry.flag_id)], entry.flag_id)
      + selectField("target_step_id", "移動先", [["", "選択してください"], ...targets], entry.target_step_id);
    const target = steps.find((candidate) => candidate.id === entry.target_step_id);
    if (target?.count !== undefined && (target.count > 1 || entry.target_battle > 1)) {
      const label = target.type === "chaos_cave" ? "移動先の繰り返し番号（行内）" : "移動先の戦闘番号（行内）";
      html += numberField("target_battle", label, entry.target_battle ?? 1, 1, target.count);
    }
  }
  html += `<label>ここからのフロア名（任意）<input data-field="floor_name" maxlength="8" value="${escapeHtml(entry.floor_name ?? "")}"></label>`;
  html = `<div class="fields">${html}</div>`;
  if (entry.type === "event_battle") {
    const battle = battlesById.get(entry.battle_id);
    const names = (battle?.monster_keys || []).map((key) => catalogs.monsters.find((monster) => monster.key === key)?.name || key);
    html += `<p class="hint">${escapeHtml(names.join(" ／ ") || "イベントエディタの「イベントバトル」タブで登録してください。")}</p>`;
  }
  return html;
}

function renderDragHandle(id, list, count) {
  const canMove = !saving && count > 1;
  return `<button type="button" class="list-drag-handle" id="drag-${list}-${id}" data-drag-id="${id}" draggable="${canMove}"
    ${canMove ? "" : "disabled"} aria-label="並べ替え" aria-describedby="${list}-${id}" aria-keyshortcuts="ArrowUp ArrowDown"
    title="ドラッグまたは上下キーで移動">⠿</button>`;
}

function renderDropZone(index) {
  return `<div class="list-drop-zone" data-drop-index="${index}"></div>`;
}

function updateSaveStatus() {
  const dirty = history.dirty || pendingEdit;
  const saveState = byId("save-state");
  const status = dirty ? "未保存" : "保存済み";
  saveState.textContent = saving ? "保存中…" : issueCount ? `${status}（エラーあり）` : status;
  saveState.className = saving ? "pill" : issueCount ? "pill error" : dirty ? "pill dirty" : "pill saved";
  byId("save").disabled = !dirty || saving;
}

function render(rebuild = true) {
  if (!history) return;
  updateSaveStatus();
  byId("undo").disabled = !history.past.length || saving;
  byId("redo").disabled = !history.future.length || saving;
  byId("add-dungeon").disabled = saving;
  const d = dungeon();
  const ranges = d ? stepRanges(d) : [];
  if (!rebuild) {
    // Keep focused controls and a clicked button alive while an input commits on blur.
    document.querySelectorAll("[data-dungeon]").forEach((button) => {
      const entry = state().data.dungeons.find((candidate) => candidate.id === button.dataset.dungeon);
      if (entry) button.querySelector("strong").textContent = entry.name;
    });
    document.querySelectorAll("[data-step]").forEach((button) => {
      const index = d?.steps.findIndex((candidate) => candidate.id === button.dataset.step);
      if (index >= 0) {
        const entry = d.steps[index];
        button.textContent = `${stepLabel(ranges[index])}. ${labels[entry.type]} ${summary(entry, d.steps, ranges)}`;
      }
    });
    return;
  }
  clearListDrag();
  const dungeons = state().data.dungeons;
  const dungeonRows = dungeons.map((entry, index) => {
    const id = escapeHtml(entry.id);
    return `
      <div class="list-item reorderable-list-item ${entry.id === state().dungeonId ? "active" : ""}" data-reorder-row data-drop-index="${index}">
        ${renderDragHandle(id, "dungeon", dungeons.length)}
        <button class="list-item-select" id="dungeon-${id}" data-dungeon="${id}"><strong>${escapeHtml(entry.name)}</strong></button>
      </div>`;
  }).join("");
  byId("dungeons").innerHTML = dungeonRows || '<p class="empty">簡易ダンジョンはありません。</p>';
  if (!d) { byId("workspace").innerHTML = '<p class="empty">ダンジョンを選択してください。</p>'; return; }
  const stepRows = d.steps.map((entry, index) => {
    const id = escapeHtml(entry.id);
    const selected = entry.id === state().stepId;
    return `${renderDropZone(index)}
      <article class="command step ${selected ? "active" : ""}" data-reorder-row>
        ${renderDragHandle(id, "step", d.steps.length)}
        <button class="step-title" id="step-${id}" data-step="${id}">${stepLabel(ranges[index])}. ${labels[entry.type]} <span class="muted">${escapeHtml(summary(entry, d.steps, ranges))}</span></button>
        <div class="toolbar"><button class="danger icon" data-action="delete-step" data-id="${id}">削除</button></div>
        ${selected ? `<div class="step-detail">${detail(entry, d.steps, ranges)}</div>` : ""}
      </article>`;
  }).join("");
  byId("workspace").innerHTML = `<div class="heading"><h2>入口から最奥部まで</h2><button data-action="delete-dungeon" class="danger">ダンジョンを削除</button></div>
    <div class="event-meta">
      <label>ダンジョン名<input data-field="name" maxlength="24" value="${escapeHtml(d.name)}"></label>
      ${selectField("bgm_id","探索中のBGM",catalogs.bgm_ids.map((key)=>[key,key]),d.bgm_id)}
      ${backgroundField(d)}
      <span class="source-id full">ID: ${escapeHtml(d.id)}</span>
    </div>
    <div class="add-step"><span>選択行の後に追加：</span><button data-add="random_encounter">＋ ランダム戦闘</button><button data-add="chaos_cave">＋ 混沌の洞窟</button><button data-add="treasure">＋ 宝箱</button><button data-add="event_battle">＋ イベント戦闘</button><button data-add="healing_spring">＋ 回復の泉</button><button data-add="simple_event">＋ 簡易イベント</button><button data-add="warp">＋ ワープ</button><button data-add="dead_end">＋ 行き止まり</button></div>
    <div data-reorder-list="step">${stepRows ? stepRows + renderDropZone(d.steps.length) : '<p class="empty">戦闘や宝箱を追加してください。</p>'}</div>`;
}

function showIssues(issues) {
  issueCount = issues.length;
  if (history) updateSaveStatus();
  byId("issue-count").textContent = String(issueCount);
  byId("issues").replaceChildren(...issues.map((issue) => {
    const item = document.createElement("div");
    item.className = "issue error";
    const message = document.createElement("p");
    message.textContent = issue.message;
    item.append(message);
    return item;
  }));
  if (!issues.length) byId("issues").innerHTML = '<div class="empty">問題はありません。</div>';
}
function changed(edit, rebuild = true) {
  history.change(edit);
  render(rebuild);
  const revision = ++validationRevision;
  clearTimeout(validationTimer);
  validationTimer = setTimeout(async () => {
    try { const result = await api("validate", clone(state().data)); if (revision === validationRevision) showIssues(result.diagnostics); }
    catch (error) { if (revision === validationRevision) showIssues([{message:error.message}]); }
  }, 200);
}
async function save() {
  if (!history || saving) return false;
  const submitted = clone(state().data);
  const revision = ++validationRevision;
  clearTimeout(validationTimer);
  saving = true; render();
  try {
    const result = await api("save", submitted);
    if (revision === validationRevision) showIssues(result.diagnostics);
    if (result.saved) history.markSaved(submitted);
    return result.saved;
  } catch (error) { showIssues([{message:error.message}]); return false; }
  finally { saving = false; render(); }
}

document.addEventListener("click", (event) => {
  const target = event.target.closest("button,a");
  if (!target || target.disabled) return;
  if (target.dataset.editorLink || target.dataset.playthroughTab) {
    event.preventDefault();
    if (!history?.dirty) location.assign(target.href);
    else { navigationUrl = target.href; byId("unsaved-navigation-dialog").showModal(); }
    return;
  }
  if (target.dataset.navigationChoice) {
    void (async () => {
      const action = target.dataset.navigationChoice;
      const dialog = byId("unsaved-navigation-dialog");
      const url = navigationUrl;
      if (action === "save" && !await save()) return;
      if (!dialog.open || navigationUrl !== url) return;
      dialog.close();
      if (action === "discard") history.markSaved(state().data);
      if (action !== "cancel") location.assign(url);
    })();
    return;
  }
  if (!history || saving) return;
  if (target.id === "save") { void save(); return; }
  if (target.id === "undo" || target.id === "redo") { history[target.id](); changed(() => {}); return; }
  if (target.dataset.dungeon) { state().dungeonId = target.dataset.dungeon; state().stepId = null; render(); return; }
  if (target.dataset.step) { state().stepId = target.dataset.step; render(); return; }
  if (target.id === "add-dungeon") {
    changed((value) => { const id = newId("dungeon"); value.data.dungeons.push({id,name:"新しいダンジョン",bgm_id:catalogs.bgm_ids.includes("da3-dungeon1") ? "da3-dungeon1" : catalogs.bgm_ids[0] || "",steps:[]}); value.dungeonId = id; value.stepId = null; }); return;
  }
  if (target.dataset.add) {
    changed((value) => { const d = dungeon(); const index = d.steps.findIndex((entry) => entry.id === value.stepId); value.stepId = addStep(d,target.dataset.add,catalogs,index < 0 ? d.steps.length : index + 1).id; }); return;
  }
  const action = target.dataset.action;
  if (action === "delete-dungeon") {
    if (!confirm("このダンジョンを削除しますか？")) return;
    changed((value) => { value.data.dungeons = value.data.dungeons.filter((entry) => entry.id !== value.dungeonId); value.dungeonId = value.data.dungeons[0]?.id ?? null; value.stepId = null; });
  } else if (action === "delete-step") {
    changed((value) => { const d = dungeon(); const index = d.steps.findIndex((entry) => entry.id === target.dataset.id); d.steps.splice(index,1); value.stepId = d.steps[Math.min(index,d.steps.length-1)]?.id ?? null; });
  }
});

function reorderEntries(list) {
  return list.dataset.reorderList === "dungeon" ? state().data.dungeons : dungeon().steps;
}

function clearListDrag() {
  if (!listDrag) return;
  const { list, row, zone } = listDrag;
  listDrag = null;
  list.classList.remove("list-item-dragging");
  row.classList.remove("dragging");
  zone?.classList.remove("drop-target");
}

document.addEventListener("dragstart", (event) => {
  const handle = event.target.closest("[data-drag-id]");
  if (!handle?.draggable || saving || !event.dataTransfer) return;
  const row = handle.closest("[data-reorder-row]");
  const list = row.parentElement;
  clearListDrag();
  listDrag = { list, row, id: handle.dataset.dragId, zone: null };
  event.dataTransfer.effectAllowed = "move";
  event.dataTransfer.setData("text/plain", listDrag.id);
  row.classList.add("dragging");
  list.classList.add("list-item-dragging");
});
document.addEventListener("dragover", (event) => {
  if (!listDrag) return;
  const zone = event.target.closest("[data-drop-index]");
  // Match the event editor: retain the highlighted insertion point outside its frame.
  if (zone?.parentElement === listDrag.list && zone !== listDrag.zone) {
    listDrag.zone?.classList.remove("drop-target");
    listDrag.zone = zone === listDrag.row ? null : zone;
    listDrag.zone?.classList.add("drop-target");
  }
  if (!listDrag.zone) return;
  event.preventDefault();
  if (event.dataTransfer) event.dataTransfer.dropEffect = "move";
});
document.addEventListener("drop", (event) => {
  if (!listDrag) return;
  const { list, id, row, zone } = listDrag;
  clearListDrag();
  if (!zone) return;
  event.preventDefault();
  const destination = Number(zone.dataset.dropIndex);
  const after = list.dataset.reorderList === "dungeon" && destination > Number(row.dataset.dropIndex);
  changed(() => moveListItem(reorderEntries(list), id, after ? destination + 1 : destination));
});
document.addEventListener("dragend", clearListDrag);

document.addEventListener("change", (event) => {
  if (!history || saving) return;
  const target = event.target;
  pendingEdit = false;
  const field = target.dataset.field;
  if (!field) return;
  changed(() => {
    const d = dungeon(), s = step(), value = target.value;
    if (field === "name" || field === "bgm_id") d[field] = value;
    else if (field === "floor_name") {
      if (value.trim()) s.floor_name = value.trim();
      else delete s.floor_name;
    }
    else if (field === "background_id") setBackground(d, value, catalogs.default_background_id);
    else if (field === "contents_type") s.contents = value === "gold" ? {type:"gold",amount:100} : {type:"item",item_key:catalogs.items[0]?.key || ""};
    else if (field === "count") s.count = Number(value);
    else if (field === "monster_level" && s.type === "chaos_cave") s.monster_level = Number(value);
    else if (field === "escape_disabled") {
      const encounter = s.type === "chaos_cave" ? s : s.encounter;
      encounter.escape_disabled = value === "true";
    } else if (field === "amount") s.contents.amount = Number(value);
    else if (field === "item_key") s.contents.item_key = value;
    else if (field === "battle_id" || field === "event_id") s[field] = value;
    else if (field === "flag_id" && s.type === "event_battle") setBattleFlag(s, value);
    else if (field === "flag_id") s.flag_id = value;
    else if (field === "target_step_id") {
      s.target_step_id = value;
      delete s.target_battle;
    } else if (field === "target_battle") {
      if (Number(value) === 1) delete s.target_battle;
      else s.target_battle = Number(value);
    } else s.encounter[field] = field.startsWith("allow_") ? value === "true" : field === "monster_level" && value !== "dynamic" ? Number(value) : value;
  }, field === "contents_type" || field === "battle_id" || field === "target_step_id");
});
document.addEventListener("input", (event) => {
  if (history && event.target.dataset.field && !saving) { pendingEdit = true; render(false); }
});
document.addEventListener("focusout", () => { if (history && pendingEdit) { pendingEdit = false; render(false); } });
document.addEventListener("keydown", (event) => {
  const handle = event.target.closest("[data-drag-id]");
  if (handle?.draggable && !saving && !listDrag && !event.metaKey && !event.ctrlKey && !event.altKey && !event.shiftKey
      && (event.key === "ArrowUp" || event.key === "ArrowDown")) {
    event.preventDefault();
    const entries = reorderEntries(handle.closest("[data-reorder-list]"));
    const index = entries.findIndex((entry) => entry.id === handle.dataset.dragId);
    const dropIndex = index + (event.key === "ArrowUp" ? -1 : 2);
    if (dropIndex < 0 || dropIndex > entries.length) return;
    changed(() => moveListItem(entries, handle.dataset.dragId, dropIndex));
    byId(handle.id).focus();
    return;
  }
  if (!(event.metaKey || event.ctrlKey) || !history) return;
  const key = event.key.toLowerCase();
  if (key === "s") { event.preventDefault(); document.activeElement?.blur(); void save(); }
  if (key === "z" && !["INPUT","TEXTAREA"].includes(event.target.tagName) && !saving) { event.preventDefault(); history[event.shiftKey ? "redo" : "undo"](); changed(() => {}); }
});
document.addEventListener("contextmenu", (event) => event.preventDefault(), { capture: true });
byId("unsaved-navigation-dialog").addEventListener("close", () => { navigationUrl = null; });
window.addEventListener("beforeunload", (event) => { if (history?.dirty || pendingEdit) { event.preventDefault(); event.returnValue = ""; } });

async function initialize() {
  try {
    // A restarted local server can issue a fresh token to its own editor UI.
    const response = await fetch("api/session-token", {headers:{"X-Dungeon-Editor-Client":"dungeon-editor-ui"}});
    if (response.ok) token = (await response.json()).token;
    const navigation = byId("editor-switch");
    document.querySelectorAll("[data-editor-link], [data-playthrough-tab]").forEach((link) => {
      const url = new URL(`/${link.dataset.editorLink || "playthrough"}/`, location.origin);
      url.searchParams.set("token", token);
      if (link.dataset.playthroughTab) url.searchParams.set("tab", link.dataset.playthroughTab);
      link.href = url.href;
    });
    navigation.hidden = false;
    const payload = await api("document");
    catalogs = payload.catalogs;
    const battles = Array.isArray(catalogs.battles) ? catalogs.battles : [];
    battlesById = new Map(battles.filter((battle) => typeof battle?.battle_id === "string")
      .map((battle) => [battle.battle_id, battle]));
    history = new History(payload.data);
    showIssues(payload.diagnostics);
    render();
  } catch (error) { showIssues([{message:error.message}]); byId("save-state").textContent = "読み込み失敗"; }
}
void initialize();
