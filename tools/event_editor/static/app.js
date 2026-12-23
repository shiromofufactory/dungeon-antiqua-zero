"use strict";

document.addEventListener("contextmenu", (event) => event.preventDefault(), { capture: true });

const CLIENT = "event-editor-ui";
const editorRoute = location.pathname.match(/^\/(tileset|map|event|playthrough)(?:\/|$)/)?.[1] || null;
const isPlaythrough = editorRoute === "playthrough";
const UI_STORAGE_KEY = isPlaythrough ? "da0.playthrough-editor.ui.v1" : "da0.event-editor.ui.v1";
const LIST_TABS = isPlaythrough ? ["menu", "event"] : ["flag", "event", "mission", "message", "battle"];
const FIELD_COMMAND_OPTIONS = [
  ["message", "メッセージを表示"],
  ["set_flag", "フラグを立てる"],
  ["clear_flag", "フラグを消す"],
  ["branch", "条件分岐"],
  ["end_event", "イベント終了"],
  ["switch_event", "別イベントに切り替え"],
  ["join_party", "パーティに加入"],
  ["set_party_member_limit", "パーティの最大人数を変更"],
  ["set_sub_pc_limit", "サブPC加入可能数を変更"],
  ["leave_party", "パーティから離脱"],
  ["leave_all_sub_pcs", "サブPCを全て離脱"],
  ["open_trial_party", "アジトで編成（ドラゴンの試練）"],
  ["set_hideout_eligibility", "アジト編成の可否を変更"],
  ["set_party_departure_lock", "固定編成を変更"],
  ["add_skill", "スキル追加"],
  ["replace_npc_equipment", "NPCの装備を交換する"],
  ["remove_character_equipment", "キャラクタの装備を外す"],
  ["give_item", "アイテムを渡す"],
  ["take_item", "アイテムを減らす"],
  ["recover_party", "パーティ全快（復活含む）"],
  ["recover_party_without_revive", "パーティ全快（復活除く）"],
  ["open_shop", "ショップを開く"],
  ["open_elven_arcanum_merchant", "エルフの秘薬商人"],
  ["start_battle", "イベントバトル開始"],
  ["play_se", "効果音を再生"],
  ["change_bgm", "BGMを変更"],
  ["stop_bgm", "BGM停止"],
  ["reset_game", "ゲームをリセット"],
  ["force_field_move", "フィールドへ強制移動"],
  ["flash_screen", "画面をフラッシュ"],
  ["change_brightness", "画面の明るさを変更"],
  ["shake_screen", "画面を横揺れ"],
  ["wait", "待機"],
  ["move_party", "パーティを移動"],
  ["move_actor", "アクターを移動"],
  ["face_party", "パーティの向きを変更"],
  ["face_actor", "アクターの向きを変更"],
];
const SIMPLE_EXCLUDED = ["flash_screen", "change_brightness", "shake_screen", "wait", "move_party", "move_actor", "face_party", "face_actor"];
const COMMAND_OPTIONS = isPlaythrough
  ? [
    ...FIELD_COMMAND_OPTIONS.filter(([key]) => !SIMPLE_EXCLUDED.includes(key)),
    ["set_monster_level", "変動モンスターレベルを変更"],
    ["open_blacksmith", "鍛冶屋【簡易イベント用】"],
    ["choose_facility", "行き先施設を選ぶ"],
  ]
  : FIELD_COMMAND_OPTIONS;
const EVENT_SKILL_CHARACTERS = {Fiora: "フィオラ", Cerion: "セリオン"};
const SPELL_TYPE_LABELS = {mystic: "理術", sacred: "聖術", nether: "冥術"};
const FACILITY_TYPES = {
  recover_party: "救護施設", open_blacksmith: "鍛冶屋", open_shop: "ショップ", open_trial_party: "アジト", open_magic_circle: "魔法陣",
  custom_facility: "任意の施設",
};
const PLAYTHROUGH_START_LOCATION = "fairy_village";

let token = new URLSearchParams(location.search).get("token") || "";
const state = {
  data: null,
  flags: [],
  flagOrigins: {},
  reservedFlags: [],
  messages: [],
  missions: [],
  battles: [],
  selectedBattle: 0,
  selectedMission: 0,
  selectedMenu: 0,
  catalogs: {},
  faceSheet: null,
  diagnostics: [],
  filterText: "",
  selectedFlag: 0,
  selectedReservedFlag: null,
  selectedEvent: 0,
  collapsedCommands: new WeakSet(),
  selectedMessage: 0,
  mode: isPlaythrough ? "menu" : "event",
  dirty: false,
  saving: false,
  history: [],
  future: [],
  timer: null,
  revision: 0,
  pendingActorEventId: null,
};
let draggedCommand = null;
let draggedListItem = null;
let pendingEditorNavigationUrl = null;
const pendingActorEventDraftId = new URLSearchParams(location.search).get("new_actor_event");
let pendingActorEventDraft = null;
let actorEventReturnMapId = null;

const $ = (id) => document.getElementById(id);
const esc = (value) => String(value ?? "")
  .replaceAll("&", "&amp;")
  .replaceAll("<", "&lt;")
  .replaceAll(">", "&gt;")
  .replaceAll('"', "&quot;");

function loadUiSettings() {
  try {
    const value = JSON.parse(localStorage.getItem(UI_STORAGE_KEY) || "null");
    return value && typeof value === "object" ? value : {};
  } catch (_error) {
    return {};
  }
}

function saveUiSettings() {
  if (!state.data) return;
  try {
    localStorage.setItem(UI_STORAGE_KEY, JSON.stringify({
      listTab: state.mode,
    }));
  } catch (_error) {}
}

function editorApiPath(path) {
  return editorRoute ? `/${editorRoute}${path}` : path;
}

function editorUrl(editor, parameters = {}) {
  if (!editorRoute) return null;
  const url = new URL(`/${editor}/`, location.origin);
  url.searchParams.set("token", token);
  for (const [key, value] of Object.entries(parameters)) {
    if (value) url.searchParams.set(key, value);
  }
  return url.href;
}

function faceSheetUrl() {
  const url = new URL(editorApiPath("/api/face-sheet"), location.origin);
  url.searchParams.set("token", token);
  return url.href;
}

function configureEditorNavigation() {
  const navigation = $("editor-switch");
  if (!navigation || !editorRoute) return;
  navigation.hidden = false;
  navigation.querySelectorAll("[data-editor-link]").forEach((link) => {
    if (isPlaythrough) {
      if (link.dataset.editorLink === editorRoute) link.setAttribute("aria-current", "page");
      else link.removeAttribute("aria-current");
    }
    link.href = editorUrl(link.dataset.editorLink, {
      map: pendingActorEventDraft?.data?.map_id || actorEventReturnMapId,
    });
  });
  if (isPlaythrough) {
    const dungeonTab = $("playthrough-dungeon-tab");
    dungeonTab.href = editorUrl("playthrough/dungeon");
    dungeonTab.hidden = false;
  }
}

function loadPendingActorEventDraft() {
  if (!pendingActorEventDraftId) return null;
  try {
    const value = JSON.parse(sessionStorage.getItem(`da0.pending-actor-event:${pendingActorEventDraftId}`) || "null");
    return value && typeof value === "object" ? value : null;
  } catch (_error) {
    return null;
  }
}

async function mapApi(path, options = {}, retry = true) {
  const response = await fetch(`/map${path}`, {
    ...options,
    headers: {
      "Content-Type": "application/json",
      "X-Map-Editor-Token": token,
      ...(options.headers || {}),
    },
  });
  if (response.status === 403 && retry && await renew()) {
    return mapApi(path, options, false);
  }
  const value = await response.json();
  if (!response.ok) throw new Error(value.error || `HTTP ${response.status}`);
  return value;
}

async function savePendingActorEventLink() {
  if (!pendingActorEventDraft || !pendingActorEventDraftId) return null;
  const eventId = state.pendingActorEventId;
  const eventExists = state.data.events.some((event) => event.id === eventId);
  if (!eventId || !eventExists) {
    throw new Error("actorへ紐づける新規イベントがありません。");
  }
  const mapData = JSON.parse(JSON.stringify(pendingActorEventDraft.data));
  const actorId = pendingActorEventDraft.actor_id;
  const actorExists = mapData.actors?.some((actor) => actor.id === actorId);
  const trigger = mapData.event_triggers?.find(
    (item) => item.anchor?.kind === "actor" && item.anchor.actor_id === actorId,
  );
  if (!actorExists || !trigger) {
    throw new Error("紐づけ先のactorまたはtriggerが見つかりません。");
  }
  trigger.event_id = eventId;
  const result = await mapApi("/api/save", {
    method: "POST",
    body: JSON.stringify({
      data: mapData,
      site_names_ja: pendingActorEventDraft.site_names_ja,
    }),
  });
  if (!result.saved) {
    const reason = result.diagnostics?.find((item) => item.severity === "error")?.message;
    throw new Error(reason || "actorへのイベント紐づけを保存できませんでした。");
  }
  sessionStorage.removeItem(`da0.pending-actor-event:${pendingActorEventDraftId}`);
  actorEventReturnMapId = mapData.map_id;
  pendingActorEventDraft = null;
  state.pendingActorEventId = null;
  return {mapId: mapData.map_id, actorId};
}

function navigateToEditor(url) {
  if (!url) return;
  if (!state.dirty) {
    location.assign(url);
    return;
  }
  pendingEditorNavigationUrl = url;
  $("unsaved-navigation-dialog").showModal();
}

function guardEditorNavigation(event) {
  const link = event.target.closest("a[href]");
  if (!link || !state.dirty) return;
  event.preventDefault();
  navigateToEditor(link.href);
}

function closeNavigationDialog() {
  pendingEditorNavigationUrl = null;
  $("unsaved-navigation-dialog").close();
}

function discardPendingActorEventDraft() {
  if (!pendingActorEventDraftId) return;
  sessionStorage.removeItem(`da0.pending-actor-event:${pendingActorEventDraftId}`);
  pendingActorEventDraft = null;
  state.pendingActorEventId = null;
}

async function handleNavigationChoice(choice) {
  const url = pendingEditorNavigationUrl;
  if (!url || choice === "cancel") {
    closeNavigationDialog();
    return;
  }
  if (choice === "discard") {
    discardPendingActorEventDraft();
    state.dirty = false;
    location.assign(url);
    return;
  }
  const buttons = $("unsaved-navigation-dialog").querySelectorAll("button");
  buttons.forEach((button) => { button.disabled = true; });
  const saved = await save();
  buttons.forEach((button) => { button.disabled = false; });
  if (saved) location.assign(url);
}

async function renew() {
  const response = await fetch(editorApiPath("/api/session-token"), {
    headers: {"X-Event-Editor-Client": CLIENT},
  });
  if (!response.ok) return false;
  token = (await response.json()).token;
  const url = new URL(location.href);
  url.searchParams.set("token", token);
  history.replaceState(null, "", url);
  configureEditorNavigation();
  return true;
}

async function api(path, options = {}, retry = true) {
  const response = await fetch(editorApiPath(path), {
    ...options,
    headers: {
      "Content-Type": "application/json",
      "X-Event-Editor-Token": token,
      ...(options.headers || {}),
    },
  });
  if (response.status === 403 && retry && await renew()) {
    return api(path, options, false);
  }
  const value = await response.json();
  if (!response.ok) throw new Error(value.error || `HTTP ${response.status}`);
  return value;
}

function toast(message) {
  const node = $("toast");
  node.textContent = message;
  node.classList.add("visible");
  clearTimeout(toast.timer);
  toast.timer = setTimeout(() => node.classList.remove("visible"), 2400);
}

function isCommandGroup(command) {
  return command.command === "branch" || command.command === "message"
    || (isPlaythrough && command.command === "choose_facility");
}

function commandGroups(commands = []) {
  const groups = [];
  for (const command of commands) {
    if (isCommandGroup(command)) groups.push(command);
    if (command.command === "branch") {
      groups.push(...commandGroups(command.then), ...commandGroups(command.else));
    }
  }
  return groups;
}

function snapshot() {
  // Undo/Redo recreates command objects. Keep their view state outside the event data.
  const groups = state.data.events.flatMap((event) => commandGroups(event.commands));
  return JSON.stringify({
    data: state.data,
    collapsedGroups: groups.flatMap((command, index) => state.collapsedCommands.has(command) ? [index] : []),
    flags: state.flags,
    flagOrigins: state.flagOrigins,
    messages: state.messages,
    missions: state.missions,
    battles: state.battles,
    selectedBattle: state.selectedBattle,
    selectedMission: state.selectedMission,
    selectedMenu: state.selectedMenu,
    selectedFlag: state.selectedFlag,
    selectedReservedFlag: state.selectedReservedFlag,
    selectedEvent: state.selectedEvent,
    selectedMessage: state.selectedMessage,
    mode: state.mode,
    pendingActorEventId: state.pendingActorEventId,
  });
}

function begin() {
  state.history.push(snapshot());
  if (state.history.length > 100) state.history.shift();
  state.future = [];
}

function commit(change) {
  begin();
  change();
  state.dirty = true;
  normalize();
  render();
  schedule();
}

