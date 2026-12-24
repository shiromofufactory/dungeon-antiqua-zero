import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';
import vm from 'node:vm';

const source = readFileSync(new URL('../tools/event_editor/static/app.js', import.meta.url), 'utf8');
const names = ['filteredList', 'emptyListMessage', 'setIdFilter', 'listForKind', 'insertListItem', 'moveListItem', 'currentMenuEntry',
  'renderLists', 'currentFlag', 'battleIds', 'currentBattle', 'currentEvent', 'currentMission', 'currentMessage',
  'isCommandGroup', 'commandGroups', 'snapshot', 'begin', 'commit', 'restore', 'normalize', 'undo', 'redo', 'uniqueId', 'addEvent',
  'eventIdPrefix', 'requestBody', 'savePendingActorEventLink', 'renderBattleEditor',
  'renderMessageEditor', 'updateMessageLineFeedback', 'linesFromTextarea', 'issuePath', 'renderIssues',
  'renderFlagEditor', 'field', 'options', 'changeFlagId', 'fullFlags'];
const declarations = names.map((name) => {
  const start = source.search(new RegExp(`(?:async )?function ${name}\\(`));
  assert.notEqual(start, -1);
  const next = source.slice(start + 1).search(/\n(?:async )?function /);
  assert.notEqual(next, -1);
  return source.slice(start, start + next + 1);
}).join('\n');

function editor() {
  const ids = ['common.first', 'forest.other', 'common.last', 'village.hidden'];
  const state = {
    collapsedCommands: new WeakSet(),
    battles: [{battle_id:'common_battle_a', monster_keys:['SLIME']}, {battle_id:'forest_battle_b', monster_keys:['SLIME']}, {battle_id:'common_battle_c', monster_keys:['SLIME']}, {battle_id:'forest_battle_d', monster_keys:['SLIME']}], selectedBattle: 2,
    data: { format_version: 1, events: ids.map((id) => ({ id, commands: [], note: 'common note' })) },
    flags: ids.map((id) => ({ flag_id: id, note: 'common note' })),
    flagOrigins: Object.fromEntries(ids.map(id => [id, id])),
    reservedFlags: [],
    missions: ids.map((id) => ({ id: id.replace('.', '_'), message: { text_ja: [`日本語 ${id}`, '本文の2行目'] } })),
    messages: ids.map((id) => ({ message_id: id, text_ja: ['common body'] })),
    selectedFlag: 2, selectedEvent: 2, selectedMission: 2, selectedMessage: 2,
    filterText: '', mode: 'event', dirty: false, history: [], future: [],
    catalogs: { monster_keys: ['SLIME', 'BAT'] },
  };
  const nodes = new Map();
  const node = (id) => {
    if (!nodes.has(id)) nodes.set(id, { innerHTML: '', className: '' });
    return nodes.get(id);
  };
  const context = vm.createContext({ state, isPlaythrough: false, LIST_TABS: ['flag', 'event', 'mission', 'message', 'battle'],
    document: { querySelectorAll: () => [] }, $: node, render() {}, schedule() {}, clearListItemDrag() {}, updateStatus() {},
    esc: (value) => String(value ?? ''), noteSummary: (value) => value,
    pendingActorEventDraft: null, pendingActorEventDraftId: null, actorEventReturnMapId: null,
    sessionStorage: { removeItem() {} }, toast() {},
  });
  vm.runInContext(declarations, context);
  return { state, context, node };
}

test('message issues show the current ID even when invalid or filtered out, preserving field and line indices', () => {
  const { state, context, node } = editor();
  state.filterText = 'forest';
  state.messages[2].message_id = 'town.Greeting';
  state.diagnostics = [
    { severity: 'error', path: 'messages[2].message_id', code: 'invalid_message_id' },
    { severity: 'warning', path: 'messages[2].text_ja[1]', code: 'message_line_too_long' },
  ];
  context.renderIssues();
  const html = node('issues').innerHTML;
  assert.ok(html.includes('messages["town.Greeting"].message_id · invalid_message_id'));
  assert.ok(html.includes('messages["town.Greeting"].text_ja[1] · message_line_too_long'));
  assert.equal(state.diagnostics[0].path, 'messages[2].message_id');

  state.messages[2].message_id = 'town.greeting';
  assert.equal(context.issuePath('messages[2]'), 'messages["town.greeting"]');
  state.messages[2].message_id = '';
  assert.equal(context.issuePath('messages[2].message_id'), 'messages[2].message_id');
  assert.equal(context.issuePath('messages[999]'), 'messages[999]');
  assert.equal(context.issuePath('events[2].commands[1].message_id'), 'events[2].commands[1].message_id');
});

