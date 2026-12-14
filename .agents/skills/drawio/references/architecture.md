# 構成図の読み順と所属範囲

図で確認したいことを一文にする。例えば「利用者の要求がどこまで届き、どのデータが複製されるか」。線を引く前に、外部の主体、共有リソース、個別の配置先、接続の向きを分ける。既存図があれば、使われている線の意味、表記、ラベルの言語を引き継ぐ。

## 2 通りの読み方

|見せたいもの|配置の起点|編集用の例|
|---|---|---|
|入口から Web、API、DB までの経路。層ごとの冗長化を比較したい|左から右へ読む。AZ を上下の行にし、同じ役割を同じ x 座標に置く。共有の ALB と NLB は行間、各 Auto Scaling グループは行をまたぐ細い縦枠。|[aws-multi-az](../assets/templates/aws-multi-az.json)|
|配信先の分岐、AZ 間の違い、社内拠点との接続|上から下へ読む。AZ を左右の列にし、対応するサブネットやサーバーの高さを揃える。利用者は上端、配信元は横、共通の入口は中央、拠点はクラウドの外。|[aws-web](../assets/templates/aws-web.json)|
|サーバーレス API の同期処理と通知|サービス間の線を主役にする。配置先が分からない VPC や AZ を描き足さない。|[aws-api](../assets/templates/aws-api.json)|
|製品未定のシステム、異なるクラウド、業務機能の責務|既知の境界だけを囲い、役割名、製品アイコン、汎用図形を選び分ける。|[architecture](../assets/templates/architecture.json) または白紙|

横型と縦型は、2 つの参考構成図から読み取った配置の選択肢。用紙の縦横比より、主経路と比較したい軸で決める。AZ が 1 つ、3 つ、非対称な場合も実際の数や役割を優先する。利用者や拠点が存在しない構成なら除く。

## 枠・色・記号の使い分け