function restore(value) {
  const restored = JSON.parse(value);
  state.data = restored.data;
  const groups = state.data.events.flatMap((event) => commandGroups(event.commands));
  state.collapsedCommands = new WeakSet(restored.collapsedGroups.map((index) => groups[index]));
  state.flags = restored.flags;
  state.flagOrigins = restored.flagOrigins || {};
  state.messages = restored.messages;
  state.missions = restored.missions || [];
  state.battles = restored.battles || [];
  state.selectedBattle = restored.selectedBattle || 0;
  state.selectedMission = restored.selectedMission || 0;
  state.selectedMenu = restored.selectedMenu || 0;
  state.selectedFlag = restored.selectedFlag || 0;
  state.selectedReservedFlag = restored.selectedReservedFlag || null;
  state.selectedEvent = restored.selectedEvent;
  state.selectedMessage = restored.selectedMessage;
  state.mode = restored.mode;
  state.pendingActorEventId = restored.pendingActorEventId || null;
  normalize();
  state.dirty = true;
  render();
  schedule(0);
}

function undo() {
  if (state.saving || !state.history.length) return;
  state.future.push(snapshot());
  restore(state.history.pop());
}

function redo() {
  if (state.saving || !state.future.length) return;
  state.history.push(snapshot());
  restore(state.future.pop());
}

function normalize() {
  if (!state.data || typeof state.data !== "object" || Array.isArray(state.data)) {
    state.data = {format_version: 1, events: []};
  }
  if (!Array.isArray(state.battles)) state.battles = [];
  state.selectedBattle = Math.max(0, Math.min(state.selectedBattle || 0, state.battles.length - 1));
  if (!Array.isArray(state.missions)) state.missions = [];
  state.selectedMission = Math.max(0, Math.min(state.selectedMission, state.missions.length - 1));
  if (!Array.isArray(state.flags)) state.flags = [];
  state.selectedFlag = Math.max(0, Math.min(state.selectedFlag || 0, state.flags.length - 1));
  if (!Array.isArray(state.data.events)) state.data.events = [];
  if (isPlaythrough) {
    if (!Array.isArray(state.data.menu)) state.data.menu = [];
    state.selectedMenu = Math.max(0, Math.min(state.selectedMenu, state.data.menu.length - 1));
  }
  if (!Array.isArray(state.messages)) state.messages = [];
  if (!LIST_TABS.includes(state.mode)) state.mode = isPlaythrough ? "menu" : "event";
  state.selectedEvent = Math.max(
    0,
    Math.min(state.selectedEvent, state.data.events.length - 1),
  );
  state.selectedMessage = Math.max(
    0,
    Math.min(state.selectedMessage, state.messages.length - 1),
  );
  for (const event of state.data.events) {
    if (!Array.isArray(event.commands)) event.commands = [];
  }
}

function currentBattle() {
  return state.battles?.[state.selectedBattle] || null;
}

function currentMenuEntry() {
  return state.data.menu?.[state.selectedMenu] || null;
}

function menuTargets(type) {
  return type === "dungeon" ? state.catalogs.dungeons || [] : state.data.events;
}

function battleIds() {
  return (state.battles || []).map((battle) => battle.battle_id).filter(Boolean).sort();
}

function currentFlag() {
  return state.flags[state.selectedFlag] || null;
}

function changeFlagId(input) {
  const flag = currentFlag();
  const oldId = flag.flag_id;
  const newId = input.value.trim();
  if (oldId === newId) {
    input.value = oldId;
    return;
  }
  if (!/^[a-z][a-z0-9_]*(?:\.[a-z][a-z0-9_]*)*$/.test(newId)
    || fullFlags([...state.flags, ...state.reservedFlags]).includes(newId)) {
    input.value = oldId;
    toast("未使用の有効なフラグIDを入力してください。");
    return;
  }
  commit(() => {
    if (Object.hasOwn(state.flagOrigins, oldId)) {
      state.flagOrigins[newId] = state.flagOrigins[oldId];
      delete state.flagOrigins[oldId];
    }
    flag.flag_id = newId;
    const pending = [state.data, state.missions];
    while (pending.length) {
      const value = pending.pop();
      if (!value || typeof value !== "object") continue;
      if (value.flag_id === oldId) value.flag_id = newId;
      for (const child of Object.values(value)) pending.push(child);
    }
  });
}

function currentEvent() {
  return state.data.events[state.selectedEvent] || null;
}

function currentMission() {
  return state.missions[state.selectedMission] || null;
}

function currentMessage() {
  return state.messages[state.selectedMessage] || null;
}

function fullFlags(records = state.flags) {
  if (!Array.isArray(records)) return [];
  return records
    .filter((item) => item && typeof item.flag_id === "string")
    .map((item) => item.flag_id)
    .sort();
}

function messageIds() {
  return state.messages
    .filter((item) => item && typeof item.message_id === "string")
    .map((item) => item.message_id)
    .sort();
}

function messageRows(command) {
  if (!command.message_ids) return [command];
  return command.message_ids.map((entry) => typeof entry === "string" ? {message_id: entry} : entry);
}

function saveMessageRows(command, rows) {
  const entries = rows.map(({message_id, if_member}) =>
    if_member === undefined ? message_id : {message_id, if_member});
  delete command.message_id;
  delete command.message_ids;
  delete command.if_member;
  if (entries.length > 1) command.message_ids = entries;
  else if (typeof entries[0] === "string") command.message_id = entries[0];
  else Object.assign(command, entries[0]);
}

function messageSpeaker(id) {
  return state.messages.find((item) => item.message_id === id)?.portrait_character_key || "";
}

function renderMessageMember(row, owner) {
  const enabled = Object.hasOwn(row, "if_member");
  return `<label class="message-member-toggle">
    <input type="checkbox" ${owner} data-command-field="skip_absent" ${enabled ? "checked" : ""}>
    特定キャラがいるときのみ
  </label>` + (enabled
    ? field("対象", `<select ${owner} data-command-field="if_member">${options(state.catalogs.character_keys || [], row.if_member)}</select>`)
    : "");
}

function renderMessageSequence(command, path) {
  const entries = messageRows(command);
  const choices = messageIds();
  const rows = entries.map((row, index) => {
    const id = row.message_id;
    const owner = `data-command-path="${esc(path)}" data-index="${index}"`;
    return `<div class="message-entry">
      <div class="command-controls">
        ${field(`メッセージID ${index + 1}`, `<select ${owner} data-command-field="message_id">${options(choices, id)}</select>`)}
        ${entries.length > 1 ? `
          <button data-action="move-line" ${owner} data-offset="-1" ${index === 0 ? "disabled" : ""}>↑</button>
          <button data-action="move-line" ${owner} data-offset="1" ${index === entries.length - 1 ? "disabled" : ""}>↓</button>
          <button class="danger" data-action="delete-line" ${owner}>行削除</button>` : ""}
      </div>
      <div class="command-controls">${renderMessageMember(row, owner)}</div>
      ${renderMessagePreview(id)}
    </div>`;
  });
  return `<div class="message-sequence">${rows.join("")}
    <button data-action="add-line" data-command-path="${esc(path)}">＋ メッセージを追加</button>
  </div>`;
}

function renderMessagePreview(messageId) {
  const message = state.messages.find((item) => item?.message_id === messageId);
  let content = '<p class="message-preview-status">メッセージを選択してください。</p>';
  let modifier = " empty";
  if (messageId && !message) {
    content = '<p class="message-preview-status">メッセージが見つかりません。</p>';
    modifier = " missing";
  } else if (message) {
    const lines = Array.isArray(message.text_ja)
      ? message.text_ja.filter((line) => typeof line === "string")
      : [];
    if (lines.some((line) => line.trim())) {
      content = lines.slice(0, 2).map((line) => `<p>${line.trim() ? esc(line) : "<br>"}</p>`).join("");
      modifier = "";
    } else {
      content = '<p class="message-preview-status">日本語は未入力です。</p>';
    }
    const face = renderFacePreview(message, 1);
    if (face) content = `<div class="message-with-face">${face}<div>${content}</div></div>`;
  }
  return `<div class="message-preview${modifier}" data-message-preview aria-live="polite">${content}</div>`;
}

function messagePortraitPosition(message) {
  if (Number.isInteger(message.portrait_x) && Number.isInteger(message.portrait_y)) {
    return {x: message.portrait_x, y: message.portrait_y, characterKey: null};
  }
  const characterKey = message.portrait_character_key;
  const face = state.faceSheet?.character_faces?.find(
    (item) => item.character_key === characterKey,
  );
  return face ? {x: face.x, y: face.y, characterKey} : null;
}

function renderFacePicker(message) {
  const sheet = state.faceSheet;
  if (!sheet || !sheet.width || !sheet.height || !sheet.face_size) {
    return '<div class="empty">顔画像を読み込めません。</div>';
  }
  const selected = messagePortraitPosition(message);
  const columns = Math.floor(sheet.width / sheet.face_size);
  const rows = Math.floor(sheet.height / sheet.face_size);
  const cells = [];
  for (let row = 0; row < rows; row += 1) {
    for (let column = 0; column < columns; column += 1) {
      const x = column * sheet.face_size;
      const y = row * sheet.face_size;
      const character = sheet.character_faces?.find(
        (item) => item.x === x && item.y === y,
      );
      const isSelected = selected?.x === x && selected?.y === y;
      const label = character
        ? `${character.character_key}（${x}, ${y}）`
        : `顔（${x}, ${y}）`;
      cells.push(`<button type="button" class="face-cell${isSelected ? " selected" : ""}" data-action="select-message-face" data-face-x="${x}" data-face-y="${y}" aria-label="${esc(label)}" title="${esc(label)}" aria-pressed="${isSelected}"></button>`);
    }
  }
  const scale = 2;
  return `<div class="face-picker">
    <div class="face-picker-toolbar"><button type="button" class="${selected ? "" : "selected"}" data-action="select-message-face" data-face-none="true" aria-pressed="${!selected}">顔なし</button></div>
    <div class="face-sheet" style="width:${sheet.width * scale}px;height:${sheet.height * scale}px;--face-columns:${columns};--face-rows:${rows};--face-cell:${sheet.face_size * scale}px">
      <img src="${esc(faceSheetUrl())}" width="${sheet.width * scale}" height="${sheet.height * scale}" alt="faces.png 顔一覧">
      <div class="face-grid">${cells.join("")}</div>
    </div>
  </div>`;
}

function renderFacePreview(message, scale) {
  if (!state.faceSheet?.width || !state.faceSheet.height) return "";
  const selected = messagePortraitPosition(message);
  return selected
    ? `<span class="selected-face-preview" role="img" aria-label="選択中の顔" style="background-image:url('${esc(faceSheetUrl())}');background-position:-${selected.x * scale}px -${selected.y * scale}px;background-size:${state.faceSheet.width * scale}px ${state.faceSheet.height * scale}px"></span>`
    : "";
}

function renderFacePickerControl(message) {
  const preview = renderFacePreview(message, 2);
  return `<div class="face-picker-control"><button type="button" data-action="open-face-picker">顔を選択</button>${preview}</div>`;
}

function noteSummary(note) {
  const characters = Array.from((note || "").replace(/\s+/g, " ").trim());
  return characters.slice(0, 20).join("") + (characters.length > 20 ? "…" : "");
}

function flagOptions(selected, {clearableOnly = false} = {}) {
  const reservedFlags = clearableOnly
    ? state.reservedFlags.filter((flag) => flag.clearable !== false)
    : state.reservedFlags;
  const records = [...state.flags, ...reservedFlags];
  return options(fullFlags(records), selected, "選択してください", (id) => {
    const summary = noteSummary(records.find((flag) => flag.flag_id === id)?.note);
    const label = state.reservedFlags.some((flag) => flag.flag_id === id) ? `${id}（予約済み）` : id;
    return summary ? `${label} — ${summary}` : label;
  });
}

function eventTargetOptions(selected) {
  const labels = new Map();
  for (const event of state.data.events) {
    if (event === currentEvent() || !event.id) continue;
    const title = isPlaythrough ? event.name : noteSummary(event.note);
    labels.set(event.id, title ? `${title}（${event.id}）` : event.id);
  }
  return options([...labels.keys()], selected, isPlaythrough ? "簡易イベントを選択" : "イベントを選択",
    (id) => labels.get(id) || id);
}

function options(values, selected, empty = "選択してください", label = (value) => value) {
  const all = [...values];
  if (selected && !all.includes(selected)) all.push(selected);
  return `<option value="" ${selected ? "" : "selected"}>${empty}</option>`
    + all.map((value) => `<option value="${esc(value)}" ${value === selected ? "selected" : ""}>${esc(label(value))}${values.includes(value) ? "" : "（不明）"}</option>`).join("");
}

function filteredList(kind, items = listForKind(kind)) {
  const fieldName = kind === "battle" ? "battle_id" : kind === "flag" ? "flag_id" : kind === "message" ? "message_id" : "id";
  const query = (state.filterText || "").trim().toLowerCase();
  return items
    .map((item, index) => ({item, index}))
    .filter(({item}) => String(item[fieldName] || "").toLowerCase().includes(query));
}

function emptyListMessage(rows, emptyLabel) {
  return rows.length
    ? ""
    : `<div class="empty">${state.filterText?.trim() ? "一致するIDはありません。" : emptyLabel}</div>`;
}

function setIdFilter(value) {
  state.filterText = value;
  clearListItemDrag();
  renderLists();
}

function eventIdPrefix() {
  const map = pendingActorEventDraft?.data;
  if (map) return map.area_parent_id || map.map_id;
  return currentEvent()?.id.split(".")[0] || "common";
}

