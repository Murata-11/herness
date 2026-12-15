"""Small, transparent bilingual matcher. Ranking provides choices, never a gate."""

from __future__ import annotations

import re
from functools import lru_cache
from itertools import chain
from pathlib import PurePosixPath

from .icons import icon_index, icon_kind, pack_entries
from .preferences import Feedback, canonical
from .styles import AWS_GROUPS, EDGES, SHAPES
from .templates import templates

PROVIDERS = {
    "aws": "aws amazon",
    "azure": "azure microsoft",
    "gcp": "gcp google cloud",
    "k8s": "k8s kubernetes",
    "net": "network ネットワーク",
}
ALIASES = {
    "aws.s3": "バケット オブジェクトストレージ ファイル保存 bucket object storage",
    "aws.lambda": "ラムダ サーバーレス 関数 function serverless",
    "aws.api_gateway": "APIゲートウェイ 公開API apigateway",
    "aws.dynamodb": "データベース DB NoSQL 永続化 保存 database",
    "aws.rds": "データベース DB リレーショナル RDB SQL database",
    "aws.sqs": "待ち行列 キュー 非同期 queue message",
    "aws.sns": "通知 配信 pubsub notification",
    "aws.ec2": "仮想マシン インスタンス VM サーバー compute instance",
    "aws.cloudfront": "配信 CDN キャッシュ",
    "aws.route_53": "DNS 名前解決 route53",
    "aws.elb": "ロードバランサ 負荷分散",
    "aws.alb": "ロードバランサ アプリケーションロードバランサー 負荷分散 HTTP HTTPS L7",
    "aws.nlb": "ロードバランサ ネットワークロードバランサー 負荷分散 TCP L4",
    "aws.igw": "インターネットゲートウェイ インターネット接続",
    "aws.nat_gateway": "NATゲートウェイ NATGW",
    "aws.vpn_gateway": "VGW 仮想プライベートゲートウェイ",
    "aws.customer_gateway": "CGW カスタマーゲートウェイ 顧客ゲートウェイ",
    "aws.ec2_instance": "インスタンス EC2インスタンス 1台 単体 サーバー 仮想マシン",
    "aws.ec2_instances": "複数台 サーバー群 インスタンス群 複数",
    "aws.rds_instance": "DBインスタンス データベース",
    "aws.rds_mysql_instance": "MySQL DBインスタンス",
    "aws.rds_postgresql_instance": "PostgreSQL Postgres DBインスタンス",
    "aws.elasticache_redis": "Redis キャッシュ",
    "aws.s3_bucket": "バケット S3バケット オブジェクト",
    "aws.s3_bucket_with_objects": "オブジェクト入り 格納済み",
    "aws.user": "利用者 ユーザー ユーザ 個人",
    "aws.users": "利用者 複数人 ユーザーグループ",
    "aws.vpc": "仮想ネットワーク network",
    "aws.cloudwatch": "監視 ログ monitoring logs",
    "aws.iam": "認証 認可 権限 ポリシー",
    "aws.eventbridge": "イベント バス event bus",
    "aws.iot_core": "IoT センサー デバイス MQTT",
    "aws.step_functions": "ワークフロー ステートマシン オーケストレーション workflow",
    "aws.cognito": "ユーザー認証 認証 ログイン",
    "aws.elasticache": "キャッシュ Redis Memcached",
    "aws.aurora": "リレーショナル RDB",
    "aws.fargate": "コンテナ サーバーレス",
    "aws.eks": "Kubernetes k8s コンテナ",
    "aws.ecs": "コンテナ container",
    "azure.virtual_machine": "仮想マシン VM サーバー",
    "azure.function_apps": "サーバーレス 関数 functions",
    "azure.storage_accounts": "blob ストレージ 保存",
    "azure.kubernetes_services": "AKS コンテナ",
    "azure.azure_cosmos_db": "NoSQL データベース",
    "azure.sql_database": "リレーショナル データベース RDB",
    "azure.virtual_networks": "仮想ネットワーク VNet",
    "azure.load_balancers": "ロードバランサ 負荷分散",
    "azure.key_vaults": "シークレット 鍵管理",
    "azure.monitor": "監視 ログ",
    "gcp.cloud_run": "サーバーレス コンテナ serverless",
    "gcp.container_engine": "GKE Kubernetes k8s",
    "gcp.cloud_functions": "関数 サーバーレス",
    "gcp.cloud_sql": "リレーショナル データベース RDB",
    "gcp.cloud_monitoring": "監視",
    "gcp.cloud_load_balancing": "ロードバランサ 負荷分散",
    "gcp.bigquery": "データウェアハウス DWH 分析",
    "gcp.cloud_storage": "バケット オブジェクトストレージ 保存 GCS",
    "gcp.compute_engine": "仮想マシン VM サーバー GCE",
    "gcp.cloud_pubsub": "メッセージ キュー 非同期 pub/sub",
    "k8s.pod": "ポッド コンテナ",
    "k8s.ing": "イングレス 入口",
    "k8s.svc": "サービス",
    "k8s.deploy": "デプロイ デプロイメント",
    "k8s.ns": "名前空間",
    "k8s.node": "ノード ワーカー",
    "k8s.pv": "永続ボリューム",
    "k8s.pvc": "永続ボリューム要求",
    "k8s.cm": "設定 コンフィグマップ",
    "net.router": "ルーター ルータ",
    "net.server": "サーバ サーバー",
    "net.firewall": "ファイアウォール FW",
    "net.load_balancer": "負荷分散 ロードバランサ LB",
    "net.users": "ユーザー 利用者 人",
    "net.internet": "インターネット",
}

