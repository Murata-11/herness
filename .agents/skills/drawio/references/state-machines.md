# 状態遷移図と状態遷移表を同じ定義から作る

組み込みソフトウェアでは、どのスレッド・機器を誰の視点で見ているかを決める。たとえば計測中のスレッドが通知を待っている間、アプリの状態は「計測中」、OS の状態は `BLOCKED` になり得る。

|確認したいこと|テンプレート|例で追う経路|
|---|---|---|
|要求と完了通知の間に別のイベントが届いたらどうするか|[イベント駆動型 `state-event`](../assets/templates/state-event.json)|計測中 → 停止処理中 → 待機中。停止処理中の開始要求だけは保留か拒否かを検討中。|
|通知を受けてから実行されるまでに何を待つか|[RTOS の実行状態 `state-rtos`](../assets/templates/state-rtos.json)|単一コアの CMSIS-RTOS2 の一部。受信待ち解除で BLOCKED → READY、スケジューラの選択で RUNNING。生成・終了・明示的な中断は対象外。|
|応答をいつまで待ち、再送をいつ打ち切るか|[応答期限と再送 `state-retry`](../assets/templates/state-retry.json)|独自の読出し通信で同時に 1 件、再送は 1 回。試行ごとに ID を変え、古い応答を破棄しても現行の期限は維持する。|
|各工程で同じ異常処理を行い、復旧後はどこへ戻るか|[階層型 `state-hierarchical`](../assets/templates/state-hierarchical.json)|運転中の親に機器異常を 1 回記述し、表では 3 つの子に展開。復旧時は再初期化して周期待ちから再開する。|

これらは設計を検討するための例。対象 OS の状態の意味、待ち条件、同時実行数、再送上限、停止完了の条件は実際の仕様に合わせる。注文のように開始から終了までを 1 ページで追う場合は従来の [`state`](../assets/templates/state.json) が使える。

## 生成・変更・確認

スキルのディレクトリを起点に実行する。リポジトリのルートからは `scripts/drawio.py` を `.agents/skills/drawio/scripts/drawio.py` に置き換える。

```sh
python scripts/drawio.py suggest "タイムアウトと再送" --context state
python scripts/drawio.py template init state-event -o measurement.json
python scripts/drawio.py build measurement.json -o measurement.drawio
python scripts/drawio.py check measurement.drawio --strict --visual
python scripts/drawio.py export measurement.drawio --page diagram -o measurement-01.png
python scripts/drawio.py export measurement.drawio --page matrix -o measurement-02.png
```

`template init` は初回だけ。手元の JSON を正本とし、変更後は `build` で「状態遷移図」(`diagram`) と「状態遷移表」(`matrix`) を同じファイルに再生成する。出力先は新しい名前にするか、置き換えてよい生成物に限って `--force` を付ける。draw.io 上の手直しや `edit` は JSON や別ページに逆反映されない。

例として「停止処理中の開始要求は拒否する」と決まった場合、`measurement.json` の `transitions` で該当する 1 行を次の内容に置き換える。

```json
{"source":"stopping","event":"start","status":"stay","action":"受付を拒否"}
```

再生成すると図から未確定の注記が消え、表の対応セルは「遷移なし」「受付を拒否」になる。状態名やイベント名だけを試す場合は、`build state-event --label "idle=開始待ち" --label "start=起動要求" -o trial.drawio` でも両ページが変わる。元の JSON はそのまま残る。

## 共通定義の書き方

次の例はそのまま `build` に渡せる。丸は `initial` から生成する。状態やイベントを列挙した順で表の行と列が決まる。

```json
{
  "name": "受信スレッド",
  "question": "処理中に届くデータをどう扱うか",
  "scope": "受信したデータを 1 件ずつ処理する。",
  "stateMachine": {
    "initial": "idle",
    "states": [
      {"id":"idle","label":"受信待ち"},
      {"id":"busy","label":"処理中"}
    ],
    "events": [
      {"id":"rx","label":"受信"},
      {"id":"done","label":"処理完了"}
    ],
    "transitions": [
      {"source":"idle","event":"rx","target":"busy","action":"処理を開始"},
      {"source":"idle","event":"done","status":"stay","action":"破棄"},
      {"source":"busy","event":"rx","status":"unknown","note":"保留か拒否か"},
      {"source":"busy","event":"done","target":"idle"}
    ]
  }
}
```

- `stateMachine` は最上位に置き、同じ入力に `pages`、`nodes`、`edges` を併記しない。状態とイベントにはそれぞれ `id` と表示名 `label` を指定する。ID は両者を通じて一意の英数字・ハイフン・アンダースコアで、先頭は英数字。日本語は表示名に使える。状態の `detail` は図だけに表示する補足。
- 各規則は `source` と `event` に ID を指定する。状態を移る場合は `target` に遷移先 ID を書く。矢印は「イベント [条件] / 動作」。`guard` には角括弧を含めず、`action` には区切りのスラッシュを含めずに文言を入れる。どちらも任意。
- 同じ状態とイベントで結果を分ける場合は、異なる `guard` を持つ規則を並べる。表は 1 セルに全条件を表示する。条件なしとの混在や同じ条件の重複はエラー。ガードは表示用の文字列なので、条件が互いに排他的か、すべてのケースを覆うかは設計時に点検する。
- 遷移先を指定しない場合は次の `status` を使う。規則を省略した組み合わせも、親から継承する規則がなければ自動で「未確定」になる。

|指定|図|表|
|---|---|---|
|`"status":"stay"`|矢印を増やさず、条件付きの処理は注記する。|「遷移なし」と任意の `action`。破棄、拒否、保留などを明示する。|
|`"status":"unknown"`|該当状態・イベントと任意の `note` を注記する。|「未確定」と `note`。見出しに未確定の組み合わせ数を表示する。|
|`"status":"outside"`|矢印なし。|この例で扱わない組み合わせを「対象外」と表示する。|
|`target` が `source` と同じ|自分に戻る矢印。|状態名に「再入」を添える。退出・進入時の処理を伴う自己遷移を区別する。|

### 階層・実行例・配置

- 状態に `parent` で親 ID を記す。親には `initial` で直下の初期子状態を指定する。最上位の `initial` は任意。途中だけを扱う RTOS 例では省略している。
- 表の 1 行は末端の状態。最も近い階層で定義した同じイベントの規則一式を採用する。子で例外を記述した場合は、そのイベントの全条件を子で定義する。親を遷移先にすると図は親の枠に接続し、表では初期子状態を順にたどった先を示す。
- RTOS 例の `trace` は任意の観測例。各行の `state` は末端の状態 ID を参照し、`application` は比較対象のアプリ状態、`label` は観測時の説明。観測順は入力した順で、実行シミュレーションは行わない。
- 図の `x,y` は見出しの下を基準とし、子は親の左上を基準とする。省略時は簡易配置。大きさは `w,h`、線は `exit,entry,points,offset`、強調は `emphasis` で調整できる。[接続と座標の指定](authoring.md#データの形) を参照。表は行数、列数、文言と条件数から寸法を求める。状態の追加や長いラベルの変更後は必ず描画を確認する。
- 図の状態のセル ID は元の状態 ID、線は `transition.状態ID.イベントID.連番`。表のセル ID は `cell.状態ID.イベントID`。同じ組み合わせを `inspect` で追跡できる。