function canSave() {
  return !state.saving && Boolean(state.data) && (state.dirty || state.diagnostics.some((item) => item.severity === "error"));
}

function updateStatus() {
  const errors = state.diagnostics.some((item) => item.severity === "error");
  const node = $("save-state");
  node.className = `pill ${errors ? "error" : state.dirty ? "dirty" : "saved"}`;
  const status = state.dirty ? "未保存" : "保存済み";
  node.textContent = state.saving ? "保存中" : errors ? `${status}（エラーあり）` : status;
  $("save").disabled = !canSave();
  $("undo").disabled = state.saving || !state.history.length;
  $("redo").disabled = state.saving || !state.future.length;
}

function listForKind(kind) {
  if (kind === "battle") return state.battles || [];
  if (kind === "flag") return state.flags;
  if (kind === "event") return state.data.events;
  if (kind === "message") return state.messages;
  if (kind === "mission") return state.missions;
  if (kind === "menu") return state.data.menu;
  return null;
}

function insertListItem(kind, item) {
  const items = listForKind(kind);
  const selectionKey = `selected${kind[0].toUpperCase()}${kind.slice(1)}`;
  const selectedIndex = state[selectionKey];
  const insertionIndex = Number.isInteger(selectedIndex) && selectedIndex >= 0 && selectedIndex < items.length
    ? selectedIndex + 1 : items.length;
  items.splice(insertionIndex, 0, item);
  const fieldName = kind === "battle" ? "battle_id" : kind === "flag" ? "flag_id" : kind === "message" ? "message_id" : "id";
  if (!String(item[fieldName] || "").toLowerCase().includes((state.filterText || "").trim().toLowerCase())) {
    state.filterText = "";
  }
  state[selectionKey] = insertionIndex;
}

function moveListItem(kind, sourceIndex, targetIndex) {
  const items = listForKind(kind);
  if (!items || !items[sourceIndex] || targetIndex < 0 || targetIndex > items.length) {
    return false;
  }
  let insertionIndex = targetIndex;
  if (sourceIndex < insertionIndex) insertionIndex -= 1;
  if (sourceIndex === insertionIndex) return false;

  const selectedBattle = currentBattle();
  const selectedFlag = currentFlag();
  const selectedMission = currentMission();
  const selectedEvent = currentEvent();
  const selectedMessage = currentMessage();
  const selectedMenu = currentMenuEntry();
  commit(() => {
    const [item] = items.splice(sourceIndex, 1);
    items.splice(insertionIndex, 0, item);
    if (selectedBattle) state.selectedBattle = state.battles.indexOf(selectedBattle);
    if (selectedFlag) state.selectedFlag = state.flags.indexOf(selectedFlag);
    if (selectedMission) state.selectedMission = state.missions.indexOf(selectedMission);
    if (selectedEvent) state.selectedEvent = state.data.events.indexOf(selectedEvent);
    if (selectedMessage) state.selectedMessage = state.messages.indexOf(selectedMessage);
    if (selectedMenu) state.selectedMenu = state.data.menu.indexOf(selectedMenu);
  });
  return true;
}

function renderLists() {
  document.querySelectorAll("[data-list-tab]").forEach((button) => {
    button.hidden = !LIST_TABS.includes(button.dataset.listTab);
    const active = button.dataset.listTab === state.mode;
    button.classList.toggle("active", active);
    button.setAttribute("aria-selected", String(active));
  });
  document.querySelectorAll("[data-list-panel]").forEach((panel) => {
    panel.hidden = panel.dataset.listPanel !== state.mode;
  });

  const flags = filteredList("flag");
  const reservedFlags = filteredList("flag", state.reservedFlags);
  const events = filteredList("event");
  const missions = filteredList("mission");
  const messages = filteredList("message");
  $("flags").className = "list";
  $("flags").innerHTML = flags.map(({item: flag, index}) => `
    <div class="list-item reorderable-list-item ${state.mode === "flag" && !state.selectedReservedFlag && index === state.selectedFlag ? "active" : ""}" data-list-drop-kind="flag" data-list-drop-index="${index}">
      <span class="list-drag-handle" draggable="true" role="button" aria-label="${esc(flag.flag_id)}を移動" title="ドラッグして移動" data-list-item-drag data-list-kind="flag" data-index="${index}">⠿</span>
      <button type="button" class="list-item-select" data-action="select-flag" data-index="${index}">
        <strong>${esc(flag.flag_id)}</strong>
        <small>${esc(noteSummary(flag.note) || "メモなし")}</small>
      </button>
    </div>
  `).join("") + (flags.length || !reservedFlags.length ? emptyListMessage(flags, "フラグはありません。") : "")
    + reservedFlags.map(({item: flag}) => `
      <button type="button" class="list-item ${state.selectedReservedFlag === flag.flag_id ? "active" : ""}" data-action="select-reserved-flag" data-flag-id="${esc(flag.flag_id)}">
        <strong>${esc(flag.flag_id)}</strong>
        <small>予約済み · ${esc(noteSummary(flag.note))}</small>
      </button>
    `).join("");

  $("events").className = "list";
  $("events").innerHTML = events.map(({item: event, index}) => `
    <div class="list-item reorderable-list-item ${state.mode === "event" && index === state.selectedEvent ? "active" : ""}" data-list-drop-kind="event" data-list-drop-index="${index}">
      <span class="list-drag-handle" draggable="true" role="button" aria-label="${esc(event.id)}を移動" title="ドラッグして移動" data-list-item-drag data-list-kind="event" data-index="${index}">⠿</span>
      <button type="button" class="list-item-select" data-action="select-event" data-index="${index}">
        <strong>${esc(isPlaythrough ? event.name || event.id : event.id)}</strong>
        ${isPlaythrough ? `<small>${esc(event.id)}</small>` : ""}
        <small>${event.commands?.length || 0} commands${isPlaythrough ? "" : ` · ${esc(event.note || "メモなし")}`}</small>
      </button>
    </div>
  `).join("") + emptyListMessage(events, "イベントはありません。");

  if (isPlaythrough) {
    const rows = filteredList("menu");
    $("menu-items").className = "list";
    $("menu-items").innerHTML = rows.map(({item, index}) => {
      const name = menuTargets(item.type).find((target) => target.id === item.target_id)?.name
        || item.target_id || "行き先未選択";
      return `
      <div class="list-item reorderable-list-item ${state.mode === "menu" && index === state.selectedMenu ? "active" : ""}" data-list-drop-kind="menu" data-list-drop-index="${index}">
        <span class="list-drag-handle" draggable="true" role="button" aria-label="${esc(name)}を移動" data-list-item-drag data-list-kind="menu" data-index="${index}">⠿</span>
        <button type="button" class="list-item-select" data-action="select-menu" data-index="${index}"><strong>${esc(name)}</strong><small>${esc(item.id)} ${esc(state.data.locations?.find((place) => place.id === item.location_id)?.name || "")}</small></button>
      </div>
    `;
    }).join("") + emptyListMessage(rows, "行き先はありません。");
    return;
  }

  if ($("missions")) {
    $("missions").className = "list";
    $("missions").innerHTML = missions.map(({item: mission, index}) => {
      const lines = mission.message?.text_ja;
      const summary = Array.isArray(lines) ? lines.join(" ").trim() : "";
      return `
      <div class="list-item reorderable-list-item ${state.mode === "mission" && index === state.selectedMission ? "active" : ""}" data-list-drop-kind="mission" data-list-drop-index="${index}">
        <span class="list-drag-handle" draggable="true" role="button" aria-label="${esc(mission.id)}を移動" title="ドラッグして表示順を変更" data-list-item-drag data-list-kind="mission" data-index="${index}">⠿</span>
        <button type="button" class="list-item-select" data-action="select-mission" data-index="${index}"><strong>${index + 1}. ${esc(mission.id)}</strong><small>${esc(summary || "日本語未入力")}</small></button>
      </div>
    `;
    }).join("") + emptyListMessage(missions, "ミッションはありません。");
  }

  if ($("battles")) {
    const battles = filteredList("battle");
    $("battles").className = "list";
    $("battles").innerHTML = battles.map(({item: battle, index}) => `
      <div class="list-item reorderable-list-item ${state.mode === "battle" && index === state.selectedBattle ? "active" : ""}" data-list-drop-kind="battle" data-list-drop-index="${index}">
        <span class="list-drag-handle" draggable="true" role="button" aria-label="${esc(battle.battle_id)}を移動" title="ドラッグして移動" data-list-item-drag data-list-kind="battle" data-index="${index}">⠿</span>
        <button type="button" class="list-item-select" data-action="select-battle" data-index="${index}"><strong>${esc(battle.battle_id)}</strong><small>${battle.mode === "knockout" ? "勝ち抜き戦" : `${battle.monster_keys?.length || 0}体`} · ${esc(battle.note || "メモなし")}</small></button>
      </div>`).join("") + emptyListMessage(battles, "イベントバトルはありません。");
  }

  $("messages").className = "list";
  $("messages").innerHTML = messages.map(({item: message, index}) => `
    <div class="list-item reorderable-list-item ${state.mode === "message" && index === state.selectedMessage ? "active" : ""}" data-list-drop-kind="message" data-list-drop-index="${index}">
      <span class="list-drag-handle" draggable="true" role="button" aria-label="${esc(message.message_id)}を移動" title="ドラッグして移動" data-list-item-drag data-list-kind="message" data-index="${index}">⠿</span>
      <button type="button" class="list-item-select" data-action="select-message" data-index="${index}">
        <strong>${esc(message.message_id)}</strong>
        <small>${esc((message.text_ja || [])[0] || "日本語未入力")}</small>
      </button>
    </div>
  `).join("") + emptyListMessage(messages, "メッセージはありません。");
}

function field(label, html, full = false) {
  return `<div class="field ${full ? "full" : ""}"><label>${label}</label>${html}</div>`;
}

function commandAt(path) {
  if (path === "mission") return currentMission();
  if (path === "menu") return currentMenuEntry();
  let commands = currentEvent().commands;
  let command = null;
  const parts = path.split("/").filter(Boolean);
  for (const part of parts) {
    if (/^\d+$/.test(part)) command = commands[Number(part)];
    else commands = command[part];
  }
  return command;
}

function listAt(path) {
  if (!path) return currentEvent().commands;
  const parts = path.split("/").filter(Boolean);
  const branch = parts.pop();
  return commandAt(parts.join("/"))[branch];
}

function commandPath(listPath, index) {
  return listPath ? `${listPath}/${index}` : String(index);
}

function isDescendantList(sourceListPath, sourceIndex, targetListPath) {
  return targetListPath.startsWith(`${commandPath(sourceListPath, sourceIndex)}/`);
}

function moveCommand(sourceListPath, sourceIndex, targetListPath, targetIndex, eventIndex = state.selectedEvent) {
  const source = listAt(sourceListPath);
  const acrossEvents = eventIndex !== state.selectedEvent;
  const target = acrossEvents ? state.data.events[eventIndex].commands : listAt(targetListPath);
  if (!source[sourceIndex] || targetIndex < 0 || targetIndex > target.length) return false;
  if (!acrossEvents && isDescendantList(sourceListPath, sourceIndex, targetListPath)) return false;

  let insertionIndex = targetIndex;
  if (source === target && sourceIndex < insertionIndex) insertionIndex -= 1;
  if (source === target && sourceIndex === insertionIndex) return false;

  commit(() => {
    const [command] = source.splice(sourceIndex, 1);
    target.splice(insertionIndex, 0, command);
    state.selectedEvent = eventIndex;
  });
  if (acrossEvents) {
    document.querySelector(`.command[data-command-path="${insertionIndex}"] > .command-row`)?.scrollIntoView({block: "nearest"});
  }
  return true;
}

function conditionAt(command, path) {
  let value = command;
  for (const part of path.split("/").filter(Boolean)) {
    value = /^\d+$/.test(part) ? value[Number(part)] : value[part];
  }
  return value;
}

