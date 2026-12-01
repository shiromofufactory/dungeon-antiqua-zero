# AGENTS.md

## 適用範囲

このファイルの指示は、リポジトリ全体に適用する。下位ディレクトリに追加の `AGENTS.md` がある場合は、より具体的な下位の指示を優先する。

## プロジェクト概要

このリポジトリは、Pyxel製RPG「Dungeon Antiqua ZERO」の開発プロジェクトである。過去作Dungeon Antiqua 1・2と世界観およびゲームシステム上のつながりを持つ一方、ZERO固有のフリーシナリオ、戦闘回数に応じた世界変化、魔力減衰、種族・武器・呪文ごとの成長を実装する予定である。

現在は設計・データ準備を進めている段階である。`content/data` にはキャラクター、アイテム、モンスター、店、スキル、呪文の正本となるJSONがあり、`app/data` はそこから生成する実行時コピーである。`app/fonts` には使用予定のフォントがある。既存データはユーザーの制作物として扱い、依頼に関係のない修正や再整形をしない。

## 基本文書

- `content/docs/da0.md`: ゲーム内容、世界設定、シナリオ、主要なゲームルールのベースドキュメント。イラスト・PVを含む制作スタッフとの共有を兼ねるため、座標、Window寸法、文言キーなど実装向けの詳細は置かない。
- `docs/features/README.md`: 機能仕様書の責務、記載基準、機能一覧。
- `docs/features/*.md`: 機能ごとの詳細な操作、UI、状態遷移、境界値、受け入れ条件。対象機能の文書がある場合は実装前に参照する。
- `docs/program-architecture.md`: ZEROのプログラム構造、責務分割、状態管理、Scene、Overlay、イベント構造の設計基準。実装・リファクタリングでは必ず参照する。
- `docs/content-workflow.md`: 共有コンテンツ、Google Sheets、ゲーム用データ、スタッフポータルの責務と同期手順。
- `docs/testing.md`: 自動テストの範囲、実行方法、テスト用データの扱い。
- `docs/desktop-build.md`: モード別のMac・Windows配布物のビルド手順、署名、Dropbox受け渡しと受け取り検証。

文書に矛盾がある場合は、ゲーム内容と体験の方向性は `content/docs/da0.md`、機能の詳細な振る舞いとUIは `docs/features/*.md`、ソフトウェア構造は `docs/program-architecture.md`、コンテンツ運用は `docs/content-workflow.md` を基準とする。表示文言の正本は `content/data/texts.json`、マスターデータの正本は対応する `content/data/*.json` とする。ユーザーの最新の明示指示は常に文書より優先する。

## 現在の主要ディレクトリ

- `app/`: ゲーム本体、生成済みゲームデータ、フォントを置く。旧名は `packages/`。
- `app/data/`: 実行時に利用する生成済みJSON。Git管理対象外で、直接編集しない。
- `app/fonts/`: Pyxelで利用するフォント。
- `content/`: スタッフ共有コンテンツのprivate Git submodule。JSON、企画文書、ポータル生成・Sheets同期処理を所有する。
- `docs/`: ゲーム本体の機能仕様、プログラム設計、運用文書。
- `scripts/`: submoduleからゲーム用JSONを生成するローカル同期スクリプト。
- `tmp/`: 一時資料。正式な仕様の根拠にする前に `docs/` の内容と照合する。

`packages/` から `app/` への改名はユーザーが行った変更である。削除と新規追加に見えるGit差分を勝手に戻さない。

## リファレンスプロジェクト

同じ親ディレクトリに過去作がある。

### Dungeon Antiqua 1

- パス: `../dungeon-antiqua`
- 主な実装: `../dungeon-antiqua/app`
- 特徴: `main.py` に主要なゲーム進行を集中させた構造。
- 参照用途: 初代のゲームルール、画面、データ、演出、プラットフォーム対応、ビルド方法の確認。
- 注意点: 巨大な `App.update()` をZEROへそのまま移植しない。

### Dungeon Antiqua 2

- パス: `../dungeon-antiqua2`
- 主な実装: `../dungeon-antiqua2/app`
- 特徴: `main.py`、`update.py`、`draw.py` に分割。`Field` と `Battle` は自身の更新・描画を持つ。
- 参照用途: 改良された戦闘・フィールド処理、データ形式、UI、サウンド、モバイル対応、ビルド方法の確認。
- 注意点: `main.py` と `update.py` は共有するApp状態が多く密結合である。ゲーム全体の `update.py`、巨大な `win_main()`、イベントIDを横断する巨大な条件分岐をZEROへ移植しない。

リファレンスプロジェクトは原則として読み取り専用で扱う。ユーザーが明示的に依頼しない限り、過去作のファイルを変更しない。コードを参考にするときはコピー元を確認し、ZEROの設計とデータ仕様に合わせて再配置する。

## アーキテクチャ原則

