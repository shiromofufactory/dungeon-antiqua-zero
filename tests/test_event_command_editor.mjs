import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';
import vm from 'node:vm';

const source = readFileSync(new URL('../tools/event_editor/static/app.js', import.meta.url), 'utf8');
const optionStart = source.indexOf('const FIELD_COMMAND_OPTIONS = [');
const optionEnd = source.indexOf('let token', optionStart);
const handlerStart = source.indexOf('document.body.addEventListener("click",');
const handlerEnd = source.indexOf('\nfunction clearCommandDrag(', handlerStart + 1);
assert.notEqual(handlerStart, -1);
assert.notEqual(handlerEnd, -1);
const names = [
  'isCommandGroup', 'commandGroups', 'snapshot', 'begin', 'commit', 'restore', 'undo', 'redo', 'normalize',
  'battleIds', 'currentBattle', 'currentEvent', 'commandAt', 'conditionAt', 'listAt', 'commandPath', 'fullFlags', 'messageIds', 'messageRows', 'saveMessageRows', 'messageSpeaker', 'renderMessageMember', 'renderMessageSequence', 'renderMessagePreview', 'renderFacePreview', 'messagePortraitPosition',
  'field', 'options', 'noteSummary', 'flagOptions', 'eventTargetOptions', 'eventSkillCharacterKeys', 'commandSummary', 'conditionSummary', 'renderCommand', 'renderDropZone',
  'renderCommandList', 'renderBranch', 'addCommand', 'defaultCondition', 'defaultCommand',
  'addDefaultCommand', 'renderCondition',
  'changeCommandType', 'requestBody', 'renderBattleEditor', 'linesFromTextarea',
  'currentMenuEntry', 'menuTargets', 'renderTravelEditor', 'locationOptions', 'mapPointFields', 'topLevelConditions', 'renderTopLevelConditions', 'renderFacilities', 'renderMenuEditor', 'renderEventEditor',
];
const declarations = names.map((name) => {
  const start = source.indexOf(`function ${name}(`);
  assert.notEqual(start, -1, name);
  const next = source.slice(start + 1).search(/\n(?:async )?function /);
  assert.notEqual(next, -1, name);
  return source.slice(start, start + next + 1);
}).join('\n');

function editor(isPlaythrough = false) {
  const state = {
    collapsedCommands: new WeakSet(),
    data: { format_version: 1, events: [{ id: 'sample.run', commands: [] }], ...(isPlaythrough ? {menu: []} : {}) },
    flags: [{ flag_id: 'story.done' }], reservedFlags: [], messages: [], missions: [],
    selectedEvent: 0, selectedFlag: 0, selectedMessage: 0, selectedMission: 0, selectedBattle: 0, selectedMenu: 0,
    mode: 'event', battles: [{battle_id:'guard',monster_keys:['Giant Spider']}], catalogs: { monster_keys: ['Giant Spider'] },
    history: [], future: [], dirty: false,
  };
  let focused = 0;
  const handlers = new Map();
  const editorNode = { addEventListener: (event, handler) => handlers.set(event, handler) };
  const context = vm.createContext({
    state, isPlaythrough, LIST_TABS: ['flag', 'event', 'mission', 'message'],
    document: { body: editorNode, querySelector: () => ({ focus: () => { focused += 1; } }) },
    $: () => editorNode,
    CSS: { escape: (value) => value },
    render() {}, schedule() {}, esc: (value) => String(value ?? ''),
  });
  vm.runInContext(`${source.slice(optionStart, optionEnd)}\n${declarations}`, context);
  vm.runInContext(source.slice(handlerStart, handlerEnd), context);
  return { state, context, handlers, editorNode, focused: () => focused };
}

test('switch_event selects another event from the same editor and supports undo and redo', () => {
  for (const simple of [false, true]) {
    const {context, handlers, state} = editor(simple);
    state.data.events.push({id: 'other.visit', [simple ? 'name' : 'note']: '教会', commands: []});
    const command = () => JSON.parse(context.requestBody()).data.events[0].commands[0];
    context.addDefaultCommand('');
    context.changeCommandType('0', 'switch_event');
    assert.deepEqual(command(), {command: 'switch_event', event_id: ''});
    const html = context.renderCommand(command(), '0', '', 0);
    assert.match(html, /value="switch_event" selected>別イベントに切り替え/);
    assert.match(html, /切り替え先.*data-command-field="event_id".*教会（other.visit）/);
    assert.doesNotMatch(html, /value="sample.run"/);
    handlers.get('change')({target: {dataset: {commandPath: '0', commandField: 'event_id'}, value: 'other.visit'}});
    assert.deepEqual(command(), {command: 'switch_event', event_id: 'other.visit'});
    context.undo();
    assert.equal(command().event_id, '');
    context.redo();
    assert.match(context.renderCommand(command(), '0', '', 0), /value="other.visit" selected/);
    state.data.events.pop();
    assert.match(context.renderCommand(command(), '0', '', 0), /other.visit（不明）/);
  }
});

test('simple events edit, reorder and undo facilities with individual conditions', () => {
  const {context, handlers, state} = editor(true);
  state.catalogs.shop_keys = ['ITEMS', 'ARMORY'];
  const command = () => JSON.parse(context.requestBody()).data.events[0].commands[0];
  const click = (action, dataset = {}) => handlers.get('click')({target: {
    closest: () => ({dataset: {action, commandPath: '0', ...dataset}}),
  }});
  const change = (dataset, value) => handlers.get('change')({target: {dataset, value}});
  context.addDefaultCommand('');
  change({commandType: '0'}, 'choose_facility');
  click('add-facility');
  const owner = '0/facilities/1';
  change({commandPath: owner, facilityField: 'command'}, 'open_shop');
  change({commandPath: owner, facilityField: 'shop_key'}, 'ARMORY');
  click('add-top-level-condition', {commandPath: owner});
  change({condCommand: owner, condPath: 'condition/conditions/0', condField: 'type'}, 'flag_not_set');

  const armory = {command: 'open_shop', shop_key: 'ARMORY', condition: {
    type: 'all', conditions: [{type: 'flag_not_set', flag_id: 'story.done'}],
  }};
  const recovery = {command: 'recover_party'};
  assert.deepEqual(command(), {command: 'choose_facility', facilities: [recovery, armory]});
  const html = context.renderCommand(command(), '0', '', 0);
  assert.match(html, /value="choose_facility" selected>行き先施設を選ぶ/);
  assert.match(html, /value="ARMORY" selected>ARMORY/);
  assert.match(html, /data-cond-command="0\/facilities\/1"/);
  assert.doesNotMatch(editor().context.renderCommand({command: 'message'}, '0', '', 0), /choose_facility/);

  click('move-facility', {index: '1', offset: '-1'});
  assert.deepEqual(command().facilities, [armory, recovery]);
  click('delete-facility', {index: '1'});
  assert.deepEqual(command().facilities, [armory]);
  context.undo();
  context.undo();
  assert.deepEqual(command().facilities, [recovery, armory]);
  context.redo();
  assert.deepEqual(command().facilities, [armory, recovery]);

  change({commandPath: '0/facilities/0', facilityField: 'command'}, 'open_magic_circle');
  assert.deepEqual(command().facilities[0], {command: 'open_magic_circle', condition: armory.condition});
  assert.match(context.renderCommand(command(), '0', '', 0), /value="open_magic_circle" selected>魔法陣/);
  context.undo();
  assert.deepEqual(command().facilities[0], armory);

  change({commandPath: '0/facilities/0', facilityField: 'command'}, 'open_trial_party');
  assert.deepEqual(command().facilities[0], {command: 'open_trial_party', condition: armory.condition});
  assert.match(context.renderCommand(command(), '0', '', 0), /value="open_trial_party" selected>アジト/);
});

test('custom facility edits its own name and simple event and preserves conditions on undo', () => {
  const {context, handlers, state} = editor(true);
  state.data.events.push({id: 'sample.church', name: 'シスターとの会話', commands: []});
  state.catalogs.shop_keys = ['ARMORY'];
  const condition = {type: 'flag_set', flag_id: 'story.done'};
  const shop = {command: 'open_shop', shop_key: 'ARMORY', condition};
  state.data.events[0].commands.push({command: 'choose_facility', facilities: [{...shop}]});
  const command = () => JSON.parse(context.requestBody()).data.events[0].commands[0];
  const change = (facilityField, value) => handlers.get('change')({target: {
    dataset: {commandPath: '0/facilities/0', facilityField}, value,
  }});
  change('command', 'custom_facility');
  change('name', '教会');
  change('event_id', 'sample.church');
  const church = {command: 'custom_facility', name: '教会', event_id: 'sample.church', condition};
  assert.deepEqual(command().facilities, [church]);
  const html = context.renderCommand(command(), '0', '', 0);
  assert.match(html, /value="custom_facility" selected>任意の施設/);
  assert.match(html, /施設名.*data-facility-field="name".*value="教会"/);
  assert.match(html, /起動イベント.*value="sample.church" selected>シスターとの会話（sample.church）/);
  assert.doesNotMatch(html, /value="sample.run"/);
  assert.equal(context.commandSummary(command()).text, '教会');
  change('command', 'open_shop');
  assert.deepEqual(command().facilities, [shop]);
  context.undo();
  assert.deepEqual(command().facilities, [church]);
  context.redo();
  assert.deepEqual(command().facilities, [shop]);
});

