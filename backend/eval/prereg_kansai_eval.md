# 関西大学シラバス知識グラフ Database 比較実験 事前登録書
## (Preregistration: Orthogonal Database & Retrieval Evaluation on Kansai University Syllabus Knowledge Graph)

- **文書種別**: 実験事前登録書 (Registered Report / Preregistration Specification)
- **統轄・裁定**: Lead Architect / Area Chair
- **査読監査**: Senior Peer Reviewer & Style Guard (IPSJ/IEICE 4大基準採点済み)
- **対象ブランチ**: `exp/graph-vector-eval`
- **対象データセット**: 関西大学 環境都市工学部（2026年度開講シラバス 1,029科目 + 履修要覧要件 136件 + 前提DAG 127本 + SIMILAR_TO 1,419本）
- **単一真実源 (SSOT)**: `context/anchor.json` (Contribution C1) / `context/architecture.md`
- **ステータス**: **FROZEN (事前登録完了・実験実行承認)**

---

## 1. 研究の背景、目的、および理論的仮説

### 1.1 背景と研究課題
現行の大学公開シラバス検索は、個々の科目が断片的な「点」として保持されており、学生がカリキュラム全体の構造や科目間のつながりを「線」として俯瞰することが極めて困難である。この情報構造の欠落により、学生は「専門用語が分からず検索できない（語彙の非対称性）」「受講要件を満たせず途中で挫折する（前提順序の無視）」「履修重複時に適切な代替科目が見つからない」といった探索摩擦に直面し、単位取得の容易さを優先する防衛的選択に陥りやすい。

### 1.2 実験の目的（Anchor C1 との整合）
本実験は、公開シラバスおよび履修系統図から構築されたカリキュラム知識基盤に対し、**非構造テキスト意味検索（PostgreSQL/pgvector）** と **トポロジー構造探索（Neo4j）** を対比・統合する技術的比較枠組みを構築し、**意味的適合性（Semantic Relevance）と前提順序充足性（Path Coverage）の相補的トレードオフ・フロンティア（Pareto Frontier）** を実証的に解明することを目的とする。

### 1.3 4つの検証仮説 (Hypotheses)

- **仮説 H1（Pure Vector / 意味空間縮約の限界）**:
  テキスト埋め込みベクトルのコサイン類似度検索のみ（C1）では、学生の曖昧な興味に対する適合度は高いものの、履修系統図のトポロジーを考慮できないため、未修得前提科目の推薦による**前提違反率（Prerequisite Violation Rate）**が有意に高くなる。
- **仮説 H2（Vector + Metadata / RDB 属性絞り込みの実力と限界）**:
  RDB の SQL WHERE 句によるメタデータ絞り込み（C2）は、開講学期・配当学年などの**単ホップ属性制約下で極めて高い適合度と低レイテンシ**を達成するが、多段ホップ（Multi-hop）の前提依存関係を展開できないため、履修シーケンス全体の保証には寄与しない。
- **仮説 H3（Pure Graph / トポロジー重視の論理整合性と表現力欠如）**:
  シラバスの全文検索や科目名一致を起点としたグラフ探索（C3）は、前提順序の充足性を 100% 保証できるが、学生の非専門的な興味キーワードに対する語彙の揺らぎを吸収できず、適合度（Recall / NDCG）が著しく低下する。
- **仮説 H4（Hybrid GraphRAG / 統合アプローチのパレート最適性）**:
  ベクトル類似度によるエントリポイント特定と、Cypher による前提条件DAG・科目群（CourseGroup）・類似エッジ（SIMILAR_TO）の同時展開（C5）により、適合度と論理整合性の双方を最大化するパレート最適解が達成される。

---

## 2. 比較対象 5 アプローチの直交定義と役割分担

直交要因計画（Factorial Design）に基づき、アルゴリズム差とインフラ/エンジン差を切り分けるため、以下の 5 条件を同一の `QuerySpec` 入力に対して実行する。

