# 実験共通基盤 (`experiments/shared`)

## 背景
これまで各実験スクリプト（`exp0`・`study1`・`exp03_kansai_2026`・`exp04_komazawa_gms_2026`）は `backend/eval/` 配下に混在しており、環境変数の読み込み、コーパス束のロード、LLM 呼び出し予算の計測、ランキング／制約充足指標の計算、Git ツリー／成果物 SHA-256 の系譜記録などが実験間で重複・散在していた。本番アプリケーション（`backend/src/`）を純化しつつ、実験間の計算定義と再現性担保を統一するため、共通ライブラリ層を `experiments/shared/` として切り出した（[ARCHITECTURE.md](../ARCHITECTURE.md) 参照）。

## 目的
1. **評価指標・計測ロジックの統一**: 全実験で同一の Recall@K・nDCG@K・PVR・PPC・CSR 計算（`metrics_base.py`, `agent_metrics.py`, `retrieval_metrics.py`）および LLM 呼び出し予算／トークン計測（`llm_meter.py`）を共有し、条件間比較の公平性を担保すること。
2. **実行環境・データ系譜の分離と再現性**: 隔離 DB 接続設定（`env.py`）、ホスト／CI／Docker コンテナ間のパス吸収（`paths.py`）、Git ツリー指紋およびラン単位 SHA-256 マニフェスト管理（`provenance.py`, `run_lineage.py`）を一元提供し、本番コード（`backend/src/`）への実験コード混入を防ぐこと。
