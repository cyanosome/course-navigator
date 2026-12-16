# 03. 関西大学 1,029 科目 比較実験・Agent/制約評価 (`exp03_kansai_2026`)

- **実験作成日**: `2026-10-08`（実験計画 `vector-vs-graph-evaluation.md`）、`2026-11-10`（Phase 2 報告書 `vector-vs-graph-evaluation-report.md`）、`2026-12-05`（再現検証・Agent/制約評価スクリプト整備）
- **作成時コミット**: `8cbc97a`（実験計画書追加）、`d32128d`（Phase 2 報告書追加）
- **ステータス**: Archived（DB レイヤー比較・再現検証完了、後続の `exp04_komazawa_gms_2026` へ設計継承）

## 背景
シラバスの自然言語検索および履修相談において、PostgreSQL (`pgvector`) 単体のベクトル検索のみで十分なのか、あるいは Neo4j を用いた GraphRAG（履修系統図 DAG・グループ構造・類似エッジ統合）を導入する必然性があるのかを、実大学規模のコーパス（関西大学 環境都市工学部 2026 年度 1,029 科目）で検証する必要があった（[ADR-0019](../../docs/adr/0019-adopt-neo4j-vector-index-and-isolate-pgvector-to-eval-branch.md)）。
また、DB レイヤー単体の検索比較に加え、実運用と同じ MCP エージェントを用いた E2E 評価（100 問）や卒業要件・制度制約推論（20 問）の先行検証、さらに第 2 実験報告書の再現性監査（[kansai_eval_verification_report.md](results/kansai_eval_verification_report.md)）を実施した結果、評価コードと成果物を再現可能な形でアーカイブする枠組みが必要となった。

## 目的
1. **DB レイヤー比較（Vector vs GraphDB / Hybrid GraphRAG）**: 隔離環境（`cn-eval-pgvector` / `cn-eval-neo4j`）上で `C1`〜`C5` の 5 手法を比較し、抽象意味検索・単ホップ属性制約・多段前提順序（PVR@10）・代替科目探索におけるパレートトレードオフを定量的に実証すること。
2. **DB レイヤーと実運用 Agent フローの対比**: DB 直接クエリ実験と実運用 LLM＋MCP エージェントの検索挙動・制約充足能力の違い（[db_eval_vs_runtime_flow_comparison.md](results/db_eval_vs_runtime_flow_comparison.md)）および再現性検証結果を記録し、`exp04_komazawa_gms_2026`（[exp04_komazawa_gms_2026/README.md](../exp04_komazawa_gms_2026/README.md)）の設計基盤とすること。

## 主な構成
- `scripts/`: 隔離 DB ローダ（`load_kansai_eval_db.py`）、DB 比較（`kansai_compare.py`）、100/20 問ベンチマーク・Agent 評価（`kansai_100_generator.py`, `kansai_gt_verifier.py`, `kansai_agent_eval.py`, `kansai_constraint_eval.py`）
- `specs/`, `results/`, `reports/`, `sources/notebooklm_bundle/`, `tests/`
