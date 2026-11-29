# Dungeon Antiqua ZERO 開発用ツール

`tools/` には、データやリソースを対話操作で制作・確認する開発用プログラムを置く。
自動生成・同期・CI向けの処理は `scripts/`、配布するゲーム本体は `app/` が所有する。

開発用ツールは次の方針に従う。

- 画像、パレット、JSONなどを `tools/` へ複製しない。
- 表示確認ツールは `app/data`、`app/images`、`app/assets.pyxpal` など本番用生成物をそのまま読む。
- マップ制作ツールは `content/maps` と `content/images/mapchips` の正本を扱い、`app/maps` を直接編集しない。
- リソース形式の解釈は `app/resources` の本番用loaderへ置き、ツール固有の状態と操作だけを `tools/` へ置く。
- ゲームのSceneやSaveDataをグローバルに変更せず、必要な対象を引数で明示する。
- カレントディレクトリへ依存させず、リポジトリルートから `python3 -m tools.<module>` で起動する。
- `pyxel package app ...` の対象へ `tools/` を含めない。

Mac配布物はルートの `build.sh` または `npm run build:mac`、Windows配布物は
`build.bat` または `npm run build:win` で生成する。MacでのWindows版受け取りは
`./receive-windows.sh` または `npm run receive:win` を使い、保存・展開完了後に
受け取ったZIPとチェックサムだけをDropboxから片付ける。モード指定、環境、Dropbox運用は
[デスクトップビルド](../docs/desktop-build.md) を参照する。

## 簡易ダンジョンエディタ

マップ素材なしで戦闘・宝箱・イベント戦闘の並びを制作する開発用Webエディタ。
統合エディタの簡易ダンジョンタブ、または次のコマンドで開く。

```sh
npm run editor -- --editor dungeon
```

制作元は `app/debug/dungeons.json`。保存後、ゲーム内のデバッグメニューを開き直して
「簡易ダンジョン」から実行する。詳細は
[`docs/features/debug-dungeons.md`](../docs/features/debug-dungeons.md)を参照する。

簡易フィールドと簡易イベントは `npm run editor -- --editor playthrough` で編集する。
制作手順は [通しテストモード](../docs/features/playthrough.md) を参照する。

## 音声変換

`tools/audio_wav/` のWAVから、ゲーム用OGGを `app/audio/`、視聴用MP3を
`output/mp3/` に一度に生成する。実行入口は次の1つである。

```sh
npm run audio:build
```

ループさせないMP3の曲は
`tools/make-loop-mp3.sh` 冒頭の `NO_LOOP_TRACKS` に拡張子なしの曲名で指定する。
対象曲はループせずWAV全体をMP3に変換し、それ以外の曲にはループ、フェードアウト、
末尾の無音を付ける。短いジングルは `LEAD_IN_TRACKS` に指定し、`LEAD_IN_MS` で
MP3冒頭の無音時間を調整する。初期値は200msで、ゲーム用OGGには付けない。

入力WAVの内容と形式ごとの変換設定をGit管理外の `output/.audio-cache/` に記録する。
次回以降、内容と設定が同じで出力が残っている曲は形式ごとに変換を省く。
MP3の出力名の日付は最後に変換した日付のまま維持する。
MP3の書き出しに成功した曲は、出力先の同じフォルダから
同じ曲名の旧日付版（`曲名_YYYYMMDD.mp3`）を削除する。
既存のMP3状態ファイルは初回実行時に新しい保存先へ移動する。
OGGの状態ファイルがない場合は変換結果を既存ファイルと比較し、内容が同じなら
`app/audio/` のファイルを置き換えない。

## Sound Test

BGMをループしながらPyxel SE（0〜63）や `app/se` 内のWAVを鳴らし、ゲームと同じ
音量係数でバランスを比較する。BGMとSEの音量はそれぞれ0〜4で変更できる。
Pyxel SEにはカタログ上の用途名も表示する。操作と検証は
[サウンドテスト仕様](../docs/features/sound-test.md)を参照する。

```sh
npm run sound-test
```

## Spell Effect Editor

