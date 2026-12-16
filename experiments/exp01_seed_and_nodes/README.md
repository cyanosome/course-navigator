# 01. 初期シード検索・ノード設計比較実験 (`exp01_seed_and_nodes`)

- **実験作成日**: `2026-10-11`（ノード設計比較 `prereg_node_compare.md`）、`2026-10-13`（シード検索比較 `prereg_retrieval_seed.md`）
- **作成時コミット**: `33ff759`（`docs(eval): ノード設計比較（S0/S1/M1/M2）の事前登録を追加する`）
- **ステータス**: Archived（シード 20 科目による技術基盤・プロトコル検証完了）

## 背景
本プロジェクトの初期フェーズ（2026-10）では、実大学の全学シラバスデータが揃う前に、シード 20 科目（`GMS-101`〜`404`、Golden 14 問）を用いてエージェントの探索経路と検索手法の技術的基盤を検証する必要があった。また、PostgreSQL（メタデータ・テキスト）と Neo4j（グラフ構造）による Polyglot Persistence 構成（[ADR-0002](../../docs/adr/0002-use-polyglot-persistence-postgres-and-neo4j.md)）において、静的 DAG 探索と LLM＋Neo4j MCP 自律探索のどちらが回答品質・根拠整合性・コストの面で優れるか、ならびに Vector / Graph / Hybrid の各検索パイプラインが意図通りに動作するかを事前登録プロトコルのもとで把握する必要があった。

## 目的
1. **ノード設計比較 (`node_compare.py`)**: 同一の Golden 14 問に対し、静的 DAG (`S0`)・静的候補＋LLM (`S1`)・MCP 自律探索 (`M1`)・MCP＋RDB グラウンディング (`M2`) の 4 構成を比較し、回答精度・未検証コード混入（ハルシネーション）・LLM 呼び出しコストの実態を計測すること。
2. **シード検索比較 (`retrieval_compare.py`, `replication_compare.py`)**: 本番用データ投入前の小規模シード 20 科目を用いて、Pure Vector (`pgvector`)・Vector+Metadata・Pure Graph・Hybrid の 4 手法が同一の `QuerySpec` と指標（Recall@K, nDCG@K, PVR）で再現可能に動作することを検証し、再現性監査（`provenance.py`）を確立すること。

## 主な構成
- **事前登録書**: [prereg_node_compare.md](prereg_node_compare.md), [prereg_retrieval_seed.md](prereg_retrieval_seed.md), [prereg_retrieval_seed_replication.md](prereg_retrieval_seed_replication.md)
- **実行ハーネス**: [node_compare.py](node_compare.py), [retrieval_compare.py](retrieval_compare.py), [replication_compare.py](replication_compare.py), [query_spec.py](query_spec.py), [report.py](report.py), [retrieval_report.py](retrieval_report.py), [e2e_test3_2.py](e2e_test3_2.py)
- **仕様・結果・記録**: `specs/`, `results/`, `docs/`, `tests/`
