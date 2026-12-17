import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import vm from "node:vm";
import { History, addStep, moveListItem, defaultEncounter, stepRanges, stepLabel, setBattleFlag, setBackground } from "../tools/debug_dungeon_editor/static/model.js";

const catalogs = { battle_ids: ["shared_guard"], monsters: [{key:"Giant Spider"}], items: [{key:"POTION"}] };
const dungeon = () => ({id:"trial",name:"調整用",bgm_id:"da3-dungeon1",steps:[]});

test("background changes are per dungeon, undoable and omitted when reset", () => {
  const h = new History({ dungeons: [dungeon(), { ...dungeon(), id: "second" }] });
  const defaultId = "background/playthrough_cave";
  const forest = "background/playthrough_forest";
  const select = (id) => h.change(({data}) => setBackground(data.dungeons[0], id, defaultId));
  select(forest);
  assert.equal(h.value.data.dungeons[0].background_id, forest);
  assert.equal(h.value.data.dungeons[1].background_id, undefined);
  h.undo();
  assert.equal(h.dirty, false);
  h.redo();
  assert.equal(h.value.data.dungeons[0].background_id, forest);
  select(defaultId);
  assert.equal(h.dirty, false);
});

test("dungeon order is saved and undoable while retaining the selected dungeon and step", () => {
  const first = dungeon();
  const chest = addStep(first, "treasure", catalogs);
  const second = { ...dungeon(), id: "second" };
  const third = { ...dungeon(), id: "third" };
  const h = new History({ format_version: 1, dungeons: [first, second, third] });
  h.value.stepId = chest.id;
  const move = (id, dropIndex) => h.change((state) => moveListItem(state.data.dungeons, id, dropIndex));

  move(first.id, -1);
  move(first.id, 4);
  move(second.id, 1);
  move(second.id, 2);
  move("missing", 0);
  assert.equal(h.past.length, 0);
  assert.equal(h.dirty, false);

  move(third.id, 0);
  assert.deepEqual(h.value.data.dungeons, [third, first, second]);
  assert.equal(h.value.dungeonId, first.id);
  assert.equal(h.value.stepId, chest.id);
  assert.equal(h.dirty, true);
  h.undo();
  assert.deepEqual(h.value.data.dungeons, [first, second, third]);
  assert.equal(h.dirty, false);
  h.redo();
  const submitted = JSON.parse(JSON.stringify(h.value.data));
  assert.deepEqual(submitted.dungeons, [third, first, second]);
  h.markSaved(submitted);
  assert.equal(h.dirty, false);

  move(third.id, 3);
  assert.deepEqual(h.value.data.dungeons, [first, second, third]);
  assert.equal(h.dirty, true);
});

test("step numbering counts every random battle and follows count changes and reordering", () => {
  const d = dungeon();
  const random = addStep(d, "random_encounter", catalogs);
  const chest = addStep(d, "treasure", catalogs);
  assert.deepEqual(stepRanges(d).map(stepLabel), ["1〜5", "6"]);
  random.count = 2;
  assert.deepEqual(stepRanges(d).map(stepLabel), ["1〜2", "3"]);
  moveListItem(d.steps, chest.id, 0);
  assert.deepEqual(stepRanges(d).map(stepLabel), ["1", "2〜3"]);
});

test("Cave of Chaos levels and repeat counts are retained through editor history", () => {
  const h = new History({format_version: 1, dungeons: [dungeon()]});
  const current = () => h.value.data.dungeons[0];
  h.change(() => addStep(current(), "chaos_cave", catalogs));
  assert.deepEqual(Object.keys(current().steps[0]).sort(), ["count", "escape_disabled", "id", "monster_level", "type"]);
  assert.equal(current().steps[0].monster_level, 7);
  assert.equal(current().steps[0].escape_disabled, false);
  assert.deepEqual(stepRanges(current()).map(stepLabel), ["1〜5"]);
  h.change(() => Object.assign(current().steps[0], {count: 2, monster_level: 9}));
  h.change(() => addStep(current(), "treasure", catalogs));
  assert.deepEqual(stepRanges(current()).map(stepLabel), ["1〜2", "3"]);
  h.undo();
  h.undo();
  assert.equal(current().steps[0].monster_level, 7);
  assert.deepEqual(stepRanges(current()).map(stepLabel), ["1〜5"]);
  h.redo();
  assert.equal(current().steps[0].monster_level, 9);
  assert.deepEqual(stepRanges(current()).map(stepLabel), ["1〜2"]);
});

