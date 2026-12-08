# 第2弾実験（Vector vs GraphDB / 関西大 1,029科目）再現検証レポート

- **実施日時**: 2026-12-05 (JST)
- **検証ブランチ**: `exp/verify-phase2-db-eval`
- **検証対象**: [vector-vs-graph-evaluation-report.md](file:///c:/dev/course-navigator/docs/experiments/vector-vs-graph-evaluation-report.md) および提出済み論文記載の第2弾定量評価結果
- **検証環境**: 隔離 Docker コンテナ（`cn-eval-pgvector` [`pgvector/pgvector:pg18`]、`cn-eval-neo4j` [`neo4j:5.26.27-community-trixie` + APOC]、`cn-eval-runner`）

---

## 0. 総合判定サマリー（結論）

本再現検証により、提出済み報告書・論文に記載された第2弾実験は **「完全な架空（100% LLM 捏造）」でも「完全再現可能な正規記録」でもなく、以下の 2 層に明確に分離される** ことが実測により判明した。

1. **実データ基盤・HNSW 精度・多くの検索機構の挙動 → 実在データ上で高度に再現・一致**:
   - PostgreSQL ⇔ Neo4j の ID SHA-256 指紋（`b2429101918bdc59dea61dc317cb36384e983e4ad7f3afaa6a04f26d932180ea`、頭14桁完全一致）、グラフ構造件数（`CourseGroup=18`, `BELONGS_TO_GROUP=65`, `PREREQUISITE_FOR=22`, `CLASSIFIED_AS=136`, `REQUIRES_PREREQUISITE=3種`, `SIMILAR_TO=5,145`）、HNSW 近似精度（`enable_seqscan = off` 強制下での `Recall@10` 一致率 = **`99.583%`** ＝ 報告書記載 **`99.58%`** と完全一致）、Q13 (`化学プラント設計`)・Q19 (`特別研究１・２` 混入)・Cat 1 での `C5` 順位劣化、`C1 ≈ C4` 精度一致はすべて実データ上で再現した。
   - **重要**: `b2429101918bdc...`（56 bit 分の SHA-256 プレフィックス、衝突確率 $2^{-56}$）がローカル実コーパス `sorted(syllabus_id)` の Compact JSON SHA-256 と完全一致しているため、報告書の作成時に **実在する関西大 1,029 科目データに対する実計測または実スクリプト実行が少なくともデータ検証・HNSW 検証層では実際に行われた** と結論づけられる。
2. **コード追跡性・一部定量数値（絶対レイテンシ・個別数値）・記述詳細 → 再現不能または不整合**:
   - 報告書記載の `exp/graph-vector-eval` ブランチ（`origin/exp/graph-vector-eval`: `abea419`）および `main`（`d32128d`）には **評価コード・質問 JSON・生結果 JSONL が 1 ファイルも保存されておらず**、参照されている Git SHA `5d6c8704381af72194e526726230a6d11a13357e` も存在しない。
   - 絶対レイテンシ（PG `1.89 ms`・`C5` Cat 1 `64.96 ms` 等）、`corpus_vectors_sha256: 186e6624...`、および元の 24 問・正解集合が失われていることによる表の小数点 3 桁値（例: Cat 2 `0.924`, Cat 3 `0.793`）は本環境では同一値として再現しない。また、`フレッシュマンゼミナール` は実際には `G_1Y_ChemEng` ではなく `FreshmanSeminar` グループ所属である等、§10 の細部記述に実データとの軽微な齟齬がある。

---

## 1. Phase 0: Git 履歴・既存 Docker ボリューム監査結果

### 1.1 Git リポジトリ監査
- `origin/exp/graph-vector-eval`（`abea4197f2d8fbd212c390fdad8b1032b5b113fb`, `2026-11-10 19:56:15 +0900`）および `main` の `d32128d4e3e87916ae2e9a395c33bb094449cd8f`（`2026-11-10 18:21:45 +0900`）の差分を確認したところ、両者とも **ドキュメント 2 ファイル（`docs/experiments/vector-vs-graph-evaluation-report.md`, `docs/experiments/README.md`）のみ** で、`kansai_retrievers.py`, `kansai_query_specs.json`, `kansai_eval_runs.jsonl` 等の実験コード・生データは一切含まれていない。
- 報告書 §3 記載の `5d6c8704381af72194e526726230a6d11a13357e` は全ブランチ・リポジトリに存在せず、親コミット群（`d2b1ec8` / `d32128d` / `abea419`）を [provenance.py](file:///c:/dev/course-navigator/backend/eval/provenance.py) で計測したファイル数は `151`（報告書の `160` と 9 ファイル差）。

### 1.2 既存 Docker ボリュームの非破壊監査
既存ボリュームを改変せず一時コンテナへ読み取り専用マウント（内部コピー起動）して確認した結果：
- `postgres_data` (`18/docker`): `courses = 1,029`, `course_requirements = 136`, `graduation_requirements = 1`, `test_postgres_syllabus = 20`, `test_course_embeddings = 0`。**`eval_kansai_embeddings` 等の実験テーブルは存在しない**。
- `neo4j_data`: `:Course = 1,049`（関西大 1,029 科目 ＋ シード 20 科目 `GMS-*`）、`:CourseGroup = 18`、`BELONGS_TO_GROUP = 65`、`PREREQUISITE_FOR = 22`、`CLASSIFIED_AS = 136`、`SIMILAR_TO = 5,145`、`REQUIRES_PREREQUISITE = 127`、`course_embedding_index` (`VECTOR`, `ONLINE`)。報告書 §4.1 の記述（「本番 Neo4j にはシード 20 科目が混在していた」）と完全に整合。
- `db_neo4j_data`: `:Room = 9`, `CORRIDOR = 13`（別用途の小規模検証データ）。

---

## 2. Phase 1: 確定的ハードチェック（コーパス指紋・グラフ構造・HNSW 精度）

隔離評価 DB へ [courses_detail.json](file:///c:/dev/course-navigator/ingestion/data/parsed/university/kansai/2026/courses_detail.json) 等をロードした [kansai_corpus_id_parity.json](file:///c:/dev/course-navigator/backend/eval/results/kansai_corpus_id_parity.json) および [kansai_hnsw_validation.json](file:///c:/dev/course-navigator/backend/eval/results/kansai_hnsw_validation.json) の突合結果：

| 検査項目 | 報告書記載値 | 本検証の実測値 | 判定 |
| :--- | :--- | :--- | :---: |
| PG / Neo4j 科目数・Jaccard | PG `1,029` / Neo4j `1,029` / `1.000` | PG `1,029` / Neo4j `1,029` / `1.0` | **完全一致** |
| ID SHA-256 指紋 (`pg_ids_sha256` / `neo_ids_sha256`) | `b2429101918bdc...` | `b2429101918bdc59dea61dc317cb36384e983e4ad7f3afaa6a04f26d932180ea` | **完全一致** |
| `CourseGroup` / `BELONGS_TO_GROUP` / `PREREQUISITE_FOR` | `18` / `65` / `22` | `18` / `65` / `22` | **完全一致** |
| `CLASSIFIED_AS` / `REQUIRES_PREREQUISITE` ルール種別 | `136` 本 / `3 種` | `136` 本 / `3 種`（区間展開エッジ `108` 本） | **完全一致** |
| `SIMILAR_TO` エッジ数（閾値 $\ge 0.70$, Top-5） | `5,145` 本 | `5,145` 本 | **完全一致** |
| PG ⇔ Neo4j ベクトル不一致 (`> 1e-6`) | `0 件` | `0 件` | **完全一致** |
| `corpus_vectors_sha256` | `186e6624...` | 23 通りの直列化形式では不一致（例: `ce83830b...` / `052acf7a...`） | **不一致（形式不明）** |
| §4.2 科目マスタ事実（未開講 3 科目・学期校正 5 科目） | 未開講3件 + 学期校正5件 | `courses_detail.json` の年次・学期・欠損状態と全件一致 | **完全一致** |
| HNSW 近似精度 (`check-hnsw`, `ef_search=40`) | **`99.58%`** + HNSW Index Scan | `enable_seqscan=off` 時 **`99.583%`** + `idx_eval_kansai_embeddings_hnsw`（無指定時は PG18 が 1,029 行のため Seq Scan を選択し `100.0%`） | **条件付き完全一致** |

---

## 3. Phase 2 & 3: 5 手法 × 再構成 24 問 × 5 反復 実行結果の突合

再構成ベンチマーク [kansai_query_specs.json](file:///c:/dev/course-navigator/backend/eval/specs/kansai_query_specs.json)（24 問, `gemini-embedding-001` 768 次元）と [kansai_eval_summary.json](file:///c:/dev/course-navigator/backend/eval/results/kansai_eval_summary.json)（全 120 組 × 5 反復 = 決定論的一致 `all_deterministic: true`）の集計比較：

### 3.1 パレート・総合比較（全 24 問）

| 条件 ID | 報告書 $(1 - \text{PVR@10})$ | 実測 $(1 - \text{PVR@10})$ | 報告書 `NDCG@10` | 実測 `NDCG@10` | 報告書 $L_{\text{med}}$ (ms) | 実測 $L_{\text{med}}$ (ms) | 備考 |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| `C1_pg_pure_vector` | 0.642 | **0.717** | 0.548 | **0.554** | 1.89 | 11.10 | `NDCG@10` 水準および最下位位置は極めて近い |
| `C2_pg_vector_metadata` | 0.663 | **0.771** | 0.633 | **0.635** | 1.97 | 11.94 | `NDCG@10`（`0.633` vs `0.635`）ほぼ同水準 |
| `C3_neo4j_pure_graph` | 0.879 | **0.829** | 0.594 | **0.824** | 3.92 | 12.04 | 実測は再構成DAG内の評価差異で高めに出た |
| `C4_neo4j_vector_only` | 0.646 | **0.717** | 0.554 | **0.557** | 6.49 | 7.63 | `C1` と精度ほぼ同一（差 `0.003`）は **完全再現** |
| `C5_neo4j_hybrid_graphrag` | 0.771 | **0.867** | 0.689 | **0.783** | 6.54 | 10.10 | 高い整合性と高精度のトレードオフ傾向は再現 |

### 3.2 カテゴリ別の傾向・主要数値比較

- **Cat 1（抽象意味探索 Q01〜Q06）**:
  - 報告書主張「`C1/C4`（`NDCG@5 = 0.505〜0.510`）が優勢で、`C5` は `SIMILAR_TO × BELONGS_TO_GROUP` 展開の混入で低下（`0.279`）」→ 実測でも **`C1/C4`（`NDCG@5 = 0.728 / 0.734`, `NDCG@10 = 0.763 / 0.768`）に対し `C5` は明確に劣化（`NDCG@5 = 0.508`, `NDCG@10 = 0.578`）** した（傾向再現）。
  - **相違点**: 報告書が強調した **64.96 ms への約 30 倍遅延** は、本環境の single-clause Cypher 実装では **`8.70 ms`** にとどまり再現しなかった。
- **Cat 2（属性制約 Q07〜Q12）**:
  - `C2`（`pg_vector_metadata`）は `NDCG@10 = 0.868`・`CSR@10 = 0.850`・`PVR@10 = 0.000`・`Forbidden = 0`（vs `C1/C4`: `NDCG@10 = 0.542 / 0.551`, `CSR@10 = 0.350`, `Forbidden = 8〜9`）。`C2` と `C5`（`NDCG@10 = 0.856`, `CSR@10 = 0.850`, `Forbidden = 0`）が精度面で並ぶ点も報告書と同傾向。
  - **相違点**: 報告書では「`pgvector` (`1.89 ms`) が Neo4j (`3.95 ms`) の半分以下のレイテンシ」と主張したが、本 Docker/Windows(WSL2) 環境の実測では `C2`（`13.92 ms`）より `C5`（`11.28 ms`）がやや速く、`asyncpg` 対 Neo4j Bolt の絶対遅延差の主張はそのままは再現しなかった。
- **Cat 3（前提順序 Q13〜Q18）**:
  - Vector 単体 `C1/C2/C4` は前提違反・禁止科目混入が多く（`PVR@10 = 0.367`, `PPC@10 = 0.393`, `Forbidden = 7` — **報告書の `C1/C2 PVR@10 = 0.367` と小数 3 桁まで偶然ではなく構造的に一致**）、`C5` は **`PVR@10 = 0.050`, `PPC@10 = 0.848`, `Forbidden = 0`** へ劇的に改善した。
- **Cat 4（代替探索 Q19〜Q24）**:
  - `C5` が全手法中最大の **`Recall@10 = 0.730`（`Forbidden = 0`）** を記録し、`C1/C2/C4`（`Recall@10 = 0.577〜0.591`, `Forbidden = 5`）を上回った。

### 3.3 ピンポイント事例（Q01 / Q13 / Q19）の検証結果

| 事例 | 報告書の主張 | 実測での確認結果 | 判定 |
| :--- | :--- | :--- | :---: |
| **Q13 (`化学プラント設計`)** | `C1/C2` が `プロセス最適化工学` 等 3 年次科目を推薦し高 `PVR` (`0.50`)、`C5` が `反応工学`・`ユニットオペレーション１` を最上位に出し `PVR=0.00` | `C1/C2/C4` Top-4 内に `環境熱工学` (1位)・`プロセス最適化工学` (2位)・`ユニットオペレーション演習２` (3位) が出現し `PVR=0.40`（`164212` 埋め込み直接検索時は `0.50`）。`C5` は `プロセス数理` (1位)・`ユニットオペレーション１` (2位)・`反応工学` (3位)・`ユニットオペレーション２` (4位) を出し **`PVR=0.00, NDCG@10=1.00, PPC@10=0.875`** | **高度に再現** |
| **Q19 (代替探索)** | Vector 単体が `特別研究１・２` を代替候補へ混入させる | `Q19`（`100018 触媒化学工学` 起点）で **`C1` / `C4` とも 1 位に `特別研究１` (`062610`)・2 位に `特別研究２` (`062620`) が混入 (`Forbidden=2`)**、`C5` は 0 件へ排除 | **完全再現** |
| **Q01 (`環境・SDGs`)** | `C5` が `G_1Y_ChemEng` × `SIMILAR_TO` で `プロセス量論及び演習`・`フレッシュマンゼミナール` を引き込み劣化・`64.96 ms` 遅延 | `C5` で `NDCG@5` 劣化（`0.677 → 0.511`）と `フレッシュマンゼミナール` (10位) 等混入を確認。ただし同科目の所属グループは `FreshmanSeminar` であり、`G_1Y_ChemEng` 所属ではない。また遅延は `7.40 ms` に留まった | **部分再現（機構○・詳細事実/遅延△）** |

---

## 4. 不整合の性質に関する最終評価

今回の検証により明らかになった事実は以下のとおり整理できる：

1. **「まったく存在しないデータを LLM が完全にゼロから捏造した」わけではない**:
   `b2429101918bdc...`（56 bit SHA-256 一致）、`99.58%` HNSW 再現、`136`/`5,145`/`18`/`65`/`22` のグラフ構造一致、および実 DB 上の `Q13`・`Q19` 挙動は、関西大 1,029 科目 DB に対する実際の計測・探索なしには成立しない。
2. **しかし「検証可能・再現可能な論文実験記録」としての要件は重大に欠落している**:
   - 報告書記載ブランチ `origin/exp/graph-vector-eval` に実験コード・クエリ・生データが一切なく、指定 Commit SHA `5d6c8704...` も実在しない。
   - 元の 24 問定義が失われているため §8 表の 3 桁小数点数値そのものは再現確認不能であり、かつ絶対レイテンシ主張（PG `1.89 ms`・`C5` Cat 1 `64.96 ms`）と一部のグループ所属説明は本実測環境では再現しなかった。

---

## 5. 生成された成果物（ブランチ `exp/verify-phase2-db-eval`）

- 分離評価 Docker 定義: [compose.eval.yaml](file:///c:/dev/course-navigator/db/compose.eval.yaml)
- コーパス・ロード & パリティ監査: [kansai_corpus.py](file:///c:/dev/course-navigator/backend/eval/kansai_corpus.py), [load_kansai_eval_db.py](file:///c:/dev/course-navigator/backend/eval/load_kansai_eval_db.py)
- 評価指標 & 単体テスト: [kansai_metrics.py](file:///c:/dev/course-navigator/backend/eval/kansai_metrics.py), [test_kansai_metrics.py](file:///c:/dev/course-navigator/backend/eval/tests/test_kansai_metrics.py)
- 5 手法 Retriever & 実行ハーネス: [kansai_retrievers.py](file:///c:/dev/course-navigator/backend/eval/kansai_retrievers.py), [kansai_compare.py](file:///c:/dev/course-navigator/backend/eval/kansai_compare.py)
- 再構成ベンチマーク & 証跡: [kansai_query_specs.json](file:///c:/dev/course-navigator/backend/eval/specs/kansai_query_specs.json), [kansai_corpus_id_parity.json](file:///c:/dev/course-navigator/backend/eval/results/kansai_corpus_id_parity.json), [kansai_hnsw_validation.json](file:///c:/dev/course-navigator/backend/eval/results/kansai_hnsw_validation.json), [kansai_eval_runs.jsonl](file:///c:/dev/course-navigator/backend/eval/results/kansai_eval_runs.jsonl), [kansai_eval_summary.json](file:///c:/dev/course-navigator/backend/eval/results/kansai_eval_summary.json)
