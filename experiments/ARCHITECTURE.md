# 実験用・単位完結基盤（Self-Contained Experiment Infrastructure）アーキテクチャ設計書

- **初版作成日**: 2026-12-10
- **移行完了**: 2026-12-16（トップレベル `experiments/` へ集約完了）
- **対象リポジトリ**: `course-navigator`
- **関連文書**:
  - [kansai_eval_verification_report.md](kansai_2026/reports/kansai_eval_verification_report.md)（第2実験 再現検証レポート）
  - [04-phase4b-agent.md](../docs/roadmap/04-phase4b-agent.md)（Phase 4B 工学的改善タスク）
  - [ADR-0019](../docs/adr/0019-adopt-neo4j-vector-index-and-isolate-pgvector-to-eval-branch.md)

---

## 1. 背景と問題意識

本プロジェクトでは開発と並行して複数の定量・定性実験（初期シード実験、Study 1、第2実験 Vector vs GraphDB、Agent/制約充足評価、駒澤大学 GMS 2026 実験スイート）を実施してきた。以前はコード・仕様・レポート・テスト・隔離 Compose が `backend/eval/`, `backend/tests/eval/`, `docs/reports/`, `docs/experiments/`, `db/compose.eval.yaml` の 5 箇所に分散していたため、`backend/` を本番アプリ本体（`src/api`, `src/agent`, `src/course_core`, `seed/`, アプリ用 `tests/`）へ純化し、実験資産をトップレベル `experiments/` 配下へ実験プロジェクト単位で集約した。

---

## 2. ディレクトリ構成（単位完結型アーキテクチャ）

各実験が **「計画（methodology / prereg）→ 仕様（specs / sources）→ 実行コード → 生結果・集計（runs / results）→ レポート（reports / docs）」を 1 つの単位ディレクトリ内で完結** させる。

```text
course-navigator/
├── backend/                        # 本番アプリ本体のみ（src/api, src/agent, src/course_core, seed/, tests/）
├── db/                             # 本番・共通 DB 定義・投入ローダー（loader/）
├── docs/                           # アーキテクチャ・ADR・ロードマップ・フロントエンド設計文書
└── experiments/                    # 実験用・単位完結基盤（トップレベルへ集約）
    ├── pyproject.toml              # 実験用依存定義（backend を editable 参照）
    ├── conftest.py                 # pytest 共通パス設定
    ├── compose.eval.yaml           # 隔離評価 DB 環境（cn-eval-pgvector, cn-eval-neo4j, cn-eval-runner）
    ├── ARCHITECTURE.md             # 本設計書
    ├── README.md                   # 実験一覧・Docker 起動・pytest 実行ガイド
    ├── shared/                     # 全実験共通ライブラリ（env, paths, corpus, llm_meter, retrievers, metrics 等）
    ├── komazawa_gms_2026/          # メイン実験: 駒澤大学 GMS 2026（Cat1~4 GT, Exp A/B/C, Exp Constraints）
    ├── kansai_2026/                # アーカイブ: 関西大学 1,029 科目（Vector vs Graph DB & 100/20問ベンチマーク）
    ├── study1_diag_ab/             # アーカイブ: Study 1 診断 A/B 評価基盤
    ├── px_curriculum/              # アーカイブ: 2026-11 PX-1/PX-2 履修系統図 予備実験レポート
    └── seed_and_nodes/             # アーカイブ: 2026-10 初期シード検索・ノード比較実験
```

---

## 3. 技術的実装要件と運用ルール

### 3.1 パッケージング・依存分離
- `experiments/pyproject.toml` にて `course-backend`（`../backend`）を editable 依存として参照し、Agent 系・診断系の実験から `agent.*` / `course_core.*` を直接 import できる状態を維持する。
- `backend/src/` は `experiments/` を一切 import しない（一方向依存：`experiments -> backend/src`）。
- `backend/Dockerfile` のビルドコンテキストには `experiments/` を含めず、本番イメージをクリーンに保つ。

### 3.2 再現性（Provenance）担保の 4 原則
1. **同一コミット原則（Atomic Commit）**: 実験レポートをマージする際は、対応する仕様・実行コード・結果・レポートを同一ブランチ／同一コミットに含める。
2. **自動指紋・系譜記録（`shared/provenance.py`, `shared/run_lineage.py`）**: 実験実行時に `git_sha`、コードツリー指紋、コーパス／成果物 SHA-256 を `run_manifest.json` へ自動記録する。
3. **隔離 DB の標準化**: すべての DB 比較実験は [compose.eval.yaml](compose.eval.yaml) の隔離コンテナ上で実行し、本番 DB を汚染しない。
4. **事前登録・方法論の凍結**: 実験開始前に仮説・指標・比較条件を `methodology.md` / `prereg_*.md` に固定し、実行記録は `runbook.md` に残す。