通常の呪文エフェクトについて、32px／64px画像の行と使用パターン数、1パターンの
ゲームフレーム数、味方・敵それぞれの対象位置補正、フラッシュ色、`se_id`を編集するPyxelツールである。
本番と同じ60fps、画像、パレット、Pyxel Sound・SE用WAVを使って、キャラクターまたはモンスターへ
重ねた状態を確認できる。画像ストリップは下部の全幅に表示し、64px画像を8セル同時に比較できる。
Pyxel Sound番号または`app/se`内のWAVをキーとともに登録・試聴し、ゲーム用SEカタログへ保存できる。詳細仕様は
[`docs/features/spell-effect-editor.md`](../docs/features/spell-effect-editor.md)を参照する。

```sh
npm run spell-effect-editor
```

起動時に本番用画像を再生成する。画面では呪文やプレビュー対象を選び、右側のボタンで値を
変更する。`PLAY`で先頭から1回再生し、`PAUSE`で一時停止、`STEP`で1/60秒送り、`RESET`で
先頭へ戻す。SE名または`NONE`をクリックするとSE選択画面を開く。上下キーで
Sound番号またはWAV候補、左右キーで音源の種類を変更し、`PREVIEW`で試聴、`APPLY`で反映する。
選択画面の`NONE`は選択中の呪文を無音に戻す。`SAVE`または`Ctrl+S`で正本、
ゲーム用生成物、登録・変更したSEを保存する。`Q`または`Esc`で終了し、未保存変更があれば確認画面を表示する。
`FLASH`行の`PICK`では、0番の黒と、2〜61番を4色単位の暗色〜明色に並べた一覧から選択する。
`ALLY`／`ENEMY`を切り替えると、OFFSET欄は選択した対象側の値を編集する。

画面を開かずに検証またはゲーム用データを再生成する場合は次を使う。未設定の戦闘用呪文は
警告になるが、特殊エフェクトを本ツールの対象外にできるよう生成は妨げない。

```sh
npm run spell-effects:validate
npm run spell-effects:build
```

## Attack Pose Editor

戦闘用キャラクターの静止ポーズと武器画像を重ね、通常攻撃の振り上げ・振り下ろしを調整する
ローカルWebツールである。詳細仕様は
[`docs/features/attack-pose-editor.md`](../docs/features/attack-pose-editor.md)を参照する。
保存時にゲーム用データも更新する。`npm start` では起動前に正本から再生成する。

```sh
npm run attack-pose-editor
npm run attack-poses:validate
npm run attack-poses:build
```

## Image Viewer

生成済み画像を本番パレットで表示する。

```sh
npm run images:build
npm run tools:image-viewer
```

パレット修正前の試作生成物を表示する場合は、先に `npm run images:build:force` を実行する。

画像IDを指定する場合:

```sh
npm run tools:image-viewer -- background/bg_nector
```

画像ID一覧:

```sh
npm run tools:image-viewer -- --list
```

操作は矢印キーでパン、`N`または`Tab`で次の画像、`P`で前の画像、`Q`または`Esc`で終了する。透過色1は市松模様として確認できる。

## 不足モンスター画像の仮版

`content/data/monsters.json` の `image_id` と `content/images/monsters` のPNG/GIFを
照合し、不足分だけを番号入りの球体PNGとして生成する。Pillowが必要
（`requirements-tools.txt`）。

```sh
python3 -B scripts/generate-monster-placeholders.py --check
python3 -B scripts/generate-monster-placeholders.py
npm run image-build
```

画像寸法はJSONの `width` / `height` に従い、球体は短辺に収まる円形とする。
本番の `app/assets.pyxpal` をそのまま使用し、背景は透過番号1（`#FF0080`）、
番号は白字・黒縁のピクセル文字で中央に描く。PNG自体に透過指定は付けず、背景を
パレット番号1の色で塗る。ゲーム描画時の `colkey=1` で透過させる。
半透明やパレット外色は使わない。

| tribe | 球体の色 | パレット番号（陰影4段階） |
| --- | --- | --- |
| ANIMAL | 緑 | 22–25 |
| UNDEAD | 灰 | 2–5 |
| GOBLIN | 黄緑 | 26–29 |
| HUMAN | 肌色 | 38–41 |
| MAGE | 紫 | 58–61 |
| GIANT | 橙 | 42–45 |
| DRAGON | 赤 | 46–49 |
| ANIMATED | 青 | 10–13 |
| DEMON | 赤紫 | 54–57 |