| 条件 ID | 手法名 | 探索エンジン | アルゴリズム・クエリ仕様 | 実験における役割・位置づけ |
| :--- | :--- | :--- | :--- | :--- |
| **C1** | `pg_pure_vector` | PostgreSQL 18 (`pgvector`) | `eval_kansai_embeddings` に対するコサイン距離 (`<=>`) 上位 $K$ 件走査 (HNSW) | 非構造テキスト意味検索ベースライン |
| **C2** | `pg_vector_metadata` | PostgreSQL 18 (`pgvector` + SQL) | コサイン距離ソートに、学期・配当学年等の SQL `WHERE` フィルタを適用 | 実務的 RDB 属性制約対照群 |
| **C3** | `neo4j_pure_graph` | Neo4j 5.x (Lucene Fulltext + Cypher) | シラバス CJK 全文検索で起点ノードを取得し、`REQUIRES_PREREQUISITE` DAG を展開 | 純粋トポロジー構造探索ベースライン |
| **C4** | `neo4j_vector_only` | Neo4j 5.x Vector Index | `db.index.vector.queryNodes('course_embedding_index', K, ...)` のみ実行 | **校正用対照群 (Calibration Baseline)**<br>※pgvector との純粋なエンジン差を検定 |
| **C5** | `neo4j_hybrid_graphrag` | Neo4j 5.x (Vector + DAG + RRF) | Vector 起点で候補を抽出し、1クエリで前提DAG（1..3段）および科目群・類似補完を展開 | 提案統合アプローチ (Hybrid GraphRAG) |

> [!NOTE]
> **Area Chair 統括裁定（W-03 対応）**:
> 論文第5章における主たる比較軸は **C1, C2, C3, C5 の 4 手法** とする。C4 は主たる提案手法との優劣比較のためではなく、「pgvector と Neo4j Vector Index の純粋なエンジン性能差（インデックス走査オーバーヘッド・レイテンシ）」を検証し、**インフラ起因の交絡を排除するための校正対照群（Sanity Check）** として扱う。

---

## 3. 実験インフラ設計と母集団厳密一致規律 (Reliability SSOT)

### 3.1 実験用インフラ分離構成 (`db/compose.eval.yaml`)
本番 MVP 稼働環境（`main` ブランチ、`postgres:18.4-alpine`）のデータを一切破壊しないため、`exp/graph-vector-eval` ブランチ専用の評価コンテナ `cn-eval-pgvector`（`pgvector/pgvector:pg18`）および `cn-eval-neo4j`（`neo4j:5.26.27`）を立ち上げ、関西大学 2026 年度データを完全分離・配置する（`gateway` ネットワーク内部通信のみ使用し、ホストポートは公開しない）。

### 3.2 母集団ノード集合 $|C| = 1,029$ の厳密一致規律 (W-01 対応)
- **交絡の排除**: Neo4j コンテナに混在していたシード 20 科目（合計 1,049 件）は、実験開始前に完全除外し、関西大学工学部 1,029 科目のみを対象ノードとして固定する。
- **検証プロトコル**:
  実験開始前に `kansai_corpus.py` が PostgreSQL の `courses.syllabus_id`（1,029件）と Neo4j の `Course.syllabus_id`（1,029件）を突き合わせ、**Jaccard 係数 1.0（ビット単位での差集合 0 件）**であることを確認したログ（`corpus_id_parity.json`）を出力・コミットする。

### 3.3 pgvector HNSW vs Exact 近似誤差検証規律 (W-04 対応)
- **検証内容**: 1,029 件規模における HNSW インデックス（`m=16, ef_construction=64, ef_search=40`）の近似探索誤差が、実験結果を歪めない水準であることを事前に確認する。
- **合格基準**: 全 24 問の評価クエリに対し、HNSW 検索結果と全件走査（Exact: `SET enable_indexscan = off`）の上位 10 件の一致度を検証し、**平均 Recall@10 一致率 $\ge 98.0\%$** であることを確認し、付録・脚注に記載する。

---

## 4. ペルソナ・課題駆動型ベンチマーク設計 (W-02 対応)

### 4.1 背景課題からの逆算シナリオ (Problem-Driven Mapping)
学生が直面する 4 大探索摩擦から逆算し、以下の 4 カテゴリ（計 24 問）を策定する。
- Cat 1: 意味・抽象テーマ探索 (6問)
- Cat 2: 属性制約付き探索 (6問)
- Cat 3: 前提条件・履修順序探索 (6問)
- Cat 4: カリキュラム補完探索 (6問)

### 4.2 アノテーション独立性規約（脱循環論法）
- **客観的グラウンドトゥルースの策定基準**:
  各設問の期待科目（Expected）および禁止科目（Forbidden）は、**関西大学公式履修要覧（PDF/冊子）の配当表、履修系統図の矢印、およびシラバス公報の「到達目標」「履修条件」の記述のみに基づいて独立作成**する。