function renderCondition(condition, commandPath, path) {
  const type = condition?.type || "flag_set";
  const attr = (name) => `data-cond-command="${commandPath}" data-cond-path="${path}" data-cond-field="${name}"`;
  let fields = "";
  let children = "";
  if (type === "launch_mode") {
    fields = field("起動モード", `<select ${attr("mode")}>${[["normal", "通常モード"], ["exhibition", "試遊版モード"], ["demo", "体験版モード"], ["beta", "βテスト版モード"], ["playthrough", "通しテストモード"]].map(([value, label]) => `<option value="${value}" ${value === condition.mode ? "selected" : ""}>${label}</option>`).join("")}</select>`);
  } else if (type === "flag_set" || type === "flag_not_set") {
    fields = field("フラグ", `<select ${attr("flag_id")}>${flagOptions(condition.flag_id)}</select>`);
  } else if (type === "member_in_party") {
    fields = field("メンバー", `<select ${attr("character_key")}>${options(state.catalogs.character_keys || [], condition.character_key)}</select>`);
  } else if (type === "party_size_below") {
    fields = field("人数（n）", `<input type="number" min="1" step="1" value="${esc(condition.count)}" ${attr("count")}>`);
  } else if (type === "any_member_spell_level_9") {
    fields = field("系統", `<select ${attr("spell_type")}>${options(Object.keys(SPELL_TYPE_LABELS), condition.spell_type, undefined, (value) => SPELL_TYPE_LABELS[value] || value)}</select>`);
  } else if (type === "item_at_least") {
    fields = field("アイテム", `<select ${attr("item_key")}>${options(state.catalogs.item_keys || [], condition.item_key)}</select>`)
      + field("個数", `<input type="number" min="1" value="${Number(condition.quantity) || 1}" ${attr("quantity")}>`);
  } else if (type === "not") {
    children = `<div class="condition-children">${renderCondition(condition.condition, commandPath, `${path}/condition`)}</div>`;
  } else if (type === "all" || type === "any") {
    children = `<div class="condition-children">${(condition.conditions || []).map((child, index) => `
      <div class="condition-child">${renderCondition(child, commandPath, `${path}/conditions/${index}`)}<button class="danger icon" data-action="delete-condition" data-command-path="${commandPath}" data-condition-path="${path}" data-index="${index}">条件を削除</button></div>
    `).join("")}<button class="icon" data-action="add-condition" data-command-path="${commandPath}" data-condition-path="${path}">子条件を追加</button></div>`;
  }
  const types = [
    ["flag_set"], ["flag_not_set"], ["member_in_party"],
    ["party_size_below", "パーティの人数がn人未満"], ["any_member_dead", "誰かが死亡状態のとき"],
    ["any_member_spell_level_9", "呪文レベルが9のメンバーがいる"],
    ["item_at_least"], ["launch_mode", "起動モード"], ["all"], ["any"], ["not"],
  ];
  if (isPlaythrough && state.data.format_version === 2) types.push(["playthrough_location", "現在地・ダンジョンの入場口"]);
  if (type === "playthrough_location") {
    fields = field("地点", `<select ${attr("location_id")}>${locationOptions(condition.location_id)}</select>`);
  }
  const typeOptions = types.map(([value, label = value]) => `<option value="${value}" ${value === type ? "selected" : ""}>${label}</option>`).join("");
  return `<div class="condition">
    <div class="condition-fields">${field("条件", `<select ${attr("type")}>${typeOptions}</select>`)}${fields}</div>
    ${children}
  </div>`;
}

function eventSkillCharacterKeys() {
  return Object.keys(EVENT_SKILL_CHARACTERS).filter((key) => state.catalogs.character_keys?.includes(key));
}

function conditionSummary(condition) {
  switch (condition.type) {
    case "flag_set":
    case "flag_not_set": {
      const flag = state.flags.find((item) => item.flag_id === condition.flag_id)
        || state.reservedFlags.find((item) => item.flag_id === condition.flag_id);
      const name = flag?.note?.trim() || condition.flag_id || "フラグ未選択";
      return `${condition.type === "flag_set" ? "ON" : "OFF"} · ${name}`;
    }
    case "member_in_party": return `${condition.character_key || "メンバー未選択"} がいる`;
    case "party_size_below": return `${condition.count}人未満`;
    case "any_member_dead": return "誰かが死亡";
    case "any_member_spell_level_9": return `${SPELL_TYPE_LABELS[condition.spell_type] || "呪文"}レベル9`;
    case "item_at_least": return `${condition.item_key || "アイテム未選択"} × ${condition.quantity}以上`;
    case "launch_mode": return `起動モード · ${condition.mode}`;
    case "playthrough_location": return `現在地 · ${condition.location_id}`;
    case "not": return `否定（${conditionSummary(condition.condition)}）`;
    case "all":
    case "any": return `${condition.type === "all" ? "すべて" : "いずれか"}（${condition.conditions.map(conditionSummary).join("、")}）`;
    default: return condition.type;
  }
}

function commandSummary(command) {
  if (command.command === "branch") {
    return {
      text: conditionSummary(command.condition),
      count: `THEN ${command.then.length} / ELSE ${command.else.length}`,
    };
  }
  if (command.command === "choose_facility") {
    const facilities = command.facilities || [];
    return {
      text: facilities.map((entry) => entry.name || FACILITY_TYPES[entry.command]).join("、"),
      count: `${facilities.length}件`,
    };
  }
  const rows = messageRows(command);
  const id = rows[0]?.message_id;
  const lines = command.text_ja || state.messages.find((item) => item?.message_id === id)?.text_ja;
  const preview = lines?.find((line) => typeof line === "string" && line.trim()) || id || "未入力";
  return {text: preview, count: rows.length > 1 ? `${rows.length}件` : ""};
}

function renderCommand(command, path, listPath, index) {
  const type = command.command;
  const collapsed = state.collapsedCommands.has(command);
  let fields = "";
  let details = "";
  const attr = (name) => `data-command-path="${path}" data-command-field="${name}"`;
  if (collapsed) {
    const {text, count} = commandSummary(command);
    fields = `<span class="command-summary"><span title="${esc(text)}">${esc(text)}</span>${count ? `<small>${esc(count)}</small>` : ""}</span>`;
  } else if (type === "set_flag" || type === "clear_flag") {
    fields = field("フラグ", `<select ${attr("flag_id")}>${flagOptions(command.flag_id, {clearableOnly: type === "clear_flag"})}</select>`);
  } else if (["join_party", "leave_party", "set_party_departure_lock", "set_hideout_eligibility", "remove_character_equipment"].includes(type)) {
    fields = field("キャラクター", `<select ${attr("character_key")}>${options(state.catalogs.character_keys || [], command.character_key)}</select>`);
    if (type === "set_hideout_eligibility") {
      fields += field("アジト編成可能", `<input type="checkbox" ${attr("eligible")} ${command.eligible === true ? "checked" : ""}>`);
    } else if (type === "set_party_departure_lock") {
      fields += field("固定編成", `<input type="checkbox" ${attr("locked")} ${command.locked === true ? "checked" : ""}>`);
    } else if (type === "join_party" || type === "leave_party") {
      const label = type === "join_party" ? "任意加入" : "任意離脱";
      fields += field(label, `<input type="checkbox" ${attr("optional")} ${command.optional === true ? "checked" : ""}>`);
    }
    if (type === "join_party") {
      fields += field("加入メッセージを表示しない", `<input type="checkbox" ${attr("hide_join_message")} ${command.hide_join_message === true ? "checked" : ""}>`);
    }
    if (type === "join_party" && !isPlaythrough) {
      fields += field("加入上限時のメッセージ", `<select ${attr("limit_message_id")}>${options(messageIds(), command.limit_message_id, "指定なし")}</select>`);
      if (command.limit_message_id) fields += renderMessagePreview(command.limit_message_id);
    }
  } else if (type === "add_skill") {
    fields = field("対象キャラ", `<select ${attr("character_key")}>${options(eventSkillCharacterKeys(), command.character_key, undefined, (key) => EVENT_SKILL_CHARACTERS[key] || key)}</select>`);
  } else if (type === "replace_npc_equipment") {
    const slots = {RIGHT: "右手", LEFT: "左手", HEAD: "頭", BODY: "体", ARM: "腕"};
    const items = state.catalogs.equipment_item_keys_by_slot?.[command.slot] || [];
    fields = field("NPC", `<select ${attr("character_key")}>${options(state.catalogs.npc_keys || [], command.character_key)}</select>`)
      + field("装備部位", `<select ${attr("slot")}>${options(Object.keys(slots), command.slot, undefined, (slot) => slots[slot] || slot)}</select>`)
      + field("交換後の装備", `<select ${attr("item_key")}>${options(items, command.item_key)}</select>`);
  } else if (type === "give_item" || type === "take_item") {
    fields = field("アイテム", `<select ${attr("item_key")}>${options(state.catalogs.item_keys || [], command.item_key)}</select>`)
      + field("個数", `<input type="number" min="1" value="${Number(command.quantity) || 1}" ${attr("quantity")}>`);
    if (type === "give_item") {
      fields += field("入手メッセージを表示", `<input type="checkbox" ${attr("show_message")} ${command.show_message === true ? "checked" : ""}>`);
    }
  } else if (type === "message") {
    const direct = isPlaythrough && Object.hasOwn(command, "text_ja");
    if (isPlaythrough) {
      fields = field("メッセージの種類", `<select data-message-source="${path}">
        <option value="direct" ${direct ? "selected" : ""}>直接入力</option>
        <option value="shared" ${direct ? "" : "selected"}>本編メッセージ</option>
      </select>`);
    }
    fields += direct
      ? field("日本語本文", `<textarea rows="4" ${attr("text_ja")}>${esc((command.text_ja || []).join("\n"))}</textarea>`)
        + renderMessageMember(command, `data-command-path="${esc(path)}"`)
      : renderMessageSequence(command, path);
  } else if (type === "set_monster_level") {
    fields = field("レベル（2〜9）", `<input type="number" min="2" max="9" value="${esc(command.level)}" ${attr("level")}>`);
  } else if (type === "set_party_member_limit") {
    fields = field("最大人数（1〜6）", `<input type="number" min="1" max="6" value="${esc(command.limit)}" ${attr("limit")}>`);
  } else if (type === "set_sub_pc_limit") {
    const deltas = [-3, -2, -1, 0, 1, 2, 3].map((delta) => {
      const label = delta === 0 ? "±0" : delta > 0 ? `+${delta}` : String(delta);
      return `<option value="${delta}" ${command.delta === delta ? "selected" : ""}>${label}</option>`;
    });
    fields = field("増減（人）", `<select ${attr("delta")}>${deltas.join("")}</select>`);
  } else if (type === "play_se") {
    fields = field("SE", `<select ${attr("se_id")}>${options(state.catalogs.se_ids || [], command.se_id)}</select>`);
  } else if (type === "change_bgm") {
    fields = field("BGM", `<select ${attr("bgm_id")}>${options(state.catalogs.bgm_ids || [], command.bgm_id)}</select>`);
  } else if (type === "flash_screen") {
    fields = field("色", `<select ${attr("color")}>${options(["white"], command.color)}</select>`);
  } else if (type === "change_brightness") {
    fields = field("明るさ", `<select ${attr("percent")}>${[0, 25, 50, 75, 100].map((value) => `<option value="${value}" ${command.percent === value ? "selected" : ""}>${value}%</option>`).join("")}</select>`);
  } else if (type === "wait" || type === "shake_screen") {
    const label = type === "wait" ? "待機時間" : "振動時間";
    fields = field(`${label}（フレーム）`, `<input type="number" min="6" step="6" value="${Number(command.frames) || 6}" ${attr("frames")}>`);
  } else if (type === "open_shop") {
    fields = field("ショップID", `<select ${attr("shop_key")}>${options(state.catalogs.shop_keys || [], command.shop_key)}</select>`);
  } else if (type === "recover_party") {
    fields = field("救護施設と同じ回復メッセージを表示", `<input type="checkbox" ${attr("show_message")} ${command.show_message === true ? "checked" : ""}>`);
  } else if (type === "choose_facility" && isPlaythrough) {
    details = renderFacilities(command, path);
  } else if (type === "force_field_move" && isPlaythrough && state.data.format_version === 2) {
    fields = field("帰着地点", `<select ${attr("location_id")}>${locationOptions(command.location_id, "入場口・現在地")}</select>`);
  } else if (type === "force_field_move" && !isPlaythrough) {
    const maps = state.catalogs.map_arrival_ids || {};
    const mapIds = Object.keys(maps).filter((id) => maps[id].length);
    const arrivals = Object.hasOwn(maps, command.map_id) ? maps[command.map_id] : [];
    fields = field("マップ", `<select ${attr("map_id")}>${options(mapIds, command.map_id)}</select>`)
      + field("到着地点", `<select ${attr("arrival_id")}>${options(arrivals, command.arrival_id)}</select>`);
  } else if (type === "switch_event") {
    fields = field("切り替え先", `<select ${attr("event_id")}>${eventTargetOptions(command.event_id)}</select>`);
  } else if (type === "start_battle") {
    const notes = new Map(state.battles.map(({battle_id, note}) => [
      battle_id, typeof note === "string" ? note.trim() : "",
    ]));
    const label = (id) => notes.get(id) || id;
    const ids = battleIds().sort((left, right) => label(left).localeCompare(label(right), "ja", { numeric: true }));
    const choices = options(ids, command.battle_id, "選択してください", label);
    fields = field("イベントバトル", `<select ${attr("battle_id")}>${choices}</select>`);
  } else if (["move_party", "move_actor", "face_party", "face_actor"].includes(type)) {
    fields = (type.endsWith("_actor") ? field("actor ID", `<select ${attr("actor_id")}>${options(state.catalogs.actor_ids || [], command.actor_id)}</select>`) : "")
      + field("方向", `<select ${attr("direction")}>${options(["up", "right", "down", "left"], command.direction)}</select>`);
    if (type.startsWith("move_")) {
      fields += field("歩数", `<input type="number" min="1" max="255" value="${Number(command.steps) || 1}" ${attr("steps")}>`);
    }
  } else if (type === "branch") {
    details = renderCondition(command.condition, path, "condition")
      + renderBranch(command.then, path, "then") + renderBranch(command.else, path, "else");
  }
  const label = COMMAND_OPTIONS.find(([value]) => value === type)?.[1] || type;
  const toggleLabel = `${label}を${collapsed ? "展開" : "折りたたむ"}`;
  const toggle = isCommandGroup(command)
    ? `<button type="button" class="command-toggle" data-action="toggle-command" data-command-path="${esc(path)}" aria-expanded="${!collapsed}" aria-label="${esc(toggleLabel)}" title="${esc(toggleLabel)}">${collapsed ? "▶" : "▼"}</button>`
    : "";
  const typeOptions = (COMMAND_OPTIONS.some(([value]) => value === type)
    ? "" : `<option value="${esc(type)}" selected>未対応: ${esc(type)}</option>`)
    + COMMAND_OPTIONS.map(([value, name]) =>
    `<option value="${value}" ${value === type ? "selected" : ""}>${name}</option>`,
  ).join("");
  if (type === "leave_party" || type === "leave_all_sub_pcs") {
    fields += field("離脱メッセージを表示しない", `<input type="checkbox" ${attr("hide_leave_message")} ${command.hide_leave_message === true ? "checked" : ""}>`);
  }
  return `<article class="command" data-command-path="${esc(path)}">
    <div class="command-row">
      <span class="drag-handle" draggable="true" role="button" aria-label="${esc(label)}を移動" title="挿入枠または左のイベント名にドラッグして移動" data-command-drag data-list-path="${esc(listPath)}" data-index="${index}">⠿</span>
      <div class="command-controls">
        ${toggle}
        <div class="command-kind"><span aria-hidden="true">${index + 1}.</span><select aria-label="コマンド ${index + 1}" data-command-type="${esc(path)}">${typeOptions}</select></div>
        ${fields}
      </div>
      <button class="danger icon" data-action="delete-command" data-list-path="${esc(listPath)}" data-index="${index}">削除</button>
    </div>
    ${details}
  </article>`;
}

