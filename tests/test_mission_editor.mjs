import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';
import vm from 'node:vm';

const source = readFileSync(new URL('../tools/event_editor/static/app.js', import.meta.url), 'utf8');
const handlerStart = source.indexOf('document.body.addEventListener("click",');
const handlerEnd = source.indexOf('\nfunction clearCommandDrag(', handlerStart + 1);
assert.notEqual(handlerStart, -1);
assert.notEqual(handlerEnd, -1);
const names = ['isCommandGroup', 'commandGroups', 'snapshot', 'begin', 'commit', 'restore', 'undo', 'redo', 'normalize', 'currentFlag', 'currentMission', 'currentBattle', 'currentEvent', 'currentMessage', 'listForKind', 'insertListItem', 'moveListItem', 'currentMenuEntry', 'commandAt', 'conditionAt', 'defaultCondition', 'uniqueId', 'linesFromTextarea', 'requestBody', 'renderMissionEditor', 'topLevelConditions', 'renderTopLevelConditions', 'renderCondition', 'field', 'options', 'noteSummary', 'flagOptions', 'fullFlags', 'renderMessagePreview', 'renderFacePreview', 'messagePortraitPosition'];
const declarations = names.map((name) => {
  const start = source.indexOf(`function ${name}(`);
  assert.notEqual(start, -1);
  const next = source.slice(start + 1).search(/\n(?:async )?function /);
  assert.notEqual(next, -1);
  return source.slice(start, start + next + 1);
}).join('\n');

function editor() {
  const state = {
    collapsedCommands: new WeakSet(),
    data: { format_version: 1, events: [] }, flags: [{ flag_id: 'quest.started' }],
    reservedFlags: [],
    missions: [
      { id: 'z_first', message: { text_ja: ['最初'], text_en: [], text_zhcn: [] } },
      { id: 'a_second', message: { text_ja: ['次'], text_en: [], text_zhcn: [] } },
    ],
    messages: [{ message_id: 'event.first', text_ja: ['最初'] }, { message_id: 'event.second', text_ja: ['次'] }],
    selectedFlag: 0, selectedMission: 0, selectedEvent: 0, selectedMessage: 0, mode: 'mission',
    history: [], future: [], dirty: false, catalogs: {},
  };
  const handlers = new Map();
  const node = { addEventListener: (event, handler) => handlers.set(event, handler) };
  const context = vm.createContext({ state, isPlaythrough: false, LIST_TABS: ['event', 'flag', 'mission', 'message'],
    document: { body: node }, render() {}, schedule() {}, $: () => node, esc: (value) => String(value ?? ''),
  });
  vm.runInContext(declarations, context);
  vm.runInContext(source.slice(handlerStart, handlerEnd), context);
  return { state, context, node, handlers };
}

test('mission order, selection and message edits survive undo and redo and enter the save payload', () => {
  const { state, context } = editor();
  assert.equal(context.moveListItem('mission', 0, 2), true);
  assert.deepEqual(state.missions.map((mission) => mission.id), ['a_second', 'z_first']);
  assert.equal(state.selectedMission, 1);
  context.commit(() => { context.currentMission().message.text_ja = ['変更']; });
  const payload = JSON.parse(context.requestBody());
  assert.deepEqual(payload.missions.map((mission) => mission.id), ['a_second', 'z_first']);
  assert.deepEqual(payload.missions[1].message.text_ja, ['変更']);
  assert.deepEqual(payload.messages[0].text_ja, ['最初']);
  assert.equal(payload.selectedMission, undefined);
  context.undo();
  assert.equal(context.currentMission().message.text_ja[0], '最初');
  context.undo();
  assert.equal(context.currentMission().id, 'z_first');
  assert.equal(state.selectedMission, 0);
  context.redo();
  assert.equal(state.selectedMission, 1);
  context.redo();
  assert.equal(context.currentMission().message.text_ja[0], '変更');
});

