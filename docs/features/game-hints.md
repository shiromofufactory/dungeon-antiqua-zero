# ゲーム内ヒント

## 設定と表示条件

- 設定の `settings.in_game_hints.label` は `settings.on` / `settings.off` の2択とし、
  左右入力で切り替える。初期値は有効。
- `Settings.in_game_hints_enabled` として端末設定へ即時保存する。古い設定にこの項目が
  ない場合も有効とする。ゲーム進行のセーブデータには含めない。
- 最初のヒントは `hint.load.mission`。ゲーム起動後、最初にセーブデータのロードが成功したときだけ
  1回表示する。タイトルへ戻った後は、同じデータ・別のデータのどちらをロードしても再表示しない。
  ロード後のフィールドへのフェードイン完了を待って開閉アニメーションを更新する。
- ニューゲーム、ロード失敗、設定が無効の場合は表示しない。
- 次の進行ヒントは、設定が有効な状態で各条件を初めて満たしたときに1回だけ表示する。
  表示時に対応する `hint.shown.*` を `SaveData.event_flags` へ保存し、ロード後も再表示しない。
  設定が無効な間に条件を満たした場合は表示済みにせず、設定を有効にした後の次回成立時に表示する。

| 条件 | 文言キー | 表示済みフラグ | 表示位置 |
|---|---|---|---|
| 「かいしん」習得者が装備画面で `special=POWER_HIT` の装備を着けたとき | `hint.equip_power_hit` | `hint.shown.equip_power_hit` | 装備画面上部 |
| 「はんげき」習得者が装備画面で `special=RETALIATE` の装備を着けたとき | `hint.equip_retaliate` | `hint.shown.equip_retaliate` | 装備画面上部 |
| NPCの離脱で着脱可能な装備が所持品に戻ったとき | `hint.first_npc_equipment_return` | `hint.shown.first_npc_equipment_return` | フィールド上部 |
| 最初の味方手番で全体／個別コマンドWindowが開き終わったとき | `hint.first_battle` | `hint.shown.first_battle` | 戦闘画面上 |
| 成長リザルトが初めて表示されたとき | `hint.first_result` | `hint.shown.first_result` | リザルト画面上 |
| 町・ダンジョンから初めてワールドマップへ出たときのフェードイン完了後 | `hint.first_world_map` | `hint.shown.first_world_map` | フィールド上 |
| ダンジョンからワールドマップへのフェードイン完了後 | `hint.first_dungeon_exit` | `hint.shown.first_dungeon_exit` | フィールド上 |
| 全滅復帰のフェードイン完了後 | `hint.first_defeat_restart` | `hint.shown.first_defeat_restart` | フィールド上 |

文言は `content/data/texts.json` を正本とする。成長変化がなくリザルト画面を省略した戦闘では
`hint.first_result` の条件を満たさない。戦闘からの逃走はダンジョン脱出に含めない。
`hint.first_world_map` は施設出口とテレポートによる到着を対象とし、ワールドマップ内の移動や
ロード直後では表示しない。初回ワールドマップ到着と初回ダンジョン脱出が同時に成立した場合は、
`hint.first_world_map` を閉じてから `hint.first_dungeon_exit` を表示する。後続ヒントも表示時に
フラグを記録してオートセーブし、ヒント間にフィールド操作を挟まない。

装備のヒントは手動・オート装備の確定後に判定し、変更前になかった装備効果が持ち主の習得済み
スキルと重なったときに表示する。オート装備で両方が成立した場合は「かいしん」「はんげき」の順に
表示する。表示済みフラグは通常のセーブで記録する。

NPCの装備返却ヒントは、イベントでの強制・任意離脱とアジトの編成確定を対象とする。
固定装備のみ、装備なし、離脱の中止、返却失敗、離脱を伴わない装備解除では表示しない。
ヒントを閉じると後続のイベントコマンドへ進む。

## Windowと操作

座標・寸法は4×4pxグリッド。

- `hint.load.mission`、`hint.first_battle`、`hint.first_world_map`、`hint.first_dungeon_exit`、
  `hint.first_defeat_restart`、`hint.first_npc_equipment_return`、装備のヒントは画面最上部のWindow `(0, 0, 64, 20)` を使う。
- `hint.first_result` は画面最下部のWindow `(0, 40, 64, 20)` を使う。
- いずれも標準Windowの8フレームの開閉アニメーションを付ける。
- 見出しは必ず `hint.heading` をX=4、Y=2に置く。
- 本文はX=4に置き、見出しの次の行からメッセージ欄・会話ログと同じ行間で表示する。
  日本語・簡体字中国語はY=6から4グリッド（16px）間隔、英語はY=5から3グリッド（12px）間隔。
  ロード後のヒント本文の各行の間に空行を挿入しない。
- 日本語はメッセージ欄と同じ `FontRole.LARGE`（`umplus_j12r.bdf`、12pxフォント）を
  見出しと本文に使用する。他言語もメッセージ欄と同じ言語別のLARGEフォントを使う。
- 開く操作から押し続けた決定・キャンセルは、入力が離されるまで閉じる操作に使わない。
  開ききった次のフレーム以降、決定またはキャンセルで閉じ始める。
- 表示中・開閉中はフィールド更新と操作を停止し、閉じきったフレームの入力も消費する。
  BGMは続ける。フィールド待機時の操作ナビは表示しない。
- 装備のヒントを閉じると、装備確定後の装備画面へ戻る。
- Esc／Startの強制割り込みゲームメニューはヒントの上で開き、再開時は同じヒントの状態へ戻る。

## 受け入れ条件

- 設定を無効にして再起動しても無効を保持し、ロード後のヒントは表示されない。
- `hint.load.mission` を表示した後にタイトルへ戻ると、そのゲーム起動中の以後のロードでは
  スロットにかかわらず再表示されない。ゲームを終了して再起動すると再び表示対象になる。
- 有効なロード直後には見出しと本文がWindow内に収まり、日本語の漢字もメッセージ欄と
  同じフォントで表示される。
- 決定・キャンセルのどちらでも閉じられ、開く操作の押しっぱなしでは閉じない。
- 開閉中に移動・メニュー操作がフィールドへ伝わらない。
- 戦闘開始・リザルトではBattleSceneの更新を停止し、ヒントを戦闘画面より手前へ表示する。
- 初回ワールドマップ到着・ダンジョン脱出・全滅復帰ではフィールドが完全に表示された後にヒントを開く。
- 初回ワールドマップ到着のヒントは同じセーブで再表示せず、初回ダンジョン脱出のヒントと
  同時に成立した場合も両方を順に表示する。
- 情報メニューの先頭には `information.mission` があり、条件成立したミッションを制作順に表示する。
  表示と操作は [`information-menu.md`](./information-menu.md) を参照する。

回帰検証は `python3 -B -m unittest tests.test_hint tests.test_settings_system tests.test_state tests.test_game`
で実行する。装備確定からの表示は `tests.test_equipment_menu` も実行する。
