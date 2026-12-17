# セーブデータ形式仕様

## 位置付け

本書はDungeon Antiqua ZEROのセーブデータ形式、保存対象、復元時の検証、バージョン移行方針を
定める。ゲーム進行状態の所有者と保存処理の配置は
[`program-architecture.md`](../program-architecture.md)、拠点IDと訪問済み状態は
[`world-sites.md`](./world-sites.md)を参照する。

セーブデータはUTF-8のJSONオブジェクトとする。識別子には表示名や翻訳後の文字列ではなく、
対応するマスターデータまたはマップデータの安定キーを保存する。

現在のゲームではスロット1〜8を
`~/.config/.pyxel/dungeon-antiqua-zero/save{slot}.json` に保存する。書き込み途中のデータを
正規スロットとして残さないよう、同じディレクトリの一時ファイルを書き終えてから置き換える。
オートセーブは同じ形式で専用の `save0.json` に保存し、手動スロット1〜8を上書きしない。
通常のマップ移動と呪文・アイテム・デバッグのテレポートは、同一マップ内でも
到着地点へのフェードインが完了した時点でオートセーブする。ワールドマップへ出る際の
回復と訪問済み拠点の更新も保存結果に含める。
ニューゲーム開始、ロード直後、全滅後の復帰ではオートセーブしない。
保存失敗時は移動を継続し、画面通知は行わない。
タイトル後のロード画面では、使用済みスロットからゲーム状態を検証・復元する。
一覧用メタデータには `format_version`、`saved_at`、`party.active_character_keys` の全要素と、
該当メンバーの `party.character_states.*.hp`、`location.map_id` を使う。保存地点名は
マップIDから表示時の言語で解決し、翻訳済みの地名をセーブへ追加しない。セーブ画面ではロード処理を経ずに、
その先頭5人を保存時の戦闘参加メンバーとしてパーティ順で顔表示し、HPが0なら
グレースケール用パレットを適用する。6人目の控えは一覧へ表示しない。
ロード画面の構成と削除操作は [`start-load.md`](./start-load.md) を参照する。

## 保存方針

- `format_version` は整数 `7` とする。
- 現在パーティと一時離脱中のキャラクターの状態を保存する。
- 世界進行の入力としてイベントフラグと戦闘回数を保存する。
- 魔力減衰率、敵強化段階、設備停止状態など、両者から導出できる結果は保存しない。
- 本編の現在位置はマップID、セル座標、向きを保存する。
- 取得済み宝箱、訪問済み拠点、アイテム図鑑、モンスター図鑑、ログを保存する。
- 戦闘の全体・個別コマンド、呪文、アイテムの選択記憶と、オートバトルの使用方針を保存する。
- オートマッピングの踏破状態は保存しない。
- 重要アイテムも通常の所持品として保存し、専用の所持一覧は設けない。
  重要アイテムによる進行状態はイベントフラグで表す。
- 保存時点では戦闘、イベントコマンド列、画面遷移、セル間の歩行が進行していないものとする。
- ロード後は保存地点のフィールド、または簡易ダンジョンの進行画面を起点とし、保存時に開いていたOverlayは復元しない。

デバッグ用ダンジョンの宝箱記録も `opened_treasures` に保持する。マップID欄の
`debug_dungeon.<ダンジョンID>` は通常マップと区別する予約名前空間とし、地点としては使用しない。
通しテスト中は専用のスロット1〜8に手動保存できる。簡易ダンジョン進行中のセーブは、
省略可能なルート属性 `debug_dungeon` にチェックポイントを持つ。

```json
"debug_dungeon": {
  "dungeon_id": "trial",
  "step_id": "random_1",
  "completed_in_step": 2,
  "fade_active": true
}
```

`dungeon_id` と `step_id` は制作元の安定ID。最奥部到達後の `step_id` はnullとする。
`completed_in_step` は0〜9998の整数、`fade_active` はboolean。
ステップIDがnullの場合の回数は0とする。通常保存時は属性を省略し、旧セーブの省略は試行状態なしとして扱う。
SaveSystemは再開情報の形を検証し、Gameは通しテストのロード時に現在のダンジョン・ステップの存在と回数を検証する。
ロード後は保存した進行位置から再開し、回復・自動実行を行わない。試行中のオートセーブは行わない。
詳細は [簡易ダンジョン仕様](./debug-dungeons.md) を参照する。
旧通常セーブにダンジョンのチェックポイントがある場合、通常モードでは `location` の実マップ・座標・向きから再開する。

