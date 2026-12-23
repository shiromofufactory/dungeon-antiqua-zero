import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';
import vm from 'node:vm';

const source = readFileSync(new URL('../tools/event_editor/static/app.js', import.meta.url), 'utf8');
const names = ['isCommandGroup', 'commandGroups', 'snapshot', 'begin', 'commit', 'restore', 'undo', 'redo', 'normalize',
  'currentFlag', 'currentBattle', 'currentEvent', 'currentMission', 'currentMessage', 'listForKind', 'moveListItem', 'currentMenuEntry',
  'commandAt', 'listAt', 'commandPath', 'isDescendantList', 'moveCommand'];
const declarations = names.map((name) => {
  const start = source.indexOf(`function ${name}(`);
  assert.notEqual(start, -1, name);
  const next = source.slice(start + 1).search(/\n(?:async )?function /);
  assert.notEqual(next, -1, name);
  return source.slice(start, start + next + 1);
}).join('\n');
const dragStart = source.indexOf('function clearCommandDrag(');
const dragEnd = source.indexOf('$("undo").addEventListener', dragStart);
assert.notEqual(dragStart, -1);
assert.notEqual(dragEnd, -1);

function editor(isPlaythrough = false) {
  const nodes = [];
  function node(classes = '', dataset = {}, parent = null) {
    const tokens = new Set(classes.split(' ').filter(Boolean));
    const handlers = new Map();
    const result = {
      dataset, parent,
      classList: {
        add: (...values) => values.forEach((value) => tokens.add(value)),
        remove: (...values) => values.forEach((value) => tokens.delete(value)),
        contains: (value) => tokens.has(value),
        toggle: (value, enabled) => enabled ? tokens.add(value) : tokens.delete(value),
      },
      matches: (selector) => selector.split(',').some((part) => {
        if (part.includes(':not(.invalid)') && tokens.has('invalid')) return false;
        const positive = part.replaceAll(':not(.invalid)', '');
        return [...positive.matchAll(/\.([\w-]+)/g)].every(([, value]) => tokens.has(value))
          && [...positive.matchAll(/\[data-([\w-]+)(?:="([^"]*)")?\]/g)].every(([, key, value]) => {
            const actual = dataset[key.replace(/-([a-z])/g, (_, letter) => letter.toUpperCase())];
            return value === undefined ? actual !== undefined : actual === value;
          });
      }),
      closest: (selector) => result.matches(selector) ? result : parent?.closest(selector) || null,
      addEventListener: (type, handler) => {
        if (!handlers.has(type)) handlers.set(type, []);
        handlers.get(type).push(handler);
      },
      dispatch(type, event) {
        for (const handler of handlers.get(type) || []) handler(event);
        parent?.dispatch(type, event);
      },
    };
    nodes.push(result);
    return result;
  }
  const document = node();
  document.body = node('', {}, document);
  document.querySelectorAll = (selector) => nodes.filter((item) => item.matches(selector));
  document.querySelector = (selector) => document.querySelectorAll(selector)[0] || null;
  const sidebar = node('sidebar', {}, document.body);
  const commands = node('', {}, document.body);
  const outside = node('', {}, document.body);
  const state = {
    collapsedCommands: new WeakSet(),
    data: { format_version: 1, events: ['first', 'second', 'third'].map((id) => ({
      id, commands: [{ command: 'wait', frames: 1 }, { command: 'wait', frames: 2 },
        { command: 'branch', condition: { type: 'any_member_dead' }, then: [], else: [] }],
    })) },
    flags: ['first', 'second', 'third'].map((flag_id) => ({ flag_id })),
    missions: ['first', 'second', 'third'].map((id) => ({ id })),
    messages: ['first', 'second', 'third'].map((message_id) => ({ message_id })),
    selectedFlag: 0, selectedEvent: 0, selectedMission: 0, selectedMessage: 0,
    mode: 'event', history: [], future: [], dirty: false,
  };
  const context = vm.createContext({ state, document, $: () => commands,
    isPlaythrough, LIST_TABS: ['flag', 'event', 'mission', 'message'], render() {}, schedule() {} });
  if (isPlaythrough) state.data.menu = [];
  vm.runInContext(`let draggedCommand = null; let draggedListItem = null;\n${declarations}\n${source.slice(dragStart, dragEnd)}`, context);
  function fire(type, target) {
    const event = { target, defaultPrevented: false, preventDefault() { this.defaultPrevented = true; },
      dataTransfer: { setData() {}, dropEffect: 'none' } };
    target.dispatch(type, event);
    return event;
  }
  function commandDrag(index = 0, listPath = '') {
    const card = node('command', {}, commands);
    const handle = node('', { commandDrag: '', index: String(index), listPath }, card);
    fire('dragstart', handle);
    return handle;
  }
  const commandZone = (index, listPath = '') => node('command-drop-zone', {
    dropListPath: listPath, dropIndex: String(index),
  }, commands);
  const listZone = (kind, index) => node('reorderable-list-item', {
    listDropKind: kind, listDropIndex: String(index),
  }, sidebar);
  return { state, context, node, fire, sidebar, commands, outside, commandDrag, commandZone, listZone };
}