LEGACY = {"gcp.container_engine": "GKE の旧名です。新しい公式画像が必要なら配布元を確認してください。"}

# One real-world object can play several different roles in a model. Keep
# alternatives visible, and give a reason for the context-specific suggestion.
VIEWS = {
    "er": (
        "er erd er図 データモデル 実体関連図 主キー 外部キー 多重度 テーブル間",
        ["entity", "row"],
        ["er"],
        "実体と属性を分け、両端の多重度を確認します。",
    ),
    "sequence": (
        "sequence シーケンス シーケンス図 時系列",
        ["lifeline", "activation"],
        ["call", "message", "reply"],
        "処理に参加する相手ごとにライフラインを置きます。",
    ),
    "timeline-rtos": (
        "実行時間図 実行タイムライン タスク実行時間 タスクスケジュール スケジューリング図",
        ["service", "text"],
        ["line"],
        "時間軸をそろえ、タスクごとに実行区間と実行待ちを分けます。",
    ),
    "state": (
        "state 状態図 状態遷移 状態遷移図 状態遷移表 ライフサイクル 状態機械 イベント駆動 ステートマシン fsm hsm rtos",
        ["state", "initial", "final"],
        ["flow"],
        "状態と、その状態を変えるイベントを区別します。",
    ),
    "class": (
        "class クラス クラス図",
        ["class", "row"],
        ["dependency", "inheritance", "realization"],
        "属性と操作を区画分けし、関連や依存の向きを示します。",
    ),
    "usecase": (
        "usecase ユースケース ユースケース図 利用目的",
        ["usecase", "actor", "zone"],
        ["line", "dependency"],
        "システムの外の役割と、その人が達成したい目的を線で結びます。",
    ),
    "swimlane": (
        "swimlane スイムレーン 担当別 担当ごと 部門別 部門ごと 担当部門 部署別 レーン 受け渡し 引き継ぎ",
        ["lane", "process", "decision"],
        ["flow"],
        "工程を担当の中に置き、境界を越える受け渡しを示します。",
    ),
    "dataflow": (
        "dfd データの流れ データフロー データフロー図",
        ["process", "database"],
        ["flow"],
        "外部実体、変換、ストアを区別し、線にデータ名を書きます。正式な DFD なら記法に合わせて図形を選び直します。",
    ),
    "flowchart": (
        "flowchart workflow flow フロー フロー図 フローチャート 業務フロー 手順図 "
        "条件分岐 合流 差し戻し 差戻し 再提出 反復 繰り返し ループ 切り分け 切分け トラブルシューティング",
        ["process", "decision", "terminal"],
        ["flow"],
        "処理と判断を分け、判断の出口に条件を添えます。",
    ),
    "network": (
        "network topology ネットワーク ネットワーク図 ネットワーク構成図",
        ["zone", "cloud"],
        ["line"],
        "物理接続と通信の向きを区別します。",
    ),
    "kubernetes": (
        "kubernetes k8s クラスタ構成図",
        ["zone", "group"],
        ["flow", "dependency"],
        "クラスタや名前空間を囲い、通信の経路と、管理・所有の関係を描き分けます。",
    ),
    "architecture": (
        "architecture aws-api aws azure gcp 構成図 システム構成図 アーキテクチャ",
        ["service", "database", "zone", "queue"],
        ["flow", "async"],
        "機能、永続ストア、境界を分け、製品が確定した所にアイコンを使えます。",
    ),
}