function renderBranch(commands, parentPath, name) {
  const path = `${parentPath}/${name}`;
  const add = addCommand(path);
  return `<div class="branch">
    <div class="branch-heading"><h3>${name}</h3>${commands.length ? "" : add}</div>
    ${renderCommandList(commands, path)}
    ${commands.length ? add : ""}
  </div>`;
}

function renderDropZone(listPath, index, emptyMessage = "") {
  return `<div class="command-drop-zone ${emptyMessage ? "empty-list" : ""}" data-drop-list-path="${esc(listPath)}" data-drop-index="${index}">${emptyMessage ? `<span>${esc(emptyMessage)}</span>` : ""}</div>`;
}

function renderCommandList(commands, listPath, emptyMessage) {
  const content = commands.map((command, index) =>
    `${renderDropZone(listPath, index)}${renderCommand(command, commandPath(listPath, index), listPath, index)}`,
  ).join("");
  return `<div class="commands" data-command-list="${esc(listPath)}">${content}${renderDropZone(listPath, commands.length, commands.length ? "" : emptyMessage)}</div>`;
}

function addCommand(listPath = "") {
  return `<div class="add-row"><button data-action="add-command" data-list-path="${esc(listPath)}">コマンド追加</button></div>`;
}

function renderEventEditor() {
  const event = currentEvent();
  if (!event) {
    $("event-editor").className = "empty";
    $("event-editor").innerHTML = "イベントを選択してください。";
    return;
  }
  $("event-editor").className = "";
  const eventLabel = isPlaythrough
    ? field("イベント名", `<input data-event-field="name" maxlength="24" value="${esc(event.name || "")}">`)
    : field("制作メモ", `<input data-event-field="note" value="${esc(event.note || "")}">`);
  const groupActions = event.commands.some(isCommandGroup) ? `
    <button class="icon" data-action="collapse-all">すべて折りたたむ</button>
    <button class="icon" data-action="expand-all">すべて展開</button>` : "";
  $("event-editor").innerHTML = `
    <div class="event-meta">${field("イベントID", `<input data-event-field="id" value="${esc(event.id)}">`)}${eventLabel}<button class="danger" data-action="delete-event">イベントを削除</button></div>
    ${isPlaythrough ? "" : `<div class="event-meta">
      ${field("バトル開始時に発動", `<input type="checkbox" data-event-battle-enabled ${event.battle_start_id !== undefined ? "checked" : ""}>`)}
      ${event.battle_start_id === undefined ? "" : `
        ${field("対象バトルID", `<select data-event-field="battle_start_id">${options(battleIds(), event.battle_start_id)}</select>`)}
        ${field("発動タイミング", `<select data-event-field="battle_start_timing">
          <option value="first_party_command" ${event.battle_start_timing !== "immediate" ? "selected" : ""}>最初の味方コマンド入力時</option>
          <option value="immediate" ${event.battle_start_timing === "immediate" ? "selected" : ""}>戦闘開始直後（敵の先手も含む）</option>
        </select>`)}`}
    </div>`}
    <div class="heading command-heading"><h2>${isPlaythrough ? "コマンド" : esc(event.id)}</h2>${groupActions}<span class="pill">${event.commands.length} commands</span></div>
    ${renderCommandList(event.commands, "", "コマンドはありません。")}
    ${addCommand()}
  `;
}

function topLevelConditions(record) {
  const condition = record.condition;
  if (condition?.type === "all") return condition.conditions || [];
  return condition ? [condition] : [];
}

function renderTopLevelConditions(record, owner, label) {
  const rows = topLevelConditions(record).map((condition, index) => {
    const path = record.condition.type === "all" ? `condition/conditions/${index}` : "condition";
    return `<div class="condition-child">
      ${renderCondition(condition, owner, path)}
      <button class="danger icon" data-action="delete-top-level-condition" data-command-path="${owner}" data-index="${index}">条件を削除</button>
    </div>`;
  }).join("");
  return `
    <div class="heading"><h2>${label}（すべて満たす）</h2><button data-action="add-top-level-condition" data-command-path="${owner}">条件を追加</button></div>
    ${rows ? `<div class="top-level-conditions">${rows}</div>` : '<p class="compact">常に表示します。</p>'}
  `;
}

function renderFacilities(command, path) {
  const facilities = command.facilities || [];
  const rows = facilities.map((facility, index) => {
    const owner = `${path}/facilities/${index}`;
    const attr = (name) => `data-command-path="${owner}" data-facility-field="${name}"`;
    const action = (name) => `data-action="${name}" data-command-path="${path}" data-index="${index}"`;
    const types = Object.keys(FACILITY_TYPES);
    let fields = "";
    if (facility.command === "open_shop") {
      fields = field("ショップID", `<select ${attr("shop_key")}>${options(state.catalogs.shop_keys || [], facility.shop_key)}</select>`);
    } else if (facility.command === "custom_facility") {
      const targets = eventTargetOptions(facility.event_id);
      fields = field("施設名", `<input ${attr("name")} maxlength="24" value="${esc(facility.name || "")}">`)
        + field("起動イベント", `<select ${attr("event_id")}>${targets}</select>`);
    }
    return `<div class="facility-row">
      <div class="command-controls">
        ${field("施設", `<select ${attr("command")}>${options(types, facility.command, undefined, (type) => FACILITY_TYPES[type])}</select>`)}
        ${fields}
        <button class="icon" ${action("move-facility")} data-offset="-1" aria-label="施設を上へ" ${index === 0 ? "disabled" : ""}>↑</button>
        <button class="icon" ${action("move-facility")} data-offset="1" aria-label="施設を下へ" ${index === facilities.length - 1 ? "disabled" : ""}>↓</button>
        <button class="danger icon" ${action("delete-facility")}>削除</button>
      </div>
      ${renderTopLevelConditions(facility, owner, "表示条件")}
    </div>`;
  }).join("");
  return `<div class="branch">${rows}<button data-action="add-facility" data-command-path="${path}">施設を追加</button></div>`;
}

function locationOptions(selected, empty = "地点を選択", locations = state.data.locations) {
  const names = new Map(locations.map(({id, name}) => {
    const duplicate = state.data.locations.some((other) => other.id !== id && other.name === name);
    return [id, duplicate ? `${name} (${id})` : name || id];
  }));
  return options([...names.keys()], selected, empty, (key) => names.get(key) || key);
}

function mapPointFields(record, owner, label) {
  const inputs = ["X", "Y"].map((axis, index) => {
    const value = record.map_point?.[index] ?? "";
    return `<label>${axis}<input type="number" min="0" max="${index === 0 ? 255 : 143}" step="1"
      data-map-point="${owner}" data-axis="${index}" value="${esc(value)}"></label>`;
  }).join("");
  return `<fieldset class="map-point-fields"><legend>${label}</legend>${inputs}</fieldset>`;
}

function renderTravelEditor(entry) {
  const data = state.data;
  const place = data.locations.find(({id}) => id === entry.location_id);
  const select = field("所属地点", `<select data-menu-field="location_id">${locationOptions(entry.location_id)}</select>`);
  const create = '<button type="button" data-action="new-location">地点を新規作成</button>';
  const top = `<div class="event-meta">${select}${create}</div>`;
  if (!place) return top;
  const other = data.locations.filter(({id}) => id !== place.id);
  const pair = data.passages.find((ends) => ends.includes(place.id));
  const opposite = pair?.find((id) => id !== place.id);
  const partners = other.filter(({id}) => data.menu.some(
    (candidate) => candidate.location_id === id && candidate.type === "dungeon" && candidate.target_id === entry.target_id
  ) && !data.passages.some((ends) => ends !== pair && ends.includes(id)));
  const roads = data.connections.map((road, index) => ({road, index}))
    .filter(({road}) => road.ends.includes(place.id));
  const adjacent = roads.map(({road}) => road.ends.find((id) => id !== place.id));
  const available = other.filter(({id}) => !adjacent.includes(id) && id !== opposite);
  const enabled = (key, label) => `<label class="teleport-option"><input type="checkbox" data-place-field="${key}" ${place[key] ? "checked" : ""}>${label}</label>`;
  return top + `<div class="event-meta">
    ${field("地点名", `<input data-place-field="name" maxlength="24" value="${esc(place.name)}">`)}
    <div class="location-options">
    ${enabled("pass_through", "イベントがない時も通過可")}
    ${enabled("arrival_only", "強制移動の到着専用")}
    <label class="teleport-option"><input type="checkbox" data-menu-field="local_only" ${entry.local_only ? "checked" : ""}>この地点にいる時だけ表示</label>
    </div>
    <button type="button" class="danger" data-action="delete-location" ${place.id === PLAYTHROUGH_START_LOCATION ? "disabled" : ""}>地点を削除</button>
  </div>
  ${mapPointFields(place, "place", "地点の地図座標")}
  ${entry.local_only || entry.map_point ? mapPointFields(entry, "entry", "行き先の地図座標（空欄は所属地点）") : ""}
  ${entry.type === "dungeon" ? field("反対側の出入口", `<select data-passage>${locationOptions(opposite, "単入口", partners)}</select>`) : ""}
  <div class="heading"><h2>隣接する行き先</h2></div>
  ${roads.map(({index}, i) => `<div class="branch">
    <strong>${esc(data.locations.find(({id}) => id === adjacent[i])?.name || adjacent[i])}</strong>
    <button type="button" data-action="remove-road" data-index="${index}">接続を解除</button>
  </div>`).join("")}
  ${field("隣接先を追加", `<select data-add-road>${locationOptions("", "追加する地点を選択", available)}</select>`)}`;
}

function renderMenuEditor() {
  const entry = currentMenuEntry();
  $("event-editor").className = entry ? "" : "empty";
  if (!entry) {
    $("event-editor").innerHTML = "行き先を追加・選択してください。";
    return;
  }
  const targets = menuTargets(entry.type);
  const targetNames = new Map(targets.map(({id, name}) => [id, name]));
  const eventSettings = entry.type === "simple_event"
    ? `${field("BGM", `<select data-menu-field="bgm_id">${options(state.catalogs.bgm_ids || [], entry.bgm_id, "未設定（フィールド曲）")}</select>`, true)}
      <label class="full teleport-option"><input type="checkbox" data-menu-field="teleport_enabled" ${entry.teleport_enabled === true ? "checked" : ""}>テレポートの行き先とする</label>`
    : "";
  $("event-editor").innerHTML = `
    <div class="event-meta">
    ${field("項目ID", `<input data-menu-field="id" value="${esc(entry.id)}">`)}
    ${field("種類", `<select data-menu-field="type">${options(["simple_event", "dungeon"], entry.type, "種類を選択", (type) => type === "dungeon" ? "簡易ダンジョン" : "簡易イベント")}</select>`)}
    <button class="danger" data-action="delete-menu">項目を削除</button></div>
    <div class="event-meta">
      ${field("行き先", `<select data-menu-field="target_id">${options([...targetNames.keys()], entry.target_id, "選択してください", (id) => targetNames.get(id) || id)}</select>`, true)}
      ${eventSettings}
    </div>
    ${state.data.format_version === 2 ? renderTravelEditor(entry) : '<button data-action="enable-travel">地点と隣接先を設定する</button>'}
    ${renderTopLevelConditions(entry, "menu", "選択条件")}
  `;
}

function updateMessageLineFeedback(textarea, limit) {
  const over = linesFromTextarea(textarea.value).flatMap((line, index) => {
    const length = Array.from(line).length;
    return length > limit ? [`${index + 1}行目（${length}文字）`] : [];
  });
  textarea.nextElementSibling.textContent = over.length
    ? `${over.join("、")}を改行してください。` : "";
}

