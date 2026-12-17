export const defaultEncounter = Object.freeze({
  monster_level: 1, danger: "low", polarity: "neutral", allow_demons: false,
  allow_humans: false, allow_giants: false, allow_large_animals: true,
  escape_disabled: false,
});
export const clone = (value) => JSON.parse(JSON.stringify(value));
export const newId = (prefix) => `${prefix}_${crypto.randomUUID().replaceAll("-", "")}`;

export function stepRanges(dungeon) {
  let completed = 0;
  return dungeon.steps.map((step) => {
    const first = completed + 1;
    completed += step.count ?? 1;
    return { first, last: completed };
  });
}

export function stepLabel(range) {
  return range.first === range.last ? `${range.first}` : `${range.first}〜${range.last}`;
}

export function addStep(dungeon, type, catalogs, at = dungeon.steps.length) {
  const step = { id: newId(type), type };
  if (type === "random_encounter") {
    const previous = dungeon.steps.slice(0, at).findLast((entry) => entry.type === type);
    step.count = 5;
    step.encounter = clone(previous?.encounter ?? defaultEncounter);
  } else if (type === "chaos_cave") {
    step.count = 5;
    step.monster_level = 7;
    step.escape_disabled = false;
  } else if (type === "treasure") {
    step.contents = { type: "gold", amount: 100 };
  } else if (type === "simple_event") {
    step.event_id = catalogs.simple_events?.[0]?.id || "";
  } else if (type === "event_battle") {
    step.battle_id = catalogs.battle_ids?.[0] || "";
  } else if (type === "warp") {
    step.flag_id = "";
    step.target_step_id = "";
  } else if (type !== "healing_spring" && type !== "dead_end") {
    throw new Error("不明なステップ種別です。");
  }
  dungeon.steps.splice(at, 0, step);
  return step;
}

export function moveListItem(entries, id, dropIndex) {
  const index = entries.findIndex((entry) => entry.id === id);
  if (index < 0 || !Number.isInteger(dropIndex) || dropIndex < 0 || dropIndex > entries.length) return;
  const target = dropIndex > index ? dropIndex - 1 : dropIndex;
  if (target === index) return;
  const [entry] = entries.splice(index, 1);
  entries.splice(target, 0, entry);
}

export function setBattleFlag(step, flagId) {
  if (flagId) step.flag_id = flagId;
  else delete step.flag_id;
}

export function setBackground(dungeon, id, defaultId) {
  if (id === defaultId) delete dungeon.background_id;
  else dungeon.background_id = id;
}

export class History {
  constructor(data) {
    this.value = { data: clone(data), dungeonId: data.dungeons[0]?.id ?? null, stepId: null };
    this.saved = JSON.stringify(data);
    this.past = [];
    this.future = [];
  }
  get dirty() { return JSON.stringify(this.value.data) !== this.saved; }
  change(edit) {
    const before = clone(this.value);
    edit(this.value);
    if (JSON.stringify(before.data) === JSON.stringify(this.value.data)) return;
    this.past.push(before);
    if (this.past.length > 100) this.past.shift();
    this.future = [];
  }
  undo() {
    if (!this.past.length) return;
    this.future.push(clone(this.value));
    this.value = this.past.pop();
  }
  redo() {
    if (!this.future.length) return;
    this.past.push(clone(this.value));
    this.value = this.future.pop();
  }
  markSaved(data) { this.saved = JSON.stringify(data); }
}