test('reserved flag can be searched and inspected without appearing in editable data', () => {
  const { state, context, node } = editor();
  const flagId = 'progress.fiora_awakened';
  state.reservedFlags = [{ flag_id: flagId, note: 'フィオラの覚醒' }];
  state.mode = 'flag';
  state.selectedReservedFlag = flagId;
  context.setIdFilter('progress');
  context.renderFlagEditor();

  assert.match(node('flags').innerHTML, /data-action="select-reserved-flag"/);
  assert.doesNotMatch(node('flags').innerHTML, /draggable/);
  assert.match(node('event-editor').innerHTML, /readonly value="progress.fiora_awakened"/);
  assert.doesNotMatch(node('event-editor').innerHTML, /delete-flag|data-flag-field/);
  assert.ok(!JSON.parse(context.requestBody()).flags.some((flag) => flag.flag_id === flagId));
});

test('renaming a flag updates nested references and preserves its original ID through undo and redo', () => {
  const { state, context } = editor();
  const oldId = 'common.last';
  state.data.events[0].commands = [{
    command: 'branch', condition: { type: 'not', condition: { type: 'flag_set', flag_id: oldId } },
    then: [{ command: 'clear_flag', flag_id: oldId }], else: [{ command: 'set_flag', flag_id: 'common.first' }],
  }];
  state.missions[0].condition = { type: 'all', conditions: [{ type: 'flag_not_set', flag_id: oldId }] };
  state.reservedFlags = [{ flag_id: 'progress.fiora_awakened' }];
  for (const invalidId of ['common.first', 'progress.fiora_awakened', 'Invalid ID']) {
    const input = { value: invalidId };
    context.changeFlagId(input);
    assert.equal(input.value, oldId);
    assert.equal(state.history.length, 0);
  }
  const check = (id, renames) => {
    const payload = JSON.parse(context.requestBody());
    const branch = payload.data.events[0].commands[0];
    assert.equal(payload.flags[2].flag_id, id);
    assert.equal(branch.condition.condition.flag_id, id);
    assert.equal(branch.then[0].flag_id, id);
    assert.equal(branch.else[0].flag_id, 'common.first');
    assert.equal(payload.missions[0].condition.conditions[0].flag_id, id);
    assert.deepEqual(payload.flag_renames, renames);
  };
  context.changeFlagId({ value: 'quest.intermediate' });
  context.changeFlagId({ value: 'quest.renamed' });
  check('quest.renamed', { [oldId]: 'quest.renamed' });
  context.undo();
  check('quest.intermediate', { [oldId]: 'quest.intermediate' });
  context.redo();
  check('quest.renamed', { [oldId]: 'quest.renamed' });
  context.changeFlagId({ value: oldId });
  check(oldId, {});
});

test('the mission list joins all Japanese lines and reflects edits to later lines', () => {
  const { state, context, node } = editor();
  state.mode = 'mission';
  context.renderLists();
  assert.match(node('missions').innerHTML, /<small>日本語 common\.first 本文の2行目<\/small>/);
  assert.doesNotMatch(node('missions').innerHTML, /common body/);
  context.currentMission().message.text_ja[1] = '変更後の2行目';
  context.currentMission().message.text_ja.push('続く3行目');
  context.renderLists();
  assert.match(node('missions').innerHTML, /<small>日本語 common\.last 変更後の2行目 続く3行目<\/small>/);
});

for (const [kind, idField, listNode] of [
  ['flag', 'flag_id', 'flags'], ['event', 'id', 'events'],
  ['mission', 'id', 'missions'], ['message', 'message_id', 'messages'], ['battle', 'battle_id', 'battles'],
]) {
  test(`${kind}: ID substring filtering preserves original indices, selection and full save payload`, () => {
    const { state, context, node } = editor();
    state.mode = kind;
    const before = context.requestBody();
    context.setIdFilter('  CoMmOn  ');
    const rows = context.filteredList(kind);
    assert.deepEqual(Array.from(rows, (row) => row.index), [0, 2]);
    const html = node(listNode).innerHTML;
    assert.match(html, /data-index="2"/);
    assert.doesNotMatch(html, /data-index="1"/);
    assert.deepEqual([...html.matchAll(/data-list-drop-index="(\d+)"/g)].map((match) => match[1]), ['0', '2']);
    assert.doesNotMatch(html, /list-drop-zone/);
    assert.equal(state[`selected${kind[0].toUpperCase()}${kind.slice(1)}`], 2);
    assert.equal(context.requestBody(), before);
    assert.equal(state.dirty, false);
    assert.equal(state.history.length, 0);
    context.setIdFilter('no_match');
    assert.equal(context.filteredList(kind).length, 0);
    assert.match(node(listNode).innerHTML, /一致するIDはありません/);
    context.setIdFilter('');
    assert.equal(context.filteredList(kind).length, 4);
    assert.equal(context.requestBody(), before);
  });

  test(`${kind}: adding a nonmatching ID keeps the filter and selects the new item`, () => {
    const { state, context } = editor();
    state.mode = kind;
    const selectionKey = `selected${kind[0].toUpperCase()}${kind.slice(1)}`;
    const query = '  CoMmOn  ';
    const visibleIndices = () => Array.from(context.filteredList(kind), (row) => row.index);
    context.setIdFilter(query);
    context.commit(() => context.insertListItem(kind, { [idField]: 'new_item' }));
    assert.equal(state.filterText, query);
    assert.deepEqual(visibleIndices(), [0, 2]);
    assert.equal(state[selectionKey], 3);
    assert.equal(context.listForKind(kind)[3][idField], 'new_item');
    context.undo();
    assert.equal(state.filterText, query);
    assert.equal(state[selectionKey], 2);
    context.redo();
    assert.equal(state.filterText, query);
    assert.equal(state[selectionKey], 3);
    context.commit(() => { context.listForKind(kind)[state[selectionKey]][idField] = 'common_new'; });
    assert.deepEqual(visibleIndices(), [0, 2, 3]);
  });

  test(`${kind}: reordering filtered rows uses source indices and supports undo/redo`, () => {
    const { state, context } = editor();
    context.setIdFilter('common');
    const records = context.listForKind(kind);
    const original = records.map((item) => item[idField]);
    assert.equal(context.moveListItem(kind, 2, 0), true);
    assert.deepEqual(records.map((item) => item[idField]), [original[2], original[0], original[1], original[3]]);
    assert.equal(state[`selected${kind[0].toUpperCase()}${kind.slice(1)}`], 0);
    context.undo();
    assert.deepEqual(Array.from(context.listForKind(kind), (item) => item[idField]), original);
    context.redo();
    assert.equal(context.listForKind(kind)[0][idField], original[2]);
  });
}