test('message and mission edits keep internal blank lines in save payload and undo', () => {
  for (const mode of ['message', 'mission']) {
    const { state, context, handlers } = editor();
    state.mode = mode;
    handlers.get('change')({ target: {
      dataset: mode === 'mission' ? { missionMessageField: 'text_ja' } : { messageField: 'text_ja' },
      value: '\r\n \r\nあいうえお\r\n\r\nかきくけこ\r\nさしすせそ\r\n\t\r\n',
    } });
    const expected = ['あいうえお', '', 'かきくけこ', 'さしすせそ'];
    const savedMessage = () => {
      const payload = JSON.parse(context.requestBody());
      return mode === 'mission' ? payload.missions[0].message : payload.messages[0];
    };
    assert.deepEqual(savedMessage().text_ja, expected);
    if (mode === 'message') {
      const preview = context.renderMessagePreview('event.first');
      assert.match(preview, /<p>あいうえお<\/p><p><br><\/p>/);
      assert.doesNotMatch(preview, /かきくけこ|さしすせそ/);
    }
    context.undo();
    assert.equal(savedMessage().text_ja[0], '最初');
    context.redo();
    assert.deepEqual(savedMessage().text_ja, expected);
    assert.deepEqual(Array.from(context.linesFromTextarea('先頭\n\n\n末尾')), ['先頭', '', '', '末尾']);
    assert.deepEqual(Array.from(context.linesFromTextarea(' \n\t\n　')), []);
    assert.deepEqual(Array.from(context.linesFromTextarea('  本文  \n \t\n末尾')), ['  本文  ', ' \t', '末尾']);
  }
});

test('existing mission all groups show their children directly and keep nested conditions editable', () => {
  const { state, context, node, handlers } = editor();
  const mission = context.commandAt('mission');
  mission.condition = context.defaultCondition('all');
  context.conditionAt(mission, 'condition').conditions.push(context.defaultCondition('not'));
  handlers.get('change')({target: {
    dataset: {condCommand: 'mission', condPath: 'condition/conditions/1/condition', condField: 'flag_id'},
    value: 'quest.done',
  }});
  assert.equal(mission.condition.conditions[1].condition.flag_id, 'quest.done');
  assert.equal(mission.condition.conditions[0].flag_id, 'quest.started');
  assert.deepEqual(state.data.events, []);
  context.renderMissionEditor();
  assert.match(node.innerHTML, /表示条件（すべて満たす）/);
  assert.doesNotMatch(node.innerHTML, /data-cond-path="condition"/);
  assert.match(node.innerHTML, /data-cond-path="condition\/conditions\/0"/);
  assert.match(node.innerHTML, /data-cond-path="condition\/conditions\/1\/condition"/);
});

test('new missions start with an empty condition list and save added conditions under all', () => {
  const { state, context, node, handlers } = editor();
  const click = (action, index) => handlers.get('click')({
    target: {closest: () => ({dataset: {action, commandPath: 'mission', index}})},
  });
  const savedCondition = () => JSON.parse(context.requestBody()).missions[state.selectedMission].condition;
  click('add-mission');
  context.renderMissionEditor();
  assert.match(node.innerHTML, /常に表示します/);
  assert.equal(savedCondition(), undefined);

  click('add-top-level-condition');
  const condition = {type: 'all', conditions: [{type: 'flag_set', flag_id: 'quest.started'}]};
  assert.deepEqual(savedCondition(), condition);
  click('delete-top-level-condition', '0');
  assert.equal(savedCondition(), undefined);
  context.undo();
  assert.deepEqual(savedCondition(), condition);
  context.redo();
  assert.equal(savedCondition(), undefined);
});

test('adding and deleting a mission adds and deletes its single inline message', () => {
  const { state, context, node, handlers } = editor();
  const click = (action) => handlers.get('click')({ target: { closest: () => ({ dataset: { action } }) } });
  click('add-mission');
  const mission = JSON.parse(context.requestBody()).missions[state.selectedMission];
  assert.deepEqual(mission, {
    id: 'mission_1',
    message: { text_ja: ['ミッションの内容'], text_en: [], text_zhcn: [] },
  });
  context.renderMissionEditor();
  assert.doesNotMatch(node.innerHTML, /制作メモ|メッセージID|new-mission-message/);
  assert.match(node.innerHTML, /<textarea[^>]+data-mission-message-field="text_ja">ミッションの内容<\/textarea>/);
  assert.match(node.innerHTML, /data-mission-message-field="text_en"/);
  assert.match(node.innerHTML, /data-mission-message-field="text_zhcn"/);
  click('delete-mission');
  assert.equal(state.missions.length, 2);
  assert.equal(state.messages.length, 2);
  context.undo();
  assert.deepEqual(JSON.parse(context.requestBody()).missions[state.selectedMission], mission);
});
