# 定量実験 A (`exp_a_quant`) 実験方法書（Methodology）

## 1. 実験目的と 4 条件直交比較
同一の LLM（`gemini-3.8-flash`, `temperature=0.2`）・同一の DB（`cn-eval-neo4j` + `cn-eval-pgvector`）・同一の詳細確認ツール（`get_course_details`）および出典グラウンディング（`course_sources_node`）を固定した上で、検索バックエンドのみを直交変化させた 4 条件を比較する。

1. `A1_pure_graph_mcp`: 公式 Neo4j MCP (`read-cypher` / `get-schema`) のみ（ベクトル検索なし）
2. `A2_pure_vector_tool`: Neo4j 意味ベクトル検索（`search_vector`）のみ
3. `A3_vector_metadata_tool`: 意味ベクトル検索＋メタデータ厳密フィルタ（`search_vector_meta`）
4. `A4_hybrid_graphrag_mcp`: Hybrid GraphRAG（`search_hybrid`: Vector + Fulltext + Graph拡張）＋ 公式 MCP `read-cypher`

## 2. 評価粒度・主要指標（Deep Research §3, §5, §6 準拠）
- **Cat 1（25問）・Cat 3（25問）・Cat 4（25問）**:
  - Agent が出力した `cited_codes`（`syllabus_id`）を初出順位を保ったまま親 `:Subject`（153 非ゼミ空間）へ射影・重複排除（`deduplicate_by_subject`）。
  - 指標：`nDCG@10`・`Recall@10`（保守的下界）、**`condensed nDCG'@10`**・**`Judged@10`**・**`Residual@10`**（Cat 1 / Cat 4-B）、`PPC@10`・`1-PVR@10`（Cat 3）、`ForbiddenMean`（Cat 4）、`seminar_violation_rate`（全カテゴリ＋別枠サニティ 5 問）。`bpref` は参考値として併記する。
- **Cat 2（25問）**:
  - 開講クラス固有属性を問うため `:Course` 単位（重複排除なし）を維持し、`ExactMatch`・`F1`・`Precision@10`・`Recall@10`・`MRR`・全条件 `CSR@10`（年次・学期・曜限・オンライン有無）を算出する。

## 3. 事後バイアス監査 ＆ 統計検定
- **Post-hoc Blind Hole-Filling**: Cat 1 / Cat 4-B の上位 10 件に未判定 `:Subject` が含まれる場合は盲検追判定 HTML を生成し、`Judged@10 = 1.0`・`Residual@10 = 0.0` を確認する。
- **Leave-One-Out (LOU) 監査**: `A1〜A4` 各条件の単独供給分を除外した際の本番スコア変動率・Kendall's $\tau$ を算出する。
- **統計検定**: 全 100 問（$N=100, d_z \approx 0.283$）およびカテゴリ別（$N=25, d_z \approx 0.581$）の双方で、`A4` 対 `A1/A2/A3` の対応あり t 検定・Wilcoxon 符号順位検定・Cohen's $d_z$・10,000 回 Bootstrap 95% 信頼区間を報告する。

## 4. 疎通確認方針
本番 GT を用いた実験の前に、実装確認専用の **LLM 作成サンプルクエリ群（5 問：Cat 1〜4＋サニティ）** を用いて `--smoke-sample` モードで実機 DB・MCP・API の E2E 疎通を確認する。
