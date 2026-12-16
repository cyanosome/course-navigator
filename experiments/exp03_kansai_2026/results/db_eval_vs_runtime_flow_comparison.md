# MCP Agent ログ調査および「DB 実験フロー vs 実運用フロー」比較レポート

- **作成日**: 2026-12-05 (JST)
- **ブランチ**: `exp/verify-phase2-db-eval`
- **調査対象**:
  - 実行ログ: [2026-10-11_node_compare.jsonl](file:///c:/dev/course-navigator/backend/eval/results/2026-10-11_node_compare.jsonl), [2026-10-11_node_compare_summary.md](file:///c:/dev/course-navigator/backend/eval/results/2026-10-11_node_compare_summary.md), [2026-10-11_e2e_test3-2.txt](file:///c:/dev/course-navigator/backend/eval/results/2026-10-11_e2e_test3-2.txt), [trace-20260927.jsonl](file:///c:/dev/course-navigator/backend/logs/trace-20260927.jsonl)
  - 実運用コード・プロンプト: [assist.py](file:///c:/dev/course-navigator/backend/src/api/routers/assist.py), [route_options.py](file:///c:/dev/course-navigator/backend/src/agent/route_options.py), [mcp_agent.py](file:///c:/dev/course-navigator/backend/src/agent/mcp_agent.py), [runner.py](file:///c:/dev/course-navigator/backend/src/agent/runner.py), [workflow.py](file:///c:/dev/course-navigator/backend/src/agent/workflow.py), [courses_tools.py](file:///c:/dev/course-navigator/backend/src/agent/courses_tools.py), [plan_candidates.py](file:///c:/dev/course-navigator/backend/src/agent/plan_candidates.py), [kansai_answer.md](file:///c:/dev/course-navigator/backend/src/agent/prompts/kansai_answer.md), [kansai_refine.md](file:///c:/dev/course-navigator/backend/src/agent/prompts/kansai_refine.md), [search.py](file:///c:/dev/course-navigator/backend/src/api/routers/search.py), [cypher_search_repo.py](file:///c:/dev/course-navigator/backend/src/course_core/repositories/cypher_search_repo.py)
  - DB レイヤー比較実験: [vector-vs-graph-evaluation-report.md](file:///c:/dev/course-navigator/docs/experiments/vector-vs-graph-evaluation-report.md), [kansai_eval_verification_report.md](file:///c:/dev/course-navigator/backend/eval/results/kansai_eval_verification_report.md)

---

## 0. 要旨（エグゼクティブ・サマリー）

ログおよび実運用コードの精査により、**「データベースレイヤーの比較実験（第2弾）」と「実運用の LLM + MCP エージェント（`POST /api/assist/ask`）」の間には、検索方式・クエリ発行回数・使用ツール・レイテンシ構造のすべてにおいて根本的な断絶がある** ことが確認された。

1. **実ログ上の LLM はベクトル検索も `SIMILAR_TO` も一度も使っていない**:
   リポジトリ内の実 MCP 実行ログ（[2026-10-11_node_compare.jsonl](file:///c:/dev/course-navigator/backend/eval/results/2026-10-11_node_compare.jsonl), 全 28 実行・`read-cypher` 133 回）を集計した結果、**`db.index.vector.queryNodes`（0 回）・`db.index.fulltext.queryNodes`（0 回）・`SIMILAR_TO`（0 回）** であり、LLM が発行していたのは **文字列 `CONTAINS` 部分一致・全件/スキーマ確認・`REQUIRES_PREREQUISITE` / `COVERS_TOPIC` の多段グラフ走査** の反復（平均 4.75 クエリ/問）だった。
2. **関西大学向け本番プロンプトでも Vector / `pgvector` / `SIMILAR_TO` は未接続**:
   実運用向けの指示書 [kansai_answer.md](file:///c:/dev/course-navigator/backend/src/agent/prompts/kansai_answer.md) が LLM に指示しているのも **`WHERE c.title CONTAINS '...'` と `CourseGroup` / `PREREQUISITE_FOR` の `read-cypher` ＋ RDB `get_course_details`** であり、第2弾 DB 実験の主役である `C5`（Vector Index + DAG + `SIMILAR_TO`）や `pgvector` は会話エージェントの実行経路に接続されていない。
3. **レイテンシ構造が 3 桁以上異なる**:
   DB 層実験は固定クエリ 1 本の純粋 DB 応答（**5〜15 ms**）を測っている一方、実運用 MCP 経路は **LLM が自律的に複数本の Cypher を書き直し・反復往復するループ（平均 6.4〜7.0 LLM リクエスト、所要 28.6〜32.7 秒、`test3-2` では 54.7〜101.2 秒）** が支配的である。

---

## 1. ログ調査：LLM は MCP でどのような検索方法を実行しているか

### 1.1 調査対象ログの範囲と前提
本リポジトリおよびローカル Docker ボリューム内に保存されている MCP 実行トレースをすべて確認したところ、実 LLM + `neo4j-mcp-server`（1.6.0, `NEO4J_READ_ONLY=true`）によるツール呼び出しの完全記録は以下の 2 件に存在する（※関西大学データを用いた Study 1 の運用ログ `chat_response` は外部 GMS サーバー上に保存されており、本ローカル環境には未格納のため、関西版仕様は本番プロンプトとルーターコードから特定した）：

1. **[2026-10-11_node_compare.jsonl](file:///c:/dev/course-navigator/backend/eval/results/2026-10-11_node_compare.jsonl)**: `gemini-3.8-flash` による `mcp_free`（14 問）＋ `mcp_grounded`（14 問）の計 **28 実行**（シード 20 科目 `GMS-*` 対象）。
2. **[2026-10-11_e2e_test3-2.txt](file:///c:/dev/course-navigator/backend/eval/results/2026-10-11_e2e_test3-2.txt)**: `POST /test/agent/mcp` の実 API E2E 実行ログ **3 問**。

（※なお [trace-20260927.jsonl](file:///c:/dev/course-navigator/backend/logs/trace-20260927.jsonl) は LLM 未使用の静的 DAG ルート `llm_calls=0, latency_ms=472` の記録である。）

### 1.2 `read-cypher` クエリ 133 回の定量内訳（`2026-10-11_node_compare.jsonl`）

全 28 実行におけるツール呼び出し総数：
- **`read-cypher`**: **133 回**（1 問あたり平均 **4.75 回**）
- **`get-schema`**: **12 回**
- **`get_course_details`（RDB ツール）**: **14 回**（`mcp_grounded` 全 14 問で呼び出し）
- **`set_model_response`（ADK 構造化出力）**: **28 回**

133 回の `read-cypher` を構文パターン別に分類した結果は次のとおりである：

| 生成された Cypher の検索パターン | 呼び出し回数 | 割合 |
| :--- | :---: | :---: |
| 前提関係走査 (`REQUIRES_PREREQUISITE`, 単独) | 54 | 40.6% |
| トピック走査 (`COVERS_TOPIC`, 単独) | 23 | 17.3% |
| 文字列部分一致 (`CONTAINS`, 単独) | 17 | 12.8% |
| スキーマ / ラベル / リレーション型探索 (`labels`, `keys`, `type`) | 17 | 12.8% |
| 全件・一覧・コード直接指定スキャン (`MATCH (c:Course) RETURN ...`) | 12 | 9.0% |
| 複合 (`REQUIRES_PREREQUISITE` + `COVERS_TOPIC`) | 7 | 5.3% |
| 複合 (`REQUIRES_PREREQUISITE` + スキーマ探索) | 2 | 1.5% |
| 複合 (`CONTAINS` + `COVERS_TOPIC`) | 1 | 0.8% |
| **Vector Index (`db.index.vector.queryNodes`)** | **0** | **0.0%** |
| **Fulltext Index (`db.index.fulltext.queryNodes`)** | **0** | **0.0%** |
| **類似エッジ走査 (`SIMILAR_TO`)** | **0** | **0.0%** |

（うち `*1..3` 等の可変長マルチホップ走査は **24 回** 含まれる。）

### 1.3 ログから読み取れる LLM 自律検索の実態と行動パターン

実際のトレース（例：`q01`, `q05`, `q08`, `q10`, `q12`）を確認すると、LLM は単一クエリで検索を完結させず、次のような **探索的・対話的なクエリ連鎖** を行っている：

1. **まず文字列 `CONTAINS` で起点ノードを探す（見つからなければ別語や一覧取得へ切替）**:
   ```cypher
   -- q01 (mcp_grounded): 1本目
   MATCH (c:Course) WHERE c.title CONTAINS 'データサイエンス入門' RETURN c
   -- q08 (mcp_grounded): 'データベース' 類義検索の入口
   MATCH (c:Course) WHERE c.title CONTAINS 'データ' OR c.title CONTAINS 'DB' RETURN c
   ```
   `test3-2` Q1 でも同様に `WHERE c.title CONTAINS 'データサイエンス'` で起点を探している。
2. **エッジの向き・範囲を段階的に確認・修正しながら複数回投げる**:
   `q01`（`mcp_grounded`）だけで **7 本の `read-cypher`** を順次発行：
   - 1 ホップ後続 `<-[r:REQUIRES_PREREQUISITE]-` → 可変長 `<-[:REQUIRES_PREREQUISITE*1..3]-` → 後続科目の別前提確認 `-[:REQUIRES_PREREQUISITE]->(p)` → 後続のさらなる後続確認（`GMS-303`, `GMS-401`） → `COVERS_TOPIC` 取得。
   - `test3-2` Q1 では `length(r)` を関係リストに使った後で `MATCH p = ... length(p)` に書き直す試行錯誤や、`*1..3` から `*1..4` への深さ拡張も見られた。
3. **「似た科目・抽象テーマ」でグラフが疎だと、全トピック・全科目を引き直して LLM が自力で関連付けを行う**:
   - `q10`（「メディア情報論に似た科目」）では、まず共有トピックを探し、1 件しか無かったため `get-schema` → `MATCH (t:Topic) RETURN t.name` → `MATCH (c:Course)-[:COVERS_TOPIC]->(t:Topic) RETURN c.code, c.title, collect(t.name)` と **全科目のトピックを引っ張り出し**、さらに `get_course_details` を 2 回呼んでシラバス本文から「UI/UX 等の関連分野」を独自に補足した。
   - 結果として [2026-10-11_node_compare_summary.md](file:///c:/dev/course-navigator/backend/eval/results/2026-10-11_node_compare_summary.md) が報告するとおり、`q10` の precision は `0.12` (`mcp_free`) / `0.33` (`mcp_grounded`) まで低下した（`mcp_free` 全体平均 precision `0.76`, `mcp_grounded` `0.82` vs 静的 `1.00`）。
4. **時間割や一覧系の問いでは全件スキャンして RDB へ流す（シード特有の挙動）**:
   - `q12`（「金曜3限に空いてる授業は?」）では、`get-schema` → `MATCH (c:Course) RETURN c.code AS code, c.title AS title`（20 科目全件）→ `get_course_details(codes=[全20科目])` という全件総当たりで `GMS-205` を特定した。
   - ただし関西大の本番用 `courses_tools.py` では `MAX_IDS_PER_CALL = 20` に制限されているため、1,029 科目規模ではこの総当たりは機能しない。
5. **コストとレイテンシの増大**:
   - LLM 1 回完結（`static_llm`：検索なし生成のみ）は平均 **6.45 秒**・入力約 0.9k トークンなのに対し、MCP 自律探索（`mcp_grounded`）は平均 **7.0 回 LLM 往復**・**32.7 秒**・入力約 23k トークン（合計 `287,684` 入力トークン / 14 問）を要した。

---

## 2. 関西大学データの本番実運用フロー（コードベース確認結果）

現在 [assist.py](file:///c:/dev/course-navigator/backend/src/api/routers/assist.py)（`POST /api/assist/ask`）および [route_options.py](file:///c:/dev/course-navigator/backend/src/agent/route_options.py) に実装されている実運用フローは、利用者の入力（`plan_context.has_answers` の有無）によって **以下の 2 系統** に分岐する。また、それとは別に単発検索 API（`POST /api/search/courses`）が独立して存在する。

### 2.1 経路 A：`POST /api/assist/ask`（`path = "mcp"`：自由相談・初期探索時）
1. **事前接続 & フォールバック判定**（[runner.py](file:///c:/dev/course-navigator/backend/src/agent/runner.py)）:
   - `lifespan` で共有起動した `McpToolset`（`uv run neo4j-mcp-server`, 約 6 秒起動）の疎通を事前確認し、失敗時は静的 DAG（`workflow`）へフォールバック。
2. **MCP 先行探索ループ**（[mcp_agent.py](file:///c:/dev/course-navigator/backend/src/agent/mcp_agent.py) ＋ [kansai_answer.md](file:///c:/dev/course-navigator/backend/src/agent/prompts/kansai_answer.md)）:
   - LLM（`config.AGENT_MODEL`、既定 `gemini-3.5-flash-lite`）が以下のツールを使って自律ループを実行：
     - `read-cypher` / `get-schema`（Neo4j 読み取り専用）：指示書に基づき **`c.title CONTAINS '...'`** による科目検索、**`CourseGroup` 一覧**、**`BELONGS_TO_GROUP`**、**`PREREQUISITE_FOR*1..3`** による前後グループ展開を実行（**Vector Index・`SIMILAR_TO`・全文検索の指示は無し**）。
     - `get_course_details`（[courses_tools.py](file:///c:/dev/course-navigator/backend/src/agent/courses_tools.py)）：候補の `syllabus_id`（最大 20 件）を PostgreSQL `courses` 表から `SELECT` し、教員・学期・曜限・単位・シラバス概要先頭 400 字を取得。
     - `set_model_response`：`PlanAnswerPayload`（`answer`, `cited_codes`, `add`/`remove` 提案）を返す。
3. **決定論的・正本照合ノード**（[grounding.py](file:///c:/dev/course-navigator/backend/src/agent/grounding.py) `nodes.course_sources_node`）:
   - LLM の出力した `cited_codes`（`syllabus_id`）を正規化し、再度 PostgreSQL `courses` 表で引き直して `sources` と `unverified_codes` に振り分け（ハルシネーション検出・除外）。

### 2.2 経路 B：`POST /api/assist/ask`（`path = "static"`：診断回答付きプラン微修正時）
- `plan_context` に診断アンケート回答（`config_version` と `answers`）がある場合、[route_options.py](file:///c:/dev/course-navigator/backend/src/agent/route_options.py) の `select_path` は **MCP 経路を通さず** `path = "static"` を選択する。
- サーバー側の決定論的診断エンジン（`DiagnoseEngine`）と [plan_candidates.py](file:///c:/dev/course-navigator/backend/src/agent/plan_candidates.py) が学期別の「選べる科目」（上位候補最大 30 件・同科目別クラス・質問文中言及科目）を組み立ててプロンプトへ注入し、**道具なしの LLM を 1 回だけ呼ぶ**（`build_single_generation_workflow`, [kansai_refine.md](file:///c:/dev/course-navigator/backend/src/agent/prompts/kansai_refine.md)）。
- ここでは Cypher 生成自体が行われない。

### 2.3 参考：会話 Agent とは未統合の固定 Cypher 検索 API（`POST /api/search/courses`）
- [search.py](file:///c:/dev/course-navigator/backend/src/api/routers/search.py) と [cypher_search_repo.py](file:///c:/dev/course-navigator/backend/src/course_core/repositories/cypher_search_repo.py) に、固定 Cypher による `hybrid`（`course_embedding_index` ＋ `REQUIRES_PREREQUISITE`）、`similarity`（`SIMILAR_TO`）、`pure_graph` が実装されている。
- ただしこれは単体 API であり、`POST /api/assist/ask` の `mcp_agent` へツールとしてもノードとしても統合されていない。また `pgvector` は本番のどの API ルーターからも使われていない。

---

## 3. DB レイヤー実験フロー vs 実運用フローの比較

```mermaid
flowchart LR
    subgraph EVAL["第2弾 DBレイヤー実験フロー（検索単体）"]
        direction TB
        E1["24問 QuerySpec（事前作成・凍結）"] --> E2["事前計算済み 768次元 Query Vector"]
        E2 --> E3["Python ハーネスが固定 SQL/Cypher を 1 回発行<br/>C1/C2: pgvector HNSW<br/>C3: Fulltext + 2層DAG<br/>C4: Neo4j Vector<br/>C5: Vector + DAG + Group + SIMILAR_TO"]
        E3 --> E4["course_code 単位で Top-10 確定<br/>(LLM 未使用・応答 5〜15 ms)"]
    end

    subgraph PROD["実運用 MCP/Agent フロー (POST /api/assist/ask)"]
        direction TB
        P1["自然言語質問 (+ 任意で診断プラン)"] --> P2{"plan_context に<br/>診断回答があるか?"}
        P2 -- "なし (MCP経路)" --> P3["McpToolset 事前接続確認<br/>(失敗時は静的DAGへ)"]
        P3 --> P4["LLM が自律ループ (平均 6〜7 往復)<br/>1. read-cypher: CONTAINS + CourseGroup/PREREQUISITE_FOR<br/>2. get_course_details: PG courses (最大20件)<br/>3. set_model_response"]
        P4 --> P5["course_sources_node: PG 正本照合<br/>(約 28〜33 秒、シード時実測)"]
        P2 -- "あり (微修正静的経路)" --> P6["DiagnoseEngine が候補を事前構築<br/>→ ツールなし LLM 1回生成 + 照合"]
    end
```

### 3.1 詳細比較表

| 比較項目 | 第2弾 DB レイヤー実験フロー（[kansai_compare.py](file:///c:/dev/course-navigator/backend/eval/kansai_compare.py)） | 実運用 MCP 経路（`POST /api/assist/ask`, `path="mcp"`） | 実運用 診断微修正経路（`path="static"`） |
| :--- | :--- | :--- | :--- |
| **目的・検証対象** | 5 つの DB 検索アルゴリズム（`C1`〜`C5`）単体のランキング精度と制約充足の比較 | 自由記述相談に対する、グラフ探索＋シラバス参照＋対話説明文の生成 | 診断で作った履修プランに対する、制約準拠の追加・削除・振替案の生成 |
| **クエリの作成主体** | 研究者/ハーネスが書いた **決定論的な固定 SQL / Cypher テンプレート** | **LLM が都度 `read-cypher` 用の Cypher を自律生成**（試行錯誤あり） | クエリ生成なし（Python 側 `DiagnoseEngine` / SQL が候補一式を取得） |
| **意味・ベクトル検索** | **あり**（`gemini-embedding-001` 768 次元、`pgvector` / `course_embedding_index`） | **なし**（ログ上 0 回、指示書にもなし。`title CONTAINS` 部分一致に依存） | **なし**（アンケート回答スコアに基づく決定論的ランキング） |
| **全文検索 (`cjk`)** | `C3` で `eval_kansai_fulltext` を使用 | **なし**（ログ上 `fulltext` 呼び出し 0 回、`CONTAINS` を使用） | なし（科目名部分一致のみ Python で照合） |
| **`SIMILAR_TO` エッジ** | `C5` で 5,145 本の類似エッジを展開 | **なし**（ログ上 `SIMILAR_TO` 呼び出し 0 回、指示書にも記載なし） | なし |
| **前提構造の扱い** | `CourseGroup.PREREQUISITE_FOR` ＋直接 `REQUIRES_PREREQUISITE`（3種） | `kansai_answer.md` は `CourseGroup` と `PREREQUISITE_FOR` のみ指示（※注1） | `Catalog` の `group_id` に属する科目を「削除ロック対象」として保護 |
| **集約単位** | `course_code` ごとに最高スコア 1 件へ集約（同一科目複数クラスを統一） | `syllabus_id` 単位（LLM に `CourseGroup` 所属クラス優先をプロンプト指示） | `syllabus_id` 単位（別クラスへの「移す」操作を明示的にサポート） |
| **DB クエリ回数/問** | **1 回（$N_{\text{query}} = 1.0$）** | 平均 **4.75 回**の `read-cypher` ＋ **`get_course_details`** ＋ **正本照合**（計 6〜12 回程度） | 事前の Catalog 読み込みのみ（LLM からのツール呼出 0 回） |
| **LLM 呼出回数** | **0 回** | 平均 **6.4〜7.0 回/問**（`node_compare` 実測） | **1 回/問** |
| **応答レイテンシ規模** | **約 5〜15 ms**（純粋 DB 探索時間） | **約 28〜33 秒**（`node_compare` 平均、`test3-2` では **54.7〜101.2 秒**） | 数秒（1 回生成のみ） |
| **出力の検証機構** | Ground Truth との指標計算（Recall, NDCG, PVR, PPC, CSR） | PG `courses` との事後照合（`course_sources_node` で架空 `syllabus_id` を排除） | 候補内存在チェック・ロック解除禁止・登録済み保護・重複確認の決定論照合 |

※注1：`kansai_answer.md` §データ構造（L20）および §遵守ルール（L78）では、LLM に対し **「科目どうしの線はありません」「必修・選択必修・選択の区分、卒業要件、卒業研究の着手条件は準備中のため答えないでください」** と指示しており、第2弾 DB 実験で使われた `CLASSIFIED_AS`（136 件）や直接 `REQUIRES_PREREQUISITE`（卒業研究着手要件 3 種）は実運用のチャット応答ではまだ使わない設定になっている。

---

## 4. 実験と実運用の乖離から導かれる重要な結論

1. **「DB 層実験の性能＝実運用 AI の性能」とはそのまま言えない**:
   - DB 層実験（第2弾）は「事前にベクトル化・固定テンプレート化された 1 本の SQL/Cypher の純粋検索精度」を測っている。
   - 一方、実運用の会話エージェント（MCP 経路）は **ベクトル検索を一切使えないまま `CONTAINS` 部分一致から手探りで `read-cypher` を平均 4.8 回発行し、約 30 秒かけて回答を組み立てている**。
   - したがって、第2弾実験で観測された「Vector 検索による抽象テーマ（Cat 1）の広い網羅性」や「Vector + グラフ再ランキング（`C5`）による高適合・低 PVR」は、**現状の MCP エージェントにはそのまま乗っていない**。

2. **実運用における最大の課題と今後の接続ポイント**:
   - **課題 1（抽象クエリでの取りこぼし）**: 実運用 LLM は `WHERE c.title CONTAINS '...'` に頼るため、「SDGs や気候変動・環境倫理を広く学びたい」のような抽象的・言い換えを含むクエリ（Cat 1）で科目名が一致せず取りこぼすか、ログ `q10`/`q12` のように広範なスキャンを行ってノイズ（precision 低下）や LLM 往復増を招きやすい。
   - **課題 2（レイテンシ支配要因の違い）**: DB クエリが `2 ms` か `10 ms` かという差は、実運用の LLM 往復（**約 30,000 ms**）の前では誤差範囲（0.03% 程度）に埋没する。実運用で効くのは **「LLM が何度も `read-cypher` を試行錯誤しなくて済む探索ツールの提供（例：第2弾で検証した `C5` や `Intent Routing` 相当のハイブリッド検索エンドポイント／ツールを MCP または Function Tool として LLM に渡すこと）」** である。
   - **発表・論文考察との接続**: 論文の提案手法 §3.3〜§3.4（「テキスト埋め込み類似度で起点抽出し、グラフ走査へ接続する」）は、現状では **DB 単体検索層（第2弾実験および `/search/courses` API）として個別に実現** されており、実運用の会話エージェント（`/assist/ask` MCP 経路）と統合することで初めて論文のアーキテクチャ全体が一貫して動作する状態になる、と明確に位置づけられる。