test('reserved flags can be selected for set_flag and conditions', () => {
  const { state, context } = editor();
  const flagId = 'progress.mystic_ultimate_unsealed';
  state.reservedFlags = [{ flag_id: flagId, note: 'テレポートを解放' }];
  assert.equal(context.defaultCommand('set_flag').flag_id, 'story.done');
  assert.match(
    context.renderCommand({command: 'set_flag', flag_id: flagId}, '0'),
    /value="progress.mystic_ultimate_unsealed" selected>.*予約済み/,
  );
  assert.match(
    context.renderCondition({type: 'flag_set', flag_id: flagId}, '0', ''),
    /value="progress.mystic_ultimate_unsealed" selected>.*予約済み/,
  );
});

test('both event editors can select, edit and undo a clear flag command', () => {
  for (const isPlaythrough of [false, true]) {
    const { context, handlers, state } = editor(isPlaythrough);
    const flagId = 'progress.mystic_ultimate_unsealed';
    state.reservedFlags = [
      {flag_id: 'progress.fiora_awakened', clearable: false},
      {flag_id: flagId, note: 'テレポートを解放', clearable: true},
    ];
    const savedCommand = () => JSON.parse(context.requestBody()).data.events[0].commands[0];
    const change = (dataset, value) => handlers.get('change')({target: {dataset, value}});
    context.addDefaultCommand('');
    change({commandType: '0'}, 'clear_flag');
    assert.deepEqual(savedCommand(), {command: 'clear_flag', flag_id: 'story.done'});

    const html = context.renderCommand(savedCommand(), '0', '', 0);
    assert.match(html, /value="clear_flag" selected>フラグを消す/);
    assert.match(html, /data-command-field="flag_id"/);
    assert.match(html, /value="progress.mystic_ultimate_unsealed".*予約済み/);
    assert.doesNotMatch(html, /progress\.fiora_awakened/);
    change({commandPath: '0', commandField: 'flag_id'}, flagId);
    assert.deepEqual(savedCommand(), {command: 'clear_flag', flag_id: flagId});
    context.undo();
    assert.equal(savedCommand().flag_id, 'story.done');
    context.redo();
    assert.equal(savedCommand().flag_id, flagId);
  }
});

test('both event editors save only the character for the player skill choice', () => {
  for (const isPlaythrough of [false, true]) {
    const { context, handlers, state } = editor(isPlaythrough);
    state.catalogs.character_keys = ['Alvan', 'Cerion', 'Fiora'];
    const saved = () => JSON.parse(context.requestBody()).data.events[0].commands[0];
    const change = (commandField, value) => handlers.get('change')({target: {
      dataset: {commandPath: '0', commandField}, value,
    }});
    const render = () => context.renderCommand(saved(), '0', '', 0);
    context.addDefaultCommand('');
    context.changeCommandType('0', 'add_skill');
    assert.match(render(), /value="add_skill" selected>スキル追加/);
    assert.match(render(), /value="Fiora" selected>フィオラ/);
    assert.match(render(), /value="Cerion" >セリオン/);
    assert.doesNotMatch(render(), /skill_key|value="Alvan"/);
    assert.deepEqual(saved(), {command: 'add_skill', character_key: 'Fiora'});
    change('character_key', 'Cerion');
    assert.deepEqual(saved(), {command: 'add_skill', character_key: 'Cerion'});
    context.undo();
    assert.deepEqual(saved(), {command: 'add_skill', character_key: 'Fiora'});
    context.redo();
    assert.deepEqual(saved(), {command: 'add_skill', character_key: 'Cerion'});
  }
});

test('forced field moves use map arrivals in normal events and no fields in simple events', () => {
  for (const isPlaythrough of [false, true]) {
    const { context, handlers, state } = editor(isPlaythrough);
    state.catalogs.map_arrival_ids = {forest: ['entrance'], village: ['gate', 'inn'], empty: []};
    const saved = () => JSON.parse(context.requestBody()).data.events[0].commands[0];
    const change = (commandField, value) => handlers.get('change')({target: {
      dataset: {commandPath: '0', commandField}, value,
    }});
    context.addDefaultCommand('');
    context.changeCommandType('0', 'force_field_move');
    const render = () => context.renderCommand(saved(), '0', '', 0);
    assert.match(render(), /value="force_field_move" selected>フィールドへ強制移動/);
    if (isPlaythrough) {
      assert.deepEqual(saved(), {command: 'force_field_move'});
      assert.doesNotMatch(render(), /data-command-field=/);
    } else {
      assert.deepEqual(saved(), {command: 'force_field_move', map_id: 'forest', arrival_id: 'entrance'});
      assert.doesNotMatch(render(), /value="empty"|value="inn"/);
      change('map_id', 'village');
      assert.equal(saved().arrival_id, 'gate');
      assert.match(render(), /data-command-field="arrival_id".*value="inn"/);
      change('arrival_id', 'inn');
      assert.equal(saved().arrival_id, 'inn');
      context.undo();
      context.undo();
      assert.equal(saved().map_id, 'forest');
      assert.equal(saved().arrival_id, 'entrance');
    }
    context.undo();
    assert.equal(saved().command, 'message');
  }
});

test('both event editors render a single command heading and group the branch condition fields', () => {
  for (const isPlaythrough of [false, true]) {
    const { context } = editor(isPlaythrough);
    const command = {
      command: 'branch', condition: {type: 'flag_set', flag_id: 'story.done'},
      then: [{command: 'end_event'}], else: [],
    };
    const html = context.renderCommand(command, '0', '', 0);

    assert.match(html, /class="command-kind">.*<select[^>]+data-command-type="0">/);
    assert.match(html, /class="condition-fields">.*data-cond-field="type".*data-cond-field="flag_id"/);
    assert.match(html, /class="branch-heading"><h3>else<\/h3>.*data-action="add-command" data-list-path="0\/else"/);
    assert.match(html, /data-drop-list-path="0\/else" data-drop-index="0"/);
    assert.doesNotMatch(html, /<code>|<label>コマンド<\/label>|後続のコマンドを実行しません/);
  }
});

for (const isPlaythrough of [false, true]) {
  test(`${isPlaythrough ? 'simple' : 'main'} event groups fold independently without editing the event`, () => {
    const { state, context, handlers, editorNode } = editor(isPlaythrough);
    state.messages = [{ message_id: 'hello', text_ja: ['こんにちは'] }];
    state.flags[0].note = '橋を渡る';
    const branch = {
      command: 'branch', condition: {type: 'flag_not_set', flag_id: 'story.done'},
      then: [{command: 'message', message_ids: ['hello', 'hello']}, {command: 'end_event'}],
      else: [{command: 'branch', condition: {type: 'any_member_dead'}, then: [], else: []}],
    };
    state.data.events[0].commands.push(branch);
    state.data.events.push({id: 'other', commands: [structuredClone(branch)]});
    const before = context.requestBody();
    function click(action, commandPath) {
      const card = {};
      const button = {dataset: {action, commandPath}, closest: () => card};
      handlers.get('click')({target: {closest: () => button}});
      return card.outerHTML ?? editorNode.innerHTML;
    }
    context.renderEventEditor();
    assert.match(editorNode.innerHTML, /data-action="collapse-all"/);
    assert.equal(editorNode.innerHTML.match(/aria-expanded="true"/g).length, 3);
    const message = click('toggle-command', '0/then/0');
    assert.match(message, /こんにちは.*2件/);
    assert.doesNotMatch(message, /message-entry/);
    const folded = click('toggle-command', '0');
    assert.match(folded, /aria-expanded="false"/);
    assert.match(folded, /OFF · 橋を渡る.*THEN 2 \/ ELSE 1/);
    assert.doesNotMatch(folded, /data-cond-field|data-drop-list-path|こんにちは/);
    const reopened = click('toggle-command', '0');
    assert.match(reopened, /data-command-path="0\/then\/0" aria-expanded="false"/);
    assert.match(reopened, /data-command-path="0\/else\/0" aria-expanded="true"/);
    assert.match(reopened, /data-drop-list-path="0\/else"/);

    assert.doesNotMatch(click('collapse-all'), /aria-expanded="true"/);
    state.selectedEvent = 1;
    context.renderEventEditor();
    assert.doesNotMatch(editorNode.innerHTML, /aria-expanded="false"/);
    state.selectedEvent = 0;
    assert.match(click('toggle-command', '0'), /誰かが死亡/);
    assert.doesNotMatch(click('expand-all'), /aria-expanded="false"/);
    assert.match(editorNode.innerHTML, /message-entry/);
    assert.equal(context.requestBody(), before);
    assert.equal(state.dirty, false);
    assert.equal(state.history.length, 0);
  });
}

test('folded simple events summarize direct messages and facility lists', () => {
  const { state, context, handlers, editorNode } = editor(true);
  state.data.events[0].commands.push(
    {command: 'message', text_ja: ['案内します', '次の行']},
    {command: 'choose_facility', facilities: [{command: 'recover_party'}, {command: 'open_shop'}]},
  );
  handlers.get('click')({target: {closest: () => ({dataset: {action: 'collapse-all'}})}});
  assert.match(editorNode.innerHTML, /案内します/);
  assert.match(editorNode.innerHTML, /救護施設、ショップ.*2件/);
  assert.doesNotMatch(editorNode.innerHTML, /次の行|facility-row|textarea/);
  context.changeCommandType('0', 'branch');
  assert.match(context.renderCommandList(state.data.events[0].commands, ''), /data-cond-field/);
});