- Pyxelの `update` / `draw` は実行時コールバックであり、ファイル分割の軸にしない。
- `main.py` は初期化、リソース読込、`Game` の生成、`px.run` への接続に限定する。
- タイトル、フィールド、街、戦闘などをSceneとして分け、各Sceneの `update()` と `draw()` は同じ機能内に置く。
- メニュー、メッセージ、選択肢、確認画面はOverlayとして扱い、入力は最上位のOverlayへ渡す。
- Scene遷移はTransitionとして明示し、文字列を各所から直接代入しない。
- Settings、SaveData、Scene固有の一時状態を分ける。
- Scene固有のタイマー、カーソル、演出状態をGame全体へ集めない。
- Domain ModelやSystemからGame、Scene、Windowへ逆参照しない。
- `Window.app` や巨大な汎用Contextをサービスロケータとして使わない。
- `draw()` は原則として状態を変更しない。タイマーや遷移は `update()` で進める。
- 通常イベントはデータとEventRunnerで表し、特殊イベントだけを個別のPythonハンドラーにする。
- 戦闘回数、敵強化、設備停止、魔力減衰はWorldProgression相当のSystemへ集約する。
- 共有されるという理由だけで処理を `util.py` へ移さず、対象となる状態の所有者へ置く。
- 行数だけを理由に細分化しない。異なる変更理由が混在したときに分割する。
- ZEROに必要性が確認される前に、ECS、汎用イベントバス、大規模なDIフレームワークを導入しない。

## データの扱い

`content/data/*.json` は配列形式のゲームデータの正本である。`app/data/*.json` は `npm run sync` で生成し、直接編集しない。識別に使用する英名・キーと表示文字列を区別し、既存キーを安易に変更しない。キー変更が必要な場合は、参照箇所、Google Sheets、セーブ互換性への影響を確認する。

データを変更するときは次を守る。

- ファイル全体の無関係な再整形を避ける。
- 数値と文字列を意図せず相互変換しない。
- 多言語用フィールドの配列構造を維持する。
- 既存レコードの並び順に意味がないと断定しない。
- ゲーム実装側で表示名を識別子として使わない。
- セーブデータに識別子を保存する場合は、将来も安定するキーを使う。

`content/scripts/get-data.mjs` と `content/scripts/put-data.mjs` はGAS経由でGoogle Sheetsと同期する。`get-data.mjs` は共有JSONを上書きし、`put-data.mjs` はGoogle Sheetsを変更するため、ユーザーが外部同期を明示的に依頼しない限り実行しない。検証目的ではルートから `npm run content:put-data:dry-run` のみ実行してよい。

スタッフは共有リポジトリのJSONを変更し、レビュー後にユーザーが `put-data.mjs` でGoogle Sheetsへ反映する。Google Sheetsから取り込む場合も、`get-data.mjs` 実行前に共有リポジトリがcleanであることを確認し、生成差分をレビューする。詳細は `docs/content-workflow.md` に従う。

## 実装時の進め方

新機能を実装する前に、次を確認する。

1. `content/docs/da0.md` で対応するゲーム内容と体験の方向性を確認する。
2. 対応する `docs/features/*.md` があれば、詳細な振る舞い、UI、受け入れ条件を確認する。
3. `docs/program-architecture.md` で状態の所有者と配置先を決める。
4. 過去作に類似処理があれば、両方を必要な範囲だけ調査する。
5. ZEROの仕様と構造に合わせて最小の縦方向の機能として実装する。
6. ゲームルール、保存、イベント、Scene遷移をリスクに応じて検証する。

過去作の関数名やクラス構造をそのまま正解とみなさない。特に `App` 全体を引数に渡す外部関数、Window名を横断するディスパッチ、Scene文字列への直接代入は、新しい所有者へ置き換える。

## 検証方針

- JSON変更時は少なくとも全対象ファイルをパースする。
- 音声変換のOGG・MP3生成、キャッシュ、視聴用MP3の旧日付版削除は `python3 -B -m unittest tests.test_audio_build` で回帰検証する。
- サウンドテストの候補・再生・音量・選択操作は `python3 -B -m unittest tests.test_sound_test tests.test_audio_resources` で回帰検証する。
- WAV・Pyxel Sound併用、共通SEチャンネル、カタログ検証、エディタ登録・試聴は `python3 -B -m unittest tests.test_audio_catalog tests.test_audio_resources tests.test_spell_effect_editor_model tests.test_spell_effect_editor_ui tests.test_spell_effect_pipeline tests.test_event_pipeline tests.test_event_editor_server tests.test_game tests.test_battle_scene tests.test_game_menu tests.test_main` で回帰検証する。
- 共有JSON変更時は `npm run content:validate` と `npm run sync` を実行する。
- ゲーム用JSONが正本と一致するかは `node scripts/sync-content.mjs --check` で確認する。
  この検証コマンドは `package.json` のnpm scriptsへ復元しない。
