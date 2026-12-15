# draw.io の基本操作と設計時の図形選択

2026-12-15 調査。以下は公式ガイドと draw.io Desktop 28.2.5 での検証を、図を作るときの判断に整理したもの。メニュー名は英語 UI の例で、テーマや製品版で異なる。記法に指定がある場合はその定義に従う。

## 画面での操作と Python の対応

|目的|エディタでの操作|Python 側の対応|
|---|---|---|
|新規作成・読み込み|[File → New、Open](https://www.drawio.com/docs/getting-started/) から白紙や既存図を開く。テンプレートは Arrange → Insert → Template からも追加可能。|`build` に JSON または例の名を渡す。既存図は `inspect` で対象の ID を得る。|
|図形を探す|[More Shapes](https://www.drawio.com/docs/getting-started/) で Flowchart、UML、Entity Relation、Networking 等を開く。左上の [Search Shapes](https://www.drawio.com/docs/manual/shapes/shape-search/) に類義語や英語名を入れる。|`suggest`、`catalog`、`icons search`。左パネルの素材検索と、キャンバス上の Edit → Find は目的が違う。|
|追加・ラベル・装飾|ドラッグで追加、ダブルクリックでラベル。右パネルの [Style](https://www.drawio.com/docs/manual/styles/shape-styles/) と Text で整える。|`nodes`、`label`、`style`。ラベルはプレーンテキスト。図形の識別子は見出しを変えても維持する。|
|線を結ぶ|[固定接続と浮動接続](https://www.drawio.com/docs/manual/connectors/connector-fixed-vs-floating/) を使い分ける。図形の接続点に固定するか、図形本体に落として周上を追従させる。|`edges` の `source` と `target` をセル ID にする。浮動を基本に、出口や入口を分けたいときは `exit` と `entry`。|
|経路を直す|[線をドラッグして経由点を調整](https://www.drawio.com/docs/manual/connectors/waypoints-connectors/) し、線のダブルクリックで意味を添える。|`points` は経由点、`offset` はラベルだけの移動。矢印を絵として置くと端点が追従しない。|
|位置・整列・間隔|複数選択し [Arrange → Align / Distribute](https://www.drawio.com/docs/manual/shapes/arrange-align-shapes/) を使う。|同じ親の要素には `align` / `distribute`。子の座標は親からの相対位置。|
|まとめる・切り替える|[Group](https://www.drawio.com/docs/manual/editor/group-shapes-connectors/) で一緒に動かす。[View → Layers](https://www.drawio.com/docs/manual/layers/) で可視性やロックを調整。別視点は下部のページタブへ。|親 `group` や `zone` と `parent` で包含を表す。`layers` は重ねて見せる内容、`pages` は別の図。[線は別レイヤーの図形にも接続可能](https://www.drawio.com/docs/manual/layers/how-layers-work/)。|
|再利用・受け渡し|[File → New Library / Open Library from](https://www.drawio.com/docs/manual/advanced/custom-shape-libraries/) で図形やひな形を共有。[File → Export as](https://www.drawio.com/docs/manual/export/export-diagram/) で閲覧用に書き出す。|`library` は draw.io のカスタムライブラリ XML。`template save` はスキル用 JSON。原本は `.drawio`。|

## 最も読みたい情報で選ぶ

|読者の問い|形・線の候補|適合を見分ける手掛かり|
|---|---|---|
|[手順と条件](https://www.drawio.com/docs/getting-started/basic-flowchart/) は何か|`terminal`、`process`、`decision`、`io`、`document`、`subprocess`|開始終了は両端が丸い形、処理は長方形、判断はひし形、入出力は平行四辺形。質問は短くし、各分岐に結果を記入。帳票自体と作成作業を区別する。|
|[担当の境界](https://www.drawio.com/docs/diagram-types/swimlane-diagrams/) をどこで越えるか|`lane` を親にし、手順を子にする|受け渡す成果物を境界を越える線に付ける。同じ職種の全行程を追えるかを見る。|
|[BPMN](https://www.drawio.com/docs/diagram-types/bpmn-2-0/) で厳密に表すか|BPMN 2.0 ライブラリのタスク、イベント、ゲートウェイ、プール|プール内の順序フローとプール間のメッセージを区別。排他・並列・包含やイベント種別を明示する。簡易レーン図を BPMN 準拠とは呼ばない。|
|どの機能・製品が連携するか|`actor`、`service`、`queue`、`database`、`cloud`、`zone`、[製品アイコン](icons.md)|概要図は責務、運用図は識別できる製品や環境を優先。境界は論理的な所属を確かめてから囲う。要求・データ・管理のどの向きかを統一する。|
|[ネットワーク](https://www.drawio.com/docs/diagram-types/network-diagrams/) の何がつながるか|`net.router`、`net.server`、`net.firewall`、`line`|物理接続には無向線、リクエスト経路には矢印。明示されていない機器や経路は増やさない。|
|[データ](https://www.drawio.com/docs/diagram-types/data-flow-diagrams/) がどこで変換されるか|外部実体、処理、ストア、データフロー|DFD の記法をそろえ、矢印には受け渡す情報の名前を書く。順序や判断が主題ならフロー図も検討。|
|[ER 図](https://www.drawio.com/docs/tutorials/crows-foot-notation/) の各端は何件か|`entity` + `rows` と `kind=er`|カラスの足のある側が「多」。○ は省略可、縦棒は 1。主キー・外部キーと、両方向に読んだ多重度が一致するか確認。未確定なら推測せず、普通の関連線に未確定と書く。|
|[クラスの責務](https://www.drawio.com/docs/diagram-types/uml/class-diagrams/) と関係は何か|`class` の属性・操作区画、`inheritance`、`realization`、`composition`、`aggregation`|白三角は親やインターフェース側。ひし形は全体側。合成は黒、集約は白。単なる利用は依存。|
|[誰がいつ呼ぶか](https://www.drawio.com/docs/diagram-types/uml/sequence-diagrams/)|`lifeline`、`activation`、`call`、`message`、`reply`|左から参加者、上から時間。同期は塗り三角、非同期は開いた矢印、応答は破線。|
|[状態](https://www.drawio.com/docs/diagram-types/uml/) は何をきっかけに変わるか|`initial`、`state`、`final`|状態はとどまる条件、遷移線は出来事とガード。組み込みでは [4 種類の状態遷移図と表](state-machines.md) でイベントの扱いを点検する。|
|[利用者の目的](https://www.drawio.com/docs/diagram-types/uml/use-case-diagrams/) は何か|`actor`、`usecase`、`zone`、`line`|システムの境界を枠で示し、外部の役割と、実現したい目的を記した楕円を結ぶ。|

## フローチャートの選び方

分岐の先で何が起きるかを確かめる。判断には短い問いを置き、すべての出口に「はい／いいえ」や「メール／郵送」のような答えを付ける。

|用途とテンプレート|配置と読み方|確認する経路|
|---|---|---|
|分岐と合流 [`flowchart-merge`](../assets/templates/flowchart-merge.json)|左右のどちらかを実行し、中央の共通処理に合流する。|どちらを選んでも送付日の記録は 1 回。両方の完了を待つ並列処理とは区別する。|
|差し戻し [`flowchart`](../assets/templates/flowchart.json)|正常経路を左から右に通し、下側に修正と再提出の経路を置く。|再提出先は確認工程。修正全般は長方形、手入力を明示する場合は `manual` を使う。|
|反復 [`flowchart-loop`](../assets/templates/flowchart-loop.json)|初期化をループの外に置き、1 行ずつ取り出して加算し、外周から判断へ戻る。|空なら 0 を出力し、複数行なら各行を 1 回ずつ加算する。通常の反復は強調しない。|
|切り分け [`flowchart-triage`](../assets/templates/flowchart-triage.json)|質問を縦に並べ、案内する対処ごとに終点を分ける。|ログなし、絞り込み中、それ以外の 3 通りで、次の行動を読み取れるか確かめる。|

`suggest "フローチャート"` の基本候補は `flowchart-merge`。既存の `build flowchart` と `template init flowchart` は引き続き申請の差し戻しを扱う。担当別の受け渡しが主題なら `swimlane` を選ぶ。

## 配色と配置を決める順序

1. **何を追うかを決める。** 業務なら主経路と差し戻し、構成なら所属と通信、ER なら関連端とキーを先に置く。隣接の理由が説明できない箱の等間隔な整列は避ける。[IBM の技術図の設計](https://www.ibm.com/design/language/infographics/technical-diagrams/design/) を参考に、位置合わせの目安を 8 単位とした。分岐や繰り返しがある場所は揃え、見出しや曲がり角には余白を取る。
2. **形と文字で読み取れるようにする。** 図形名は役割や対象、線には動詞・データ・条件を短く書く。複数の意味を持つ矢印には説明を添える。[C4 の記法](https://c4model.com/diagrams/notation) と [draw.io の一貫性のガイド](https://www.drawio.com/docs/best-practice/consistent-diagrams/) を参照。同じ仕組みを示す図同士では名称と向きを揃える。
3. **色には役割を持たせる。** 一般図は白い紙面、濃灰の線、必要なら薄い灰色の見出しから始める。差し戻しや障害経路に注意を向けたい場合だけ部分的に強調する。組織のテンプレートやブランド、[AWS の所属範囲](architecture.md) など既知の表現があるときはその意味を優先する。[Microsoft のアーキテクチャ図のガイド](https://learn.microsoft.com/ja-jp/azure/well-architected/architect-role/design-diagrams) も参考になる。
4. **実寸で読み返す。** 見出し、本文、注釈を 20、15、13 程度から試し、印刷・投影・埋め込みの大きさに合わせる。図が小さくなるときは関係の薄い情報を別ページに分ける。本文は背景と 4.5 対 1、識別が必要な輪郭は背景と 3 対 1 が検討の目安。[デジタル庁の色とアクセシビリティ](https://design.digital.go.jp/dads/foundations/color/accessibility/) を参照。色を見分けにくい人にも、線種、言葉、位置で関係が追えるかを確認する。

大事なのは読み手がどこで判断に迷うか。色数・余白・対称性の指標を一律の合否条件にしない。強調色の変更、自動配置の軸、矢印の位置は [JSON の書き方](authoring.md) を参照。

## テンプレートの外へ広げる

例として「どの部署がどのデータを更新するか」なら、担当レーンとデータストアを組み合わせ、矢印を更新方向に統一する。時刻順も重要なら、別ページにシーケンス図を追加する。製品を確定していない設計なら機能名で描き、配置や役割を維持したまま後でアイコンに差し替えられるようにする。

図形 ID を確かめるには、エディタ上の見本で [Extras → Edit Diagram](https://www.drawio.com/docs/manual/advanced/diagram-source-edit/) を開き、該当セルの `style` と親子関係を調べる。[スタイル一覧](https://www.drawio.com/docs/reference/diagram-generation/style-reference/) と [独自図形の定義](https://www.drawio.com/docs/manual/shapes/shape-complex-create-edit/) も使える。未知の名前を推測したときは実際に描画し、単なる長方形や空白に置き換わっていないか見る。