test('populated THEN and ELSE sections place one add button after their own last drop zone', () => {
  for (const isPlaythrough of [false, true]) {
    const { context } = editor(isPlaythrough);
    for (const name of ['then', 'else']) {
      const commands = [{command: 'end_event'}, {command: 'end_event'}];
      const html = context.renderBranch(commands, '0/then/1', name);
      const path = `0/then/1/${name}`;
      const lastDrop = html.indexOf(`data-drop-list-path="${path}" data-drop-index="2"`);
      assert.ok(lastDrop >= 0);
      assert.ok(html.indexOf(`data-action="add-command" data-list-path="${path}"`) > lastDrop);
      assert.equal(html.match(/data-action="add-command"/g).length, 1);
    }
  }
});

test('simple messages switch between direct text and a main event reference with undo', () => {
  const { context, handlers, state } = editor(true);
  state.messages = [{message_id: 'sample.welcome', text_ja: ['ようこそ']}];
  const change = (dataset, value) => handlers.get('change')({target: {dataset, value}});
  const command = () => JSON.parse(context.requestBody()).data.events[0].commands[0];
  context.addDefaultCommand('');
  change({commandField: 'text_ja', commandPath: '0'}, '案内');
  assert.match(context.renderCommand(command(), '0', '', 0), /data-message-source="0"/);
  change({messageSource: '0'}, 'shared');
  assert.match(context.renderCommand(command(), '0', '', 0), /value="sample.welcome"/);
  change({commandField: 'message_id', commandPath: '0'}, 'sample.welcome');
  assert.deepEqual(command(), {command: 'message', message_id: 'sample.welcome'});
  const html = context.renderCommand(command(), '0', '', 0);
  assert.match(html, /value="shared" selected/);
  assert.match(html, /data-message-preview[^>]*><p>ようこそ<\/p>/);
  change({messageSource: '0'}, 'direct');
  assert.deepEqual(command(), {command: 'message', text_ja: []});
  context.undo();
  assert.equal(command().message_id, 'sample.welcome');
  context.undo();
  context.undo();
  assert.deepEqual(command(), {command: 'message', text_ja: ['案内']});
});

test('simple events enter Japanese text directly and edit the dynamic monster level', () => {
  const { context, handlers, state } = editor(true);
  context.addDefaultCommand('');
  const commands = state.data.events[0].commands;
  assert.equal(commands[0].command, 'message');
  const html = context.renderCommand(commands[0], '0', '', 0);
  assert.match(html, /textarea[^>]+data-command-field="text_ja"/);
  assert.doesNotMatch(html, /move_actor|face_party|change_brightness|flash_screen|message_id|portrait/);
  assert.match(html, /start_battle/);
  handlers.get('change')({ target: {
    dataset: {commandField: 'text_ja', commandPath: '0'}, value: '準備完了。\n\n出発します。',
  }});
  context.addDefaultCommand('');
  context.changeCommandType('1', 'set_monster_level');
  handlers.get('change')({ target: {
    dataset: {commandField: 'level', commandPath: '1'}, value: '7',
  }});
  assert.deepEqual(JSON.parse(context.requestBody()).data.events[0].commands, [
    {command: 'message', text_ja: ['準備完了。', '', '出発します。']},
    {command: 'set_monster_level', level: 7},
  ]);
  context.undo();
  assert.equal(state.data.events[0].commands[1].level, 2);
});

test('the blacksmith command can be authored and undone in simple events', () => {
  for (const isPlaythrough of [false, true]) {
    const { context } = editor(isPlaythrough);
    const savedCommand = () => JSON.parse(context.requestBody()).data.events[0].commands[0];
    context.addDefaultCommand('');
    context.changeCommandType('0', 'open_blacksmith');
    if (isPlaythrough) {
      assert.deepEqual(savedCommand(), {command: 'open_blacksmith'});
      assert.match(context.renderCommand(savedCommand(), '0', '', 0), /value="open_blacksmith" selected>鍛冶屋【簡易イベント用】/);
      context.undo();
    } else {
      assert.doesNotMatch(context.renderCommand(savedCommand(), '0', '', 0), /open_blacksmith/);
    }
    assert.equal(savedCommand().command, 'message');
  }
});

test('both event editors offer the Dragon Trial party command without arguments', () => {
  for (const isPlaythrough of [false, true]) {
    const { context } = editor(isPlaythrough);
    context.addDefaultCommand('');
    context.changeCommandType('0', 'open_trial_party');
    const command = JSON.parse(context.requestBody()).data.events[0].commands[0];
    assert.deepEqual(command, {command: 'open_trial_party'});
    const html = context.renderCommand(command, '0', '', 0);
    assert.match(html, /value="open_trial_party" selected>アジトで編成（ドラゴンの試練）/);
    assert.doesNotMatch(html, /data-command-field=/);
  }
});

test('both event editors can select and undo the Elven Arcanum merchant command', () => {
  for (const isPlaythrough of [false, true]) {
    const { context } = editor(isPlaythrough);
    const savedCommand = () => JSON.parse(context.requestBody()).data.events[0].commands[0];
    context.addDefaultCommand('');
    context.changeCommandType('0', 'open_elven_arcanum_merchant');
    assert.deepEqual(savedCommand(), {command: 'open_elven_arcanum_merchant'});
    const html = context.renderCommand(savedCommand(), '0', '', 0);
    assert.match(html, /value="open_elven_arcanum_merchant" selected>エルフの秘薬商人/);
    assert.doesNotMatch(html, /data-command-field=/);
    context.undo();
    assert.equal(savedCommand().command, 'message');
  }
});

test('both event editors can turn hideout eligibility off and undo the change', () => {
  for (const isPlaythrough of [false, true]) {
    const { context, handlers, state } = editor(isPlaythrough);
    state.catalogs.character_keys = ['Elika', 'Cress'];
    const command = () => JSON.parse(context.requestBody()).data.events[0].commands[0];
    context.addDefaultCommand('');
    context.changeCommandType('0', 'set_hideout_eligibility');
    assert.deepEqual(command(), {command: 'set_hideout_eligibility', character_key: 'Elika', eligible: true});
    assert.match(context.renderCommand(command(), '0', '', 0), /data-command-field="eligible" checked/);
    handlers.get('change')({target: {dataset: {commandPath: '0', commandField: 'eligible'}, checked: false}});
    assert.equal(command().eligible, false);
    context.undo();
    assert.equal(command().eligible, true);
  }
});

test('both event editors default to showing bulk departure messages', () => {
  for (const isPlaythrough of [false, true]) {
    const { context } = editor(isPlaythrough);
    context.addDefaultCommand('');
    context.changeCommandType('0', 'leave_all_sub_pcs');
    const command = JSON.parse(context.requestBody()).data.events[0].commands[0];
    assert.deepEqual(command, {command: 'leave_all_sub_pcs'});
    const html = context.renderCommand(command, '0', '', 0);
    assert.match(html, /value="leave_all_sub_pcs" selected>サブPCを全て離脱/);
    assert.match(html, /離脱メッセージを表示しない/);
    assert.doesNotMatch(html, /data-command-field="hide_leave_message"[^>]*checked/);
  }
});

test('both event editors save departure locks and optional departures as booleans', () => {
  for (const isPlaythrough of [false, true]) {
    const { context, handlers, state } = editor(isPlaythrough);
    state.catalogs.character_keys = ['Elika', 'Cress'];
    const commands = () => JSON.parse(context.requestBody()).data.events[0].commands;
    const change = (index, commandField, checked) => handlers.get('change')({
      target: {dataset: {commandPath: String(index), commandField}, checked},
    });
    context.addDefaultCommand('');
    context.changeCommandType('0', 'set_party_departure_lock');
    assert.match(context.renderCommand(commands()[0], '0', '', 0), /data-command-field="locked" checked/);
    change(0, 'locked', false);
    assert.deepEqual(commands()[0], {command: 'set_party_departure_lock', character_key: 'Elika', locked: false});
    context.undo();
    assert.equal(commands()[0].locked, true);

    context.addDefaultCommand('');
    context.changeCommandType('1', 'leave_party');
    assert.match(context.renderCommand(commands()[1], '1', '', 1), /任意離脱/);
    change(1, 'optional', true);
    assert.deepEqual(commands()[1], {command: 'leave_party', character_key: 'Elika', optional: true});
    change(1, 'hide_leave_message', true);
    assert.equal(commands()[1].hide_leave_message, true);
    assert.match(context.renderCommand(commands()[1], '1', '', 1), /data-command-field="hide_leave_message"[^>]*checked/);
    context.undo();
    assert.equal(commands()[1].hide_leave_message, undefined);
    context.redo();
    assert.equal(commands()[1].hide_leave_message, true);
  }
});

test('both event editors can change the sub PC limit and undo the edit', () => {
  for (const isPlaythrough of [false, true]) {
    const { context, handlers } = editor(isPlaythrough);
    const savedCommand = () => JSON.parse(context.requestBody()).data.events[0].commands[0];
    context.addDefaultCommand('');
    context.changeCommandType('0', 'set_sub_pc_limit');
    assert.deepEqual(savedCommand(), {command: 'set_sub_pc_limit', delta: 0});
    const html = context.renderCommand(savedCommand(), '0', '', 0);
    assert.match(html, /value="set_sub_pc_limit" selected>サブPC加入可能数を変更/);
    assert.match(html, /data-command-field="delta"[^>]*>/);
    assert.match(html, /value="0" selected>±0/);
    assert.match(html, /value="3"[^>]*>\+3/);
    handlers.get('change')({target: {dataset: {commandPath: '0', commandField: 'delta'}, value: '-2'}});
    assert.equal(savedCommand().delta, -2);
    context.undo();
    assert.equal(savedCommand().delta, 0);
  }
});