function renderMessageEditor() {
  const message = currentMessage();
  if (!message) {
    $("event-editor").className = "empty";
    $("event-editor").innerHTML = "メッセージを選択してください。";
    return;
  }
  $("event-editor").className = "";
  const hasFace = message.portrait_character_key || Number.isInteger(message.portrait_x);
  const limit = hasFace ? 17 : 19;
  $("event-editor").innerHTML = `
    <div class="heading"><h2>メッセージ編集</h2><button class="danger" data-action="delete-message">メッセージを削除</button></div>
    <div class="message-form">
      ${field("メッセージID", `<input data-message-field="message_id" value="${esc(message.message_id)}">`, true)}
      ${field("顔（任意）", renderFacePickerControl(message), true)}
      ${field(`日本語（${hasFace ? "顔あり" : "顔なし"}・1行${limit}文字まで・超過時は${hasFace ? "警告" : "エラー"}）`,
        `<textarea rows="6" wrap="off" data-message-field="text_ja" style="--line-width:${limit}em">${esc((message.text_ja || []).join("\n"))}</textarea><small class="line-feedback" aria-live="polite"></small>`, true)}
      ${field("英語（未翻訳なら空欄）", `<textarea rows="6" data-message-field="text_en">${esc((message.text_en || []).join("\n"))}</textarea>`, true)}
      ${field("簡体字中国語（未翻訳なら空欄）", `<textarea rows="6" data-message-field="text_zhcn">${esc((message.text_zhcn || []).join("\n"))}</textarea>`, true)}
    </div>
  `;
  const textarea = $("event-editor").querySelector('[data-message-field="text_ja"]');
  textarea.addEventListener("input", () => updateMessageLineFeedback(textarea, limit));
  updateMessageLineFeedback(textarea, limit);
}

function renderMissionEditor() {
  const mission = currentMission();
  $("event-editor").className = mission ? "" : "empty";
  if (!mission) {
    $("event-editor").innerHTML = "ミッションを追加・選択してください。";
    return;
  }
  $("event-editor").innerHTML = `
    <div class="event-meta mission-meta">${field("ミッションID", `<input data-mission-field="id" value="${esc(mission.id)}">`)}<button class="danger" data-action="delete-mission">ミッションを削除</button></div>
    ${renderTopLevelConditions(mission, "mission", "表示条件")}
    <div class="heading compact"><h2>メッセージ</h2></div>
    <div class="message-form compact">${[
      ["text_ja", "日本語"], ["text_en", "英語（未翻訳なら空欄）"], ["text_zhcn", "簡体字中国語（未翻訳なら空欄）"],
    ].map(([key, label]) => field(label + "（1行ごとにゲーム内の1行）", `<textarea rows="5" data-mission-message-field="${key}">${esc((mission.message?.[key] || []).join("\n"))}</textarea>`, true)).join("")}</div>
  `;
}

function renderFlagEditor() {
  const reserved = state.reservedFlags.find((flag) => flag.flag_id === state.selectedReservedFlag);
  if (reserved) {
    $("event-editor").className = "";
    $("event-editor").innerHTML = `
      <div class="heading"><h2>予約済みフラグ</h2></div>
      <div class="message-form">
        ${field("グローバルID", `<input readonly value="${esc(reserved.flag_id)}">`, true)}
        ${field("制作メモ", `<textarea rows="3" readonly>${esc(reserved.note)}</textarea>`, true)}
      </div>
    `;
    return;
  }
  const flag = currentFlag();
  $("event-editor").className = flag ? "" : "empty";
  if (!flag) {
    $("event-editor").innerHTML = "グローバルフラグを追加・選択してください。";
    return;
  }
  $("event-editor").innerHTML = `
    <div class="heading"><h2>グローバルフラグ編集</h2><button class="danger" data-action="delete-flag">フラグを削除</button></div>
    <div class="message-form">
      ${field("グローバルID", `<input data-flag-field="flag_id" value="${esc(flag.flag_id)}">`, true)}
      ${field("制作メモ", `<textarea rows="6" data-flag-field="note">${esc(flag.note || "")}</textarea>`, true)}
    </div>
  `;
}

function renderBattleEditor() {
  const battle = currentBattle();
  $("event-editor").className = battle ? "" : "empty";
  if (!battle) { $("event-editor").innerHTML = "イベントバトルを追加・選択してください。"; return; }
  const fieldEventIds = state.data.events
    .filter((event) => event.id && event.battle_start_id === undefined)
    .map((event) => event.id).sort();
  const knockout = battle.mode === "knockout";
  $("event-editor").innerHTML = `
    <div class="event-meta">${field("バトルID", `<input data-battle-field="battle_id" value="${esc(battle.battle_id)}">`)}${field("制作メモ", `<input data-battle-field="note" value="${esc(battle.note || "")}">`)}<button class="danger" data-action="delete-battle">イベントバトルを削除</button></div>
    <div class="event-meta">${field("バトル形式", `<select data-battle-field="mode"><option value="normal">通常戦</option><option value="knockout" ${knockout ? "selected" : ""}>勝ち抜き戦</option></select>`)}${field("全滅時イベント", `<select data-battle-field="defeat_event_id">${options(fieldEventIds, battle.defeat_event_id, "指定なし（通常の全滅復帰）")}</select>`, true)}</div>
    <h2>${knockout ? "敵の出場順（5体・上から1体ずつ）" : "敵編成（1〜5体・上から配置）"}</h2>
    <p class="compact">本編イベントと簡易ダンジョンで共通の編成です。同じモンスターを複数指定できます。${knockout ? "" : "画面内に収まらない敵は戦闘開始時に除外します。"}</p>
    ${(battle.monster_keys || []).map((key, index) => `<div class="add-row"><select aria-label="敵${index+1}" data-registered-monster-index="${index}">${options(state.catalogs.monster_keys || [], key)}</select><button data-action="remove-registered-monster" data-index="${index}" ${battle.monster_keys.length <= 1 ? "disabled" : ""}>削除</button></div>`).join("")}
    <button data-action="add-registered-monster" ${battle.monster_keys.length >= 5 ? "disabled" : ""}>敵を追加</button>`;
}

function renderEditor() {
  if (state.mode === "menu") {
    renderMenuEditor();
  } else if (state.mode === "battle") {
    renderBattleEditor();
  } else if (state.mode === "mission") {
    renderMissionEditor();
  } else if (state.mode === "message") {
    renderMessageEditor();
  } else if (state.mode === "flag") {
    renderFlagEditor();
  } else {
    renderEventEditor();
  }
}

function issuePath(path) {
  return path.replace(/^messages\[(\d+)\]/, (prefix, index) => {
    const id = state.messages?.[index]?.message_id;
    return typeof id === "string" && id.trim() ? `messages[${JSON.stringify(id)}]` : prefix;
  });
}

function renderIssues() {
  const errors = state.diagnostics.filter((item) => item.severity === "error").length;
  const warnings = state.diagnostics.filter((item) => item.severity === "warning").length;
  $("issue-count").textContent = errors ? `${errors} error / ${warnings} warning` : `${warnings} warning`;
  $("issues").innerHTML = state.diagnostics.map((item) => `
    <div class="issue ${item.severity}"><strong>${esc(issuePath(item.path))} · ${esc(item.code)}</strong><p>${esc(item.message)}</p></div>
  `).join("") || '<div class="empty">問題はありません。</div>';
  updateStatus();
}

function render() {
  $("id-filter").value = state.filterText;
  renderLists();
  renderEditor();
  renderIssues();
  saveUiSettings();
}

function addEvent(linkToPendingActor = false) {
  let createdEvent = null;
  commit(() => {
    const id = uniqueId(`${eventIdPrefix()}.event`, state.data.events);
    createdEvent = isPlaythrough ? {id, name: "新しいイベント", commands: []} : {id, note: "", commands: []};
    insertListItem("event", createdEvent);
    state.mode = "event";
    if (linkToPendingActor) state.pendingActorEventId = createdEvent.id;
  });
  return createdEvent;
}

function defaultCondition(type = "flag_set") {
  if (type === "launch_mode") return {type, mode: isPlaythrough ? "playthrough" : "normal"};
  if (type === "playthrough_location") return {type, location_id: state.data.locations[0]?.id || ""};
  if (type === "any_member_dead") return {type};
  if (type === "any_member_spell_level_9") return {type, spell_type: "mystic"};
  if (type === "flag_set" || type === "flag_not_set") return {type, flag_id: fullFlags()[0] || ""};
  if (type === "member_in_party") return {type, character_key: state.catalogs.character_keys?.[0] || ""};
  if (type === "party_size_below") return {type, count: 2};
  if (type === "item_at_least") return {type, item_key: state.catalogs.item_keys?.[0] || "", quantity: 1};
  if (type === "not") return {type, condition: defaultCondition()};
  return {type, conditions: [defaultCondition()]};
}

function defaultCommand(type) {
  const one = (key, values) => ({command: type, [key]: values?.[0] || ""});
  if (type === "set_flag" || type === "clear_flag") return one("flag_id", fullFlags());
  if (type === "join_party") return {...one("character_key", state.catalogs.character_keys), optional: false};
  if (type === "leave_party" || type === "remove_character_equipment") return one("character_key", state.catalogs.character_keys);
  if (type === "leave_all_sub_pcs") return {command: type};
  if (type === "open_trial_party") return {command: type};
  if (type === "set_hideout_eligibility") return {...one("character_key", state.catalogs.character_keys), eligible: true};
  if (type === "set_party_departure_lock") return {...one("character_key", state.catalogs.character_keys), locked: true};
  if (type === "add_skill") return one("character_key", eventSkillCharacterKeys());
  if (type === "replace_npc_equipment") return {...one("character_key", state.catalogs.npc_keys), slot: "RIGHT", item_key: ""};
  if (type === "give_item") return {...one("item_key", state.catalogs.item_keys), quantity: 1, show_message: false};
  if (type === "take_item") return {...one("item_key", state.catalogs.item_keys), quantity: 1};
  if (type === "message") return isPlaythrough ? {command: type, text_ja: []} : one("message_id", messageIds());
  if (type === "set_monster_level") return {command: type, level: 2};
  if (type === "set_sub_pc_limit") return {command: type, delta: 0};
  if (type === "set_party_member_limit") return {command: type, limit: 6};
  if (type === "play_se") return one("se_id", state.catalogs.se_ids);
  if (type === "change_bgm") return one("bgm_id", state.catalogs.bgm_ids);
  if (type === "stop_bgm" || type === "reset_game") return {command: type};
  if (type === "flash_screen") return {command: type, color: "white"};
  if (type === "change_brightness") return {command: type, percent: 100};
  if (type === "wait" || type === "shake_screen") return {command: type, frames: 6};
  if (type === "recover_party" || type === "recover_party_without_revive") return {command: type};
  if (type === "open_shop") return one("shop_key", state.catalogs.shop_keys);
  if (type === "choose_facility") return {command: type, facilities: [{command: "recover_party"}]};
  if (type === "switch_event") return {command: type, event_id: ""};
  if (type === "force_field_move") {
    if (isPlaythrough) return {command: type};
    const maps = state.catalogs.map_arrival_ids || {};
    const mapId = Object.keys(maps).find((id) => maps[id].length) || "";
    return {command: type, map_id: mapId, arrival_id: maps[mapId]?.[0] || ""};
  }
  if (type === "start_battle") return {command: type, battle_id: battleIds()[0] || ""};
  if (type === "move_party") return {command: type, direction: "down", steps: 1};
  if (type === "move_actor") return {command: type, actor_id: state.catalogs.actor_ids?.[0] || "", direction: "down", steps: 1};
  if (type === "face_party") return {command: type, direction: "down"};
  if (type === "face_actor") return {command: type, actor_id: state.catalogs.actor_ids?.[0] || "", direction: "down"};
  if (["end_event", "open_blacksmith", "open_elven_arcanum_merchant"].includes(type)) return {command: type};
  return {command: "branch", condition: defaultCondition(), then: [], else: []};
}

function addDefaultCommand(listPath) {
  const list = listAt(listPath);
  const path = commandPath(listPath, list.length);
  commit(() => { list.push(defaultCommand("message")); });
  document.querySelector(`select[data-command-type="${CSS.escape(path)}"]`)?.focus();
}

function changeCommandType(path, type) {
  if (!COMMAND_OPTIONS.some(([value]) => value === type)) return;
  const parts = path.split("/");
  const index = Number(parts.pop());
  const list = listAt(parts.join("/"));
  if (!list[index] || list[index].command === type) return;
  commit(() => { list[index] = defaultCommand(type); });
}

function uniqueId(base, records, fieldName = "id") {
  const used = new Set(records.map((item) => item[fieldName]));
  let number = 1;
  while (used.has(`${base}_${number}`)) number += 1;
  return `${base}_${number}`;
}

function linesFromTextarea(value) {
  if (!value) return [];
  const lines = value.replaceAll("\r", "").split("\n");
  let start = 0;
  let end = lines.length;
  while (start < end && !lines[start].trim()) start += 1;
  while (end > start && !lines[end - 1].trim()) end -= 1;
  return lines.slice(start, end);
}

function requestBody() {
  if (isPlaythrough) return JSON.stringify({data: state.data});
  const flagRenames = Object.fromEntries(Object.entries(state.flagOrigins || {})
    .filter(([id, originalId]) => id !== originalId)
    .map(([id, originalId]) => [originalId, id]));
  return JSON.stringify({
    data: state.data,
    flags: state.flags,
    flag_renames: flagRenames,
    messages: state.messages,
    missions: state.missions,
    battles: state.battles,
  });
}

function schedule(delay = 100) {
  clearTimeout(state.timer);
  const revision = ++state.revision;
  state.timer = setTimeout(async () => {
    try {
      const result = await api("/api/validate", {method: "POST", body: requestBody()});
      if (revision !== state.revision) return;
      state.diagnostics = result.diagnostics;
      renderIssues();
    } catch (error) {
      toast(error.message);
    }
  }, delay);
}