def _view(context, query):
    for text in (context, query):
        norm = canonical(text)
        words = set(_tokens(norm))
        if "use case" in norm:
            words.add("usecase")
        if "data flow" in norm:
            words.add("dfd")
        if "rtos" in words and ("timeline" in words or "タイムライン" in norm):
            words.add("実行時間図")
        if "テーブル" in norm and any(term in norm for term in ("関係", "関連", "リレーション")):
            words.add("er")
        if "google cloud" in norm or "amazon" in words:
            words.add("architecture")
        for key, (names, shapes, edges, why) in VIEWS.items():
            if norm in names.split() or any(_hit(name, words, norm) for name in names.split()):
                return {"id": key, "shapes": shapes, "edges": edges, "reason": why}
    return None


def _tokens(text):
    return re.findall(r"[a-z0-9]+|[^\W\d_a-z]+", canonical(text))


def compact(value):
    return "".join(_tokens(value))


def _hit(term, tokens, full):
    if term in tokens:
        return True
    if len(term) < 2 or term.isascii():
        return False
    # Avoid treating a cluster as a UML class, or async as synchronous.
    if term == "クラス":
        return "クラス" in full.replace("クラスタ", "")
    if term == "ループ":
        return "ループ" in full.replace("グループ", "")
    if term == "同期":
        return "同期" in full.replace("非同期", "")
    if term == "公開":
        return "公開" in full.replace("非公開", "")
    return term in full


@lru_cache(maxsize=4096)
def _index(key, label, terms):
    main = set(_tokens(key + " " + label))
    extra = set(_tokens(terms))
    return main, extra, compact(label), compact(key)


def score(query, key, label, terms=""):
    """Prefer exact identifiers, then whole names, product names and aliases."""
    if not query:
        return 1
    tokens = set(_tokens(query))
    if not tokens:
        return 0
    q = compact(query)
    main, extra, name, code = _index(key, label, terms)
    if q in (code, name):
        return 60
    if tokens.issubset(main):
        return 32 + 4 / max(1, len(main))
    if q in extra:
        return 35 if q in {"functions", "gke", "aks", "vm", "gce"} else 26
    if len(q) >= 3 and (q in code or q in name) and not ("非同期" in name and q.startswith("同期")):
        return 22
    hits = [t for t in main if _hit(t, tokens, q)]
    aliases = [t for t in extra - main if _hit(t, tokens, q)]
    value = 10 * len(hits) + sum(6 + min(3, len(t) - 2) for t in aliases)
    if value and code in tokens:
        value += 6
    if value and name and len(name) >= 3 and name in q:
        value += 4
    return value


def _provider_query(query, provider):
    query = canonical(query)
    for prefix, label in (
        ("google cloud", "gcp"),
        ("amazon web services", "aws"),
        ("microsoft azure", "azure"),
        ("amazon", "aws"),
        ("aws", "aws"),
        ("google", "gcp"),
        ("gcp", "gcp"),
        ("azure", "azure"),
        ("k8s", "k8s"),
        ("kubernetes", "k8s"),
    ):
        if provider and provider != label:
            continue
        if re.search(r"(?<![a-z0-9])" + prefix + r"(?![a-z0-9])", query):
            query = re.sub(r"(?<![a-z0-9])" + prefix + r"(?![a-z0-9])", " ", query).strip(" .:_-/")
            provider = provider or label
            break
    return query, provider