test('both event editors edit and save the party member limit as a number', () => {
  for (const isPlaythrough of [false, true]) {
    const { context, handlers } = editor(isPlaythrough);
    const savedCommand = () => JSON.parse(context.requestBody()).data.events[0].commands[0];
    context.addDefaultCommand('');
    context.changeCommandType('0', 'set_party_member_limit');
    assert.deepEqual(savedCommand(), {command: 'set_party_member_limit', limit: 6});
    const html = context.renderCommand(savedCommand(), '0', '', 0);
    assert.match(html, /value="set_party_member_limit" selected>パーティの最大人数を変更/);
    assert.match(html, /type="number" min="1" max="6" value="6"[^>]*data-command-field="limit"/);
    handlers.get('change')({target: {dataset: {commandPath: '0', commandField: 'limit'}, value: '5'}});
    assert.equal(savedCommand().limit, 5);
    context.undo();
    assert.equal(savedCommand().limit, 6);
    context.redo();
    assert.equal(savedCommand().limit, 5);
  }
});

test('recruitment failure messages can be selected and cleared in story events', () => {
  const { context, handlers, state } = editor();
  state.messages = [{message_id: 'sample.full'}];
  context.addDefaultCommand('');
  context.changeCommandType('0', 'join_party');
  const savedCommand = () => JSON.parse(context.requestBody()).data.events[0].commands[0];
  const html = context.renderCommand(savedCommand(), '0', '', 0);
  assert.match(html, /data-command-field="limit_message_id"[^>]*>.*value="sample.full"/);
  const change = (value) => handlers.get('change')({
    target: {dataset: {commandPath: '0', commandField: 'limit_message_id'}, value},
  });
  change('sample.full');
  assert.equal(savedCommand().limit_message_id, 'sample.full');
  change('');
  assert.equal(Object.hasOwn(savedCommand(), 'limit_message_id'), false);
});

test('simple field shows destination names and keeps the referenced ID when an event is renamed', () => {
  const { context, handlers, state, editorNode } = editor(true);
  state.data.events[0].name = '門番との会話';
  state.catalogs.dungeons = [{id: 'wood', name: '北の森'}];
  state.data.menu.push({id: 'visit', type: 'simple_event', target_id: 'sample.run'});
  const change = (dataset, value) => handlers.get('change')({ target: { dataset, value } });
  context.renderEventEditor();
  assert.match(editorNode.innerHTML, /data-event-field="name"[^>]+value="門番との会話"/);
  context.renderMenuEditor();
  assert.match(editorNode.innerHTML, /value="sample.run" selected>門番との会話<\/option>/);
  assert.doesNotMatch(editorNode.innerHTML, /data-menu-field="name"/);
  change({eventField: 'name'}, '関所の案内');
  context.renderMenuEditor();
  assert.match(editorNode.innerHTML, /value="sample.run" selected>関所の案内<\/option>/);
  assert.deepEqual(JSON.parse(context.requestBody()).data.menu, [
    {id: 'visit', type: 'simple_event', target_id: 'sample.run'},
  ]);
  change({menuField: 'type'}, 'dungeon');
  context.renderMenuEditor();
  assert.match(editorNode.innerHTML, /value="wood" selected>北の森<\/option>/);
});

test('simple field selects and clears the destination BGM only for simple events', () => {
  const { context, handlers, state, editorNode } = editor(true);
  state.catalogs.bgm_ids = ['theme-a', 'theme-b'];
  state.catalogs.dungeons = [{id: 'wood', name: '北の森'}];
  state.data.menu.push({id: 'visit', type: 'simple_event', target_id: 'sample.run'});
  const saved = () => JSON.parse(context.requestBody()).data.menu[0];
  const change = (menuField, value) => handlers.get('change')({target: {dataset: {menuField}, value}});
  context.renderMenuEditor();
  assert.match(editorNode.innerHTML, /data-menu-field="bgm_id"><option value="" selected>未設定（フィールド曲）/);
  change('bgm_id', 'theme-b');
  assert.equal(saved().bgm_id, 'theme-b');
  context.renderMenuEditor();
  assert.match(editorNode.innerHTML, /value="theme-b" selected/);
  change('bgm_id', '');
  assert.equal(Object.hasOwn(saved(), 'bgm_id'), false);
  context.undo();
  assert.equal(saved().bgm_id, 'theme-b');
  change('type', 'dungeon');
  assert.equal(Object.hasOwn(saved(), 'bgm_id'), false);
  context.renderMenuEditor();
  assert.doesNotMatch(editorNode.innerHTML, /data-menu-field="bgm_id"/);
  context.undo();
  assert.equal(saved().bgm_id, 'theme-b');
});

test('simple field edits and undoes teleport registration for simple events', () => {
  const { context, handlers, state, editorNode } = editor(true);
  state.catalogs.dungeons = [{id: 'wood', name: '北の森'}];
  state.data.menu.push({id: 'visit', type: 'simple_event', target_id: 'sample.run'});
  const saved = () => JSON.parse(context.requestBody()).data.menu[0];
  const change = (menuField, input) => handlers.get('change')({target: {dataset: {menuField}, ...input}});
  const checkbox = /type="checkbox" data-menu-field="teleport_enabled"[^>]*>/;

  context.renderMenuEditor();
  assert.match(editorNode.innerHTML, /テレポートの行き先とする/);
  assert.doesNotMatch(editorNode.innerHTML.match(checkbox)[0], /checked/);
  change('teleport_enabled', {checked: true});
  assert.equal(saved().teleport_enabled, true);
  context.renderMenuEditor();
  assert.match(editorNode.innerHTML.match(checkbox)[0], /checked/);
  change('teleport_enabled', {checked: false});
  assert.equal(Object.hasOwn(saved(), 'teleport_enabled'), false);
  context.undo();
  assert.equal(saved().teleport_enabled, true);
  change('type', {value: 'dungeon'});
  assert.equal(Object.hasOwn(saved(), 'teleport_enabled'), false);
  context.renderMenuEditor();
  assert.doesNotMatch(editorNode.innerHTML, checkbox);
  context.undo();
  assert.equal(saved().teleport_enabled, true);
});

test('simple field adds and removes top-level conditions under an implicit all', () => {
  const { context, handlers, state, editorNode } = editor(true);
  state.flags.push({flag_id: 'story.closed'});
  state.data.menu.push({id: 'visit', type: 'simple_event', target_id: 'sample.run'});
  const click = (action, index) => handlers.get('click')({
    target: {closest: () => ({dataset: {action, commandPath: 'menu', index}})},
  });
  const changeCondition = (index, condField, value) => handlers.get('change')({
    target: {dataset: {condCommand: 'menu', condPath: `condition/conditions/${index}`, condField}, value},
  });
  const savedCondition = () => JSON.parse(context.requestBody()).data.menu[0].condition;

  context.renderMenuEditor();
  assert.match(editorNode.innerHTML, /常に表示します/);
  click('add-top-level-condition');
  click('add-top-level-condition');
  changeCondition(0, 'flag_id', 'story.done');
  changeCondition(1, 'flag_id', 'story.closed');
  changeCondition(1, 'type', 'flag_not_set');

  const both = {type: 'all', conditions: [
    {type: 'flag_set', flag_id: 'story.done'},
    {type: 'flag_not_set', flag_id: 'story.closed'},
  ]};
  assert.deepEqual(savedCondition(), both);
  context.renderMenuEditor();
  assert.match(editorNode.innerHTML, /選択条件（すべて満たす）/);
  assert.match(editorNode.innerHTML, /data-cond-path="condition\/conditions\/0"/);
  assert.match(editorNode.innerHTML, /data-cond-path="condition\/conditions\/1"/);
  assert.doesNotMatch(editorNode.innerHTML, /data-cond-path="condition"|子条件を追加/);

  click('delete-top-level-condition', '0');
  assert.deepEqual(savedCondition(), {type: 'all', conditions: [both.conditions[1]]});
  click('delete-top-level-condition', '0');
  assert.equal(savedCondition(), undefined);
  context.undo();
  context.undo();
  assert.deepEqual(savedCondition(), both);
  context.redo();
  context.redo();
  assert.equal(savedCondition(), undefined);
});

test('simple field keeps a legacy any group together when another condition is added', () => {
  const { context, handlers, state, editorNode } = editor(true);
  const existing = {type: 'any', conditions: [
    {type: 'flag_set', flag_id: 'story.done'}, {type: 'any_member_dead'},
  ]};
  state.data.menu.push({id: 'visit', type: 'simple_event', target_id: 'sample.run', condition: existing});
  context.renderMenuEditor();
  assert.match(editorNode.innerHTML, /value="any" selected/);
  handlers.get('click')({target: {closest: () => ({dataset: {action: 'add-top-level-condition', commandPath: 'menu'}})}});
  assert.deepEqual(JSON.parse(context.requestBody()).data.menu[0].condition, {
    type: 'all', conditions: [existing, {type: 'flag_set', flag_id: 'story.done'}],
  });
  context.undo();
  handlers.get('change')({target: {
    dataset: {condCommand: 'menu', condPath: 'condition', condField: 'type'}, value: 'all',
  }});
  context.renderMenuEditor();
  assert.match(editorNode.innerHTML, /data-cond-path="condition\/conditions\/0"[^>]*data-cond-field="type"/);
  assert.match(editorNode.innerHTML, /value="all" selected/);
});