async function save() {
  if (!canSave()) return false;
  const workspace = document.querySelector("main");
  state.saving = true;
  workspace.inert = true;
  clearTimeout(state.timer);
  state.revision += 1;
  updateStatus();
  try {
    const result = await api("/api/save", {method: "POST", body: requestBody()});
    state.diagnostics = result.diagnostics;
    if (result.saved) {
      state.flagOrigins = Object.fromEntries(fullFlags().map((id) => [id, id]));
      state.dirty = false;
      state.history = [];
      state.future = [];
      if (isPlaythrough) {
        toast(result.generated
          ? "通しテストを保存し、ゲーム用のイベントとメッセージを生成しました。"
          : "通しテストを保存しました。ゲーム用データは生成できませんでした。問題一覧を確認してください。");
      } else if (result.generated) {
        try {
          const linkedActor = await savePendingActorEventLink();
          toast(linkedActor
            ? `イベントを保存し、${linkedActor.mapId}のactor ${linkedActor.actorId}へ紐づけました。`
            : "編集データを保存し、ゲーム用データを生成しました。");
        } catch (error) {
          toast(`イベントは保存済みです。${error.message}`);
        }
      } else {
        toast("編集データを保存しました。ゲーム用データの生成結果は問題一覧を確認してください。");
      }
    } else {
      toast("編集データを保存できませんでした。");
    }
    render();
    return Boolean(result.saved);
  } catch (error) {
    toast(error.message);
    return false;
  } finally {
    state.saving = false;
    workspace.inert = false;
    updateStatus();
  }
}

function applyDocument(payload, selectedEventId = null, selectedListTab = null) {
  clearTimeout(state.timer);
  state.revision += 1;
  state.data = payload.data;
  state.flags = payload.flags;
  state.flagOrigins = Object.fromEntries(fullFlags().map((id) => [id, id]));
  state.reservedFlags = payload.reserved_flags || [];
  state.messages = payload.messages;
  state.missions = payload.missions || [];
  state.battles = payload.battles || [];
  state.selectedBattle = 0;
  state.selectedMission = 0;
  state.selectedMenu = 0;
  state.catalogs = payload.catalogs;
  state.faceSheet = payload.face_sheet;
  state.diagnostics = payload.diagnostics;
  const requestedEventIndex = selectedEventId === null || !Array.isArray(state.data?.events)
    ? -1
    : state.data.events.findIndex((event) => event?.id === selectedEventId);
  state.selectedEvent = requestedEventIndex >= 0 ? requestedEventIndex : 0;
  state.selectedMessage = 0;
  state.selectedFlag = 0;
  state.selectedReservedFlag = null;
  state.pendingActorEventId = null;
  state.mode = selectedEventId !== null ? "event" : selectedListTab;
  state.dirty = payload.is_new;
  state.history = [];
  state.future = [];
  normalize();
  const url = new URL(location.href);
  url.searchParams.delete("namespace");
  url.searchParams.delete("tab");
  if (requestedEventIndex >= 0) url.searchParams.set("event", selectedEventId);
  else url.searchParams.delete("event");
  history.replaceState(null, "", url);
  render();
}

document.body.addEventListener("click", (event) => {
  const target = event.target.closest("[data-action]");
  if (!target) return;
  const action = target.dataset.action;
  if (action === "select-list-tab") {
    state.mode = target.dataset.listTab;
    render();
  } else if (action === "enable-travel") {
    commit(() => {
      const data = state.data;
      data.format_version = 2;
      const startEntry = data.menu.find((entry) => entry.id === PLAYTHROUGH_START_LOCATION) || data.menu[0];
      data.locations = data.menu.map((entry) => {
        entry.location_id = entry === startEntry ? PLAYTHROUGH_START_LOCATION : entry.id;
        const target = menuTargets(entry.type).find(({id}) => id === entry.target_id);
        return {id: entry.location_id, name: entry === startEntry ? "妖精の里" : target?.name || entry.id};
      });
      if (!startEntry) data.locations.push({id: PLAYTHROUGH_START_LOCATION, name: "妖精の里"});
      data.connections = [];
      data.passages = [];
    });
  } else if (action === "new-location") {
    commit(() => {
      const entry = currentMenuEntry();
      const id = "location_" + crypto.randomUUID().replaceAll("-", "");
      const target = menuTargets(entry.type).find((item) => item.id === entry.target_id);
      state.data.locations.push({id, name: target?.name || "新しい地点"});
      entry.location_id = id;
    });
  } else if (action === "delete-location") {
    commit(() => {
      const id = currentMenuEntry().location_id;
      state.data.locations = state.data.locations.filter((place) => place.id !== id);
      state.data.connections = state.data.connections.filter((road) => !road.ends.includes(id));
      state.data.passages = state.data.passages.filter((pair) => !pair.includes(id));
      for (const entry of state.data.menu) {
        if (entry.location_id === id) entry.location_id = "";
      }
    });
  } else if (action === "remove-road") {
    commit(() => state.data.connections.splice(Number(target.dataset.index), 1));
  } else if (action === "add-menu") {
    commit(() => {
      const type = "simple_event";
      insertListItem("menu", {id: uniqueId("menu", state.data.menu), type, target_id: menuTargets(type)[0]?.id || "",
        ...(state.data.format_version === 2 ? {location_id: ""} : {})});
      state.mode = "menu";
    });
  } else if (action === "select-menu") {
    state.selectedMenu = Number(target.dataset.index);
    render();
  } else if (action === "delete-menu") {
    commit(() => state.data.menu.splice(state.selectedMenu, 1));
  } else if (action === "add-top-level-condition") {
    commit(() => {
      const record = commandAt(target.dataset.commandPath);
      record.condition = {type: "all", conditions: [...topLevelConditions(record), defaultCondition()]};
    });
  } else if (action === "delete-top-level-condition") {
    commit(() => {
      const record = commandAt(target.dataset.commandPath);
      const index = Number(target.dataset.index);
      const conditions = topLevelConditions(record).filter((_, currentIndex) => currentIndex !== index);
      if (conditions.length) record.condition = {type: "all", conditions};
      else delete record.condition;
    });
  } else if (action === "add-flag") {
    commit(() => {
      state.selectedReservedFlag = null;
      insertListItem("flag", {flag_id: uniqueId("flag", state.flags, "flag_id"), note: ""});
      state.mode = "flag";
    });
  } else if (action === "select-flag") {
    state.selectedFlag = Number(target.dataset.index);
    state.selectedReservedFlag = null;
    state.mode = "flag";
    render();
  } else if (action === "select-reserved-flag") {
    state.selectedReservedFlag = target.dataset.flagId;
    state.mode = "flag";
    render();
  } else if (action === "delete-flag" && !state.selectedReservedFlag) {
    commit(() => {
      const [flag] = state.flags.splice(state.selectedFlag, 1);
      delete state.flagOrigins[flag.flag_id];
    });
  } else if (action === "add-mission") {
    commit(() => {
      insertListItem("mission", {
        id: uniqueId("mission", state.missions),
        message: {text_ja: ["ミッションの内容"], text_en: [], text_zhcn: []},
      });
      state.mode = "mission";
    });
  } else if (action === "select-mission") {
    state.selectedMission = Number(target.dataset.index);
    state.mode = "mission";
    render();
  } else if (action === "delete-mission") {
    commit(() => state.missions.splice(state.selectedMission, 1));
  } else if (action === "add-event") {
    addEvent();
  } else if (action === "select-event") {
    state.selectedEvent = Number(target.dataset.index);
    state.mode = "event";
    render();
  } else if (action === "delete-event") {
    commit(() => {
      const [deleted] = state.data.events.splice(state.selectedEvent, 1);
      if (deleted?.id === state.pendingActorEventId) state.pendingActorEventId = null;
    });
  } else if (action === "add-message") {
    commit(() => {
      const base = `${eventIdPrefix()}.message`;
      insertListItem("message", {
        message_id: uniqueId(base, state.messages, "message_id"),
        text_ja: ["メッセージ"],
        text_en: [],
        text_zhcn: [],
      });
      state.mode = "message";
    });
  } else if (action === "select-message") {
    state.selectedMessage = Number(target.dataset.index);
    state.mode = "message";
    render();
  } else if (action === "delete-message") {
    commit(() => state.messages.splice(state.selectedMessage, 1));
  } else if (action === "open-face-picker") {
    $("face-picker-dialog-content").innerHTML = renderFacePicker(currentMessage());
    $("face-picker-dialog").showModal();
  } else if (action === "close-face-picker") {
    $("face-picker-dialog").close();
  } else if (action === "select-message-face") {
    commit(() => {
      const message = currentMessage();
      delete message.portrait_character_key;
      delete message.portrait_x;
      delete message.portrait_y;
      if (!target.dataset.faceNone) {
        const x = Number(target.dataset.faceX);
        const y = Number(target.dataset.faceY);
        const character = state.faceSheet?.character_faces?.find(
          (item) => item.x === x && item.y === y,
        );
        if (character) {
          message.portrait_character_key = character.character_key;
        } else {
          message.portrait_x = x;
          message.portrait_y = y;
        }
      }
    });
    $("face-picker-dialog").close();
  } else if (action === "toggle-command") {
    const path = target.dataset.commandPath;
    const command = commandAt(path);
    if (state.collapsedCommands.has(command)) state.collapsedCommands.delete(command);
    else state.collapsedCommands.add(command);
    const parts = path.split("/");
    const index = Number(parts.pop());
    target.closest(".command").outerHTML = renderCommand(command, path, parts.join("/"), index);
    document.querySelector(`[data-action="toggle-command"][data-command-path="${CSS.escape(path)}"]`)?.focus({preventScroll: true});
  } else if (action === "collapse-all" || action === "expand-all") {
    for (const command of commandGroups(currentEvent().commands)) {
      if (action === "collapse-all") state.collapsedCommands.add(command);
      else state.collapsedCommands.delete(command);
    }
    renderEventEditor();
    document.querySelector(`[data-action="${action}"]`)?.focus({preventScroll: true});
  } else if (action === "add-command") {
    addDefaultCommand(target.dataset.listPath);
  } else if (action === "delete-command") {
    commit(() => listAt(target.dataset.listPath).splice(Number(target.dataset.index), 1));
  } else if (["add-line", "move-line", "delete-line"].includes(action)) {
    commit(() => {
      const command = commandAt(target.dataset.commandPath);
      const rows = messageRows(command);
      const index = Number(target.dataset.index);
      if (action === "add-line") rows.push({message_id: rows.at(-1)?.message_id ?? ""});
      if (action === "delete-line") rows.splice(index, 1);
      if (action === "move-line") {
        const next = index + Number(target.dataset.offset);
        if (next >= 0 && next < rows.length) [rows[index], rows[next]] = [rows[next], rows[index]];
      }
      saveMessageRows(command, rows);
    });
  } else if (action === "add-facility") {
    commit(() => (commandAt(target.dataset.commandPath).facilities ??= []).push({command: "recover_party"}));
  } else if (action === "delete-facility") {
    commit(() => commandAt(target.dataset.commandPath).facilities.splice(Number(target.dataset.index), 1));
  } else if (action === "move-facility") {
    const facilities = commandAt(target.dataset.commandPath).facilities;
    const index = Number(target.dataset.index);
    const destination = index + Number(target.dataset.offset);
    if (destination >= 0 && destination < facilities.length) {
      commit(() => {
        const [facility] = facilities.splice(index, 1);
        facilities.splice(destination, 0, facility);
      });
    }
  } else if (action === "add-battle") {
    commit(() => { insertListItem("battle", {battle_id: uniqueId("battle", state.battles, "battle_id"), note: "", monster_keys: [state.catalogs.monster_keys?.[0] || ""]}); state.mode = "battle"; });
  } else if (action === "select-battle") {
    state.selectedBattle = Number(target.dataset.index); state.mode = "battle"; render();
  } else if (action === "delete-battle") {
    commit(() => state.battles.splice(state.selectedBattle, 1));
  } else if (action === "add-registered-monster") {
    commit(() => currentBattle().monster_keys.push(state.catalogs.monster_keys?.[0] || ""));
  } else if (action === "remove-registered-monster") {
    commit(() => currentBattle().monster_keys.splice(Number(target.dataset.index), 1));
  } else if (action === "add-condition") {
    commit(() => conditionAt(commandAt(target.dataset.commandPath), target.dataset.conditionPath).conditions.push(defaultCondition()));
  } else if (action === "delete-condition") {
    commit(() => conditionAt(commandAt(target.dataset.commandPath), target.dataset.conditionPath).conditions.splice(Number(target.dataset.index), 1));
  }
});