test('knockout battles display the ordered five slots and save the mode with the lineup', () => {
  const { context, node } = editor();
  const lineup = ['BAT', 'SLIME', 'BAT', 'BAT', 'SLIME'];
  context.commit(() => Object.assign(context.currentBattle(), {
    mode: 'knockout', monster_keys: lineup, defeat_event_id: 'common.first',
  }));
  context.renderBattleEditor();
  const html = node('event-editor').innerHTML;
  assert.match(html, /value="knockout" selected/);
  assert.match(html, /敵の出場順（5体・上から1体ずつ）/);
  assert.equal((html.match(/data-registered-monster-index/g) || []).length, 5);
  const saved = JSON.parse(context.requestBody()).battles[2];
  assert.deepEqual(saved.monster_keys, lineup);
  assert.equal(saved.mode, 'knockout');
  assert.equal(saved.defeat_event_id, 'common.first');
  context.undo();
  context.renderBattleEditor();
  assert.match(node('event-editor').innerHTML, /敵編成（1〜5体・上から配置）/);
});

test('new events store complete IDs and avoid collisions across prefixes', () => {
  const { state, context } = editor();
  const created = context.addEvent();
  assert.equal(created.id, 'common.event_1');
  assert.equal(context.addEvent().id, 'common.event_2');
  context.pendingActorEventDraft = { data: { map_id: 'cave_b2', area_parent_id: 'cave' } };
  assert.equal(context.addEvent(true).id, 'cave.event_1');
  assert.equal(state.pendingActorEventId, 'cave.event_1');
  assert.equal(JSON.parse(context.requestBody()).namespace, undefined);
});

test('actor event links save the complete ID without adding the prefix twice', async () => {
  const { state, context } = editor();
  context.pendingActorEventDraftId = 'draft';
  context.pendingActorEventDraft = { actor_id: 'guide', data: {
    map_id: 'cave_b2', area_parent_id: 'cave', actors: [{ id: 'guide' }],
    event_triggers: [{ anchor: { kind: 'actor', actor_id: 'guide' }, event_id: '' }],
  } };
  const created = context.addEvent(true);
  let saved;
  context.mapApi = async (_path, options) => { saved = JSON.parse(options.body); return { saved: true }; };
  await context.savePendingActorEventLink();
  assert.equal(saved.data.event_triggers[0].event_id, created.id);
  assert.equal(created.id, 'cave.event_1');
  assert.equal(state.pendingActorEventId, null);
});

test('Japanese line feedback follows portrait selection and clears after a line break', () => {
  const { context, node } = editor();
  const panel = node('event-editor');
  const line = '妖精の戦士の遺骸を見た奴がいるとか・・';
  const textarea = {
    value: line, nextElementSibling: {},
    addEventListener(type, callback) { this[type] = callback; },
  };
  panel.querySelector = () => textarea;
  context.renderFacePickerControl = () => '';
  context.renderMessageEditor();
  assert.match(panel.innerHTML, /顔なし・1行19文字まで・超過時はエラー/);
  assert.equal(textarea.nextElementSibling.textContent, '');
  textarea.value = [line, '', line + '・'].join('\n');
  textarea.input();
  assert.match(textarea.nextElementSibling.textContent, /3行目（20文字）/);
  textarea.value = line + '\n・';
  textarea.input();
  assert.equal(textarea.nextElementSibling.textContent, '');
  context.currentMessage().portrait_x = 0;
  context.currentMessage().portrait_y = 0;
  context.renderMessageEditor();
  assert.match(panel.innerHTML, /顔あり・1行17文字まで・超過時は警告/);
  assert.match(textarea.nextElementSibling.textContent, /1行目（19文字）/);
});
