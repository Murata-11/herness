# JSON から編集可能な図を作る

`python scripts/drawio.py` はこのスキル内のスクリプトを指す。入力は UTF-8。相対パスはコマンド実行時の作業ディレクトリから解決する。入出力の `-` は標準入力・標準出力で使える。Windows の古いシェルで文字化けする場合は UTF-8 ファイルを使う。

## 候補を確認する

```sh
python scripts/drawio.py catalog
python scripts/drawio.py catalog decision
python scripts/drawio.py suggest "テーブルと多重度" --context er --role 実体
python scripts/drawio.py sheet database entity lifeline aws.dynamodb --title "注文データの表現" -o choices.drawio
python scripts/drawio.py export choices.drawio -o choices.png
python scripts/drawio.py template list
python scripts/drawio.py template init aws-api -o draft.json
python scripts/drawio.py build draft.json -o draft.drawio
python scripts/drawio.py template init flowchart-merge -o delivery.json
python scripts/drawio.py build flowchart-loop -o loop.drawio
python scripts/drawio.py build flowchart-triage -o triage.drawio
python scripts/drawio.py build timing-signal -o timing.drawio
python scripts/drawio.py build flowchart --label "start=書類を受領" -o quick.drawio
```

`--label ID=TEXT` は単一ページの明示 ID を差し替える。[組み込みの状態遷移 4 種類](state-machines.md) では状態 ID・イベント ID の表示名を図と表の両方で差し替える。例の内容を丸ごと採用する前に、不要な要素を除き、経路や条件が依頼と一致するか確かめる。例は [assets/templates](../assets/templates) にある。[フローチャート 4 種類](design.md#フローチャートの選び方) や `swimlane`、`er`、`class`、`sequence`、`state`、`architecture`、`aws-multi-az`、`aws-web`、`aws-api`、`network`、`kubernetes` を任意に混ぜてもよい。

`sheet` は基本図形、線、アイコン、`native:NAME`、`asset:NAME` を任意の組み合わせで並べる。`--columns 2` で 2 列にできる。サイズは比較用に調整するため、実際の既定寸法は `catalog ID` を見る。ID を省いた `sheet -o symbols.drawio` は業務フロー（`steps`）、構成（`systems`）、データと UML（`models`）、線と ER の多重度（`links`）、アイコンの例（`icons`）、AWS の境界（`aws-groups`）とリソース（`aws-resources`）の 7 ページ。例えば `export symbols.drawio --page links -o arrows.png` で線だけを描画できる。

## 白紙から作る例

「観測地点から測定値を集め、公開前に人が注記を付ける」例。自前の形を名前で再利用し、図形ライブラリの六角形、汎用図形と合わせる。

```json
{
  "name": "観測値を公開するまで",
  "direction": "LR",
  "shapes": {
    "station": {
      "base": "native:hexagon",
      "w": 152, "h": 56,
      "style": {"fillColor": "#FFFFFF", "strokeColor": "#494E4B", "perimeter": "hexagonPerimeter2"}
    }
  },
  "nodes": [
    {"id":"north","shape":"station","label":"北の観測点"},
    {"id":"south","shape":"station","label":"南の観測点"},
    {"id":"merge","shape":"service","label":"測定値を集計"},
    {"id":"annotate","shape":"manual","label":"担当者が注記"},
    {"id":"bulletin","shape":"document","label":"公開レポート"}
  ],
  "edges": [
    {"source":"north","target":"merge"},
    {"source":"south","target":"merge"},
    {"source":"merge","target":"annotate"},
    {"source":"annotate","target":"bulletin"}
  ]
}
```

これを `observations.json` として保存し、`python scripts/drawio.py build observations.json -o observations.drawio` で生成できる。自動配置は最初の案。配置を細かく制御するなら `x` と `y` を両方与える。

## 読みやすい配置を作る

- 左から右へ読む `LR` が既定。上から下なら `TB`。自動配置は図形本体の中心を揃える。横方向は線の文字幅を見て段間を広げる。一定の段間なら `"gap":80` などを指定する。循環や水平・垂直の混在は実際の経路を見て直す。
- 主な処理を一列に通したいときはページに `"mainPath":["start","review","accepted"]` のように実在する ID を列挙する。並列の候補を同じ段に置くとき、その中で指定された要素を基準に位置を合わせる。省略時は、その先に接続がある候補が 1 つならそこを通す。同格の分岐は両側に振り分ける。指定済みの座標は優先される。
- 下に名前が付くアイコンから下へ配線する場合、自動配置の `TB` では名前を右へ移す。手動のときは `"style":{"verticalLabelPosition":"middle","labelPosition":"right","align":"left","verticalAlign":"middle","spacingLeft":8,"spacingTop":0}` でも移せる。
- `"emphasis":true` は対象の線や図形の輪郭・文字にだけ効く。アイコンはラベルを強調する。色は既定の赤茶 `#904027`、文書やページの `"accent":"#234B72"`、ビルド時の `--accent "#234B72"` の順で置き換えられる。個別の `style` が最優先。
- AWS 構成図で所属が複数の軸にまたがるときは、[AZ の行・列とレイヤーの組み方](architecture.md) を参照。必要な境界だけを `template zones` で生成できる。

## データの形

|対象|指定と挙動|
|---|---|
|単一ページ|`nodes` が必須で空配列も可。`id`、`name`、`width`、`height`、`background`、`direction`、`gap`、`mainPath`、`accent`、`shapes`、`layers`、`edges` は任意。図全体のサイズは余白付きの自動値も使える。|
|複数ページ|`{"pages":[{"id":"overview","name":"概要","nodes":[]},{"id":"detail","name":"詳細","nodes":[]}]}`。外側から `shapes`、`direction`、`gap`、`accent` を継承できる。ページ間で同じセル ID を使える。|
|状態遷移図と状態遷移表|`stateMachine` に `states`、`events`、`transitions` を記述し、`build` で 2 ページを生成する。[定義と変更例](state-machines.md#共通定義の書き方) を参照。|
|レイヤー|`"layers":[{"id":"base","name":"本体"},{"id":"ops","name":"運用","visible":false,"locked":true}]`。先頭が既定の親。省略時は `1`。モデルのルートは `0`。|
|図形|`id` はページ内で一意の文字列。`label` はプレーンテキストで改行は `\n`。`shape` の既定は `process`。`x,y` は親の左上を原点とする。`w,h` は正の数。位置・サイズの単位はモデル座標。|
|グループ|`group` は透明な親。`zone` や `lane` は見出しを持つ親。子に `"parent":"親ID"` と指定する。グループ外を通る線は、通常は両端の共通祖先を親にする。|
|属性行|`"shape":"entity","rows":[{"key":"PK","label":"id"},{"id":"fk","key":"FK","label":"customer_id"},"name"]`。既定 ID は `親ID.r1` から。`key` があれば別セル `行ID.key` にし、列の幅 `keyWidth` は既定 36。`rowHeight` は既定 28。`class` の属性・操作も行にできる。|
|接続線|`source` と `target` は図形 ID。`id` を省くと `edge-1` から採番。後で修正する線には明示 ID が便利。`label` は線の意味、`kind` は `catalog` の候補。既定は `flow`。|
|波形・目盛|`{"kind":"line","sourcePoint":[40,80],"points":[[96,80],[96,40]],"targetPoint":[160,40]}` は途中で立ち上がる線。端ごとに図形 ID か親からの座標を選ぶ。座標の端には `exit` / `entry` を付けない。座標を使う線は自動配置の対象外で、既定の親は先頭のレイヤー。グループ内に描くときは `parent` を指定。[波形や目盛を編集する例](engineering.md) を参照。|
|接続位置|`exit` と `entry` は各図形の左上から幅・高さを 1 とした比率。`[1,0.5]` は右中央。指定点に直接接続するため、円やひし形では輪郭上の点か確認する。|
|経路と文字|`"points":[[320,100],[320,264]]` は線の親座標系にある経由点。`"offset":[0,-16]` はラベルを 16 上へ移動。細かい位置は実際の描画で確認する。|
|ER|`"kind":"er","cardinality":["1","0..*"]` は source 端に 1、target 端に 0 件以上。指定は `1`、`0..1`、`0..*`、`1..*`、`*`。最後は最小件数を定めない「多」。|
|装飾|`style` はキーと値のオブジェクトまたは draw.io のスタイル文字列。例は `{"fillColor":"none","fontSize":14,"dashed":1}`。既定値、プリセット、個別指定の順に上書きする。|

## プリセットにないものを使う

- `shapes` の `base` に既存形や別の定義を指定し、サイズ・色・輪郭を再利用する。素の draw.io 図形なら `"shape":"native:mxgraph.flowchart.predefined_process"` のように実際の ID を指定する。
- 任意のスタイルなら `"shape":"process","style":{"shape":"triangle","direction":"east"}`。線は `"kind":"line","style":{"endArrow":"open","dashed":1}` など。ラベルは HTML として実行されない。
- 複合図形は親の内側に編集可能な複数の子を配置する。画像は [`asset:NAME` と `--asset`](icons.md) で紐付ける。
- 独自ステンシルや未対応のメタデータまで作るときは [公式ファイル形式](https://www.drawio.com/docs/reference/file-format/) と [スタイル](https://www.drawio.com/docs/reference/diagram-generation/style-reference/) を参照して XML を拡張できる。`inspect` と `check` で構造を確認する。

## Python から直接組む

`scripts` を import の検索先に加え、ループや独自レイアウトを使える。次のコードはスキルのディレクトリを起点にする。

```python
from pathlib import Path
import sys

sys.path.insert(0, str(Path("scripts").resolve()))
from drawio_tools.build import build
from drawio_tools.common import output
from drawio_tools.validate import require_valid

stages = ["受付", "確認", "配信"]
nodes = [{"id": f"n{i}", "shape": "service", "label": s} for i, s in enumerate(stages)]
edges = [{"source": f"n{i}", "target": f"n{i + 1}"} for i in range(len(nodes) - 1)]
doc = build({"name": "配信手順", "nodes": nodes, "edges": edges})
print(require_valid(doc))
output("steps.drawio", doc.bytes(indent=True))
```

`doc.pages[0].root` は標準ライブラリの ElementTree 要素。ジェネレーターで表しにくい部分だけ追加できる。