$("event-editor").addEventListener("change", (event) => {
  const target = event.target;
  if (target.dataset.battleField) {
    const key = target.dataset.battleField;
    commit(() => {
      if ((key === "defeat_event_id" && !target.value) || (key === "mode" && target.value === "normal")) delete currentBattle()[key];
      else currentBattle()[key] = target.value;
    });
  } else if (target.dataset.registeredMonsterIndex !== undefined) {
    commit(() => { currentBattle().monster_keys[Number(target.dataset.registeredMonsterIndex)] = target.value; });
  } else if (target.dataset.flagField && !state.selectedReservedFlag) {
    if (target.dataset.flagField === "flag_id") changeFlagId(target);
    else commit(() => { currentFlag().note = target.value; });
  } else if (target.dataset.mapPoint) {
    commit(() => {
      const entry = currentMenuEntry();
      const record = target.dataset.mapPoint === "entry" ? entry
        : state.data.locations.find(({id}) => id === entry.location_id);
      const point = record.map_point?.slice() || [null, null];
      point[Number(target.dataset.axis)] = target.value === "" ? null : Number(target.value);
      if (point.every((value) => value === null)) delete record.map_point;
      else record.map_point = point;
    });
  } else if (target.dataset.placeField) {
    commit(() => {
      const place = state.data.locations.find(({id}) => id === currentMenuEntry().location_id);
      if (target.dataset.placeField === "name") place.name = target.value;
      else if (target.checked) place[target.dataset.placeField] = true;
      else delete place[target.dataset.placeField];
    });
  } else if (target.dataset.addRoad !== undefined && target.value) {
    commit(() => state.data.connections.push({ends: [currentMenuEntry().location_id, target.value]}));
  } else if (target.dataset.passage !== undefined) {
    commit(() => {
      const id = currentMenuEntry().location_id;
      state.data.passages = state.data.passages.filter((ends) => !ends.includes(id));
      if (target.value) state.data.passages.push([id, target.value]);
    });
  } else if (target.dataset.menuField) {
    commit(() => {
      const entry = currentMenuEntry();
      const fieldName = target.dataset.menuField;
      if (fieldName === "bgm_id" && !target.value) {
        delete entry.bgm_id;
        return;
      }
      if (["teleport_enabled", "local_only"].includes(fieldName)) {
        if (target.checked) entry[fieldName] = true;
        else delete entry[fieldName];
        return;
      }
      entry[fieldName] = target.value;
      if (fieldName === "type") {
        entry.target_id = menuTargets(entry.type)[0]?.id || "";
        if (entry.type !== "simple_event") {
          delete entry.teleport_enabled;
          delete entry.bgm_id;
        }
      }
    });
  } else if (target.dataset.missionField) {
    commit(() => { currentMission()[target.dataset.missionField] = target.value; });
  } else if (target.dataset.missionMessageField) {
    commit(() => {
      const mission = currentMission();
      mission.message ??= {text_ja: [], text_en: [], text_zhcn: []};
      mission.message[target.dataset.missionMessageField] = linesFromTextarea(target.value);
    });
  } else if (target.dataset.eventField) {
    commit(() => {
      const eventRecord = currentEvent();
      if (target.dataset.eventField === "id" && eventRecord.id === state.pendingActorEventId) {
        state.pendingActorEventId = target.value;
      }
      eventRecord[target.dataset.eventField] = target.value;
    });
  } else if (target.dataset.eventBattleEnabled !== undefined) {
    commit(() => {
      if (target.checked) currentEvent().battle_start_id = battleIds()[0] || "";
      else {
        delete currentEvent().battle_start_id;
        delete currentEvent().battle_start_timing;
      }
    });

  } else if (target.dataset.commandType !== undefined) {
    changeCommandType(target.dataset.commandType, target.value);
  } else if (target.dataset.facilityField) {
    commit(() => {
      const facility = commandAt(target.dataset.commandPath);
      facility[target.dataset.facilityField] = target.value;
      if (target.dataset.facilityField === "command") {
        delete facility.shop_key;
        delete facility.name;
        delete facility.event_id;
        if (target.value === "open_shop") facility.shop_key = state.catalogs.shop_keys?.[0] || "";
        if (target.value === "custom_facility") Object.assign(facility, {name: "", event_id: ""});
      }
    });
  } else if (target.dataset.messageField) {
    commit(() => {
      const fieldName = target.dataset.messageField;
      currentMessage()[fieldName] = fieldName.startsWith("text_")
        ? linesFromTextarea(target.value)
        : target.value;
    });
  } else if (target.dataset.messageSource) {
    commit(() => {
      const command = commandAt(target.dataset.messageSource);
      delete command.if_member;
      if (target.value === "shared") {
        delete command.text_ja;
        command.message_id = "";
      } else {
        delete command.message_id;
        delete command.message_ids;
        command.text_ja = [];
      }
    });
  } else if (target.dataset.commandField) {
    commit(() => {
      const command = commandAt(target.dataset.commandPath);
      const fieldName = target.dataset.commandField;
      if (["message_id", "skip_absent", "if_member"].includes(fieldName)) {
        const rows = messageRows(command);
        const row = rows[Number(target.dataset.index ?? 0)];
        if (fieldName === "skip_absent") {
          if (target.checked) row.if_member = messageSpeaker(row.message_id);
          else delete row.if_member;
        } else if (fieldName === "message_id") {
          if (Object.hasOwn(row, "if_member") && row.if_member === messageSpeaker(row.message_id)) {
            row.if_member = messageSpeaker(target.value);
          }
          row.message_id = target.value;
        } else {
          row.if_member = target.value;
        }
        if (command.message_ids) saveMessageRows(command, rows);
        return;
      }
      if (["limit_message_id", "location_id"].includes(fieldName) && !target.value) {
        delete command[fieldName];
        return;
      }
      command[fieldName] = ["show_message", "hide_join_message", "hide_leave_message", "optional", "locked", "eligible"].includes(fieldName) ? target.checked
        : fieldName === "text_ja" ? linesFromTextarea(target.value)
        : ["quantity", "steps", "frames", "percent", "level", "delta", "limit"].includes(fieldName)
        ? Number(target.value)
        : target.value;
      if (command.command === "replace_npc_equipment" && fieldName === "slot") {
        const items = state.catalogs.equipment_item_keys_by_slot?.[command.slot] || [];
        if (!items.includes(command.item_key)) command.item_key = "";
      }
      if (command.command === "force_field_move" && fieldName === "map_id") {
        command.arrival_id = state.catalogs.map_arrival_ids?.[command.map_id]?.[0] || "";
      }
    });
  } else if (target.dataset.condField) {
    commit(() => {
      const {condCommand, condPath, condField: fieldName} = target.dataset;
      const command = commandAt(condCommand);
      const condition = conditionAt(command, condPath);
      if (fieldName === "type") {
        const replacement = defaultCondition(target.value);
        if (replacement.flag_id !== undefined && condition.flag_id !== undefined) {
          replacement.flag_id = condition.flag_id;
        }
        const topLevelOwner = condCommand === "menu" || condCommand === "mission" || /\/facilities\/\d+$/.test(condCommand);
        if (topLevelOwner && condPath === "condition" && replacement.type === "all") {
          command.condition = {type: "all", conditions: [replacement]};
        } else {
          Object.keys(condition).forEach((key) => delete condition[key]);
          Object.assign(condition, replacement);
        }
      } else {
        condition[fieldName] = ["quantity", "count"].includes(fieldName) ? Number(target.value) : target.value;
      }
    });
  }
});

function clearCommandDrag() {
  draggedCommand?.target?.classList.remove("active", "drop-target");
  draggedCommand = null;
  document.body.classList.remove("command-dragging");
  document.querySelectorAll(".command.dragging, .command-drop-zone.invalid").forEach((node) => {
    node.classList.remove("dragging", "invalid");
  });
}

$("event-editor").addEventListener("dragstart", (event) => {
  const handle = event.target.closest("[data-command-drag]");
  if (!handle || !event.dataTransfer) return;
  draggedCommand = {
    listPath: handle.dataset.listPath,
    index: Number(handle.dataset.index),
  };
  event.dataTransfer.effectAllowed = "move";
  event.dataTransfer.setData("text/plain", commandPath(draggedCommand.listPath, draggedCommand.index));
  handle.closest(".command").classList.add("dragging");
  document.body.classList.add("command-dragging");
  document.querySelectorAll(".command-drop-zone").forEach((zone) => {
    zone.classList.toggle("invalid", isDescendantList(
      draggedCommand.listPath,
      draggedCommand.index,
      zone.dataset.dropListPath,
    ));
  });
});

document.addEventListener("dragover", (event) => {
  if (!draggedCommand) return;
  // Keep the last highlighted destination until another frame or event row is reached.
  const zone = event.target.closest(".command-drop-zone:not(.invalid)");
  const row = event.target.closest('[data-list-drop-kind="event"]');
  if (zone || row) {
    draggedCommand.target?.classList.remove("active", "drop-target");
    draggedCommand.target = row && Number(row.dataset.listDropIndex) === state.selectedEvent ? null : zone || row;
    draggedCommand.target?.classList.add(row ? "drop-target" : "active");
  }
  if (!draggedCommand.target) return;
  event.preventDefault();
  if (event.dataTransfer) event.dataTransfer.dropEffect = "move";
});

document.addEventListener("drop", (event) => {
  if (!draggedCommand?.target) return;
  event.preventDefault();
  const {listPath, index, target} = draggedCommand;
  clearCommandDrag();
  if (target.dataset.listDropKind === "event") {
    const eventIndex = Number(target.dataset.listDropIndex);
    const commands = state.data.events[eventIndex].commands;
    const end = commands.findIndex(({command}) => command === "end_event" || command === "switch_event");
    moveCommand(listPath, index, "", end < 0 ? commands.length : end, eventIndex);
  } else {
    moveCommand(listPath, index, target.dataset.dropListPath, Number(target.dataset.dropIndex));
  }
});

$("event-editor").addEventListener("dragend", clearCommandDrag);

function clearListItemDrag() {
  draggedListItem = null;
  document.querySelectorAll(".reorderable-list-item.dragging, .reorderable-list-item.drop-target").forEach((node) => {
    node.classList.remove("dragging", "drop-target");
  });
}

document.querySelector(".sidebar").addEventListener("dragstart", (event) => {
  const handle = event.target.closest("[data-list-item-drag]");
  if (!handle || !event.dataTransfer) return;
  draggedListItem = {
    kind: handle.dataset.listKind,
    index: Number(handle.dataset.index),
  };
  event.dataTransfer.effectAllowed = "move";
  event.dataTransfer.setData("text/plain", `list:${draggedListItem.kind}:${draggedListItem.index}`);
  handle.closest(".reorderable-list-item").classList.add("dragging");
});

document.addEventListener("dragover", (event) => {
  if (!draggedListItem) return;
  const row = event.target.closest(`[data-list-drop-kind="${draggedListItem.kind}"]`);
  if (row) {
    draggedListItem.target?.classList.remove("drop-target");
    draggedListItem.target = Number(row.dataset.listDropIndex) === draggedListItem.index ? null : row;
    draggedListItem.target?.classList.add("drop-target");
  }
  if (!draggedListItem.target) return;
  event.preventDefault();
  if (event.dataTransfer) event.dataTransfer.dropEffect = "move";
});

document.addEventListener("drop", (event) => {
  if (!draggedListItem?.target) return;
  event.preventDefault();
  const { kind, index, target } = draggedListItem;
  const destination = Number(target.dataset.listDropIndex);
  clearListItemDrag();
  moveListItem(kind, index, destination > index ? destination + 1 : destination);
});

document.querySelector(".sidebar").addEventListener("dragend", clearListItemDrag);

$("undo").addEventListener("click", undo);
$("redo").addEventListener("click", redo);
$("save").addEventListener("click", save);
$("id-filter").addEventListener("input", (event) => setIdFilter(event.target.value));
$("editor-switch").addEventListener("click", guardEditorNavigation);
$("playthrough-dungeon-tab").addEventListener("click", guardEditorNavigation);
$("unsaved-navigation-dialog").addEventListener("click", (event) => {
  const choice = event.target.closest("[data-navigation-choice]")?.dataset.navigationChoice;
  if (choice) handleNavigationChoice(choice);
});
$("unsaved-navigation-dialog").addEventListener("close", () => {
  pendingEditorNavigationUrl = null;
});
window.addEventListener("keydown", (event) => {
  if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "s") {
    event.preventDefault();
    if (document.activeElement?.matches("input, textarea, select")) document.activeElement.blur();
    save();
  } else if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "z") {
    event.preventDefault();
    event.shiftKey ? redo() : undo();
  }
});
window.addEventListener("beforeunload", (event) => {
  if (state.dirty) {
    event.preventDefault();
    event.returnValue = "";
  }
});

configureEditorNavigation();
if (isPlaythrough) {
  document.body.classList.add("playthrough-editor");
  document.title = "DA ZERO — 通しテストエディタ";
  document.querySelector("h1").textContent = "通しテストエディタ";
  $("list-tab-event").textContent = "簡易イベント";
  $("list-panel-event").querySelector("h2").textContent = "簡易イベント";
  $("save").textContent = "保存";
}

(async function initialize() {
  try {
    const parameters = new URLSearchParams(location.search);
    pendingActorEventDraft = loadPendingActorEventDraft();
    actorEventReturnMapId = pendingActorEventDraft?.data?.map_id || null;
    const uiSettings = loadUiSettings();
    // Accept older map-editor links while selecting by the complete ID.
    const namespace = parameters.get("namespace");
    const event = parameters.get("event");
    const requestedEvent = event && namespace && !event.includes(".") ? `${namespace}.${event}` : event;
    const requestedListTab = parameters.get("tab") ?? uiSettings.listTab;
    state.filterText = "";
    applyDocument(await api("/api/document"), requestedEvent, requestedListTab);
    if (pendingActorEventDraftId) {
      if (!pendingActorEventDraft?.data?.map_id) {
        throw new Error("イベント追加用のマップ内容を復元できませんでした。");
      }
      const created = addEvent(true);
      configureEditorNavigation();
      toast(`${pendingActorEventDraft.actor_id}用の${created.id}を追加しました。`);
    }
  } catch (error) {
    toast(error.message);
  }
})();