test('command drops outside the highlighted frame use it and remain one undo step', () => {
  const { state, context, fire, outside, commandDrag, commandZone } = editor();
  const zone = commandZone(3);
  commandDrag();
  fire('dragover', zone);
  assert.equal(zone.classList.contains('active'), true);
  assert.equal(fire('dragover', outside).defaultPrevented, true);
  assert.equal(fire('drop', outside).defaultPrevented, true);
  assert.deepEqual(state.data.events[0].commands.map((command) => command.frames), [2, undefined, 1]);
  assert.equal(zone.classList.contains('active'), false);
  assert.equal(state.history.length, 1);
  context.undo();
  assert.deepEqual(Array.from(state.data.events[0].commands, (command) => command.frames), [1, 2, undefined]);
  context.redo();
  assert.equal(state.data.events[0].commands[2].frames, 1);
  assert.equal(fire('drop', outside).defaultPrevented, false);
  assert.equal(state.history.length, 1);
});

test('a folded branch and its folded child follow a drag, undo and redo', () => {
  const { state, context, fire, outside, commandDrag, commandZone } = editor();
  const commands = () => state.data.events[0].commands;
  const message = {command: 'message', message_id: 'greeting'};
  commands()[2].then.push(message);
  state.collapsedCommands.add(commands()[2]);
  state.collapsedCommands.add(message);
  function check(index) {
    assert.ok(state.collapsedCommands.has(commands()[index]));
    assert.ok(state.collapsedCommands.has(commands()[index].then[0]));
    assert.equal(commands().filter(command => state.collapsedCommands.has(command)).length, 1);
  }
  commandDrag(2);
  fire('dragover', commandZone(0));
  fire('drop', outside);
  check(0);
  context.undo();
  check(2);
  context.redo();
  check(0);
});