- **禁止事項**: システム内部の Cypher クエリ出力や特定検索エンジンの抽出結果を正解としてトレースする行為を厳格に禁止する。
- **一次評価メトリクスの確定**: LLM による非決定的な採点（LLM-as-a-Judge）は一次評価から排除し、すべて数理的に一意に定まる決定論的メトリクスのみで評価する。
- **2026年度未開講科目の校正**: ベンチマーク案作成時に履修系統図に含まれていたが 2026 年度開講シラバスに存在しない（`syllabus_id: null`）3 科目（`グリーンケミストリー`, `エネルギー材料学`, `品質管理`）は、事前調査による校正記録 `ground_truth_resolution.json` を残したうえで 2026 年度コーパスから適切に除外/解決する。

---

## 5. 評価指標の数理的形式定義

各試行（手法 $c \in \{C1, C2, C3, C4, C5\}$、クエリ $q_i$、上位 $K=5, 10$ 件の推薦集合 $R_K(q_i)$）について、以下の 6 指標を算出する。

### 5.1 意味的適合度指標 (Semantic Relevance)
- **Recall@K**:
  $$\text{Recall}@K(q_i) = \frac{|R_K(q_i) \cap \text{Expected}(q_i)|}{|\text{Expected}(q_i)|}$$
- **NDCG@K**:
  $$\text{DCG}@K(q_i) = \sum_{j=1}^K \frac{2^{\text{rel}(r_j)} - 1}{\log_2(j + 1)}, \quad \text{NDCG}@K(q_i) = \frac{\text{DCG}@K(q_i)}{\text{IDCG}@K(q_i)}$$
  （ここで $\text{rel}(r_j) \in \{0, 1, 2\}$: 2=完全適合, 1=関連科目, 0=不適合）

### 5.2 トポロジー・論理整合性指標 (Logical & Topological Soundness)
- **前提条件違反率 (Prerequisite Violation Rate: PVR@K)**:
  推薦された科目のうち、学生の既修得科目集合 $S_{\text{taken}}$ で前提条件が満たされていない科目の割合。
  $$\text{PVR}@K(q_i) = \frac{\sum_{c \in R_K(q_i)} \mathbb{I}\Big(\text{Prereq}(c) \setminus S_{\text{taken}}(q_i) \neq \emptyset\Big)}{K}$$
- **前提パス網羅度 (Prerequisite Path Completeness: PPC@K)**:
  目標科目 $c_{\text{target}}$ に対する前提条件グラフ $G_{\text{pre}}(c_{\text{target}})$ に含まれる全必須科目のうち、推薦集合 $R_K(q_i)$ に含まれている割合。
  $$\text{PPC}@K(q_i) = \frac{|R_K(q_i) \cap G_{\text{pre}}(c_{\text{target}})|}{|G_{\text{pre}}(c_{\text{target}})|}$$
- **制約適合率 (Constraint Satisfaction Rate: CSR@K)**:
  学期・配当学年などの属性制約 $\text{Cond}(q_i)$ を満たしている科目の割合。
  $$\text{CSR}@K(q_i) = \frac{|\{c \in R_K(q_i) \mid c \models \text{Cond}(q_i)\}|}{K}$$

### 5.3 実行効率性指標 (Computational Efficiency)
- **レイテンシ中央値 ($L_{\text{med}}$)**: ウォームアップ後、各クエリを 5 回反復測定した際の所要時間中央値（ミリ秒）。
- **DB クエリ発行数 ($N_{\text{query}}$)**: `QueryCounter` によりインターセプトされた物理 DB クエリ実行回数。

---

## 6. 実験実行・再現性プロトコル

1. **実行環境と Git SHA の固定**:
   実験開始時のコミット SHA、Docker イメージ、Python パッケージバージョンを `eval.provenance` に記録する。
2. **反復計測とウォームアップ**:
   各手法・各クエリについて、初回走査（コールドスタート）を除外後、5 回反復計測を行い中央値・四分位範囲を記録する。
3. **成果物のスコープ限定**:
   `exp/graph-vector-eval` ブランチで得られた結果のうち、`main` ブランチへマージするのは評価報告書（`docs/experiments/vector-vs-graph-evaluation-report.md`）および確定データセット関連ドキュメントのみとする。

---

## 7. 報告フォーマット規約（単一合算スコアの禁止）

論文第5章および実験報告書においては、特定手法の全勝をアピールする「単一総合平均スコア」の提示を禁止する。
必ず以下の 2 つの可視化フォーマットを採用すること：
1. **カテゴリ別レーダーチャート**: Cat 1〜Cat 4 の各カテゴリにおける各手法の適合度・前提充足度・レイテンシを個別に表示。
2. **多軸パレート図 (Pareto Frontier)**: 横軸に「前提条件充足度（$1 - \text{PVR}$）」、縦軸に「意味適合度（NDCG@10）」を取り、各手法のトレードオフ曲線を明示。