test('the production note field is only shown for regular events', () => {
  for (const isPlaythrough of [true, false]) {
    const { context, state, editorNode } = editor(isPlaythrough);
    state.data.events[0].note = '制作時のメモ';
    context.renderEventEditor();
    assert.equal(editorNode.innerHTML.includes('制作メモ'), !isPlaythrough);
    assert.equal(editorNode.innerHTML.includes('data-event-field="note"'), !isPlaythrough);
  }
});

test('battle start sorts by Japanese display name in both editors and saves the chosen battle ID', () => {
  for (const isPlaythrough of [false, true]) {
    const { context, handlers, state } = editor(isPlaythrough);
    state.battles = [
      {battle_id: 'guard', note: ' アリーナの門番 '},
      {battle_id: 'boss', note: 'リンデン攻防戦10'},
      {battle_id: 'unnamed', note: '  '},
      {battle_id: 'reinforcements', note: 'リンデン攻防戦2'},
    ];
    const command = {command: 'start_battle', battle_id: 'guard'};
    state.data.events[0].commands.push(command);

    const html = context.renderCommand(command, '0');
    const battleSelect = html.match(/<select[^>]*data-command-field="battle_id"[^>]*>(.*?)<\/select>/s)[1];
    const choices = [...battleSelect.matchAll(/<option value="([^"]*)"[^>]*>([^<]*)<\/option>/g)]
      .map(([, id, label]) => [id, label]);
    assert.deepEqual(choices, [
      ['', '選択してください'],
      ['unnamed', 'unnamed'],
      ['guard', 'アリーナの門番'],
      ['reinforcements', 'リンデン攻防戦2'],
      ['boss', 'リンデン攻防戦10'],
    ]);
    assert.match(battleSelect, /value="guard" selected>/);
    assert.deepEqual(state.battles.map(({battle_id}) => battle_id), ['guard', 'boss', 'unnamed', 'reinforcements']);
    assert.doesNotMatch(html, /敵編成は/);

    handlers.get('change')({target: {
      dataset: {commandField: 'battle_id', commandPath: '0'}, value: 'boss',
    }});
    assert.equal(JSON.parse(context.requestBody()).data.events[0].commands[0].battle_id, 'boss');
    assert.match(context.renderCommand(command, '0'), /value="boss" selected>リンデン攻防戦10<\/option>/);
  }
});

test('battle start timing defaults to party input and is cleared with the trigger', () => {
  const {context, handlers, editorNode} = editor();
  const toggle = checked => handlers.get('change')({target: {dataset: {eventBattleEnabled: ''}, checked}});
  const saved = () => JSON.parse(context.requestBody()).data.events[0];
  toggle(true);
  context.renderEventEditor();
  assert.match(editorNode.innerHTML, /value="first_party_command" selected/);
  handlers.get('change')({target: {dataset: {eventField: 'battle_start_timing'}, value: 'immediate'}});
  assert.equal(saved().battle_start_timing, 'immediate');
  toggle(false);
  assert.equal('battle_start_timing' in saved(), false);
  assert.equal('battle_start_id' in saved(), false);
  context.undo();
  context.renderEventEditor();
  assert.match(editorNode.innerHTML, /value="immediate" selected/);
  context.redo();
  assert.equal('battle_start_timing' in saved(), false);
});

test('event battle defeat event selects field events, clears the reference and supports undo', () => {
  const { state, context, handlers, editorNode } = editor();
  state.data.events.push({ id: 'sample.opening', battle_start_id: 'guard', commands: [] });
  context.renderBattleEditor();
  assert.match(editorNode.innerHTML, /data-battle-field="defeat_event_id"/);
  assert.match(editorNode.innerHTML, /value="sample.run"/);
  assert.doesNotMatch(editorNode.innerHTML, /value="sample.opening"/);

  const select = (value) => handlers.get('change')({ target: { dataset: { battleField: 'defeat_event_id' }, value } });
  const savedBattle = () => JSON.parse(context.requestBody()).battles[0];
  select('sample.run');
  assert.equal(savedBattle().defeat_event_id, 'sample.run');
  context.renderBattleEditor();
  assert.match(editorNode.innerHTML, /value="sample.run" selected/);
  select('');
  assert.equal('defeat_event_id' in savedBattle(), false);
  context.undo();
  assert.equal(savedBattle().defeat_event_id, 'sample.run');
  context.redo();
  assert.equal('defeat_event_id' in savedBattle(), false);
});

test('add button creates a message command with its fields and permits changing its type', () => {
  const { state, context, focused } = editor();

  context.addDefaultCommand('');

  assert.equal(focused(), 1);
  assert.equal(state.data.events[0].commands[0].command, 'message');
  assert.equal(state.dirty, true);
  assert.equal(state.history.length, 1);
  const initialHtml = context.renderCommandList(state.data.events[0].commands, '', 'なし');
  assert.match(initialHtml, /data-command-field="message_id"/);
  assert.match(initialHtml, /<option value="message" selected>メッセージを表示<\/option>/);
  assert.match(initialHtml, /class="command-kind"><span[^>]*>1\.<\/span><select[^>]*data-command-type="0"/);
  assert.match(initialHtml, /<option value="stop_bgm"\s*>BGM停止<\/option>/);
  assert.match(initialHtml, /<option value="face_actor"\s*>アクターの向きを変更<\/option>/);
  assert.doesNotMatch(context.renderCommandList(state.data.events[0].commands, '', 'なし'), /data-command-field="battle_id"/);

  context.changeCommandType('0', 'start_battle');

  assert.equal(state.data.events[0].commands[0].command, 'start_battle');
  assert.equal(state.data.events[0].commands[0].battle_id, 'guard');
  assert.equal('monster_keys' in state.data.events[0].commands[0], false);
  assert.equal(state.dirty, true);
  assert.equal(state.history.length, 2);
  const html = context.renderCommandList(state.data.events[0].commands, '', 'なし');
  assert.match(html, /data-command-type="0"/);
  assert.match(html, /data-command-field="battle_id"/);
  assert.doesNotMatch(html, /data-battle-monster-index/);
  assert.match(html, /<select[^>]*data-command-field="battle_id"/);
  assert.doesNotMatch(html, /data-draft-command/);
});

test('NPC equipment picks compatible gear and restores the selection with undo', () => {
  const { state, context, handlers } = editor();
  Object.assign(state.catalogs, {
    character_keys: ['Fiora', 'Alvan'],
    npc_keys: ['Alvan'],
    equipment_item_keys_by_slot: { RIGHT: ['SWORD', 'AXE'], LEFT: ['SHIELD', 'SWORD'] },
  });
  context.addDefaultCommand('');
  context.changeCommandType('0', 'replace_npc_equipment');
  const saved = () => JSON.parse(context.requestBody()).data.events[0].commands[0];
  const html = () => context.renderCommand(saved(), '0', '', 0);
  const select = (commandField, value) => handlers.get('change')({
    target: { dataset: { commandPath: '0', commandField }, value },
  });
  assert.deepEqual(saved(), {
    command: 'replace_npc_equipment', character_key: 'Alvan', slot: 'RIGHT', item_key: '',
  });
  assert.match(html(), /NPCの装備を交換する/);
  assert.match(html(), /value="AXE"/);
  assert.doesNotMatch(html(), /value="Fiora"|value="SHIELD"/);
  select('item_key', 'AXE');
  select('slot', 'LEFT');
  assert.equal(saved().item_key, '');
  assert.match(html(), /value="SHIELD"/);
  assert.doesNotMatch(html(), /value="AXE"/);
  context.undo();
  assert.equal(saved().slot, 'RIGHT');
  assert.equal(saved().item_key, 'AXE');
  context.redo();
  assert.equal(saved().slot, 'LEFT');
  assert.equal(saved().item_key, '');
});

test('both event editors can remove equipment from a selected PC or NPC', () => {
  for (const isPlaythrough of [false, true]) {
    const { state, context, handlers } = editor(isPlaythrough);
    state.catalogs.character_keys = ['Fiora', 'Alvan'];
    state.catalogs.npc_keys = ['Alvan'];
    context.addDefaultCommand('');
    context.changeCommandType('0', 'remove_character_equipment');
    const saved = () => JSON.parse(context.requestBody()).data.events[0].commands[0];
    assert.deepEqual(saved(), {command: 'remove_character_equipment', character_key: 'Fiora'});
    const html = context.renderCommand(saved(), '0', '', 0);
    assert.match(html, /value="remove_character_equipment" selected>キャラクタの装備を外す/);
    assert.match(html, /value="Fiora" selected/);
    assert.match(html, /value="Alvan"/);
    assert.doesNotMatch(html, /data-command-field="(?:slot|item_key|optional)"/);

    handlers.get('change')({target: {
      dataset: {commandPath: '0', commandField: 'character_key'}, value: 'Alvan',
    }});
    assert.deepEqual(saved(), {command: 'remove_character_equipment', character_key: 'Alvan'});
    context.undo();
    assert.equal(saved().character_key, 'Fiora');
    context.redo();
    assert.equal(saved().character_key, 'Alvan');
  }
});