通しテストのセーブ・ロード一覧では、簡易フィールドは本編と同じ「ワールドマップ」、街は地点名、簡易ダンジョンはダンジョン名を表示する。
街の施設一覧から保存した場合のみ、一覧表示用にトップレベルの `playthrough_town_id` に地点ID（地点定義のない形式では簡易イベントID）を記録する。
ダンジョン名は `debug_dungeon.dungeon_id` から解決する。街の識別情報がない旧セーブも、ダンジョン以外は「ワールドマップ」と表示する。再開位置は従来どおりとする。

通しテストの手動セーブは専用ディレクトリのスロット1〜8を使用する。
`location` は例として `{"type": "playthrough", "location_id": "fairy_village"}` の形を使う。現在地を保存し、ダンジョン中は入場口を指す。地点を使う簡易フィールドのロードには、登録済みの地点IDが必要となる。
簡易ダンジョン内で保存した場合は同じ `location` に加えて `debug_dungeon` のチェックポイントを
持ち、保存時の進行位置から再開する。詳細は [通しテストモード](./playthrough.md#開始と再開) を参照する。

## JSON全体例

次は構造を示す最小の有効例である。実際の初期パーティや初期値を定めるものではない。

```json
{
  "format_version": 7,
  "saved_at": "2026-09-04T12:34:56+09:00",
  "progress": {
    "gold": 100,
    "experience": 0,
    "battle_count": 0,
    "encounter_count": 0,
    "encounter_half_point": false,
    "difficulty": "normal",
    "play_time_frames": 0
  },
  "location": {
    "map_id": "worldmap",
    "x": 17,
    "y": 39,
    "facing": "down"
  },
  "party": {
    "departure_locked_character_keys": ["Cerion", "Elika", "Iris"],
    "active_character_keys": [
      "Fiora"
    ],
    "character_states": {
      "Fiora": {
        "internal_level": 1,
        "experience_offset": 0,
        "has_joined": true,
        "departure_level": null,
        "hp_applied_level": 1,
        "mp_applied_level": 1,
        "hp": 44,
        "max_hp": 44,
        "mp": 12,
        "max_mp": 12,
        "formation_row": "FRONT",
        "poisoned": false,
        "paralyzed": false,
        "ability_bonuses": {
          "strength": 0,
          "agility": 0,
          "magic": 0
        },
        "skill_keys": [],
        "event_spell_keys": [],
        "equipment": {
          "RIGHT": "DAGGER",
          "LEFT": null,
          "HEAD": null,
          "BODY": "ROBE",
          "ARM": null
        },
        "proficiencies": {
          "eq_sword": {"level": 0, "progress": 0},
          "eq_knife": {"level": 1, "progress": 0},
          "eq_katana": {"level": 0, "progress": 0},
          "eq_spear": {"level": 0, "progress": 0},
          "eq_hammer": {"level": 0, "progress": 0},
          "eq_axe": {"level": 0, "progress": 0},
          "eq_throwing": {"level": 1, "progress": 0},
          "eq_rod": {"level": 1, "progress": 0},
          "eq_shield": {"level": 0, "progress": 0},
          "sp_mystic": {"level": 1, "progress": 0},
          "sp_sacred": {"level": 0, "progress": 0},
          "sp_nether": {"level": 1, "progress": 0}
        }
      }
    }
  },
  "inventory": {
    "quantities": {
      "POTION": 2
    },
    "recorded_item_keys": [
      "DAGGER",
      "POTION",
      "ROBE"
    ],
    "shop_seen_item_keys": ["POTION"]
  },
  "event_flags": [],
  "forged_item_keys": [],
  "visited_site_ids": [],
  "opened_treasures": [],
  "monster_records": {
    "Giant Spider": {
      "revealed_field_keys": [
        "profile",
        "FIRE",
        "treasure_identified",
        "treasure_acquired"
      ]
    }
  },
  "logs": [],
  "battle_command_memory": {
    "global_command": null,
    "commands": {},
    "spells": {},
    "items": {}
  },
  "auto_battle": {
    "disabled_spells": {},
    "allowed_items": []
  },
  "auto_recovery": {
    "threshold": 80,
    "method": "spells_items",
    "healer_key": null
  }
}
```

JSONオブジェクトのプロパティ順には意味を持たせない。書き出し時はレビューと再現性のため、
順序に意味がない配列と辞書キーを安定ソートしてよい。

## トップレベル

| フィールド | 型 | 必須 | 内容 |
|---|---|---|---|
| `format_version` | integer | 必須 | セーブ形式のバージョン。現在は `7` |
| `saved_at` | string | 必須 | ISO 8601形式の保存日時。ゲーム進行の判定には使わない |
| `progress` | object | 必須 | パーティ共有の数値進行状態 |
| `location` | object | 必須 | ロード後に再開するフィールド位置 |
| `party` | object | 必須 | 現在パーティと全キャラクター状態 |
| `inventory` | object | 必須 | 未装備品の数量とアイテム図鑑 |
| `forged_item_keys` | string[] | 旧データでは省略可 | 鍛冶屋で製造済みのアイテムキー |
| `event_flags` | string[] | 必須 | 成立済み・選択済みイベント状態 |
| `visited_site_ids` | string[] | 必須 | テレポート候補に使う訪問済み拠点ID。通しテストでは簡易フィールドの項目ID |
| `opened_treasures` | object[] | 必須 | 取得済み宝箱のマップIDと宝箱ID |
| `monster_records` | object | 必須 | モンスターごとの図鑑開示状態 |
| `logs` | object[] | 必須 | ロード後も参照できるメッセージログ |
| `battle_command_memory` | object | 旧データでは省略可 | 戦闘の選択記憶。現行の書き出しでは空の記憶も保存する |
| `auto_battle` | object | 旧データでは省略可 | オートバトルの使用方針 |
| `auto_recovery` | object | 旧データでは省略可 | メニューから実行するオート回復の設定 |

すべての必須コレクションは、要素がない場合も省略せず、空の配列または空のオブジェクトとして
保存する。

## 共有進行状態

`progress` は次のフィールドを持つ。

| フィールド | 型・範囲 | 内容 |
|---|---|---|
| `gold` | integer、0〜999999 | 所持金 |
| `experience` | 0以上のinteger | フィオラの累計経験値。各キャラの経験値計算の基準 |
| `battle_count` | 0以上のinteger | 世界進行の判定に使う完了済み戦闘回数 |
| `encounter_count` | 0以上のinteger | 次のランダムエンカウントまで引き継ぐ加算値の整数部分 |
| `encounter_half_point` | boolean | 加算値に0.5の端数がある場合は `true` |
| `monster_level` | integer、2〜9 | 「変動」指定のエンカウントに使うモンスターレベル。デバッグ編集結果を保持する |
| `sub_pc_limit` | integer、2〜5 | 活動パーティに加入できる `type=SUB` の人数上限 |
| `party_member_limit` | integer、1〜6 | NPCや控えも含めた活動パーティ全体の人数上限 |
| `difficulty` | `normal` / `hard` | 難易度の安定値 |
| `play_time_frames` | 0以上のinteger | 60fps基準のプレイ時間 |

敵強化段階、魔力減衰率、種族ごとの補正、設備の稼働状態は保存しない。
`WorldProgression` はロード後も `event_flags` と `battle_count` から毎回これらを導出する。
`encounter_count` と `encounter_half_point` は探索中の途中経過としてそのまま復元する。
項目がない既存セーブの値はそれぞれ0と `false` とする。

`monster_level` は手動セーブ・オートセーブの両方で保存する。ニューゲームの初期値は2とし、
項目がない既存v1・v2・v3も2として復元する。明示的な `null`、boolean、文字列、小数、
範囲外の値は拒否する。通常マップ、デバッグエンカウント、簡易ダンジョンの「変動」指定で
同じ値を使い、固定レベル指定には適用しない。既存セーブの解釈を維持する省略可能な項目の
追加であるため、形式バージョンは3を維持する。

`sub_pc_limit` と `party_member_limit` は手動セーブ・オートセーブに保存する。
ニューゲームと各項目を省略した既存セーブでは、それぞれ3と6を使う。
明示的な `null`、boolean、文字列、小数、範囲外の値は拒否する。
読み込んだ時点で同行中のメンバーは、加入上限を超えている場合もそのまま復元する。

## 現在位置

`location` は次のフィールドを持つ。

| フィールド | 型・値 | 内容 |
|---|---|---|
| `map_id` | string | 生成済みマップの安定ID |
| `x` | 0以上のinteger | セル単位のX座標 |
| `y` | 0以上のinteger | セル単位のY座標 |
| `facing` | `up` / `right` / `down` / `left` | 再開時の向き |

保存位置はセル境界上に限定し、ピクセル単位の移動オフセット、移動中の方向、カメラ座標は
保存しない。復元時はマップの存在と座標範囲を検証する。マップ編集によって保存セルが通行不能へ
変わっていてもロードは拒否せず、その座標から再開する。保存時にメニューを開いていた場合も、
ロード後はこの位置のフィールドから再開する。

## パーティとキャラクター

### 現在パーティ

`party.active_character_keys` は現在同行しているキャラクターの安定キーを表示順に保持する。
先頭5名が戦闘参加、6人目が控えとなるため、この配列だけはソートしない。

- 要素数は1〜6とする。
- 重複を許可しない。
- 各キーは `character_states` に存在し、`has_joined` が `true` で、`characters.json` のレコードへ解決できなければならない。
- フィオラを必ず含める。
- 現在パーティに1人以上の前列を必要とし、6人目の控えは前列とする。

`party.character_states` はキャラクター安定キーをプロパティ名とし、加入済みキャラクターを
一時離脱中も保持する。未登録のキャラと `has_joined: false` のキャラは未加入とする。

`party.departure_locked_character_keys` は固定編成がONのキャラクター安定キーの配列とする。
加入前や離脱中のキャラクターも指定できる。重複と未定義のキーは認めない。
旧セーブで項目がない場合は `characters.json` の `initial_departure_locked` から復元し、
空配列が明示されている場合は空の状態を復元する。現行の形式バージョンのまま保存する。

`party.hideout_eligible_character_keys` はアジト編成可能なキャラクター安定キーの配列とする。
加入前のキーも保存でき、重複と未定義のキーは認めない。空配列は全員OFFを表す。
旧セーブで項目がない場合は、アジトが有効なら保存時の同行者を編成可能にする。
アジト解放済みの旧通しテストでは、加入済みのエリカのアジト編成と固定編成をONにして復元する。
アジト解放前の旧セーブは全員OFFで開始する。

### キャラクター状態

各キャラクター状態は次を持つ。

| フィールド | 型・値 | 内容 |
|---|---|---|
| `internal_level` | integer、1〜99 | 現在の内部LV |
| `experience_offset` | integer | 基準経験値へ加えて内部LVを求めるキャラ別差分。フィオラは0 |
| `has_joined` | boolean | 初加入済みなら `true`。一時離脱中も維持する |
| `departure_level` | integer、1〜99 / `null` | 離脱中の成長の基準となる内部LV。離脱時またはアジトで成長を反映した時点の値。同行中・未加入・基準LVが不明な場合は `null` |
| `hp_applied_level` | integer、1〜99 | 最大HPに適用済みの内部LV |
| `mp_applied_level` | integer、1〜99 | 最大MPに適用済みの内部LV |
| `hp` | integer、0〜`max_hp` | 現在HP |
| `max_hp` | integer、1〜999 | 成長を反映した最大HP |
| `mp` | integer、0〜`max_mp` | 現在MP |
| `max_mp` | integer、0〜255 | 成長を反映した最大MP |
| `max_hp_boost` | integer、0〜999、省略可 | アイテムで実際に増えた最大HPの合計。省略時は0 |
| `max_mp_boost` | integer、0〜255、省略可 | アイテムで実際に増えた最大MPの合計。省略時は0 |
| `formation_row` | `FRONT` / `BACK` | 前列・後列 |
| `poisoned` | boolean | 現在の毒状態。ワールドマップへ移動する際は自動解除する |
| `paralyzed` | boolean | 現在の麻痺状態。ワールドマップへ移動する際は自動解除する |
| `ability_bonuses` | object | 能力上昇アイテムと熟練度上限後の戦闘成長による永続上昇量 |
| `ability_points` | object、省略可 | 熟練度上限後の戦闘で蓄積した能力別のポイント |
| `skill_keys` | string[] | 現在習得しているスキルの安定キー |
| `event_spell_keys` | string[] | 熟練度から導出できないイベント習得呪文の安定キー |
| `equipment` | object | 各装備スロットのアイテムキーまたは `null` |
| `event_equipment_overrides` | object、省略可 | イベントでNPCの固定装備が変わった部位と、変更後のアイテムキーまたは `null` |
| `proficiencies` | object | 武器・呪文種別ごとのLVと熟練度 |

`ability_bonuses` は `strength`、`agility`、`magic` の0以上の整数を必須とする。各能力について、
キャラクター正本の基礎値と保存した永続上昇量の合計は32以下でなければならない。装備補正は
アイテム正本と現在装備から導出するため、ここへ含めない。
3種類の能力上昇アイテムと戦闘で確定した上昇はこのフィールドへ保存する。
v1・v2からの復元でも同じ検証と復元を行い、従来の全能力0のデータもそのまま読み込める。

`ability_points` は `strength`、`agility`、`magic` の0〜99の整数を保持する。
永続値が32に達した能力のポイントは0とする。フィールドを省略した既存セーブは全能力を0点で復元する。

`equipment` は `RIGHT`、`LEFT`、`HEAD`、`BODY`、`ARM` の5プロパティを必須とする。
装備品は `inventory.quantities` に重複して数えない。復元後は未装備品と、離脱中を含む
全キャラクターの装備品を合算し、アイテムごとの所持上限を検証する。

`event_equipment_overrides` は加入済みNPCに適用する。指定のない部位は正本の初期装備で固定を判定する。
アイテムキーは対応する品を装備中に固定し、`null` はその部位の初期装備の固定を解除する。
キーは既存アイテムを参照し、部位に適合する必要がある。省略時は全ての部位で初期装備の規則を使う。

`proficiencies` は `ProficiencyKind` の全12キーを必須とし、各値を次のオブジェクトとする。

```json
{
  "level": 1,
  "progress": 25
}
```

- `level` は0〜9、`progress` は0〜99とする。
- 武器・盾・呪文の適性が下がった場合や0になった場合も、保存したLVと熟練度をそのまま復元する。
- 適性はセーブに含めず、成長時には現在の適性を使う。上限を超えた保存値は維持し、加算しない。
- LV1以上の通常呪文の習得状態は呪文熟練度から導出し、個別には保存しない。
- `event_spell_keys` にはLV0のイベント習得呪文だけを保存する。

睡眠、混乱、沈黙、スタン、戦闘中のバフ、行動待ち時間、選択済みコマンドなど、戦闘終了時に
破棄される状態は保存しない。

## 戦闘コマンドの記憶

`battle_command_memory` はGameが所有する `BattleCommandMemory` の保存表現とする。
Sceneのカーソル座標・選択中の未確定行動を保存せず、確認済みの選択を安定キーで保存する。

| フィールド | 型・値 | 内容 |
|---|---|---|
| `global_command` | `fight` / `escape` / `auto` / `null` | パーティ共通の全体コマンド。未記憶は `null` |
| `commands` | object | キャラクターキーから `BattleCommand` の文字列値への対応 |
| `spells` | object | キャラクターキーから呪文の安定キーへの対応 |
| `items` | object | キャラクターキーから下記アイテム選択への対応 |

アイテム選択は `{"item_key": "MIRACLE RING", "equipment_slot": "ARM"}` の形式とする。
`equipment_slot` は `RIGHT` / `LEFT` / `HEAD` / `BODY` / `ARM`、未装備の所持品なら `null`。
パーティ番号は保存せず、並び替え・控え・離脱後もキャラクターキーに紐付ける。
「かばう」の対象、攻撃・呪文の対象、オート実行中かどうか、予測器の計算位置は保存しない。

ロード時は型、非空のキャラクター・呪文・アイテムキー、コマンド値、装備スロット値を検証する。
構造や列挙値が不正なら通常の不正セーブと同じくロードを拒否し、現在の状態を変更しない。
記憶は過去の選択なので、呪文・アイテムが現在使用可能かどうかはロードの成立条件にしない。
記憶した選択が現在の候補にない場合は、戦闘の既存の初期選択へ戻す。

端末設定のコマンド記憶が有効なら保存時の記憶を復元し、無効なら復元した記憶を消去する。
設定自体はSettingsの保存対象とし、セーブスロットから上書きしない。
ロード後の開始Window、オート中断時の記憶更新は [戦闘](./battle.md) を参照する。
ニューゲームでは空の記憶から始める。タイトル復帰・再起動後も、ロードにより保存時の記憶を復元する。

## オートバトルの設定

`auto_battle.disabled_spells` はキャラクターの安定キーから使用を禁止した系統
（`sacred` / `mystic` / `nether`）の配列への辞書とする。離脱中の設定も保持する。
`auto_battle.allowed_items` は使用を許可したアイテムの安定キー
（`POTION` / `REMEDY` / `PANACEA` / `MANA DROP`）の配列とする。
各配列内の重複や未対応キーは保存形式のエラーとする。

項目が省略された旧セーブは空の辞書と配列で補い、呪文はすべて許可、消耗品はすべて不許可で始める。
セーブ形式はバージョン4を維持する。詳細は [オートバトル](./auto-battle.md#設定画面) を参照する。

## オート回復の設定

`auto_recovery` はセーブごとの設定で、画面の位置や実行結果は保存しない。
詳細な候補と判断は [オート回復](./auto-recovery.md) を参照する。

| フィールド | 型・値 | 内容 |
|---|---|---|
| `threshold` | `60` / `70` / `80` / `90` / `100` | 回復対象とするHP割合。初期値は `80` |
| `method` | `spells` / `spells_items` / `items_spells` | 回復手段の優先順。初期値は `spells_items` |
| `healer_key` | キャラクターの安定キー / `null` | 優先する神聖呪文の術者。`null` はバランス |

旧セーブで項目がなければ初期値を補う。不正な値はロードを拒否する。
指定した術者が現在パーティから離脱していれば、ロード時に `null` へ戻す。

## 所持品とアイテム図鑑

`inventory.quantities` はアイテム安定キーから未装備の所持数への辞書とする。

- 所持数は1以上の整数とし、0個のキーは書き出さない。
- 消耗品は99個、装備品は装備中を含めて9個を上限とする。
- 未知のアイテムキーを許可しない。

`inventory.recorded_item_keys` は取得済みのアイテムキーを、重複のない配列として
保持する。現在所持している品と、全キャラクターが装備している品はこの配列にも含まれていなければ
ならない。所持数が0になっても図鑑記録は削除しない。
全表示フラグ `progress.item_index_show_all` は通常の `event_flags` に保存し、未入手品のキーを
`inventory.recorded_item_keys` に追加しない。フラグのない旧セーブには通常の一覧表示を適用する。

`inventory.shop_seen_item_keys` は購入一覧で表示したことのあるアイテムキーを、重複のない配列として
保持する。現在のセーブは空の配列も書き出す。項目のない旧セーブは店頭で見た記録を空として読み込む。

`forged_item_keys` は鍛冶屋で製造に成功したアイテムキーを、重複のない配列として保持する。
現行セーブは空の配列も書き出す。項目のない旧セーブは製造履歴を空として読み込む。

重要アイテムも `inventory.quantities` と `inventory.recorded_item_keys` で保存し、専用の配列は
設けない。重要アイテムの取得、使用、喪失によってイベント条件が変化する場合は、
それぞれに対応する `event_flags` を正本とする。

## イベント、訪問済み拠点、宝箱

`event_flags` と `visited_site_ids` は、重複のない文字列配列とする。`event_flags` の各値は
`content/events/flags.json` と同じ形式のグローバルフラグID、`visited_site_ids` は非空の安定ID
とする。旧セーブに残る未宣言フラグは別の意味へ読み替えず、そのまま保持する。どちらも集合として扱い、書き出し時は安定ソートする。イベントフラグはイベント条件と結果、訪問済み拠点IDは
テレポート候補の抽出に使い、両者を兼用しない。

初加入前に任意加入を辞退したサブPCは、内部フラグ `sub_pc.<キャラキー>.declined` を
`event_flags` に保存する。キャラキーは[再会セリフ](./events.md#サブpcの加入辞退別れ再会のセリフ)と同じ規則で作る。
加入成立時にフラグを外し、以後は `character_states` の `has_joined` で再会を判定する。

`opened_treasures` の各要素は次の形式とする。

```json
{
  "map_id": "nectar_forest",
  "treasure_id": "entrance_potion"
}
```

- `map_id` と `treasure_id` の組を宝箱の一意な識別子とし、`treasure_id` には
  制作用マップの `actors[].id` を使う。
- 座標はマップ制作上変更され得るため保存しない。
- 同じ組の重複を許可しない。
- Goldまたはアイテムの付与に成功した時だけ追加する。所有上限超過で宝箱を閉じた場合は追加しない。
- 復元時は記録された宝箱を開いた画像で表示し、再操作では報酬、メッセージ、演出を発生させない。
- マップまたは宝箱IDが存在しない場合は、対応する形式バージョンの移行処理で解決する。
- 宝箱以外の扉、破壊物、NPC位置などの動的なマップ実体状態は保存対象に含めず、
  必要な恒久変化はイベントフラグから導出する。

オートマッピング用の訪問セル、可視セル、踏破率は保存しない。

## モンスター図鑑

`monster_records` はモンスター安定キーから図鑑状態への辞書とする。辞書にキーが存在することが、
そのモンスターが図鑑へ登録済みであることを表す。表示名、能力値、弱点、耐性、ドロップ内容などの
実データは `monsters.json` から取得し、セーブデータへ複製しない。

各図鑑状態は `revealed_field_keys` を持つ。

```json
{
  "revealed_field_keys": [
    "profile",
    "FIRE",
    "treasure_identified",
    "treasure_acquired"
  ]
}
```

`revealed_field_keys` は重複のない安定キーの配列とし、DA2と同様に「遭遇済みだが一部の情報は
未判明」という状態を表せるようにする。`profile` は基礎情報、`ResistanceType` の各値は対応する
属性の弱点・耐性を確認済みであることを表す。`treasure_acquired` は、そのモンスターからお宝を
実際に取得済みであることを表し、`treasure_identified` は「しきべつ」でお宝名を確認済みで
あることを表す。`identified_defeat` は `is_boss=2` の識別済み個体を撃破し、図鑑で同種の最大HPを
開示できるようになったことを表す。キーがない旧セーブでは未解禁とする。遭遇、攻撃・呪文・アイテム・識別による
開示条件と、戦闘中の相性表示は [`battle.md`](./battle.md) を正本とする。
未知の開示キーを別の意味へ読み替えない。

## ログ

`logs` は新しいものから古いものへの順で、最大20件を保持する。各要素は次の形式とする。

```json
{
  "text_key": "shop.sale.start.2",
  "arguments": {}
}
```

- 通常UIのログは `text_key` で `content/data/texts.json` を参照する。
- イベントメッセージのログは `text_key` の代わりに
  `"message_id": "fairy_village.meet_alvan.first"` を持ち、`content/events/messages.json` を
  参照する。1件のログに両方は指定しない。
- `arguments` は名前付きプレースホルダーへ渡す文字列、整数、booleanまたは `null` の辞書とする。
- 翻訳後の完成文字列、表示言語、フォント、色、改行後のレイアウトは保存しない。
- ロード後は現在のSettingsと言語で文言を解決する。
- 同じ `text_key` または `message_id` と同じ `arguments` のログを再記録する場合は、
  既存の同一ログをすべて削除してから先頭へ追加する。引数が異なるログは別のメッセージとして扱う。

ログの先頭へ1件追加した結果20件を超えた場合は、末尾の最も古い項目から削除する。

## 保存対象外

次はセーブへ保存しない。

- オートマッピングの踏破状態
- 重要アイテム専用の所持状態
- イベントフラグと戦闘回数から導出可能な世界進行状態
- キャラクター、アイテム、呪文、モンスター、マップのマスターデータ
- 装備と成長状態から再計算できる攻撃、防御、命中、回避、術防御、耐性
- Settingsが所有する言語、音量、画面倍率、表示モード、画面フラッシュ、入力設定
- Window、Overlay、カーソルの表示座標・未確定選択、ガイド、カメラ、フェード、BGM再生位置
- セル間の移動オフセット、遷移予約、イベント実行位置
- 戦闘Sceneと戦闘中だけ有効な状態

## 読み込みとバージョン移行

1. JSONルートと `format_version` を検証する。
2. 対応する `format_version` の全必須フィールドと型、範囲、重複を検証する。
3. マップ、拠点、宝箱、キャラクター、アイテム、スキル、呪文、モンスターの安定キーを
   対応する正本へ解決する。
4. `CharacterDefinition` からMemberを再構築し、保存済みの可変状態を適用する。
5. 全キャラクターの装備とインベントリを合算して所持上限と装備可否を検証する。
6. 現在パーティの人数、順序、前後列、控えの規則を検証する。
7. 保存マップとセルを検証し、FieldSceneを生成する。
8. 戦闘コマンド記憶を検証し、ゲーム状態と同時に復元する。
9. オート回復設定を検証し、現在パーティにいない優先術者を解除する。

コマンド記憶はv2からの省略可能な項目とし、
項目がない既存v1・v2・v3では空の `BattleCommandMemory` を補う。
記憶オブジェクト内で省略された `global_command` は `null`、各対応表は空の辞書として補う。

v2以降では `internal_level` を表示・デバッグ用のキャッシュとして保存するが、ロード時には
`progress.experience + experience_offset` と
[現在の累計必要経験値曲線](./battle.md#内部lvの必要経験値)から再計算する。
曲線調整前に作成したセーブの内部LVも現在の曲線に従う。保存済みのHP・MPや武器・呪文熟練度は引き継ぐ。
新規加入時の差分は、加入時内部LVの累計必要経験値から、その時点の基準経験値を引いて求める。

v1では保存済み内部LVの累計必要経験値から従来の共有経験値を引き、移行用の差分を生成する。
v2・v3では保存済みの差分を使う。v1〜v3は、パーティ内外を問わず保存されたキャラを加入済みとして復元する。
旧セーブでフィオラの差分が0以外なら、フィオラの経験値を0〜999,999の範囲で新たな基準とし、差分を0にする。
その際、ほかのキャラは基準の変更分を差分から引いて、移行前の個別経験値を維持する。

v5では `departure_level` を保存する。v1〜v4や `departure_level` が `null` の離脱中キャラは、
ロード時に再計算した内部LVを離脱中の成長の基準にする。そこから上がった内部LVが、再加入時やアジトで編成を開いた時の成長計算の対象となる。

v6では同行中・離脱中を問わず `hp_applied_level` と `mp_applied_level` を必須とする。
旧セーブを使うには両項目をファイルへ事前に追加する。ゲームは保存済みの適用LVを復元する。

v7では武器種を「つえ」に統合する。旧セーブの全キャラクターの `eq_rod` はレベルと熟練度を
そのまま復元し、`eq_wand` は破棄する。ロード時はメモリ上で移行し、次回の保存でv7を書き出す。

v3では妖精の里の識別子を `fairy_village` に統一する。既存v1・v2は読み込み時に以下を移行し、
次の通常保存で現行形式として書き出す。元のセーブファイルは読み込み時に変更しない。

- 現在地と取得済み宝箱のマップID `faily_village` を `fairy_village` にする。
- 宣言済み進行フラグ `faily_village.event_1`・`faily_village.event_2` を対応する `fairy_village.*` にする。
  既に新旧の両方を持つ場合は1件へ統合し、他の未宣言フラグはそのまま保持する。
- 会話ログの `message_id` の接頭辞 `faily_village.` を `fairy_village.` にする。
  UI文言の `text_key` とログの引数は変更しない。
- セーブ一覧の保存地点名も、復元処理とは独立して旧マップIDを補正する。

`format_version` がないデータはZEROの正規セーブとして扱わない。将来のバージョンでは、旧形式を
新しいメモリ上の状態へ変換する明示的な移行処理を用意する。実装が対応していない新しい
`format_version` は破損データとして初期化せず、ロードできないことを利用者へ通知する。

同じ形式バージョンの未知フィールドや未知キーを黙って破棄しない。フィールド追加、名称変更、
意味変更のいずれでも、保存済みデータの解釈が変わる場合は形式バージョンを更新する。

## 受け入れ条件

- JSONへ変換して復元した後、所持金、共有経験値、難易度、プレイ時間、戦闘回数、
  エンカウント変数が一致する。
- マップID、セル座標、向きを復元し、セル間移動やOverlayの途中状態を持ち越さない。
- 現在パーティの順序、控え、前後列を復元できる。
- 離脱中を含む全キャラクターの成長、HP・MP、永続能力上昇、スキル、イベント呪文、装備、
  持続状態異常を復元できる。
- インベントリ数量と全キャラクターの装備を重複なく復元し、所持上限を再検証できる。
- イベントフラグ、訪問済み拠点、取得済み宝箱を重複のない状態で復元できる。
- アイテム図鑑と、部分開示を含むモンスター図鑑を復元できる。
- ログを文言キーと引数から現在言語で再構築できる。
- オートマッピング、重要アイテム専用状態、導出済み世界進行状態がJSONへ出力されない。
- 不正な型、範囲外の値、重複、未知の安定キー、未対応バージョンを安全に拒否できる。
