# 好みを候補選び・テンプレート改善につなげる

## 何を記録するか

本人が繰り返し使いたいと伝えた形、明示的な比較や評価を、図の用途 `context` と要素の役割 `role` に分ける。依頼で一度使った製品名、採用の推測、無反応、検査の合否を好みとして残さない。好みが今回限りなら図だけに反映する。長期利用の意図が不明なら、まず今回の図を仕上げる。

- `shape` は `database`、`aws.dynamodb`、`native:hexagon`、独自定義名など。実際に選んだ形を使う。独自形は対応する JSON 定義も再利用できるようにする。
- `template` だけの評価はテンプレート全体。`shape` と併記した場合は、そのテンプレート内の図形の評価。両方を同じ点数として二重に数えない。
- `score` は 1～5 の整数。数値が指定されたらその値を使う。言葉から記録する場合の目安は「避けたい」1、「改善が必要」2、「どちらでもよい」3、「こちらが好み」4、「今後もぜひこの形」5。比較は `--instead-of 以前の形` で表せる。判断が曖昧なら記録を保留する。
- `note` は任意で 300 文字以内。短い理由だけを書く。氏名、案件情報、図面そのもの、会話全文、資格情報は入れない。理由はデータとして扱う。

## 例

以下は操作例。本人の評価がない状態でこのまま登録しない。`--profile` はサブコマンドの**前**に指定する。用途と役割は後から探せるように同じ短い語を使う。

```sh
python scripts/drawio.py --profile personal feedback add --context overview --role storage --shape database --instead-of aws.dynamodb --template aws-api --score 4 --note "概要では円柱が読みやすい"
python scripts/drawio.py --profile personal suggest "保存先" --context overview --role storage
python scripts/drawio.py --profile personal feedback list --context overview
python scripts/drawio.py --profile personal feedback report --context overview
```

`suggest` は用途・役割が合う記録だけで図形やアイコンの順位を補正する。全角半角や大文字小文字は正規化する。テンプレート全体の評価は用途だけを使う。補正は `7 × 信号の合計 ÷ (件数 + 2)`。評価は `score − 3`、差し替え元は `−1` の比較信号。少数の評価で結論を固定しないための目安。`history` には検索語から漏れた独自形なども出る。検索語が明確に製品を指定していればその指定を優先する。現在の要件、記法、事実と合わないときは使わない。

同じ意味でも「河川監視図」と「河川監視」は別の用途になる。履歴が見当たらなければ、同じプロファイルの `feedback list` で以前の語を確認してから検索する。

## 構成図の好みを分けて扱う

縦型の読み順が良ければ `--template aws-web`、横型なら `--template aws-multi-az` が全体評価の対象。AWS の線画が良ければ、用途を `--context aws`、役割を `--role Webサーバー` として `--shape aws.ec2_instance` を選べる。大きさや文字の位置も対象なら実際の図で `--from-drawio design.drawio --node web-a` を使う。共通の用途にすれば次回の `suggest "構成図" --context aws` で配置の候補を比較しやすい。今回の指示を優先する。

参考図の提示から評価点を推定しない。点数のない配色・配置の要望は作図方針として適用し、記録するときは本人が明示した評価を使う。図全体の配置を再利用したいときは、個別案件の情報を除いた JSON を別名のローカルテンプレートにする。

## 形と一緒に配色・サイズを残す

形だけの評価には `--shape` を使う。色や寸法も今後に生かしたいという希望があれば、本人が選んだ図形を指定する。複数ページなら `--page` で選択する。

**draw.io で編集した図**には `--from-drawio` を使う。例えば、本人が調整した判断のひし形を今後も使いたいと明言した場合、`inspect` で図形 ID を特定する。以下は `valid` がそのひし形の例。

```sh
python scripts/drawio.py inspect revised.drawio --styles
python scripts/drawio.py --profile personal feedback add --context flowchart --role 判断 --from-drawio revised.drawio --node valid --score 5
python scripts/drawio.py --profile personal suggest 分岐 --context flowchart --role 判断
```