test('the unset flag condition preserves the selected flag and can be undone in both editors', () => {
  for (const isPlaythrough of [false, true]) {
    const { state, context, handlers } = editor(isPlaythrough);
    const flagId = 'story.other';
    state.flags.push({flag_id: flagId});
    context.addDefaultCommand('');
    context.changeCommandType('0', 'branch');
    const change = (field, value) => handlers.get('change')({target: {
      dataset: {condCommand: '0', condPath: 'condition', condField: field}, value,
    }});
    const condition = () => JSON.parse(context.requestBody()).data.events[0].commands[0].condition;
    change('flag_id', flagId);
    change('type', 'flag_not_set');

    assert.deepEqual(condition(), {type: 'flag_not_set', flag_id: flagId});
    const html = context.renderCondition(condition(), '0', 'condition');
    assert.match(html, /value="flag_not_set" selected>flag_not_set<\/option>/);
    assert.match(html, /data-cond-field="flag_id".*value="story.other" selected/);
    assert.doesNotMatch(html, /condition-children/);
    context.undo();
    assert.deepEqual(condition(), {type: 'flag_set', flag_id: flagId});
    context.redo();
    assert.deepEqual(condition(), {type: 'flag_not_set', flag_id: flagId});
  }
});

test('branch death condition saves no attributes and switching types supports undo and redo', () => {
  const { state, context, handlers } = editor();
  context.addDefaultCommand('');
  context.changeCommandType('0', 'branch');
  const original = JSON.parse(context.requestBody()).data.events[0].commands[0].condition;
  handlers.get('change')({ target: {
    dataset: { condCommand: '0', condPath: 'condition', condField: 'type' }, value: 'any_member_dead',
  } });
  const condition = JSON.parse(context.requestBody()).data.events[0].commands[0].condition;
  assert.deepEqual(condition, { type: 'any_member_dead' });
  const html = context.renderCondition(condition, '0', 'condition');
  assert.match(html, /value="any_member_dead" selected>誰かが死亡状態のとき<\/option>/);
  assert.doesNotMatch(html, /data-cond-field="(?:flag_id|character_key|quantity)"|子条件を追加/);
  context.undo();
  assert.deepEqual(JSON.parse(context.requestBody()).data.events[0].commands[0].condition, original);
  context.redo();
  assert.deepEqual(JSON.parse(context.requestBody()).data.events[0].commands[0].condition, condition);
  handlers.get('change')({ target: {
    dataset: { condCommand: '0', condPath: 'condition', condField: 'type' }, value: 'item_at_least',
  } });
  assert.equal(state.data.events[0].commands[0].condition.type, 'item_at_least');
  assert.equal(state.data.events[0].commands[0].condition.quantity, 1);
});

test('party size condition edits and saves a numeric threshold with undo and redo', () => {
  const { context, handlers } = editor();
  context.addDefaultCommand('');
  context.changeCommandType('0', 'branch');
  const editCondition = (field, value) => handlers.get('change')({ target: {
    dataset: { condCommand: '0', condPath: 'condition', condField: field }, value,
  } });
  const condition = () => JSON.parse(context.requestBody()).data.events[0].commands[0].condition;

  editCondition('type', 'party_size_below');
  assert.deepEqual(condition(), { type: 'party_size_below', count: 2 });
  const html = context.renderCondition(condition(), '0', 'condition');
  assert.match(html, /value="party_size_below" selected>パーティの人数がn人未満<\/option>/);
  assert.match(html, /type="number" min="1" step="1" value="2"[^>]*data-cond-field="count"/);

  editCondition('count', '6');
  assert.deepEqual(condition(), { type: 'party_size_below', count: 6 });
  context.undo();
  assert.equal(condition().count, 2);
  context.redo();
  assert.equal(condition().count, 6);
});

test('level nine spell condition selects and saves each school with undo and redo', () => {
  const { context, handlers } = editor();
  context.addDefaultCommand('');
  context.changeCommandType('0', 'branch');
  const editCondition = (field, value) => handlers.get('change')({ target: {
    dataset: { condCommand: '0', condPath: 'condition', condField: field }, value,
  } });
  const condition = () => JSON.parse(context.requestBody()).data.events[0].commands[0].condition;

  editCondition('type', 'any_member_spell_level_9');
  assert.deepEqual(condition(), { type: 'any_member_spell_level_9', spell_type: 'mystic' });
  const html = context.renderCondition(condition(), '0', 'condition');
  assert.match(html, /value="any_member_spell_level_9" selected>呪文レベルが9のメンバーがいる<\/option>/);
  assert.match(html, /data-cond-field="spell_type"/);
  assert.match(html, /value="mystic" selected>理術<\/option>/);
  for (const [spellType, label] of [['sacred', '聖術'], ['nether', '冥術']]) {
    assert.match(html, new RegExp(`value="${spellType}"[^>]*>${label}</option>`));
    editCondition('spell_type', spellType);
    assert.deepEqual(condition(), { type: 'any_member_spell_level_9', spell_type: spellType });
  }
  context.undo();
  assert.equal(condition().spell_type, 'sacred');
  context.redo();
  assert.equal(condition().spell_type, 'nether');
});

test('launch mode condition edits all four modes and supports undo and redo', () => {
  const { context, handlers } = editor();
  context.addDefaultCommand('');
  context.changeCommandType('0', 'branch');
  handlers.get('change')({ target: {
    dataset: { condCommand: '0', condPath: 'condition', condField: 'type' }, value: 'launch_mode',
  } });
  const condition = () => JSON.parse(context.requestBody()).data.events[0].commands[0].condition;
  assert.deepEqual(condition(), { type: 'launch_mode', mode: 'normal' });
  const html = context.renderCondition(condition(), '0', 'condition');
  for (const [mode, label] of [['normal', '通常モード'], ['exhibition', '試遊版モード'], ['demo', '体験版モード'], ['beta', 'βテスト版モード']]) {
    assert.match(html, new RegExp(`value="${mode}"[^>]*>${label}</option>`));
    handlers.get('change')({ target: {
      dataset: { condCommand: '0', condPath: 'condition', condField: 'mode' }, value: mode,
    } });
    assert.deepEqual(condition(), { type: 'launch_mode', mode });
  }
  context.undo();
  assert.equal(condition().mode, 'demo');
  context.redo();
  assert.equal(condition().mode, 'beta');
});

test('undo removes the added default message and redo restores it', () => {
  const { state, context } = editor();
  context.addDefaultCommand('');
  context.undo();

  assert.equal(state.data.events[0].commands.length, 0);
  assert.equal(state.history.length, 0);
  context.redo();
  assert.equal(state.data.events[0].commands[0].command, 'message');
});

test('flash command starts with the supported color', () => {
  const { state, context } = editor();
  context.addDefaultCommand('');
  context.changeCommandType('0', 'flash_screen');

  assert.deepEqual(JSON.parse(context.requestBody()).data.events[0].commands[0], {
    command: 'flash_screen', color: 'white',
  });
  assert.match(context.renderCommand(state.data.events[0].commands[0], '0', '', 0), /data-command-field="color"/);
});

test('both editors offer the optional recovery message only with revival', () => {
  for (const simple of [false, true]) {
    const {context, handlers} = editor(simple);
    const command = () => JSON.parse(context.requestBody()).data.events[0].commands[0];
    const render = () => context.renderCommand(command(), '0', '', 0);
    const toggle = (checked) => handlers.get('change')({target: {
      dataset: {commandField: 'show_message', commandPath: '0'}, checked,
    }});
    context.addDefaultCommand('');
    context.changeCommandType('0', 'recover_party');
    assert.deepEqual(command(), {command: 'recover_party'});
    assert.match(render(), /value="recover_party" selected>パーティ全快（復活含む）/);
    assert.match(render(), /救護施設と同じ回復メッセージを表示.*type="checkbox".*data-command-field="show_message"/);
    assert.doesNotMatch(render(), /data-command-field="show_message"[^>]*checked/);
    toggle(true);
    assert.deepEqual(command(), {command: 'recover_party', show_message: true});
    assert.match(render(), /data-command-field="show_message"[^>]*checked/);
    context.undo();
    assert.deepEqual(command(), {command: 'recover_party'});
    context.redo();
    assert.equal(command().show_message, true);
    toggle(false);
    assert.equal(command().show_message, false);
    context.changeCommandType('0', 'recover_party_without_revive');
    assert.deepEqual(command(), {command: 'recover_party_without_revive'});
    assert.match(render(), /value="recover_party_without_revive" selected>パーティ全快（復活除く）/);
    assert.doesNotMatch(render(), /data-command-field=/);
  }
});

test('BGM stop replaces track selection, saves without attributes and permits undo', () => {
  const {state, context} = editor();
  state.catalogs.bgm_ids = ['da3-field'];
  context.addDefaultCommand('');
  context.changeCommandType('0', 'change_bgm');
  context.changeCommandType('0', 'stop_bgm');
  assert.deepEqual(JSON.parse(context.requestBody()).data.events[0].commands[0], {command:'stop_bgm'});
  const html = context.renderCommand(state.data.events[0].commands[0], '0', '', 0);
  assert.match(html, /value="stop_bgm" selected>BGM停止<\/option>/);
  assert.doesNotMatch(html, /フェードアウトして停止/);
  assert.doesNotMatch(html, /data-command-field="bgm_id"/);
  context.undo();
  assert.equal(state.data.events[0].commands[0].command, 'change_bgm');
  assert.equal(state.data.events[0].commands[0].bgm_id, 'da3-field');
  context.redo();
  assert.equal(state.data.events[0].commands[0].command, 'stop_bgm');
});

