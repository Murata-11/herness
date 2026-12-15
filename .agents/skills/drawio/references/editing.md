# 既存図を編集・検査・出力する

## 必要な箇所だけ変更する

```sh
python scripts/drawio.py inspect original.drawio --styles
python scripts/drawio.py edit original.drawio changes.json --page page-1 -o revised.drawio
python scripts/drawio.py check revised.drawio --visual
python scripts/drawio.py export revised.drawio --page page-1 -o review.png
```

`inspect` が表示するのは操作用の要約。元の XML には追加のスタイル、図形固有の属性、メタデータなどがあるため、要約から原本を再構成しない。`--styles` は埋め込み画像本体を省く。結果に社内情報が含まれる場合は必要な箇所だけ扱う。

`changes.json` は操作の配列。複数ページの場合は `--page` に ID または一意の名前を指定するか、`{"page":"page-1","ops":[...]}` で包む。下記は `build flowchart` の結果に適用できる。

```json
[
  {"op":"set","id":"valid","label":"記入漏れ？","style":{"fillColor":"#FFE6BC"}},
  {"op":"set","id":"route","label":"上長へ転送"},
  {"op":"set","id":"ok","label":"漏れなし","offset":[0,-18]},
  {"op":"add","node":{"id":"memo","shape":"note","x":780,"y":284,"w":268,"h":76,"label":"申請番号を引き継ぐ"}},
  {"op":"add","edge":{"id":"describe-route","source":"route","target":"memo","kind":"annotation"}}
]
```

|操作|指定例・注意|
|---|---|
|ラベル、装飾、移動、サイズ|`{"op":"set","id":"box","move":[20,-8],"w":188,"h":76}`。絶対位置は `x`、`y` を使う。移動量と併用しない。親の変更は新しい親座標系に合わせて位置も直す。|
|形の差し替え|`{"op":"set","id":"db","shape":"database"}`。`shape` や線の `kind` を変えると新しいスタイルで置換する。以前のスタイルを残すなら `style` で変更点だけ渡す。テキスト書式を変える場合はラベルも点検する。|
|接続変更|`{"op":"set","id":"link","target":"next","points":[],"entry":[0,0.5]}`。空配列で経由点を解除。線の `parent` を変えたら経由点も新しい座標系にする。|
|端点の移動|`{"op":"set","id":"link","targetPoint":[480,120]}` で終点を親座標に固定する。旧 `target` と `entry` を解除し、再び `target` を指定すると固定座標を消す。始点は `sourcePoint` と `source`。親を変えたら固定座標も更新する。|
|追加|`add` に `node`、`edge`、`layer` のいずれか。編集では新規セルに ID、図形に `x,y` が必要。新しい線の親は既定で先頭レイヤー。グループ内の線は `parent` を指定できる。|
|レイヤーの表示・ロック|`{"op":"set","id":"control","visible":false,"locked":true}` で既存レイヤーを非表示・ロック。追加時にも `layer` の中に同じ設定を書ける。`inspect` で状態を確認する。非表示の内容もファイルに残る。|
|整列|`{"op":"align","ids":["a","b","c"],"axis":"middle"}`。先頭に合わせて `left / center / right / top / middle / bottom`。|
|均等配置|`{"op":"distribute","ids":["a","b","c"],"axis":"x"}`。`x` または `y`。両端を基準に図形間の空白を均等化。整列と同様、同じ親の図形を選ぶ。|
|削除|`{"op":"delete","id":"obsolete"}`。子や接続線が残るなら先に付け替える。まとめて消したい場合だけ `"cascade":true`。|
|ページ名|`{"op":"rename-page","name":"受注"}`。単体の `mxGraphModel` にはページ名がない。|

編集はメモリー上で順に適用する。失敗したら成果物を書き込まない。既存パスの上書きは `--force` を明示したときだけ。参照 ID が同じでも、XML の引用符や空白は再シリアライズで変わり得る。

## 入力形式と確認