既存画像は仮版も含めて上書きしない。生成PNGにはテキストメタ情報
`da0_placeholder=monster-sphere-v1`、`image_id`、`tribe` を付ける。
本画像がPNGの場合は同じファイルを置き換え、GIFの場合は対応する仮PNGを削除してから
追加する（同じ画像IDのPNG/GIFを併存させない）。置き換え後は `npm run image-build` で
実行時画像へ反映する。共有JSON・Sheets・ゲーム本体の描画処理は変更しない。

## Map Production Editor

マップチップメタデータ、マップ、イベントの3画面は、単一のローカルWebサーバーと認証セッションで
動作する。共通入口ではマップ画面を最初に開き、ヘッダーの「マップチップ」「マップ」「イベント」で
切り替える。各画面の未保存変更は別画面への移動前にブラウザが確認する。

```sh
npm run tools:editor
```

以下の各コマンドは、最初に表示する画面を変える互換入口である。どの入口から起動しても、
ヘッダーから3画面すべてへ移動できる。

## Map Chip Metadata Tool

ワールド、ダンジョン、町で使用する16×16pxマップチップへ、地面の親子関係、8方向境界、
表示差分、アニメーション、複数セルオブジェクト、通行可否を設定するローカルWebツールである。
仕様は
[`docs/features/map-chip-metadata-tool.md`](../docs/features/map-chip-metadata-tool.md) を参照する。

```sh
npm run tools:mapchip-metadata
```

起動後はローカルURLを既定ブラウザで開く。別のブラウザで確認するときは、ターミナルに表示された
token付きURLを開く。自動でブラウザを開かない場合は次を使う。

ツール再起動前の画面が残っている場合、保存・検証時に現在のローカルセッションへ自動で
再接続する。再接続できない場合は、ツールを再起動して新しく開いた画面を使用する。

```sh
npm run tools:mapchip-metadata -- --no-browser
```

既定では `content/maps/tilesets/worldmap.json` と
`content/images/mapchips/worldmap.png` を開く。メタデータJSONは検証成功時だけ原子的に保存する。
画像のパレット不一致は問題一覧へ警告として表示するが、メタデータの保存は妨げない。
ヘッダーから既存タイルセットを切り替えたり、同じ元画像を再利用して新規作成したりできる。
ソース画像は作成後に変更できない。使用中でない通常タイルセットはソース画像欄から削除できる。
保存済みオブジェクト定義IDを変更して保存すると、同じタイルセットを使う全制作用マップの
`definition_id` も追随して更新する。追随先のない定義削除など、マップに未定義参照を残す変更は
保存できない。

対話UIは `tools/mapchip_metadata/`、UIから独立した検証処理は `scripts/map_pipeline/` に置く。
後続のマップエディタも同じ検証処理を利用する。

## Map Editor

タイルセットメタデータを使って地面とオブジェクトを配置し、制作用マップとゲーム用生成物を
同時に保存するローカルWebツールである。仕様は
[`docs/features/map-editor.md`](../docs/features/map-editor.md)を参照する。

```sh
npm run tools:map-editor
```