test('game reset is named in Japanese, saves without attributes and supports undo/redo', () => {
  const {state, context} = editor();
  state.catalogs.bgm_ids = ['da3-field'];
  context.addDefaultCommand('');
  context.changeCommandType('0', 'change_bgm');
  context.changeCommandType('0', 'reset_game');
  assert.deepEqual(JSON.parse(context.requestBody()).data.events[0].commands[0], {command: 'reset_game'});
  const html = context.renderCommand(state.data.events[0].commands[0], '0', '', 0);
  assert.match(html, /ゲームをリセット/);
  assert.doesNotMatch(html, /タイトル画面に戻ります/);
  assert.doesNotMatch(html, /data-command-field=/);
  context.undo();
  assert.equal(state.data.events[0].commands[0].command, 'change_bgm');
  assert.equal(state.data.events[0].commands[0].bgm_id, 'da3-field');
  context.redo();
  assert.equal(state.data.events[0].commands[0].command, 'reset_game');
});

test('give item message toggle saves boolean ON/OFF and supports undo without a take-item option', () => {
  const { state, context, handlers } = editor();
  state.catalogs.item_keys = ['POTION'];
  context.addDefaultCommand('');
  context.changeCommandType('0', 'give_item');
  assert.deepEqual(JSON.parse(context.requestBody()).data.events[0].commands[0], {
    command: 'give_item', item_key: 'POTION', quantity: 1, show_message: false,
  });
  handlers.get('change')({target: {dataset: {commandField: 'show_message', commandPath: '0'}, value: 'on', checked: true}});
  assert.equal(JSON.parse(context.requestBody()).data.events[0].commands[0].show_message, true);
  assert.match(context.renderCommand(state.data.events[0].commands[0], '0', '', 0), /type="checkbox"[^>]*data-command-field="show_message"[^>]*checked/);
  context.undo();
  assert.equal(state.data.events[0].commands[0].show_message, false);
  context.redo();
  handlers.get('change')({target: {dataset: {commandField: 'show_message', commandPath: '0'}, value: 'on', checked: false}});
  assert.equal(JSON.parse(context.requestBody()).data.events[0].commands[0].show_message, false);
  context.changeCommandType('0', 'take_item');
  assert.doesNotMatch(context.renderCommand(state.data.events[0].commands[0], '0', '', 0), /data-command-field="show_message"/);
  assert.equal('show_message' in state.data.events[0].commands[0], false);
});

test('both event editors save and undo optional recruitment and show legacy joins unchecked', () => {
  for (const isPlaythrough of [false, true]) {
    const { state, context, handlers } = editor(isPlaythrough);
    state.catalogs.character_keys = ['Sylpha'];
    const commands = state.data.events[0].commands;
    commands.push({command: 'join_party', character_key: 'Sylpha'});
    const render = () => context.renderCommand(state.data.events[0].commands[0], '0', '', 0);
    const saved = () => JSON.parse(context.requestBody()).data.events[0].commands[0];
    const setOptional = (checked) => handlers.get('change')({
      target: {dataset: {commandField: 'optional', commandPath: '0'}, checked},
    });
    assert.match(render(), /任意加入/);
    assert.match(render(), /type="checkbox"[^>]*data-command-field="optional"/);
    assert.doesNotMatch(render(), /checked/);
    assert.match(render(), /加入メッセージを表示しない/);
    handlers.get('change')({target: {
      dataset: {commandField: 'hide_join_message', commandPath: '0'}, checked: true,
    }});
    assert.equal(saved().hide_join_message, true);
    assert.match(render(), /data-command-field="hide_join_message"[^>]*checked/);
    context.undo();
    assert.equal(saved().hide_join_message, undefined);
    context.redo();
    assert.equal(saved().hide_join_message, true);
    context.undo();
    setOptional(true);
    assert.deepEqual(saved(), {command: 'join_party', character_key: 'Sylpha', optional: true});
    assert.match(render(), /data-command-field="optional"[^>]*checked/);
    context.undo();
    assert.equal(saved().optional, undefined);
    context.redo();
    setOptional(false);
    assert.equal(saved().optional, false);
    context.changeCommandType('0', 'leave_party');
    assert.match(render(), /data-command-field="optional"/);
    assert.doesNotMatch(render(), /data-command-field="optional"[^>]*checked/);
    context.changeCommandType('0', 'join_party');
    assert.equal(saved().optional, false);
  }
});

test('wait uses a six-frame input and saves edited duration as an integer with undo', () => {
  const { state, context, handlers } = editor();
  context.addDefaultCommand('');
  context.changeCommandType('0', 'wait');
  assert.deepEqual(JSON.parse(context.requestBody()).data.events[0].commands[0], {
    command: 'wait', frames: 6,
  });
  const html = context.renderCommand(state.data.events[0].commands[0], '0', '', 0);
  assert.match(html, /type="number" min="6" step="6"/);
  assert.match(html, /data-command-field="frames"/);
  assert.doesNotMatch(html, /data-command-field="(?:steps|direction)"/);
  handlers.get('change')({ target: { dataset: { commandField: 'frames', commandPath: '0' }, value: '18' } });
  assert.equal(JSON.parse(context.requestBody()).data.events[0].commands[0].frames, 18);
  context.undo();
  assert.equal(state.data.events[0].commands[0].frames, 6);
  context.redo();
  assert.equal(state.data.events[0].commands[0].frames, 18);
});

test('screen commands save numeric brightness and six-frame shake duration with undo', () => {
  const { state, context, handlers } = editor();
  context.addDefaultCommand('');
  context.changeCommandType('0', 'change_brightness');
  assert.deepEqual(JSON.parse(context.requestBody()).data.events[0].commands[0], {command: 'change_brightness', percent: 100});
  let html = context.renderCommand(state.data.events[0].commands[0], '0', '', 0);
  for (const percent of [0, 25, 50, 75, 100]) assert.match(html, new RegExp(`value="${percent}"[^>]*>${percent}%`));
  handlers.get('change')({target: {dataset: {commandField: 'percent', commandPath: '0'}, value: '0'}});
  assert.equal(JSON.parse(context.requestBody()).data.events[0].commands[0].percent, 0);
  assert.match(context.renderCommand(state.data.events[0].commands[0], '0', '', 0), /value="0" selected>0%/);
  context.undo();
  assert.equal(state.data.events[0].commands[0].percent, 100);
  context.redo();
  assert.equal(state.data.events[0].commands[0].percent, 0);
  context.changeCommandType('0', 'shake_screen');
  assert.deepEqual(JSON.parse(context.requestBody()).data.events[0].commands[0], {command: 'shake_screen', frames: 6});
  html = context.renderCommand(state.data.events[0].commands[0], '0', '', 0);
  assert.match(html, /振動時間/);
  assert.match(html, /type="number" min="6" step="6"/);
  assert.doesNotMatch(html, /data-command-field="percent"/);
  handlers.get('change')({target: {dataset: {commandField: 'frames', commandPath: '0'}, value: '18'}});
  assert.equal(JSON.parse(context.requestBody()).data.events[0].commands[0].frames, 18);
  context.undo();
  assert.equal(state.data.events[0].commands[0].frames, 6);
});

test('facing commands select direction and actor without steps, with undo and redo', () => {
  const { state, context } = editor();
  state.catalogs.actor_ids = ['elder'];
  context.addDefaultCommand('');
  context.changeCommandType('0', 'face_party');
  assert.deepEqual(JSON.parse(context.requestBody()).data.events[0].commands[0], {
    command: 'face_party', direction: 'down',
  });
  let html = context.renderCommand(state.data.events[0].commands[0], '0', '', 0);
  assert.match(html, /data-command-field="direction"/);
  assert.doesNotMatch(html, /data-command-field="(?:actor_id|steps)"/);
  context.changeCommandType('0', 'face_actor');
  assert.deepEqual(JSON.parse(context.requestBody()).data.events[0].commands[0], {
    command: 'face_actor', actor_id: 'elder', direction: 'down',
  });
  html = context.renderCommand(state.data.events[0].commands[0], '0', '', 0);
  assert.match(html, /data-command-field="actor_id"/);
  assert.match(html, /data-command-field="direction"/);
  assert.doesNotMatch(html, /data-command-field="steps"/);
  context.undo();
  assert.equal(state.data.events[0].commands[0].command, 'face_party');
  context.redo();
  assert.equal(state.data.events[0].commands[0].command, 'face_actor');
  context.changeCommandType('0', 'move_actor');
  assert.match(context.renderCommand(state.data.events[0].commands[0], '0', '', 0), /data-command-field="steps"/);
});

test('changing an existing command replaces its fields and undo restores them', () => {
  const { state, context } = editor();
  context.addDefaultCommand('');
  context.changeCommandType('0', 'start_battle');

  context.changeCommandType('0', 'set_flag');

  assert.deepEqual(JSON.parse(context.requestBody()).data.events[0].commands[0], {
    command: 'set_flag', flag_id: 'story.done',
  });
  const html = context.renderCommandList(state.data.events[0].commands, '', 'なし');
  assert.match(html, /data-command-field="flag_id"/);
  assert.doesNotMatch(html, /data-command-field="battle_id"/);

  context.undo();
  assert.equal(state.data.events[0].commands[0].command, 'start_battle');
  assert.equal(state.data.events[0].commands[0].battle_id, 'guard');
});