[公式形式](https://www.drawio.com/docs/reference/file-format/) に沿った UTF-8 の `mxfile` または `mxGraphModel` を対象とする。圧縮ページは Base64、raw DEFLATE、URL デコードの順に戻し、編集対象のみ非圧縮にする。`object` / `UserObject` の ID と label を区別する。図形データを保持する PNG・SVG や他社形式は、先にエディタで開き `.drawio` として保存すると扱える。XML と JSON の入力は 32 MiB、DTD と外部実体は非対応。独自の圧縮スタイルやプラグイン固有ラベルはエディタの表示も確認する。

- `check` は構造上のエラーがあれば終了コード 1。`--strict` を付けると警告だけでも 1。入力や読み書きの失敗は 2。標準出力は原則 JSON。
- ID は空文字・重複を避ける。Desktop 28.2.5 で `map`、`push`、`includes` などが内部の配列と衝突した。`node-map` のような接頭辞を使い、参照側も合わせる。表示ラベルは自由。
- 親参照、循環、接続先、数値、寸法を検査する。意図した線の開放端や重なり、明示しない分岐条件は警告になり得る。既存の正当な図形を警告だけで消さない。
- 文字幅・同じ親の矩形の重なり・簡単な直線経路は概算。エディタ固有の折り返し、複雑な経路、フォント、線ラベル、未知のステンシルは描画で確認する。表示の確認ができなければその旨を伝える。

## 図を見直すときの補助情報

`check FILE --visual` は構造エラーがないとき、各ページの `visual` に次の値を追加する。図や評価履歴には書き込まない。`hints` は `--strict` の終了コードに影響しない。

|見る値|読み方と対応|
|---|---|
|`nonwhiteFills`、`strokes`|製品アイコンなどを除いた、明示の 6 桁の塗り色（白以外）と線色。AWS の境界は含める。用途を説明できない色だけを減らす。|
|`textChecks`、`minTextContrast`|文字色と背景を推定できたラベルの件数、最小比率。通常 4.5、大きい文字は 3 を目安に `text-contrast` を出す。輪郭と親の背景は 3 を下回ると `stroke-contrast`。淡い補助線や装飾も該当し得る。|
|`segmentsChecked`、`route-caption`|座標から推定できた水平・垂直の線分数と、線が外側のラベルや枠の見出しに触れる候補。`ids` の順は線、図形。ラベルの側や接続点を変えて再描画する。|

比率は [W3C の sRGB 計算法](https://www.w3.org/WAI/WCAG22/Understanding/contrast-minimum.html) に基づく参考値。大きい文字は図面上のサイズ 24 以上または太字の 19 以上と仮定する。背景未指定は白と仮定。透明度、グラデーション、複雑な文字装飾、同じ場所に重なる別レイヤーの背景、描画時に決まる折れ線は正確に評価できない。数値だけで適合を判断せず、目的の倍率で目視する。

## 共有用の出力

```sh
python scripts/drawio.py export revised.drawio --page page-1 --scale 2 -o review.png
python scripts/drawio.py export revised.drawio --page page-1 -o review.svg
python scripts/drawio.py export revised.drawio --page page-1 -o review.pdf
python scripts/drawio.py library revised.drawio -o favorites.xml
```

`export` はローカルの [draw.io Desktop](https://github.com/jgraph/drawio-desktop) と表示環境が必要。自動検出できなければ `--desktop "実行ファイルの絶対パス"` を渡す。指定ページだけを書き出す。外部 URL を含む図では、表示時に外部読込が発生し得る。機密図は外部の変換サービスへ送らずローカル素材を使う。

`library` は [mxlibrary 形式](https://www.drawio.com/docs/reference/format-custom-shape-library/) に 1 ページを 1 項目として格納する。図形一式だけを登録する場合は、その部分を別ページにまとめておく。エディタで File → Open Library from → Device を選ぶ。Desktop が項目の先頭レイヤーだけを挿入するため、ライブラリ内では全レイヤーを 1 枚にまとめる。原本のレイヤーはそのまま。非表示レイヤーの要素は非表示のままデータに含まれるため、メタデータと併せて配布前に見直す。