- ポータルに関係する変更は `npm run portal:build` を実行し、生成ページを目視確認する。
- ゲームルールは可能な範囲でPyxel非依存のテストを用意する。
- ゲームルールと画面の期待値に制作データの現在値を使わない。必要な値をテストで指定するか、`tests/fixtures/` の専用データを使う。制作データの検証は形式・値域・参照・読込可否・生成元との一致を対象とする。
- 共通イベントバトルの登録・編成検証・本編と簡易ダンジョンの同一ID解決・参照中の削除拒否は `python3 -B -m unittest tests.test_event_battles tests.test_event_pipeline tests.test_events tests.test_game_events tests.test_debug_dungeon tests.test_event_editor_server tests.test_editor_server`、登録一覧とID選択は `node --test tests/test_event_editor_lists.mjs tests/test_event_command_editor.mjs tests/test_debug_dungeon_editor.mjs` で回帰検証する。
- イベントバトルの全滅時イベントは `python3 -B -m unittest tests.test_event_battles tests.test_game_events tests.test_battle_scene tests.test_debug_dungeon tests.test_event_editor_server` と `node --test tests/test_event_command_editor.mjs` で、指定・解除・参照検証・暗転中の起動・本編と簡易ダンジョンの共通帰還を回帰検証する。
- チーム勝ち抜き戦は `python3 -B -m unittest tests.test_knockout_battle tests.test_event_battles tests.test_debug_dungeon tests.test_battle_scene tests.test_battle_result tests.test_audio_resources` と `node --test tests/test_event_editor_lists.mjs` で出場順・敵の登録・途中勝利・交代・敗北時イベントと返却・リザルトのBGMと出場者の成長を回帰検証する。
- 戦闘リザルトの熟練度表示切り替えは `python3 -B -m unittest tests.test_battle_result tests.test_battle_scene tests.test_battle_progression tests.test_input_icons` で実際の獲得値・増加なしのハイフン・習得通知への入力優先・X／Bのガイド・6人時のガイド省略を回帰検証する。
- 簡易ダンジョンの通しテストからの起動・進行・宝箱記録・FADE・手動セーブ再開・オートセーブ抑止・通常退出と全滅時の回復は `python3 -B -m unittest tests.test_debug_dungeon tests.test_game tests.test_debug_menu tests.test_game_menu tests.test_encounter tests.test_treasure_system tests.test_game_events tests.test_save_system tests.test_launch_modes tests.test_main tests.test_editor_server`、設定引き継ぎ・並べ替え・Undo／Redoは `node --test tests/test_debug_dungeon_editor.mjs tests/test_editor_navigation.mjs` で回帰検証する。
- 起動モード・試遊版の初期LVと日本語固定・モード別イベント条件・デバッグ表示は `python3 -B -m unittest tests.test_launch_modes tests.test_main tests.test_game tests.test_events tests.test_event_pipeline tests.test_game_events tests.test_save_system`、条件の編集とUndoは `node --test tests/test_event_command_editor.mjs` で回帰検証する。
- 通しテストの開始・条件による表示・簡易イベントからの戦闘と復帰・専用セーブは `python3 -B -m unittest tests.test_launch_modes tests.test_debug_dungeon tests.test_save_system tests.test_editor_server`、エディタのコマンドとステップは `node --test tests/test_event_command_editor.mjs tests/test_debug_dungeon_editor.mjs` で回帰検証する。
- 起動モード別の武器・呪文・経験値上限と経験値到達色、上限超過NPCの保持、戦闘・メニュー呪文・自動回復への適用は `python3 -B -m unittest tests.test_member tests.test_battle_progression tests.test_spell_progression tests.test_auto_recovery tests.test_spell_menu tests.test_battle_scene tests.test_launch_modes tests.test_game tests.test_save_system` で回帰検証する。
- 仮タイトル・モード別の開始経路・押しっぱなし入力・タイトル復帰は `python3 -B -m unittest tests.test_title tests.test_start_menu tests.test_launch_modes tests.test_game tests.test_game_menu tests.test_input` で回帰検証する。
- 開始時の操作説明・入力種別変更・初回判定・試遊版での毎回表示・端末設定の互換性は `python3 -B -m unittest tests.test_control_guide tests.test_launch_modes tests.test_state tests.test_settings_system tests.test_title tests.test_start_menu tests.test_game tests.test_game_menu tests.test_input` で回帰検証する。
- オートバトルの判断・予測・毒と眠りの治療・固定回復の優先・Scene接続は `python3 -B -m unittest tests.test_auto_battle` で回帰検証する。
- スキル「いのり」の成功条件・MP上限・演出と、手動／オートの接続は `python3 -B -m unittest tests.test_battle_magic tests.test_battle_screen_mock tests.test_auto_battle` で回帰検証する。
- スキル「ふくつのとうし」のHP境界・物理攻撃・手番開始時の回復とキュアー演出・予測・入力待ちの明滅とパレット上限は `python3 -B -m unittest tests.test_battle_screen_mock tests.test_battle_scene tests.test_battle_iai tests.test_battle_counter tests.test_auto_battle tests.test_palette` で回帰検証する。
- 戦闘中のアイテム消費と全滅時の返却は `python3 -B -m unittest tests.test_battle_screen_mock tests.test_battle_scene tests.test_debug_dungeon tests.test_game_events` で回帰検証する。
- 呪文の全対象ミスは `python3 -B -m unittest tests.test_battle_screen_mock.BattleScreenMockTest.test_all_missed_spell_targets_add_eighteen_frames_before_return` で手動・オートの待機、部分成功、帰還後の手番進行を回帰検証する。
- オートの味方対象呪文と手動・オートの全段ミスの帰還は `python3 -B -m unittest tests.test_battle_screen_mock.BattleScreenMockTest.test_auto_ally_spell_returns_when_effect_finishes tests.test_battle_screen_mock.BattleScreenMockTest.test_missed_attack_waits_at_target_and_returns_before_next_turn tests.test_battle_screen_mock.BattleScreenMockTest.test_jump_attack_wait_and_walk_return_survive_cancelling_auto tests.test_battle_iai` で演出完了・待機時間・帰還と次の手番への接続を回帰検証する。
- 全体呪文の対象ごとのエフェクト、SE、ダメージと画面フラッシュは `python3 -B -m unittest tests.test_battle_screen_mock.BattleScreenMockTest.test_spark_staggers_target_sprites_sounds_and_damage tests.test_battle_monster_spells` で回帰検証する。
- 混乱中の対象への必中・会心補正は `python3 -B -m unittest tests.test_battle_physical tests.test_battle_screen_mock.BattleScreenMockTest.test_normal_attack_ignores_confused_monster_evasion tests.test_battle_iai tests.test_battle_monster_specials tests.test_auto_battle` で味方・敵の物理攻撃、同士討ち、予測への接続を回帰検証する。
- 武器の種族特効・属性特効の非重複と、命中後補正・追加効果・二刀流・いあい・予測への接続は `python3 -B -m unittest tests.test_battle_tribe tests.test_battle_physical tests.test_auto_battle tests.test_battle_iai tests.test_battle_monster_records` で回帰検証する。
- 装備による種族耐性は `python3 -B -m unittest tests.test_battle_tribe tests.test_battle_earthquake tests.test_battle_physical tests.test_battle_drain tests.test_battle_counter tests.test_battle_monster_critical tests.test_auto_battle` で照合・被ダメージ・会心と追加効果の抑止・耐性表示・予測を回帰検証する。
- モンスターの吸収攻撃は `python3 -B -m unittest tests.test_battle_drain tests.test_battle_physical tests.test_battle_monster_specials tests.test_battle_monster_spells tests.test_battle_scene tests.test_auto_battle tests.test_audio_resources` で回復上限・致死攻撃・ミス・かばう・とっしん・混乱・演出パターンと遅延・SE・予測を回帰検証する。
- ブラッドサックの特殊エフェクトは `python3 -B -m unittest tests.test_spell_effect_renderer tests.test_spell_effect_pipeline tests.test_spell_effect_editor_ui tests.test_battle_monster_spells tests.test_battle_drain` で種類選択・設定保存と生成・フラッシュと吸収の同時再生・術者の向き・呪文SEの単発再生を回帰検証する。
- ブラッドサックと武器の吸収は `python3 -B -m unittest tests.test_battle_monster_spells tests.test_battle_tribe tests.test_battle_drain tests.test_auto_battle` で闇耐性による呪文のミスと武器吸収の抑止・結果表示・通常攻撃といあい・オートバトル予測を回帰検証する。
- じゅもんミラーとモンスターの「鏡」は `python3 -B -m unittest tests.test_battle_reflection tests.test_battle_monster_spells tests.test_battle_screen_mock tests.test_monster_ai tests.test_auto_battle tests.test_spell_effect_pipeline tests.test_spell_effect_editor_model tests.test_spell_effect_editor_ui` で防御・反射・全体呪文の直接命中との併用・術者の撃破・予測・演出設定を回帰検証する。
- モンスターの複数の物理追加効果は `node --test tests/test_content_monster_extra.mjs` と `python3 -B -m unittest tests.test_battle_physical tests.test_battle_drain tests.test_battle_monster_specials tests.test_battle_counter tests.test_auto_battle` でSheets取り込み・共通乱数・個別耐性・状態の優先順位・吸収との併用・オートバトル予測を回帰検証する。
- モンスターの毒・炎のブレスは `python3 -B -m unittest tests.test_battle_poison_breath tests.test_battle_fire_breath tests.test_monster_ai tests.test_battle_monster_specials tests.test_battle_monster_spells tests.test_auto_battle tests.test_battle_scene` で全体対象・威力・毒付与・耐性・演出時間・背景色の復帰・知恵7の炎耐性評価・行動候補と予測を回帰検証する。
- 味方の「ブレス」は `python3 -B -m unittest tests.test_battle_fire_breath tests.test_battle_commands tests.test_auto_battle tests.test_battle_screen_mock tests.test_battle_monster_records` で武器非依存の威力・HP消費・敵全体の選択とキャンセル・炎弱点と炎耐性・相性表示・発動ポーズ・背景と波打ちの同期・オートバトル予測を回帰検証する。
- モンスターの毒属性呪文は `python3 -B -m unittest tests.test_battle_monster_spells tests.test_battle_screen_mock tests.test_auto_battle` でダメージと毒付与の成否・装備の毒耐性・致死時の付与抑止・予測を回帰検証する。
- ディストーションは `python3 -B -m unittest tests.test_battle_distortion tests.test_battle_monster_spells tests.test_battle_reflection tests.test_battle_monster_critical tests.test_auto_battle` で即死・失敗時のダメージ・死耐性・反射先・会心演出と予測を回帰検証する。
- カースは `python3 -B -m unittest tests.test_battle_curse tests.test_battle_monster_spells tests.test_battle_reflection tests.test_auto_battle` でHPの境界・闇耐性・反射先と予測を回帰検証する。
- モンスターの `REVIVE1` は `python3 -B -m unittest tests.test_battle_monster_revive tests.test_battle_monster_spells tests.test_auto_battle tests.test_battle_screen_mock tests.test_battle_progression` で優先条件・元の配置・蘇生演出・手番復帰・予測・再撃破の報酬を回帰検証する。
- 知恵2の状態異常呪文と仲間呼びの抽選・蘇生優先は `python3 -B -m unittest tests.test_monster_ai tests.test_battle_monster_spells tests.test_battle_monster_revive tests.test_auto_battle` で回帰検証する。
- 知恵3の行動ローテーションは `python3 -B -m unittest tests.test_monster_ai tests.test_battle_monster_spells tests.test_auto_battle` で開始位置・順番・使えない枠の飛ばし・後衛の待機・予測への引き継ぎを回帰検証する。
- モンスターの全体攻撃の間隔は `python3 -B -m unittest tests.test_battle_area_attacks tests.test_monster_ai tests.test_auto_battle` で呪文・ブレス・地震の候補除外、発動失敗、本人の手番・撃破による解除、知恵3の例外、予測への引き継ぎを回帰検証する。
- モンスターの2回行動は `python3 -B -m unittest tests.test_battle_double_action tests.test_battle_monster_specials tests.test_battle_area_attacks tests.test_battle_counter tests.test_auto_battle` で呪文の重複除外、タイムライン・状態の更新、全体攻撃と反撃、予測を回帰検証する。
- モンスターの遠距離攻撃は `python3 -B -m unittest tests.test_monster_ai tests.test_battle_monster_specials tests.test_battle_screen_mock tests.test_auto_battle` で `遠` の読込・両列からの通常攻撃・対象の除外・知恵3の順番・予測を回帰検証する。
- モンスターの「まきつき」は `python3 -B -m unittest tests.test_battle_constriction tests.test_battle_physical tests.test_monster_ai tests.test_battle_monster_specials tests.test_auto_battle` で命中率・ダメージ・スタン・候補と予測を回帰検証する。
- モンスターの「いかく」は `python3 -B -m unittest tests.test_battle_intimidation tests.test_battle_earthquake tests.test_battle_double_action tests.test_battle_screen_mock tests.test_auto_battle` で隠れ中の対象除外、種族、スタンの確率、SEと被ダメージ動作、スタンの文字表示、行動順を回帰検証する。
- 武器の攻撃後ウェイト短縮は `python3 -B -m unittest tests.test_battle_attack_wait tests.test_battle_commands tests.test_battle_screen_mock tests.test_auto_battle` で二刀流・射程・コマンドごとの行動ゲージと予測を回帰検証する。
- モンスターのMPドレインは `python3 -B -m unittest tests.test_battle_mp_drain tests.test_battle_counter tests.test_battle_monster_spells tests.test_battle_reflection tests.test_monster_ai tests.test_auto_battle` で呪文への反撃・魔力での判定・両列・手番とゲージの維持・吸収量・演出・予測を回帰検証する。
- ラミアの「誘」は `python3 -B -m unittest tests.test_battle_temptation tests.test_monster_ai tests.test_battle_monster_spells tests.test_auto_battle` で対象・術防御と混乱耐性・全画面フラッシュ・成功時の演出・予測を回帰検証する。
- パージとマジックシールドは `python3 -B -m unittest tests.test_battle_purge tests.test_battle_monster_spells tests.test_battle_reflection tests.test_monster_ai tests.test_auto_battle tests.test_battle_fire_breath tests.test_save_system` で対象・正の補正のみ解除・反射・付与と耐性・発動条件・結果反映・予測・セーブ互換性を回帰検証する。
- 「黒い風」は `python3 -B -m unittest tests.test_battle_black_wind tests.test_monster_ai tests.test_auto_battle tests.test_battle_poison_breath tests.test_battle_fire_breath tests.test_spell_effect_pipeline tests.test_spell_effect_editor_model tests.test_audio_resources` で知恵別の候補・ローテーション・状態解除・SE・エフェクト・背景色の復帰・予測を回帰検証する。
- 混乱が解除された手番の通常行動と不意打ち隊列の復帰は `python3 -B -m unittest tests.test_member tests.test_monster tests.test_battle_screen_mock tests.test_battle_scene tests.test_auto_battle` で回帰検証する。
- 呪文と「誘」の全画面フラッシュは `python3 -B -m unittest tests.test_spell_effect tests.test_spell_effect_renderer tests.test_spell_effect_pipeline tests.test_spell_effect_editor_ui tests.test_battle_temptation tests.test_battle_monster_spells tests.test_game_menu` で範囲の保存・生成・再生・パレットの復帰・割り込みを回帰検証する。
- モンスターの反撃・地震は `python3 -B -m unittest tests.test_battle_counter tests.test_battle_earthquake tests.test_battle_physical tests.test_battle_iai tests.test_battle_monster_specials tests.test_battle_scene tests.test_auto_battle tests.test_game tests.test_game_menu tests.test_audio_resources` で反撃条件・右手判定・予約取消・手番維持・必中と会心抑止・妖精のmissと状態保持・防御・スタン・全体対象・揺れとカメラ復元・予測を回帰検証する。
- 味方の「はんげき」は `python3 -B -m unittest tests.test_battle_counter tests.test_battle_monster_specials tests.test_battle_screen_mock tests.test_auto_battle` で射程・かばう・ミス時の抽選・連撃での予約取消・元の敵手番からの撃破・オートバトル予測を回帰検証する。
- スタンの基本付与率と「死」耐性による補正・会心や弱点時の抽選、沈黙・スロウ・防御低下の持続手番は `python3 -B -m unittest tests.test_battle_physical tests.test_battle_screen_mock tests.test_battle_monster_spells tests.test_battle_earthquake tests.test_auto_battle` で実戦と予測を回帰検証する。
- 敵の会心演出は `python3 -B -m unittest tests.test_battle_monster_critical tests.test_battle_physical tests.test_battle_monster_specials tests.test_battle_counter tests.test_battle_drain tests.test_battle_scene` で防御ミス・0ダメージ時のフラッシュ／SMASH／SE抑止と、通常攻撃・反撃・とっしんの命中時演出を回帰検証する。
- 戦闘設定とコマンド記憶は `python3 -B -m unittest tests.test_battle_preferences tests.test_state tests.test_settings_system tests.test_game` で設定互換性・即時保存・復元を回帰検証する。
- セーブ形式と戦闘コマンド記憶の永続化は `python3 -B -m unittest tests.test_save_system tests.test_battle_preferences tests.test_game` でスロット保存・ロード・旧形式互換を回帰検証する。
- ミッションの検証・条件判定・情報メニュー表示は `python3 -B -m unittest tests.test_missions tests.test_information_menu tests.test_event_editor_server tests.test_editor_server`、エディタ操作は `node --test tests/test_mission_editor.mjs` で回帰検証する。
- イベントの単一ファイル保存・完全ID・マップ参照は `python3 -B -m unittest tests.test_event_pipeline tests.test_event_editor_server tests.test_editor_server tests.test_map_editor_server`、4種類のIDフィルタ・選択・並べ替え・Undoとactorへの紐づけは `node --test tests/test_event_editor_lists.mjs tests/test_editor_navigation.mjs` で回帰検証する。
- イベントエディタのドラッグ中の挿入枠と枠外ドロップ、移動先の切替、分岐への移動、4種類の一覧、Undo／Redoと中断は `node --test tests/test_event_editor_drag.mjs` で回帰検証する。
- イベントコマンドの検証・実行・待機・ゲームメニュー中の停止とゲームリセットは `python3 -B -m unittest tests.test_game tests.test_game_events tests.test_events tests.test_event_pipeline tests.test_event_editor_server tests.test_game_menu tests.test_launch_modes`、コマンドの編集とUndoは `node --test tests/test_event_command_editor.mjs` で回帰検証する。
- NPCのイベント装備は `python3 -B -m unittest tests.test_events tests.test_game_events tests.test_event_pipeline tests.test_event_editor_server tests.test_inventory tests.test_save_system` と `node --test tests/test_event_command_editor.mjs` で交換・固定・離脱と再加入・保存復元・エディタ選択を回帰検証する。
- イベントの明るさ変更・横揺れは `python3 -B -m unittest tests.test_screen_effects tests.test_palette tests.test_game_events tests.test_game_menu` で補間・パレット合成・位置復元・割り込み停止を回帰検証する。
- イベントのBGM停止は `python3 -B -m unittest tests.test_audio_resources tests.test_events tests.test_game_events tests.test_event_pipeline tests.test_event_editor_server tests.test_game_menu` でフェードアウト・予約解除・停止保持・次曲再生・割り込み停止を回帰検証する。
- セーブ形式を変更した場合は保存・復元と旧データ移行を検証する。
- 3種類の能力上昇アイテムは `python3 -B -m unittest tests.test_member tests.test_item_menu tests.test_save_system tests.test_status_menu tests.test_equipment_menu tests.test_game` で対象選択・1上昇・上限32・装備補正との分離・消費と中断・v1〜v3の保存復元を回帰検証する。
- 妖精の里のID表記修正とセーブv1・v2からv3への移行は `python3 -B -m unittest tests.test_save_system tests.test_game tests.test_start_menu tests.test_floating` で現在地・進行フラグ・宝箱・会話ログ・保存地点名を検証する。
- 強制割り込みゲームメニューは `python3 -B -m unittest tests.test_game_menu tests.test_input tests.test_audio_resources` で停止・復帰・BGM保持を回帰検証する。
- SceneやOverlayを変更した場合は、遷移元・遷移先・キャンセル復帰を確認する。
- フィールド待機時の操作ナビは `python3 -B -m unittest tests.test_field_menu_guide` で待機時間・入力種別・表示抑止を回帰検証する。
- デバッグのパーティ編集は `python3 -B -m unittest tests.test_debug_party tests.test_debug_menu tests.test_battle_progression tests.test_save_system tests.test_game` で加入・LV変更時の経験値補正・既存補正の保持・保存復元・少量経験値でのLVとHP据え置き・次LV境界を回帰検証する。
- 加入済み状態と経験値差分は `python3 -B -m unittest tests.test_battle_progression tests.test_events tests.test_debug_party tests.test_debug_menu tests.test_save_system tests.test_launch_modes tests.test_game` で死亡・離脱時の復活と離脱中の経験値獲得・上限超過分・離脱中の内部LV上昇に応じた再加入熟練度とHP・MP再計算・加入履歴表示・メンバー選択一覧の内部LVと経験値差分・v1〜v5の保存復元を回帰検証する。
- デバッグのイベントフラグ編集は `python3 -B -m unittest tests.test_debug_flags tests.test_debug_menu tests.test_launch_modes tests.test_game tests.test_actor_visibility tests.test_game_events tests.test_save_system` でON/OFF・100件のページ切替・未登録ID保持・戻る操作・ゲームへの接続を回帰検証する。
- デバッグの変動モンスターレベル編集は `python3 -B -m unittest tests.test_game tests.test_debug_menu tests.test_encounter tests.test_debug_dungeon tests.test_launch_modes tests.test_save_system tests.test_state` で2〜9の入力・範囲外拒否・キャンセル・メニュー再表示時の保持・固定レベル指定との分離・手動／オートセーブとロード・旧セーブの初期値補完を回帰検証する。
- フロア別のエンカウント有無・編成・設定保存は `python3 -B -m unittest tests.test_encounter tests.test_game tests.test_map_source tests.test_map_resources tests.test_map_editor_server tests.test_debug_menu`、エディタの設定切替・値保持・Undoは `node --test tests/test_map_editor_encounters.mjs` で回帰検証する。
- 寸法の異なる敵の非重複配置・96×96pxの敵と前列下段1体の配置・画面に収まらない個体の除外・仲間呼びと援軍は `python3 -B -m unittest tests.test_encounter tests.test_battle_scene tests.test_battle_monster_specials tests.test_monster_ai` で回帰検証する。
- Pyxel描画に関わる変更は、起動確認に加えて該当画面を目視確認する。
- イベント中のフィールドアニメーション・制御移動・非表示actorは `python3 -B -m unittest tests.test_game_events tests.test_field tests.test_actor_visibility tests.test_game_menu` で継続・位置停止・二重更新防止・強制割り込みを回帰検証する。
- イベント制御actorの外周通過・範囲外の初期配置からの登場と、PC・自律移動の外周禁止、地形・占有・マップ外への移動停止は `python3 -B -m unittest tests.test_game_events tests.test_field tests.test_map_resources tests.test_actor_visibility tests.test_game_menu` で回帰検証する。
- マップエディタのオブジェクト操作は `node --test tests/test_map_editor_objects.mjs`、制作用マップの検証・生成は `python3 -B -m unittest tests.test_map_source` で回帰検証する。
- 移動先未選択の移動口の警告・保存・再読込・ゲーム用データへの収録保留と、移動先設定後の有効化は `python3 -B -m unittest tests.test_map_source tests.test_map_editor_server tests.test_map_resources tests.test_world_sites tests.test_game` で回帰検証する。
- actorのフラグ表示条件は `python3 -B -m unittest tests.test_actor_visibility tests.test_map_source tests.test_map_resources tests.test_map_editor_server tests.test_game tests.test_game_events`、エディタでの指定・解除・Undoは `node --test tests/test_map_editor_objects.mjs` で回帰検証する。
- オブジェクトのフラグ表示条件は `python3 -B -m unittest tests.test_map_source tests.test_map_resources tests.test_map_editor_server tests.test_field tests.test_game tests.test_game_events` と `node --test tests/test_map_editor_objects.mjs` で保存・条件評価・通行・描画・トリガー・Undoを回帰検証する。
- マップエディタの地面外周塗布・矩形塗り・Undoは `node --test tests/test_map_editor_grounds.mjs` で回帰検証する。
- マップエディタのドラッグ中の自動スクロール・塗布と範囲の追従・Undo・終了と中断時の停止は `node --test tests/test_map_editor_auto_scroll.mjs` で回帰検証する。
- マップエディタの寸法変更・完全に範囲外となる配置の自動削除・関連配置の削除とUndo／Redoは `node --test tests/test_map_editor_resize.mjs` で回帰検証する。
- 一部がマップ外にあるオブジェクトの配置・移動・保存生成・範囲内セルだけの描画と通行・描画順の維持は `node --test tests/test_map_editor_objects.mjs tests/test_map_editor_resize.mjs` と `python3 -B -m unittest tests.test_map_source tests.test_map_resources tests.test_map_editor_server tests.test_field tests.test_actor_visibility` で回帰検証する。
- 人物actorの部分表示・範囲外への移動・残る画像からの選択・寸法変更後の保持は `node --test tests/test_map_editor_objects.mjs tests/test_map_editor_resize.mjs tests/test_map_editor_auto_scroll.mjs`、保存・生成・読込・ゲーム内の位置保持は `python3 -B -m unittest tests.test_map_source tests.test_map_resources tests.test_map_editor_server tests.test_field tests.test_actor_visibility` で回帰検証する。
- マップ外周の地面自由化・保存生成とゲーム内の外周非表示・進入禁止・カメラ制限・小さいマップの中央表示は `python3 -B -m unittest tests.test_map_source tests.test_map_editor_server tests.test_map_resources tests.test_field tests.test_game_events tests.test_actor_visibility` で回帰検証する。
- マップチップ・マップ・イベント間およびマップ・タイルセット選択時の未保存変更の確認と切替、各エディタのブラウザ標準右クリックメニュー抑止は `node --test tests/test_editor_navigation.mjs` で回帰検証する。
- マップチップエディタのオブジェクト一覧・レイヤー絞り込み・新規作成・並び替えは `node --test tests/test_mapchip_objects.mjs` で回帰検証する。
- マップチップエディタの地面複製は `node --test tests/test_mapchip_grounds.mjs` でID採番・境界を含む全項目の独立したコピー・ベース地面の保持・Undo／Redoを回帰検証する。
- ビルドや配布物の生成は、ユーザーが依頼した範囲でのみ行う。
- Mac・Windowsビルドのモード埋め込み・ZIP内容・署名の呼び出し・Dropbox受け渡し検証・展開・受け取り後の限定削除と更新検出・失敗時の成果物保持は `python3 -B -m unittest tests.test_desktop_build tests.test_windows_build` で検証する。