test('dropping a folded branch on a simple event moves both arms before its end in one undo step', () => {
  const {state, context, fire, node, commandDrag, commandZone, listZone, outside} = editor(true);
  const branch = {
    command: 'branch', condition: {type: 'member_in_party', character_key: 'Priest'},
    then: [{command: 'message', text_ja: ['再会']}],
    else: [{command: 'branch', condition: {type: 'any_member_dead'}, then: [{command: 'recover_party'}], else: []}],
  };
  const choose = {command: 'choose_facility', facilities: [
    {command: 'custom_facility', name: '教会', event_id: 'third'},
  ]};
  const end = {command: 'end_event'};
  state.data.events[0].commands = [branch, choose];
  state.data.events[2].commands = [end];
  state.collapsedCommands.add(branch);
  state.collapsedCommands.add(branch.else[0]);
  const frame = commandZone(2);
  const row = listZone('event', 2);
  const label = node('', {}, row);
  const before = JSON.stringify(state.data);
  commandDrag();
  fire('dragover', frame);
  assert.equal(fire('dragover', label).dataTransfer.dropEffect, 'move');
  assert.equal(frame.classList.contains('active'), false);
  assert.equal(row.classList.contains('drop-target'), true);
  assert.equal(fire('drop', outside).defaultPrevented, true);
  assert.equal(row.classList.contains('drop-target'), false);
  assert.equal(state.history.length, 1);
  assert.equal(state.selectedEvent, 2);
  assert.deepEqual(state.data.events[0].commands, [choose]);
  assert.deepEqual(state.data.events[2].commands, [branch, end]);
  const after = JSON.stringify(state.data);
  context.undo();
  assert.equal(state.selectedEvent, 0);
  assert.equal(JSON.stringify(state.data), before);
  assert.ok(state.collapsedCommands.has(context.currentEvent().commands[0]));
  context.redo();
  assert.equal(state.selectedEvent, 2);
  assert.equal(JSON.stringify(state.data), after);
  assert.ok(state.collapsedCommands.has(context.currentEvent().commands[0].else[0]));
});

test('commands dropped on an event run before its switch', () => {
  const {state, fire, commandDrag, listZone} = editor();
  const moved = state.data.events[0].commands[0];
  const target = state.data.events[1];
  const transfer = {command: 'switch_event', event_id: 'third'};
  target.commands = [transfer];
  commandDrag();
  fire('dragover', listZone('event', 1));
  fire('drop', listZone('event', 1));
  assert.deepEqual(target.commands, [moved, transfer]);
});

test('nested commands move to empty and populated events without reordering events', () => {
  for (const initial of [[], [{command: 'message', message_id: 'test.intro'}]]) {
    const {state, fire, commandDrag, listZone} = editor();
    const source = state.data.events[0].commands[2].then;
    const moved = {command: 'recover_party'};
    source.push(moved, {command: 'end_event'});
    state.data.events[1].commands = [...initial];
    const row = listZone('event', 1);
    commandDrag(0, '2/then');
    fire('dragover', row);
    fire('drop', row);
    assert.deepEqual(source, [{command: 'end_event'}]);
    assert.deepEqual(state.data.events.map(({id}) => id), ['first', 'second', 'third']);
    assert.deepEqual(state.data.events[1].commands, [...initial, moved]);
    assert.equal(state.selectedEvent, 1);
  }
});

test('command destination switches between event rows and frames and cancels on the current event or dragend', () => {
  const {state, fire, commandDrag, commandZone, listZone, outside} = editor();
  const current = listZone('event', 0);
  current.classList.add('active');
  const row = listZone('event', 1);
  const frame = commandZone(3);
  const handle = commandDrag();
  fire('dragover', row);
  fire('dragover', current);
  assert.equal(row.classList.contains('drop-target'), false);
  assert.ok(current.classList.contains('active'));
  assert.equal(fire('drop', current).defaultPrevented, false);
  fire('dragover', row);
  fire('dragend', handle);
  assert.equal(row.classList.contains('drop-target'), false);
  assert.equal(fire('drop', outside).defaultPrevented, false);
  assert.equal(state.history.length, 0);
  commandDrag();
  fire('dragover', row);
  fire('dragover', frame);
  assert.equal(row.classList.contains('drop-target'), false);
  fire('drop', outside);
  assert.equal(state.selectedEvent, 0);
  assert.equal(state.data.events[0].commands.at(-1).frames, 1);
});

test('moving onto another command frame replaces the highlighted destination', () => {
  const { state, fire, outside, commandDrag, commandZone } = editor();
  const first = commandZone(3);
  const next = commandZone(2);
  commandDrag();
  fire('dragover', first);
  fire('dragover', next);
  assert.equal(first.classList.contains('active'), false);
  assert.equal(next.classList.contains('active'), true);
  fire('drop', outside);
  assert.deepEqual(state.data.events[0].commands.map((command) => command.frames), [2, 1, undefined]);
});

