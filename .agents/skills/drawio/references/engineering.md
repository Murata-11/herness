# 組み込み・システム設計の図を選ぶ

各テンプレートは架空の計測システムを使った独立した作例。表のリンクから JSON と参考にした公開図を確認できる。実機のタイミング、パケット形式、アドレスや故障条件には対象の仕様を使う。

|図で確かめたいこと|テンプレート|公開図・記法|
|---|---|---|
|応答時にデータは有効か|[信号タイミング `timing-signal`](../assets/templates/timing-signal.json)|[WaveDrom 3.2、5.1](https://wavedrom.com/tutorial.html)|
|タスクが CPU を実際に使う時間は何 ms か|[実行時間図 `timeline-rtos`](../assets/templates/timeline-rtos.json)|[FreeRTOS Kernel Book 図 4.18](https://github.com/FreeRTOS/FreeRTOS-Kernel-Book/blob/main/ch04.md#fig4.18)|
|応答の有無で呼出元への結果がどう変わるか|[分岐付きシーケンス `sequence-alt`](../assets/templates/sequence-alt.json)|[draw.io の UML シーケンス図](https://www.drawio.com/docs/diagram-types/uml/sequence-diagrams/)|
|測定値は先頭から何バイト目にあるか|[パケットのビット割付 `packet-layout`](../assets/templates/packet-layout.json)|[Mermaid の Packet Diagram](https://mermaid.js.org/syntax/packet.html#examples)|
|更新先が起動元や設定領域に重ならないか|[メモリマップ `memory-map`](../assets/templates/memory-map.json)|[Espressif の OTA 領域図](https://docs.espressif.com/projects/esp-jumpstart/en/latest/esp32/firmwareupgrade.html)|
|どの故障の組み合わせで保存に失敗するか|[故障の木 `fault-tree`](../assets/templates/fault-tree.json)|[ReliaSoft の論理ゲート](https://help.reliasoft.com/blocksim22/content/fault_tree_block_types.htm)|
|誰がシステムを使い、どこまでを担当するか|[C4 コンテキスト `c4-context`](../assets/templates/c4-context.json)|[C4 System context diagram](https://c4model.com/diagrams/system-context)|
|配布物はどの機器の何の上で動くか|[機器への配置 `deployment-edge`](../assets/templates/deployment-edge.json)|[C4 Deployment diagram](https://c4model.com/diagrams/deployment)・[PlantUML の配置図](https://plantuml.com/deployment-diagram)|
|外部からの値をどこで検査して保存するか|[信頼境界付き DFD `dfd-trust`](../assets/templates/dfd-trust.json)|[OWASP のデータフロー図](https://community.owasp.org/Threat_Modeling_Process#data-flow-diagrams)|
|どのトピックがどの購読者に届くか|[MQTT 配信 `mqtt-pubsub`](../assets/templates/mqtt-pubsub.json)|[HiveMQ の送受信](https://www.hivemq.com/blog/mqtt-essentials-part2-publish-subscribe/)・[ワイルドカード](https://www.hivemq.com/blog/mqtt-essentials-part-5-mqtt-topics-best-practices/)|

## 変更して使う

```sh
python scripts/drawio.py template init timing-signal -o timing.json
python scripts/drawio.py build timing.json -o timing.drawio
python scripts/drawio.py check timing.drawio --strict --visual
python scripts/drawio.py export timing.drawio -o timing.png
python scripts/drawio.py build c4-context --label "operator=保守担当者" --label "admin=運用管理者" -o context.drawio
```

各図は枠や目盛、本体、見出し・注記の 3 レイヤーに分かれる。`--label` は指定 ID の文字だけを変更する。寸法や計算結果は自動更新されない。値を変えたら図中の `title`、`caption` や関連する注記も見直す。`check` は構造や配置の確認に使い、数値は次の方法で検算する。

### 時間を読む 3 図

- **信号**　1 µs が横 88、時刻 `t` の位置は `x = 192 + 88 × t`。`req-wave` と `ack-wave` の各 `points` は立上りと立下りの順に 2 点ずつ。`measure` の両端を立上りに合わせ、差を `readout` に書く。例では 4 − 1 = 3 µs。`bus-1` の有効区間は 2〜6 µs で、前後の `bus-0`、`bus-2` は無効。
- **RTOS**　1 ms が横 72。単一コアの同時刻に塗りの区間が重ならないようにする。通信は `tx-first` と `tx-back` の合計 3 ms、破線の `tx-pause` を含む経過時間は 5 ms。実行可能から実行中への遷移条件を調べるときは [`state-rtos`](state-machines.md) を使う。
- **シーケンス**　共通の要求 `query` の送信から 50 ms を計る。`ok-condition` と `timeout-condition` の条件を対にし、成功側だけに計測器からの `answer` を置く。期限を変えたら両条件と注記を更新する。

### 配置と容量を照合する 2 図

- **パケット**　各行の左端が最上位。列番号は左から 0〜15。1 ビットは横 46、1 行は縦 72。フィールド幅と子の `-label`、`-size` を合わせる。例では +4 と +5 バイトを上位から読み、`00 E7` は 231、0.1 °C 単位で 23.1 °C。予約値は 0。
- **メモリ**　上から `boot`、`slot-a`、`slot-b`、`cfg`。128 KiB が縦 48。各領域は開始を含み、次の境界を含まない。最後の境界 `0x100000` から 1 を引いた `0x0FFFFF` が最終バイト。変更時は `offset-*`、`bound-*` と容量・用途の行を合わせる。

### 条件と関係を追う 5 図

- **故障の木**　式は `A OR (B AND C)`。A 単独、または B と C の同時故障で保存できない。B、C はそれぞれ単独なら保存できる。原因を移動するときは円と説明をまとめた `cause-A` などを動かす。線は円に接続している。
- **C4**　`product` と `mission` に対象名と責務を書く。人物、外部システムとの関係は矢印の動詞で示す。人物名を長くしたら図の端や関係線との間隔を確認する。
- **配置**　機器 `gw` の中に実行環境 `gw-runtime`、その中に配布物 `gw-file` がある。名前は `gw-label`、`gw-env`、`gw-file-name` で変更できる。通信路は機器間を無向の線で結ぶ。
- **DFD**　境界を越える `incoming` から `inspect` に入り、正常値は `convert` 経由で `history`、不正行と理由は `rejected` に届く。保存先の平行線はその保存先を親に持つ。枠を広げるときは上下の線の終点も動かす。
- **MQTT**　送信と配信は実線、購読登録は購読者からブローカーへの破線。`site/A/temp` は現場表示と履歴保存、`site/B/temp` は履歴保存に届く。フィルター `site/+/temp` の `+` は 1 階層だけに一致するため、`site/A/outdoor/temp` はどちらにも届かない。