自動テストをまとめて実行するコマンドと対象は [テストガイド](docs/testing.md) を参照する。

## Gitと既存変更

- 作業開始時と終了時に `git status --short` を確認する。
- ユーザーの未コミット変更を保持し、無関係なファイルを変更しない。
- `packages/` から `app/` への移動を巻き戻さない。
- `tmp/`、過去作リポジトリを勝手に整理・削除しない。
- 明示的な依頼がない限り、コミット、push、外部同期、配布を行わない。
- 破壊的なGit操作や広範囲な自動整形を行わない。

## 文書化

プロジェクト固有の設計判断は日本語で `docs/` に記録する。コードと文書が食い違う変更では、同じ作業内で該当文書も更新する。

画面座標、Window寸法、表示件数、カーソル挙動、文言キー、モック固有動線などの詳細は `docs/features/` に置き、`content/docs/da0.md` へ追記しない。`da0.md` には、制作スタッフがゲーム内容や演出意図を理解するために必要な概要と主要ルールだけを残す。実際の表示文言は機能仕様書へ複製せず、`content/data/texts.json` のキーを参照する。`program-architecture.md` と `tools/README.md` にも機能仕様を重複させず、責務や操作入口から該当する機能仕様書へリンクする。

新しい正式文書を追加した場合は、このファイルの「基本文書」または関連文書から参照できるようにする。`tmp/` の資料だけを正式仕様の根拠にしない。