test("escape option in both encounter types edits a boolean and supports undo and redo", () => {
  const app = readFileSync(new URL("../tools/debug_dungeon_editor/static/app.js", import.meta.url), "utf8");
  const start = app.indexOf('document.addEventListener("change"');
  const end = app.indexOf('document.addEventListener("input"', start);
  const d = dungeon();
  for (const type of ["random_encounter", "chaos_cave"]) {
    const entry = addStep(d, type, catalogs);
    delete (entry.encounter ?? entry).escape_disabled;
  }
  const history = new History({ format_version: 1, dungeons: [d] });
  const selected = () => history.value.data.dungeons[0].steps.find((entry) => entry.id === history.value.stepId);
  let change;
  vm.runInNewContext(app.slice(start, end), {
    document: { addEventListener: (_type, listener) => { change = listener; } },
    history, saving: false, changed: (edit) => history.change(edit), step: selected,
    dungeon: () => history.value.data.dungeons[0],
  });

  for (const entry of d.steps) {
    history.value.stepId = entry.id;
    const settings = () => selected().encounter ?? selected();
    change({ target: { dataset: { field: "escape_disabled" }, value: "true" } });
    assert.equal(settings().escape_disabled, true);
    history.undo();
    assert.equal(settings().escape_disabled, undefined);
    history.redo();
    assert.equal(settings().escape_disabled, true);
    change({ target: { dataset: { field: "escape_disabled" }, value: "false" } });
    assert.equal(settings().escape_disabled, false);
  }
});

test("healing springs insert, reorder and undo as single steps without editable event data", () => {
  const d = dungeon();
  addStep(d, "random_encounter", catalogs);
  addStep(d, "treasure", catalogs);
  const h = new History({format_version:1,dungeons:[d]});
  h.change((state) => addStep(state.data.dungeons[0], "healing_spring", catalogs, 1));
  const spring = h.value.data.dungeons[0].steps[1];
  assert.deepEqual(Object.keys(spring).sort(), ["id", "type"]);
  assert.deepEqual(stepRanges(h.value.data.dungeons[0]).map(stepLabel), ["1〜5", "6", "7"]);
  h.undo();
  assert.equal(h.value.data.dungeons[0].steps.length, 2);
  h.redo();
  assert.deepEqual(h.value.data.dungeons[0].steps[1], spring);
  moveListItem(h.value.data.dungeons[0].steps, spring.id, 0);
  assert.deepEqual(stepRanges(h.value.data.dungeons[0]).map(stepLabel), ["1", "2〜6", "7"]);
});

test("event battles select a shared ID and never copy a lineup into a dungeon", () => {
  const entry = addStep(dungeon(), "event_battle", catalogs);
  assert.equal(entry.battle_id, "shared_guard");
  assert.equal("monster_keys" in entry, false);
  assert.equal("flag_id" in entry, false);
});

test("optional battle flag can be selected, cleared and restored through history and reordering", () => {
  const d = dungeon();
  const battle = addStep(d, "event_battle", catalogs);
  addStep(d, "treasure", catalogs);
  const h = new History({format_version:1,dungeons:[d]});
  const steps = () => h.value.data.dungeons[0].steps;
  h.change(() => setBattleFlag(steps()[0], "trial.guard"));
  assert.equal(steps()[0].flag_id, "trial.guard");
  h.change(() => moveListItem(steps(), battle.id, steps().length));
  assert.equal(steps()[1].flag_id, "trial.guard");
  h.change(() => setBattleFlag(steps()[1], ""));
  assert.equal("flag_id" in steps()[1], false);
  h.undo();
  assert.equal(steps()[1].flag_id, "trial.guard");
  h.redo();
  assert.equal("flag_id" in steps()[1], false);
});

test("dead end separates floors and can be undone", () => {
  const d = dungeon();
  const boss = addStep(d, "event_battle", catalogs);
  boss.floor_name = "下層";
  const h = new History({format_version: 1, dungeons: [d]});
  const current = () => h.value.data.dungeons[0];
  h.change(() => addStep(current(), "dead_end", catalogs, 0));
  assert.equal(current().steps[0].type, "dead_end");
  assert.equal(stepLabel(stepRanges(current())[1]), "2");
  h.undo();
  assert.deepEqual(current().steps, [boss]);
  h.redo();
  assert.equal(current().steps[1].floor_name, "下層");
});

test("warp counts as one step and keeps its destination through reordering and undo", () => {
  const d = dungeon();
  const battles = addStep(d, "random_encounter", catalogs);
  const h = new History({ format_version: 1, dungeons: [d] });
  const current = () => h.value.data.dungeons[0];
  h.change(() => {
    const warp = addStep(current(), "warp", catalogs, 0);
    assert.equal(warp.flag_id, "");
    assert.equal(warp.target_step_id, "");
    h.value.stepId = warp.id;
  });
  const id = h.value.stepId;
  const warp = () => current().steps.find((entry) => entry.id === id);
  h.change(() => Object.assign(warp(), { flag_id: "trial.guard", target_step_id: battles.id, target_battle: 2 }));
  assert.deepEqual(stepRanges(current()).map(stepLabel), ["1", "2〜6"]);
  h.change(() => moveListItem(current().steps, battles.id, 0));
  assert.deepEqual(stepRanges(current()).map(stepLabel), ["1〜5", "6"]);
  assert.equal(warp().target_step_id, battles.id);
  assert.equal(warp().target_battle, 2);
  h.undo();
  h.undo();
  assert.equal(warp().target_step_id, "");
  h.redo();
  assert.equal(warp().flag_id, "trial.guard");
  assert.equal(warp().target_step_id, battles.id);
});