def _aws_layout(text, provider):
    """Offer an orientation when the question names AWS or its infrastructure."""
    words = set(_tokens(text))
    q = compact(text)
    if provider not in ("aws", None) or not (
        provider == "aws"
        or words & {"vpc", "ec2", "alb", "nlb", "rds", "cloudfront", "2az", "aws"}
        or any(term in q for term in ("マルチaz", "multiaz", "aws構成図"))
    ):
        return None
    if (
        "awsapi" in q
        or "サーバーレス" in q
        or words & {"serverless", "lambda", "sqs", "dynamodb"}
        or "apigateway" in q
    ):
        return "aws-api"
    # "AZs side by side" describes the columns, not the reading direction.
    if re.search(r"az[をはがのに]*上下|上下に?az", q):
        return "aws-multi-az"
    if re.search(r"az[をはがのに]*左右|左右に?az", q):
        return "aws-web"
    if words & {"vertical", "portrait", "tb"} or any(t in q for t in ("縦", "上から下", "awsweb")):
        return "aws-web"
    if words & {"horizontal", "landscape", "lr"} or any(t in q for t in ("横", "左から右", "awsmultiaz")):
        return "aws-multi-az"
    if words & {"vpn", "hybrid"} or any(t in q for t in ("拠点", "オンプレ", "ハイブリッド")):
        return "aws-web"
    if words & {"nlb", "asg", "nat"} or "autoscaling" in q:
        return "aws-multi-az"
    return "aws"


def _native_item(key):
    if key in AWS_GROUPS:
        return {"id": key, "label": AWS_GROUPS[key][0], "provider": "aws", "kind": "group"}
    row = icon_index()[key]
    return {"id": key, "label": row["label"], "provider": key.split(".")[0], "kind": icon_kind(row)}


def search_icons(query, limit=8, provider=None, pack=None, fmt=None, weights=None, kind=None):
    exact = canonical(query)
    query, provider = _provider_query(query, provider)
    matches = []
    if pack:
        words = set(_tokens(query))
        # Also resolve Japanese product aliases to file-name terms when useful.
        aliases = {
            key.split(".")[1]
            for key, terms in ALIASES.items()
            if (not provider or key.startswith(provider + "."))
            and any(word in terms.split() for word in words if not word.isascii())
        }
        for member in pack_entries(pack):
            p = PurePosixPath(member)
            ext = p.suffix[1:].lower()
            if fmt and ext != fmt:
                continue
            value = max(score(s, p.stem, p.stem, p.parent.name) for s in {query, *aliases})
            if value:
                boost = (2 if ext == "svg" else 0) + (1 if "64" in _tokens(p.stem) else 0)
                matches.append((value + boost, {"member": member, "format": ext}))
    else:
        groups = ((k, {"label": preset[0], "terms": preset[1]}, "group") for k, preset in AWS_GROUPS.items())
        icons = ((k, row, icon_kind(row)) for k, row in icon_index().items())
        for key, row, category in chain(icons, groups):
            family, slug = key.split(".")
            if (provider and family != provider) or (kind and kind != category):
                continue
            value = (
                100
                if exact == key
                else score(query, slug, row["label"], row.get("terms", ALIASES.get(key, "")))
            )
            if category == "group" and compact(exact) == compact(row["label"]):
                value = max(value, 60)
            if category == "resource" and compact(query) in canonical(ALIASES.get(key, "")).split():
                value = max(value, 36)
            if category == "group" and value and exact != key and not kind:
                # "VPC" can mean the service tile. "VPC 枠" asks for the boundary.
                value += 20 if any(s in query for s in ("枠", "境界", "group", "領域")) else -0.25
            pref = (weights or {}).get(("shape", key))
            if value or (pref and pref["adjustment"] > 0):
                item = _native_item(key)
                if key in LEGACY:
                    item["note"] = LEGACY[key]
                if pref:
                    value += pref["adjustment"]
                    item["preference"] = pref
                matches.append((value, item))
    matches.sort(key=lambda m: (-m[0], m[1].get("id", m[1].get("member"))))
    return {"total": len(matches), "matches": [row for _, row in matches[:limit]]}