1. **外から内へ所属を描く。** AWS Cloud は白地に濃い輪郭とロゴ、Region は青い旗、VPC は緑の記号、AZ は青系の細い破線。見出しは各枠の左上に小さく置く。全体の名称をページ名で十分表せるときは、大きな見出しを重ねない。
2. **面の色でサブネットを読み分ける。** 公開用は淡い緑、非公開用は淡い青。鍵と `Public subnet` / `Private subnet` の文字を併記する。分類の根拠は [AWS のサブネットの定義](https://docs.aws.amazon.com/vpc/latest/userguide/configure-subnets.html) で確認する。鍵はサブネットの識別記号として扱う。
3. **粒度で絵柄を変える。** `aws.ec2` はサービス、`aws.ec2_instance` は 1 台、`aws.ec2_instances` は複数台。四角いサービス記号と個別リソースの線画を使い分け、役割が同じなら大きさを揃える。名前は通常下へ、下向きの矢印が続く場合は横へ。ブランド色は各ライブラリの版に合わせる。[アイコンの検索と取得](icons.md)
4. **接続と所属を独立に編集できるようにする。** 物理的な配置は `parent` で AWS Cloud → Region → VPC → AZ → subnet → resource とたどれる。これが判明している部分だけ使う。AZ 共通の機器を 1 つの AZ の子にせず、共通の親や `shared` レイヤーに置く。別の切り口のグループは橙の破線を重ねる。[draw.io のレイヤー](https://www.drawio.com/docs/manual/layers/how-layers-work/)
5. **線に意味を持たせる。** 例では要求は細い実線矢印、DNS・複製などの補助経路は説明付きの破線矢印、関連付けは無向の破線、拠点接続は無向の実線。線が多いときは経路の種類を凡例にまとめる。本文の説明と照合するときだけ番号を添える。主経路に戻る必要のない情報は別ページにもできる。

この考え方は他環境にも使える。例えば Azure ではサブスクリプション、リソースグループ、仮想ネットワークの意味を確認する。異なる分類軸を機械的に入れ子にしない。製品特有の色や鍵の意味は対応する環境で確認する。

## 既存の例に依存しない作り方

```sh
python scripts/drawio.py suggest "AWS で AZ を左右に並べ、社内拠点も示す"
python scripts/drawio.py template init aws-web -o web.json
python scripts/drawio.py template zones --direction TB --region "東京リージョン" --az "AZ A" --az "AZ B" --az "AZ C" --subnet public --subnet private=アプリ --subnet private=DB -o base.json
```

`template zones` は名前を指定した AZ に同じ種類の枠を並べる。引数 `--az` は 1 回以上。サブネット未確定なら `--subnet` を省ける。左右に読む図は `LR`、上下に読む図は `TB`。AZ の数やサービス、接続先は推測しない。非対称のときは JSON で不要な枠を削り、残る枠の位置や幅を調整する。

上の 3 AZ の例で最初の AZ の 2 番目のサブネットに 1 台だけ置くなら、次のオブジェクトを `nodes` に加える。ラベルには担当する機能を書く。

```json
{"id":"web-a","parent":"az-1-subnet-2","shape":"aws.ec2_instance","label":"注文受付","x":92,"y":56}
```

- `x,y` は親の左上からの距離。枠の左上約 32 単位を見出しに空ける。アイコンの基準は個別リソース 40、サービス 44〜48 単位。主経路の中心を揃え、折れ線は機器の外、見出しのない位置で曲げる。数値は図の密度や表示倍率で変えられる。
- 横型の `web-a` と `web-b` の親は別々のサブネット。`web-asg` はその上の `scaling` レイヤーで 2 台の範囲を示す。端末や VPC を動かしたら、別レイヤーの共有機器、枠、経由点も確認する。
- 両例の線の親は `routes`。ここに置いた `points` はページ座標で指定する。他の親を使う場合はその親の座標系に変える。手動の折れ線を固定するときは `style.edgeStyle` を `none` にし、`exit` と `entry` を合わせる。配置変更が多ければ自動接続も試す。

```sh
python scripts/drawio.py build base.json -o design.drawio
python scripts/drawio.py check design.drawio --visual
python scripts/drawio.py export design.drawio -o design.png
```

## 作例の意味と確認先

- [Route 53 と CloudFront](https://docs.aws.amazon.com/Route53/latest/DeveloperGuide/routing-to-cloudfront-distribution.html) の名前解決を利用者の要求と描き分けた。[WAF の関連付け](https://docs.aws.amazon.com/waf/latest/developerguide/web-acl-associating-aws-resource.html) も分離した。静的ファイルの [S3 配信元](https://docs.aws.amazon.com/AmazonCloudFront/latest/DeveloperGuide/DownloadDistS3AndCustomOrigins.html) は Region 内、VPC の外に置いた。
- [2 AZ の VPC の例](https://docs.aws.amazon.com/vpc/latest/userguide/vpc-example-private-subnets-nat.html) に沿って、各 AZ に公開用と非公開用のサブネットを用意した。中央の [ロードバランサー](https://docs.aws.amazon.com/elasticloadbalancing/latest/userguide/how-elastic-load-balancing-works.html) は複数 AZ にまたがる論理的な入口を 1 つの記号で表す。横型の NAT gateway は外向き経路の一部だけを示す。全経路やルートテーブルが目的なら別途詳しく描く。
- [Auto Scaling グループ](https://docs.aws.amazon.com/autoscaling/ec2/userguide/auto-scaling-groups.html) は同じ役割のインスタンスを囲う。作例の RDS は [待機系が 1 台のマルチ AZ 配置](https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/Concepts.MultiAZSingleStandby.html) を想定し、アプリの SQL はプライマリへ、同期は待機系へ向けた。[読み取りレプリカ](https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/USER_ReadRepl.html) を使う設計なら役割名と読み取り経路を変える。
- 記号の対応は [draw.io の AWS 図](https://www.drawio.com/docs/diagram-types/aws-diagrams/) と [AWS Architecture Icons](https://aws.amazon.com/architecture/icons/) も確認する。図例のサービス構成は説明用。実案件の事実や必須構成として流用しない。