test("field warp is selectable and clears the battle number with undo and redo", () => {
  const app = readFileSync(new URL("../tools/debug_dungeon_editor/static/app.js", import.meta.url), "utf8");
  const d = dungeon();
  const battles = addStep(d, "random_encounter", catalogs);
  const warp = addStep(d, "warp", catalogs);
  Object.assign(warp, {flag_id: "trial.guard", target_step_id: battles.id, target_battle: 3});
  const h = new History({format_version: 1, dungeons: [d]});
  h.value.stepId = warp.id;
  let change;
  const ui = vm.runInNewContext(`
    ${app.slice(app.indexOf("const byId"), app.indexOf("function renderDragHandle"))}
    history = h;
    catalogs = { flags: [{flag_id: "trial.guard"}] };
    ${app.slice(app.indexOf('document.addEventListener("change"'), app.indexOf('document.addEventListener("input"'))}
    ({detail, summary, step, dungeon})
  `, {
    document: { addEventListener: (_, listener) => { change = listener; } },
    h, changed: (edit) => h.change(edit), stepLabel, URL, location: {href: "http://localhost/"},
  });
  const render = (fn) => fn(ui.step(), ui.dungeon().steps, stepRanges(ui.dungeon()));
  assert.match(render(ui.detail), /<option value="@field"[^>]*>フィールド<\/option>/);
  change({target: {dataset: {field: "target_step_id"}, value: "@field"}});
  assert.equal(render(ui.summary), "フィールド · trial.guard");
  assert.doesNotMatch(render(ui.detail), /target_battle|無効な移動先/);
  assert.equal("target_battle" in ui.step(), false);
  h.undo();
  assert.equal(ui.step().target_battle, 3);
  assert.equal(ui.step().target_step_id, battles.id);
  h.redo();
  assert.equal(ui.step().target_step_id, "@field");
});

test("random settings inherit the preceding encounter at the insertion position as an independent copy", () => {
  const d = dungeon();
  const first = addStep(d,"random_encounter",catalogs);
  assert.deepEqual(first.encounter,defaultEncounter);
  first.encounter.monster_level = 2;
  first.encounter.danger = "high";
  addStep(d,"treasure",catalogs);
  const last = addStep(d,"random_encounter",catalogs);
  last.encounter.monster_level = 9;
  const inserted = addStep(d,"random_encounter",catalogs,2);
  assert.equal(inserted.encounter.monster_level,2);
  assert.equal(inserted.encounter.danger,"high");
  inserted.encounter.allow_demons = true;
  assert.equal(first.encounter.allow_demons,false);
  const beforeFirst = addStep(d,"random_encounter",catalogs,0);
  assert.deepEqual(beforeFirst.encounter,defaultEncounter);
});

test("treasure identity survives reordering, deletion and undo/redo", () => {
  const d = dungeon();
  const chest = addStep(d,"treasure",catalogs);
  addStep(d,"event_battle",catalogs);
  const h = new History({format_version:1,dungeons:[d]});
  h.value.dungeonId = d.id;
  h.value.stepId = chest.id;
  h.change((state) => moveListItem(state.data.dungeons[0].steps, chest.id, 2));
  assert.equal(h.value.data.dungeons[0].steps[1].id,chest.id);
  assert.equal(h.dirty,true);
  h.undo();
  assert.equal(h.value.data.dungeons[0].steps[0].id,chest.id);
  assert.equal(h.dirty,false);
  h.redo();
  h.change((state) => state.data.dungeons[0].steps.pop());
  h.undo();
  assert.equal(h.value.data.dungeons[0].steps[1].id,chest.id);
  const next = addStep(h.value.data.dungeons[0],"treasure",catalogs);
  assert.notEqual(next.id,chest.id);
});

test("new edits after undo clear redo and an in-flight save never marks newer edits saved", () => {
  const h = new History({format_version:1,dungeons:[dungeon()]});
  h.change((state) => { state.data.dungeons[0].name = "保存対象"; });
  const submitted = structuredClone(h.value.data);
  h.change((state) => { state.data.dungeons[0].name = "追加編集"; });
  h.markSaved(submitted);
  assert.equal(h.dirty,true);
  h.undo();
  assert.equal(h.dirty,false);
  h.change((state) => { state.data.dungeons[0].name = "別の編集"; });
  assert.equal(h.future.length,0);
});