test('branch commands also default to message and can change type', () => {
  const { state, context } = editor();
  state.data.events[0].commands.push({
    command: 'branch', condition: { type: 'flag_set', flag_id: 'story.done' },
    then: [], else: [],
  });

  context.addDefaultCommand('0/then');
  assert.equal(state.data.events[0].commands[0].then[0].command, 'message');
  context.changeCommandType('0/then/0', 'end_event');

  assert.equal(state.data.events[0].commands[0].then[0].command, 'end_event');
  assert.equal(state.data.events[0].commands[0].else.length, 0);
});

test('enabling field travel creates a fixed Fairy Village start without a destination setting', () => {
  const {context, handlers, state, editorNode} = editor(true);
  state.data.menu.push({id: 'visit', type: 'simple_event', target_id: 'sample.run'});
  handlers.get('click')({target: {closest: () => ({dataset: {action: 'enable-travel'}})}});
  const saved = JSON.parse(context.requestBody()).data;
  assert.deepEqual(saved.locations, [{id: 'fairy_village', name: '妖精の里'}]);
  assert.equal(saved.menu[0].location_id, 'fairy_village');
  assert.equal('start_location_id' in saved, false);
  context.renderMenuEditor();
  assert.match(editorNode.innerHTML, /data-action="delete-location" disabled/);
  assert.doesNotMatch(editorNode.innerHTML, /開始地点|data-start-location/);
});

test('playthrough roads, passage partners and forced arrivals keep location IDs through undo and save', () => {
  const {context, handlers, state, editorNode} = editor(true);
  state.catalogs.dungeons = [{id: 'cave', name: '洞窟'}];
  Object.assign(state.data, {
    format_version: 2,
    locations: ['town', 'west', 'east'].map(id => ({id, name: id})), connections: [], passages: [],
    menu: [{id: 'town', type: 'simple_event', target_id: 'sample.run', location_id: 'town'},
      ...['west', 'east'].map(id => ({id, type: 'dungeon', target_id: 'cave', location_id: id}))],
  });
  const change = (dataset, value) => handlers.get('change')({target: {dataset, value}});
  const click = (action, dataset) => handlers.get('click')({target: {closest: () => ({dataset: {action, ...dataset}})}});
  const saved = () => JSON.parse(context.requestBody()).data;
  change({mapPoint: 'place', axis: '0'}, '0');
  change({mapPoint: 'place', axis: '1'}, '143');
  assert.deepEqual(saved().locations[0].map_point, [0, 143]);
  context.undo();
  assert.deepEqual(saved().locations[0].map_point, [0, null]);
  context.redo();
  context.renderMenuEditor();
  assert.match(editorNode.innerHTML, /data-axis="1" value="143"/);
  assert.doesNotMatch(editorNode.innerHTML, /開始地点|data-start-location/);
  change({addRoad: ''}, 'west');
  state.selectedMenu = 1;
  context.renderMenuEditor();
  assert.match(editorNode.innerHTML, /<strong>town<\/strong>/);
  assert.doesNotMatch(editorNode.innerHTML, /通行条件|road\//);
  assert.match(editorNode.innerHTML, /選択条件/);
  click('add-top-level-condition', {commandPath: 'menu'});
  assert.equal(saved().menu[1].condition.conditions[0].type, 'flag_set');
  assert.deepEqual(saved().connections, [{ends: ['town', 'west']}]);
  change({passage: ''}, 'east');
  state.selectedMenu = 2;
  context.renderMenuEditor();
  assert.match(editorNode.innerHTML, /value="west" selected>west/);
  context.undo();
  assert.deepEqual(saved().passages, []);
  context.redo();
  assert.deepEqual(saved().passages, [['west', 'east']]);
  click('remove-road', {index: '0'});
  assert.deepEqual(saved().connections, []);
  context.undo();
  assert.deepEqual(saved().connections[0].ends, ['town', 'west']);

  state.data.events[0].commands = [{command: 'force_field_move'}];
  change({commandPath: '0', commandField: 'location_id'}, 'east');
  assert.equal(saved().events[0].commands[0].location_id, 'east');
  change({commandPath: '0', commandField: 'location_id'}, '');
  assert.deepEqual(saved().events[0].commands[0], {command: 'force_field_move'});
});

for (const simple of [false, true]) {
  test(`${simple ? 'simple' : 'story'} previews show the first two lines beside the portrait`, () => {
    const {context, state} = editor(simple);
    context.faceSheetUrl = () => '/api/face-sheet';
    state.faceSheet = {
      width: 128, height: 256, face_size: 32,
      character_faces: [{character_key: 'Sylpha', x: 64, y: 128}],
    };
    const message = {message_id: 'sample.a', text_ja: ['一行目', '二行目', '三行目']};
    state.messages = [message];
    const preview = () => context.renderMessagePreview('sample.a');
    assert.doesNotMatch(preview(), /三行目|selected-face-preview/);
    message.portrait_character_key = 'Sylpha';
    assert.match(preview(), /selected-face-preview.*background-position:-64px -128px.*一行目.*二行目/);
    delete message.portrait_character_key;
    Object.assign(message, {portrait_x: 0, portrait_y: 32});
    assert.match(preview(), /background-position:-0px -32px/);
    assert.doesNotMatch(preview(), /三行目/);
    assert.equal(message.text_ja.length, 3);
  });

  test(`${simple ? 'simple' : 'story'} messages support sequences, previews and undo`, () => {
    const {context, handlers, state} = editor(simple);
    state.messages = [
      {message_id: 'sample.a', text_ja: ['質問']},
      {message_id: 'sample.b', text_ja: ['返事']},
    ];
    const command = () => JSON.parse(context.requestBody()).data.events[0].commands[0];
    const click = (action, index, offset) => handlers.get('click')({target: {
      closest: () => ({dataset: {action, commandPath: '0', index, offset}}),
    }});
    const change = (dataset, value) => handlers.get('change')({target: {dataset, value}});
    context.addDefaultCommand('');
    if (simple) change({messageSource: '0'}, 'shared');
    change({commandPath: '0', commandField: 'message_id', index: '0'}, 'sample.a');
    click('add-line');
    assert.deepEqual(command().message_ids, ['sample.a', 'sample.a']);
    change({commandPath: '0', commandField: 'message_id', index: '1'}, 'sample.b');
    assert.deepEqual(command(), {command: 'message', message_ids: ['sample.a', 'sample.b']});
    assert.match(context.renderCommand(command(), '0', '', 0), /質問[\s\S]*返事/);
    click('add-line');
    assert.deepEqual(command().message_ids, ['sample.a', 'sample.b', 'sample.b']);
    const html = context.renderCommand(command(), '0', '', 0);
    assert.equal(html.match(/value="sample.b" selected/g)?.length, 2);
    assert.equal(html.match(/<p>返事<\/p>/g)?.length, 2);
    context.undo();
    click('move-line', '1', '-1');
    assert.deepEqual(command().message_ids, ['sample.b', 'sample.a']);
    click('delete-line', '0');
    assert.deepEqual(command(), {command: 'message', message_id: 'sample.a'});
    context.undo();
    assert.deepEqual(command().message_ids, ['sample.b', 'sample.a']);
    context.redo();
    assert.equal(command().message_id, 'sample.a');
    if (simple) {
      context.undo();
      change({messageSource: '0'}, 'direct');
      assert.deepEqual(command(), {command: 'message', text_ja: []});
    }
  });
}

for (const simple of [false, true]) {
  test(`${simple ? 'simple' : 'story'} message member conditions follow individual rows`, () => {
    const {context, handlers, state} = editor(simple);
    state.catalogs.character_keys = ['Fiora', 'Sylpha'];
    state.messages = [
      {message_id: 'sample.a', portrait_character_key: 'Sylpha'},
      {message_id: 'sample.b', portrait_character_key: 'Fiora'},
    ];
    const command = () => JSON.parse(context.requestBody()).data.events[0].commands[0];
    const change = (field, value, index = '0') => handlers.get('change')({target: {
      dataset: {commandPath: '0', commandField: field, index}, value, checked: value === true,
    }});
    const click = (action, index, offset) => handlers.get('click')({target: {
      closest: () => ({dataset: {action, commandPath: '0', index, offset}}),
    }});
    context.addDefaultCommand('');
    if (simple) {
      change('skip_absent', true);
      change('if_member', 'Fiora');
      assert.equal(command().if_member, 'Fiora');
      handlers.get('change')({target: {dataset: {messageSource: '0'}, value: 'shared'}});
      assert.equal(command().if_member, undefined);
    }
    change('message_id', 'sample.a');
    change('skip_absent', true);
    assert.equal(command().if_member, 'Sylpha');
    assert.match(context.renderCommand(command(), '0', '', 0), /特定キャラがいるときのみ/);
    click('add-line');
    const first = {message_id: 'sample.a', if_member: 'Sylpha'};
    assert.deepEqual(command().message_ids, [first, 'sample.a']);
    change('skip_absent', true, '1');
    change('message_id', 'sample.b', '1');
    assert.equal(command().message_ids[1].if_member, 'Fiora');
    change('if_member', 'Sylpha', '1');
    click('move-line', '1', '-1');
    assert.deepEqual(command().message_ids, [{message_id: 'sample.b', if_member: 'Sylpha'}, first]);
    click('delete-line', '0');
    assert.deepEqual(command(), {command: 'message', ...first});
    change('skip_absent', false);
    assert.deepEqual(command(), {command: 'message', message_id: 'sample.a'});
    context.undo();
    assert.equal(command().if_member, 'Sylpha');
    context.redo();
    assert.equal(command().if_member, undefined);
  });
}
