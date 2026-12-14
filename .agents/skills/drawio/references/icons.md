# アイコンの検索・取得・埋め込み

## 選び方

- オフラインで編集しやすくしたいときは draw.io の内蔵 ID が便利。受け手のバージョンで使えるか描画して確かめる。
- 公式版の指定、見た目の版固定、他環境での再現が重要なら、配布元で利用条件を確認し、選んだ SVG・PNG を埋め込む。画像は 1 つのオブジェクトとして移動・接続できる。内部のパスまでは通常の図形のように編集できない。
- 製品の選定前なら、機能名を書いた `service` や `database` なども選択肢。見つからない製品を別の製品のアイコンで代用しない。形が同じアイコンもあるので、正式名称か役割を併記する。

## 1. 内蔵図形を探す

```sh
python scripts/drawio.py icons search "Lambda" --provider aws
python scripts/drawio.py icons show aws.lambda
python scripts/drawio.py icons search "EC2" --provider aws --kind service
python scripts/drawio.py icons search "EC2" --provider aws --kind resource
python scripts/drawio.py icons search "サブネット" --kind group
python scripts/drawio.py icons show aws.group_vpc
python scripts/drawio.py sheet aws.ec2 aws.ec2_instance aws.ec2_instances aws.alb -o resources.drawio
python scripts/drawio.py icons search "仮想マシン" --provider azure
python scripts/drawio.py icons search "Cloud Run" --provider gcp
python scripts/drawio.py icons search "Pod" --provider k8s
python scripts/drawio.py icons search "ルーター" --provider net
```

検索結果の `id` を図形の `shape` に指定する。例えば `{"id":"handler","shape":"aws.lambda","label":"AWS Lambda\n注文を登録"}`。`icons show` でスタイルと既定サイズを取得できる。結果が多いときは `--limit 12`、少ないときは略称や英語名を試す。

|検索範囲|件数|例|draw.io 側の表現|
|---|---:|---|---|
|`aws` の `service`|362|`aws.lambda`、`aws.s3`、`aws.dynamodb`|`mxgraph.aws4.resourceIcon` と `resIcon` の組|
|`aws` の `resource`|16|`aws.ec2_instance`、`aws.igw`、`aws.alb`、`aws.nlb`、`aws.s3_bucket`|背景タイルが付かない個別の `mxgraph.aws4.…` 図形|
|`aws` の `group`|8|`aws.group_vpc`、`aws.group_az`、`aws.group_private_subnet`|[枠の定義](../assets/aws-groups.json)。見出し・色と子要素を持てる親図形。|
|`azure`|597|`azure.virtual_machine`、`azure.function_apps`|内蔵の `img/lib/azure2/…`|
|`gcp`|88|`gcp.cloud_run`、`gcp.bigquery`|`mxgraph.gcp2.…`|
|`k8s`|38|`k8s.pod`、`k8s.svc`、`k8s.deploy`|`mxgraph.kubernetes.icon2` と `prIcon`|
|`net`|57|`net.server`、`net.router`|`mxgraph.networks2.…`|

内蔵アイコン 1,158 件と枠 8 件を検索できる。AWS の境界を探すときは「VPC 枠」と入力するか `--kind group` を使う。AWS 以外は `--kind icon`。絞り込みは内蔵図形向けで、外部の ZIP については実際のファイル名を検索する。枠に子を入れる例は [構成図の配置](architecture.md) を参照。