test('a drop follows the displayed command frame even when its event target is another frame', () => {
  const { state, fire, commandDrag, commandZone } = editor();
  const highlighted = commandZone(3);
  const other = commandZone(1);
  commandDrag();
  fire('dragover', highlighted);
  fire('drop', other);
  assert.deepEqual(state.data.events[0].commands.map((command) => command.frames), [2, undefined, 1]);
});

test('highlighted branch lists accept an outside drop while descendants remain invalid', () => {
  const { state, fire, outside, commandDrag, commandZone } = editor();
  const nested = commandZone(0, '2/then');
  commandDrag();
  fire('dragover', nested);
  fire('drop', outside);
  assert.equal(state.data.events[0].commands[1].then[0].frames, 1);

  const invalid = commandZone(0, '1/then');
  commandDrag(1);
  assert.equal(invalid.classList.contains('invalid'), true);
  assert.equal(fire('dragover', invalid).defaultPrevented, false);
  assert.equal(invalid.classList.contains('active'), false);
  assert.equal(fire('drop', invalid).defaultPrevented, false);
  assert.equal(state.history.length, 1);
});

for (const kind of ['flag', 'event', 'mission', 'message']) {
  test(`${kind}: highlighted row accepts drops outside the sidebar and preserves selection and undo`, () => {
    const { state, context, node, fire, sidebar, outside, listZone } = editor();
    const zone = listZone(kind, 2);
    const item = node('reorderable-list-item', {}, sidebar);
    const handle = node('', { listItemDrag: '', listKind: kind, index: '0' }, item);
    fire('dragstart', handle);
    fire('dragover', zone);
    assert.equal(zone.classList.contains('drop-target'), true);
    assert.equal(fire('dragover', outside).defaultPrevented, true);
    assert.equal(fire('drop', outside).defaultPrevented, true);
    const id = (record) => record.flag_id || record.message_id || record.id;
    assert.deepEqual(Array.from(context.listForKind(kind), id), ['second', 'third', 'first']);
    assert.equal(state[`selected${kind[0].toUpperCase()}${kind.slice(1)}`], 2);
    assert.equal(zone.classList.contains('drop-target'), false);
    assert.equal(state.history.length, 1);
    context.undo();
    assert.deepEqual(Array.from(context.listForKind(kind), id), ['first', 'second', 'third']);
    context.redo();
    assert.deepEqual(Array.from(context.listForKind(kind), id), ['second', 'third', 'first']);
  });
}

test('a nested row label targets its position, returning to the source cancels the move', () => {
  const { state, node, fire, listZone } = editor();
  const item = listZone('event', 2);
  const handle = node('', { listItemDrag: '', listKind: 'event', index: '2' }, item);
  const target = listZone('event', 1);
  target.classList.add('active');
  const label = node('', {}, target);
  fire('dragstart', handle);
  fire('dragover', label);
  fire('dragover', item);
  assert.equal(target.classList.contains('drop-target'), false);
  assert.equal(fire('drop', item).defaultPrevented, false);
  fire('dragend', handle);
  assert.equal(state.history.length, 0);
  fire('dragstart', handle);
  fire('dragover', label);
  fire('drop', label);
  assert.deepEqual(state.data.events.map(({ id }) => id), ['first', 'third', 'second']);
  assert.equal(target.classList.contains('active'), true);
});

test('ending a drag clears its highlight, and external drags cannot reorder commands', () => {
  const { state, fire, outside, commandDrag, commandZone } = editor();
  const zone = commandZone(3);
  assert.equal(fire('dragover', zone).defaultPrevented, false);
  assert.equal(fire('drop', zone).defaultPrevented, false);
  const handle = commandDrag();
  fire('dragover', zone);
  fire('dragend', handle);
  assert.equal(zone.classList.contains('active'), false);
  assert.equal(fire('dragover', outside).defaultPrevented, false);
  assert.equal(fire('drop', outside).defaultPrevented, false);
  assert.equal(state.history.length, 0);
});