既定では `worldmap` マップを開く。`content/maps/sources/worldmap.json` がなければ、
32×24セルの海で埋めた新規マップとして開始し、保存するまでファイルは作成しない。
ヘッダーから既存マップを切り替え、マップID、タイルセット、profile、寸法を指定して別マップを
作成できる。マップ寸法、初期地面、外周の編集は
[`マップエディタ仕様`](../docs/features/map-editor.md)、ゲーム内の表示範囲は
[`フィールド仕様`](../docs/features/field.md#移動と描画) を参照する。
同じprofileの別タイルセットへ変更すると、寸法を維持してマップ内容を初期化する。未参照の通常マップは
制作用データとゲーム用生成物をまとめて削除できる。

```sh
npm run tools:map-editor -- --map field_01 --tileset dungeon --profile dungeon
```

保存時に `content/maps/sources/<map_id>.json` と、Git管理外の
`app/maps/<map_id>.json`、`app/maps/<map_id>.bin` を生成する。全マップを再生成する場合は
`npm run maps:build` を使う。

「イベント」タブではactorを配置し、cell、object、actorをアンカーにしたイベントトリガーを
編集できる。イベント本文の作成は次のEvent Editorで行う。

## Event Editor

通常イベント、グローバルフラグ、条件分岐、メッセージ、音声、パーティ・actor移動などを構造化入力で
作成するローカルWebツールである。仕様は
[`docs/features/events.md`](../docs/features/events.md)を参照する。

```sh
npm run editor -- --editor event
```

全イベントを `content/events/events.json` にまとめ、`common.event_0` のような完全IDで編集する。
ヘッダーの「IDフィルタ」はフラグ・イベント・ミッション・メッセージ・イベントバトルの5タブに共通で、
入力した文字列をIDに含む項目だけを左の一覧へ表示する。空欄で全件へ戻る。
「ミッション」タブでは条件と多言語本文を編集し、一覧のドラッグでゲーム内の表示順を変更できる。

保存時に `content/events/events.json`、`content/events/flags.json`、
`content/events/messages.json`、`content/events/missions.json`、`content/events/battles.json` を検証し、成功した
場合だけ原子的に保存して、Git管理外の `app/events/events.json` と
`app/events/messages.json` を再生成する。キャラクター、アイテム、イベントメッセージ、BGM、
SE、宣言済みグローバルフラグは一覧から選択できる。JSONを手編集する場合も
`python3 -B scripts/validate-events.py` と `npm run events-build` が同じ検証処理を使用する。

イベントバトルの登録・編成編集はイベントエディタの「イベントバトル」タブから行う。
本編コマンドと簡易ダンジョンは登録済みIDを選択する。正本と参照検証は
[イベント仕様](../docs/features/events.md#イベントバトルと戦闘からの起動)を参照する。

## Battle Test

戦闘の状態・更新・描画は `app/scenes/battle.py` が所有する。`tools/screen_mocks/battle.py` は
本番Sceneへテスト用パーティ、敵編成、全アイテム1個ずつの所持状態を渡して単独実行する入口である。
本編に接続済みのメニュー画面には単独モックを置かず、ゲーム内の動線と `app/ui/` を直接対象にした
回帰テストで確認する。

```text
tools/screen_mocks/
├── _runtime.py             # 共通初期化、資産、入力設定
├── _runner.py              # 例外表示と終了コード
├── _fixtures.py            # 疑似パーティなどの戦闘fixture
└── battle.py               # 本番BattleSceneをfixtureで単独起動
```

Pyxel、共通アセット、パレット、Q終了入力は `_runtime.py`、想定内エラーの表示と
終了コードは `_runner.py` へ集約する。ゲームデータJSON自体は本編と同じ
`app.resources.load_record_array()` で読み、戦闘テスト固有の疑似パーティ構築だけを
`_fixtures.py` に置く。

確定済みのフィールド、メインメニュー、接続済み子画面はゲーム本体へ移行した。
起動方法と仕様は [`docs/features/field.md`](../docs/features/field.md) を参照する。

`background/bg_nector`、キャラクター、モンスター、ウィンドウなどの本番用リソースと
本編の `BattleScene` を使い、指定したパーティ状態と敵編成で戦闘を単独実行する。

```sh
npm run test-battle
```

パーティ構成、内部レベル、前後列、開始HP・MPは
`tools/screen_mocks/battle.py` の `BATTLE_TEST_PARTY` で指定する。開始HP・MPを `None` にすると
最大値で開始する。敵の種類は `BATTLE_TEST_MONSTER_KEYS` で指定し、前衛・後衛は本編と同じく
表示スロットから決まる。Sキーによる再開始でも同じ状態へ戻る。
全員が死亡すると「ぜんめつした...」を表示し、決定またはキャンセル入力後に同じ指定状態から
戦闘を再開始する。

起動直後はコマンドウィンドウが閉じている。`Z`または`Enter`を押すと中央から開き、開き切った後は矢印キーでコマンドカーソルを移動できる。もう一度`Z`または`Enter`を押すと現在位置のコマンドキーを取得してウィンドウを閉じる。`Q`または`Esc`で終了する。
起動前に呪文エフェクトのゲーム用データを再生成する。登録済み呪文または使用効果アイテムの
ターゲットを決定すると、対象側のOFFSET、フラッシュ、SEを使ってエフェクトを再生し、完了後に
次の手番へ進む。