[索引](../assets/icons.tsv) は [draw.io Desktop 28.2.5](https://github.com/jgraph/drawio-desktop/releases/tag/v28.2.5) の公開ライブラリで識別子、色、縦横比などを確認した検索用の抜粋。画像本体やステンシル定義は同梱していない。件数は検索 ID の数で、製品や異なる絵柄の数ではない。表示がほぼ空白になった `azure.elixir` は除外した。[draw.io のライブラリ更新](https://www.drawio.com/blog/shape-library-updates/) により別バージョンでは名称やデザインが異なる。

エディタでは [More Shapes → Networking](https://www.drawio.com/docs/diagram-types/aws-diagrams/) でライブラリを追加し、[図形検索](https://www.drawio.com/docs/manual/shapes/shape-search/) でサービス名や類義語を試す。候補以外も使える。小さな見本を保存して `inspect 見本.drawio --styles` で実在するスタイルを得る。外部クリップアートの検索は Desktop や通信制限下で利用できない場合がある。

検索には製品名を 1 つずつ渡すと選びやすい。例えば `Azure Kubernetes Service`、`Amazon Elastic Kubernetes Service`、`Kubernetes Service` は別の候補を返す。GKE に対応する内蔵 ID は [旧名の Container Engine](https://docs.cloud.google.com/kubernetes-engine/docs/release-notes-archive) を使う。現行版の見た目が必要なら公式配布元を確認する。

## 2. 公式パックを取得する

`icons sources` で配布ページ、検証した ZIP と SHA-256 を確認できる。`icons fetch` はネットワークを利用する。取得先や利用条件を確認し、必要なパックだけを作業場所に保存する。既に ZIP やフォルダがあれば取得は省ける。

|配布元|例と注意点|
|---|---|
|[AWS Architecture Icons](https://aws.amazon.com/architecture/icons/)|Icon package のサービス・リソース・グループを区別する。例えば AWS Lambda サービスと個別の Lambda 関数では用途が異なる。パックは更新される。|
|[Microsoft Azure Architecture Icons](https://learn.microsoft.com/en-us/azure/architecture/icons/)|Download SVG icons を利用。図での利用条件を読み、変形・切り抜き・回転などを避ける。|
|[Google Cloud Product Icons](https://cloud.google.com/icons)|`fetch gcp` は Core product icons。カテゴリ用や従来版は配布ページで目的に合わせて選ぶ。|
|[Kubernetes 公式コミュニティ](https://github.com/kubernetes/community/tree/main/icons)|必要な SVG・PNG を選び、ローカルフォルダを `--pack` に指定するか直接 `--asset` で使う。|

```sh
python scripts/drawio.py icons sources
python scripts/drawio.py icons fetch aws -o work/aws.zip
python scripts/drawio.py icons search Lambda --pack work/aws.zip --format svg --limit 4
python scripts/drawio.py icons get "Architecture-Service-Icons_07312026/Arch_Compute/64/Arch_AWS-Lambda_64.svg" --pack work/aws.zip -o work/lambda.svg
python scripts/drawio.py sheet aws.lambda asset:official --asset official=work/lambda.svg --title "Lambda の内蔵図形と公式 SVG" -o work/compare.drawio
python scripts/drawio.py export work/compare.drawio -o work/compare.png
```

上のメンバー名は検証した版の例。検索結果の `member` をそのまま使う。ZIP 全体の展開は不要。Azure と Google Cloud も同様に探せる。

```sh
python scripts/drawio.py icons fetch azure -o work/azure.zip
python scripts/drawio.py icons search "Function Apps" --pack work/azure.zip --format svg
python scripts/drawio.py icons fetch gcp -o work/gcp.zip
python scripts/drawio.py icons search "Cloud Run" --pack work/gcp.zip --format svg
```

既定の URL は検証時点のスナップショット。リンク切れやハッシュ不一致時は配布ページで新しい版を確認し、手動取得済みの ZIP を指定する。同一配布ホストの HTTPS ZIP なら `icons fetch aws --url URL --sha256 検証済みの値 -o work/new.zip` も使える。配布版や取得日、ハッシュは再現が必要なときに残す。

## 3. ローカル画像を図に入れる

`vendor.json` の例

```json
{
  "name": "注文の保存",
  "nodes": [
    {"id":"handler","shape":"asset:fn","label":"AWS Lambda"},
    {"id":"db","shape":"aws.dynamodb","label":"Amazon DynamoDB"}
  ],
  "edges": [{"source":"handler","target":"db","label":"保存","offset":[0,-16]}]
}
```

```sh
python scripts/drawio.py build vendor.json --asset fn=work/lambda.svg -o vendor.drawio
python scripts/drawio.py check vendor.drawio
python scripts/drawio.py export vendor.drawio -o vendor.png
```

`--asset 名前=パス` は複数回指定可能。完成図の閲覧には元画像は不要。JSON から再生成する場合だけ再度紐付ける。外部由来の JSON にローカルパスを読ませず、使用するファイルをコマンドで渡す。

ZIP は 128 MiB・30,000 項目、各画像は 2 MiB 以内。自己完結した静的 SVG と PNG を扱う。一部の SVG 機能や外部参照を拒否する。安全性を保証するサニタイザーではないため、信頼する配布元を使い、非対応の SVG は公式 PNG や内蔵図形を検討する。アイコン自体の配布は各権利者の条件を確認する。