def suggest(query, profile, *, context="", role="", limit=5, provider=None):
    weights = Feedback(profile).weights(context, role)
    query = query.strip()
    view = _view(context, query)
    result = {"view": view}
    topic, provider = _provider_query(query, provider)
    if not provider:
        _, provider = _provider_query(context, None)
        if not provider and canonical(context) in PROVIDERS:
            provider = canonical(context)
    layout = _aws_layout(query + " " + context, provider)
    if layout and not view:
        view = result["view"] = _view("architecture", query)
    if layout and view["id"] == "architecture":
        view["reason"] = (
            "サービスとデータの経路を先に置き、配置先が確定した範囲だけを囲います。"
            if layout == "aws-api"
            else "同じ役割を揃え、横に読むときは AZ を行、縦に読むときは列に置けます。枠だけなら template zones も使えます。"
        )
    for category, entries in (
        ("shape", [{"id": k, "label": s[0], "terms": s[1], "use": s[2]} for k, s in SHAPES.items()]),
        ("edge", [{"id": k, "label": s[0], "terms": s[1], "use": s[2]} for k, s in EDGES.items()]),
        ("template", list(templates(profile))),
    ):
        ranking = []
        for entry in entries:
            key = entry["id"]
            if key.startswith(("aws-", "aws.")) and provider in ("azure", "gcp", "k8s"):
                continue
            # Match a shared family name through tags. A more specific term
            # should outrank the original template even with --context state.
            family, _, variant = key.partition("-")
            family_match = category == "template" and family in ("flowchart", "state", "sequence")
            fields = (variant if family_match else key, entry["label"], entry["terms"])
            value = score(query, *fields) if query else 0
            scope = context if category == "template" else role
            if scope:
                value += score(scope, *fields) * 0.65
            if category == "template":
                if view and (key == view["id"] or (family_match and view["id"] == family)):
                    value += 18
                if key in ("state", "sequence") and value:
                    value += 2  # Prefer the generic example when no variant is specified.
                if key == "state-event" and value:
                    value += 1  # Break ties for embedded event models.
                if key == "flowchart-merge" and value:
                    value += 2  # Default on a tie, below a single specific keyword.
                if view and view["id"] in ("architecture", "network"):
                    if key == layout:
                        value += 36
                    elif layout in ("aws", "aws-web", "aws-multi-az") and key in ("aws-web", "aws-multi-az"):
                        value += 24 if layout == "aws" else 14
            if view and key in view.get(category + "s", []):
                value += 4 - 0.5 * view[category + "s"].index(key)
                if (
                    category == "shape"
                    and key == view["shapes"][0]
                    and view["id"] in ("er", "sequence")
                    and score(
                        query + " " + role,
                        "database",
                        "データベース",
                        "db テーブル database 永続化 保存先 datastore",
                    )
                ):
                    value += 72
            pref = weights.get((category, key))
            if pref:
                entry["preference"] = pref
            if value or (pref and pref["adjustment"] > 0) or not (query or scope):
                entry.pop("terms")
                ranking.append((value + (pref or {}).get("adjustment", 0), entry))
        ranking.sort(key=lambda m: -m[0])
        result[category + "s"] = [entry for _, entry in ranking[:limit]]
    result["icons"] = (
        search_icons(query or role, limit, provider, weights=weights)["matches"]
        if query or role or provider
        else []
    )
    if (
        layout
        and (not result["icons"] or not (topic or role or weights))
        and view
        and view["id"] == "architecture"
    ):
        ids = (
            ("aws.group_cloud", "aws.api_gateway", "aws.lambda")
            if layout == "aws-api"
            else (
                "aws.group_cloud",
                "aws.group_region",
                "aws.group_vpc",
                "aws.group_az",
                "aws.group_public_subnet",
                "aws.group_private_subnet",
                "aws.alb",
                "aws.ec2_instance",
            )
        )
        result["icons"] = [_native_item(key) for key in ids[:limit]]
    if view and view["id"] == "kubernetes" and not result["icons"] and provider in (None, "k8s"):
        result["icons"] = [
            _native_item(key) for key in ("k8s.ns", "k8s.ing", "k8s.svc", "k8s.pod", "k8s.deploy")[:limit]
        ]
    result["history"] = [{"type": kind, "id": key, **info} for (kind, key), info in weights.items()]
    result["alternatives"] = (
        "候補は任意です。白紙から nodes と edges を組み、shapes、native:NAME、style、asset:NAME を自由に併用できます。"
    )
    return result