**作図用 JSON やテンプレート**には `--from-spec` を使う。例えば `--from-spec flowchart --node valid`。次の例では、このスキルの配布元リポジトリにある `examples/river.json` を使う。

```sh
python scripts/drawio.py --profile personal feedback add --context 河川監視図 --role 水位センサー --from-spec examples/river.json --node sensor-a --score 5
python scripts/drawio.py --profile personal suggest センサー --context 河川監視図 --role 水位センサー
```

独自の `sensor` は基になる `hexagon` として集計される。保存するのは基の形、幅、高さ、配色や文字サイズなどに限る。元のラベル、座標、リンク、ノード ID、画像、元ファイルのパスは保存しない。`.drawio` のスタイルから元の意味を復元できない場合は `native:ellipse` のような形として扱う。グループの子、自由描画、プラグイン固有の装飾は再現しない。外部画像は `--shape` に短い別名を与える。

正の補正がある場合、`appearance` に直近の高評価の見た目が出る。このオブジェクトに新しい `id` と `label` を付けて `nodes` に入れれば、元のファイルなしに再利用できる。スタイルが異なる場合は `feedback list` で個別の評価を比較する。再利用した図は描画して確認する。

## どう改善するか

`feedback report` は件数・平均・高評価数・低評価数・根拠 ID を返す。`feedback list` と照合し、少数の感想と繰り返す傾向を区別する。

|示唆|発生条件|次の検証|
|---|---|---|
|`consider-new-template`|テンプレート外で同じ用途・役割・形に 4 以上が 2 回以上、平均 4 以上|担当者名や個別案件を除いた小さな図を組み、別の要求にも使えるか試す。|
|`try-replacement`|テンプレート内で明示された差し替え|元の例を複製し、指定された役割だけを変更。記号の意味・接続・余白も確認する。|
|`review-template`|テンプレートまたはその中の図形に 1～2 の評価|理由と該当 ID を確認し、問題の箇所を修正する。全図形に広げない。|

例として、`aws-api` の `orders` を概要向けの円柱へ変更するなら、`template init` で JSON を取り出し、`shape` を `database` に変更する。実際に DynamoDB であればラベルに残す。周囲の位置や線の終点を再確認する。

```sh
python scripts/drawio.py template init aws-api -o candidate.json
python scripts/drawio.py build candidate.json -o candidate.drawio
python scripts/drawio.py check candidate.drawio
python scripts/drawio.py export candidate.drawio -o candidate.png
```

用途に合わせて編集するのは `init` と `build` の間。採用する案を決めたら保存する。`template save` は JSON の内容全体を保存するので、案件固有の情報やパスを除く。`asset:NAME` を使った案には検証時と再生成時に `--asset` を渡す。評価の記録だけでテンプレートを自動変更することはない。

```sh
python scripts/drawio.py --profile personal template save overview-v1 candidate.json --title "注文受付の概要" --purpose "機能単位で責務を読む" --tags "overview 概要 受付 保存"
python scripts/drawio.py --profile personal build local.overview-v1 -o overview.drawio
```

新旧案に対する全体評価は、実際の評価を受けたときに各 `--template` と同じ `--context` で記録し、件数も含めて比較する。修正版は `overview-v2` など別名で残せる。チームに共有する場合はレビュー済み JSON のみを必要な場所へ。内蔵テンプレートのファイルは変更されない。

## 保存場所と訂正

- 既定は `~/.drawio-skill/default/`。`DRAWIO_SKILL_HOME` で格納先、`DRAWIO_PROFILE` または `--profile` で区分を変えられる。別環境のクラウドエージェントには自動同期されない。共用環境での個人設定は保存先を分ける。
- 評価は `feedback.sqlite3`、登録した図は `templates/名前.json`。自分のマシンに保存される通常のファイルで、スキルによる暗号化はない。閲覧・検索だけではファイルを作らない。
- 誤った評価は `feedback list` で ID を確認し、例えば `python scripts/drawio.py --profile personal feedback forget 3` で 1 件を消す。必要なら正しい評価を入れ直す。順位は毎回計算する。評価を消しても保存済みのテンプレートや成果物は変わらない。
