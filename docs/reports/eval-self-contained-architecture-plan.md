# 実験用・単位完結基盤（Self-Contained Experiment Infrastructure）設計計画書・レポート

- **作成日**: 2026-12-10
- **対象リポジトリ**: `course-navigator`
- **関連文書**:
  - [kansai_eval_verification_report.md](file:///c:/dev/course-navigator/backend/eval/results/kansai_eval_verification_report.md)（第2実験 再現検証レポート）
  - [04-phase4b-agent.md](file:///c:/dev/course-navigator/docs/roadmap/04-phase4b-agent.md)（Phase 4B 工学的改善タスク）
  - [ADR-0019](file:///c:/dev/course-navigator/docs/adr/0019-adopt-neo4j-vector-index-and-isolate-pgvector-to-eval-branch.md)

---

## 1. 背景と現状の問題意識

本プロジェクトでは開発と並行して複数の定量・定性実験（Seed 実験、Study 1、第2実験 Vector vs GraphDB、Agent/制約充足評価など）を実施してきたが、現状の評価基盤には以下の構造的課題が蓄積している。

### 1.1 評価資産の分散・二重管理
現在、実験・評価に関するコード、データ、ドキュメントがリポジトリ内の **5 箇所** に分散している。

1. `backend/eval/`: 評価スクリプト群（`kansai_*`, `study1/`, `node_compare.py`, `retrieval_compare.py` 等）、`specs/`、`results/`、`notebooklm_bundle*`
2. `backend/eval/tests/` および `backend/tests/eval/`: 評価用単体テストが **2 箇所に二重配置**
3. `docs/experiments/`: 事前登録書（prereg）、runbook、実験レポート（`vector-vs-graph-evaluation-report.md` 等）
4. `db/compose.eval.yaml`: 評価用隔離 Docker Compose 定義（`cn-eval-pgvector`, `cn-eval-neo4j`, `cn-eval-runner`）
5. `ingestion/src/loaders/graph/experimental_requirements_loader.py` 等: 実験用ローダ・コーパスデータ

### 1.2 再現性（Provenance）の欠落リスク
[kansai_eval_verification_report.md](file:///c:/dev/course-navigator/backend/eval/results/kansai_eval_verification_report.md) における第2実験の再現検証では、以下の問題が顕在化した。
- レポート（`docs/experiments/vector-vs-graph-evaluation-report.md`）のみがブランチ／`main` に残り、対応する評価コード・クエリ仕様（`specs/`）・生結果（`results/*.jsonl`）が欠落していた。
- 参照されていた Git Commit SHA（`5d6c8704...`）がリポジトリに存在せず、数値の完全な追跡が困難になった。

### 1.3 依存関係の 2 類型
`backend/eval/*.py` の import 先を調査した結果、実験コードは以下の 2 類型に分かれる。

| 類型 | 代表スクリプト | `backend/src/` への依存 | 性質 |
| :--- | :--- | :--- | :--- |
| **A. 独立型（DB・検索層比較）** | `kansai_compare.py`, `kansai_retrievers.py`, `kansai_metrics.py` | **なし**（DB ドライバ + `eval.*` のみ） | 本番アプリコードと独立して実行・比較可能 |
| **B. 密結合型（Agent / 診断統合）** | `kansai_agent_eval.py`, `kansai_constraint_eval.py`, `diag_metrics.py`, `node_compare.py`, `retrieval_compare.py` | **あり**（`agent.*`, `course_core.*` を直接 import） | アプリ本体の特定リビジョンと結合して動作 |

---

## 2. 設計方針：モノレポ内トップレベル集約 vs 別リポジトリ分離

「別リポジトリに分離すべきか、同一リポジトリ内の別ディレクトリにまとめるべきか」について、再現性・依存管理・運用コストの観点から比較検討した。

| 評価軸 | 案 A: 同一リポジトリ内の独立トップレベル `experiments/` へ集約（採用） | 案 B: 別リポジトリ（`course-navigator-eval`）へ分離 |
| :--- | :--- | :--- |
| **単一 SHA による再現性** | **◎** 1 つの Git SHA で「アプリ本体・コーパス・評価コード・specs・生結果・レポート」をアトミックに固定可能 | **△** サブモジュールやパッケージタグの二重管理が必要となり、バージョン不整合が起きやすい |
| **密結合型 eval の import** | **◎** `uv` workspace / editable install により `agent` / `course_core` を直接参照可能 | **×** `backend` を都度パッケージ配信または submodule 化する必要がある |
| **本番ビルドとの分離** | **◎** `backend/` から切り離すことで本番 Docker イメージや CI への混入を防止 | **◎** 物理的に分離される |
| **ブランチ・PR 運用の容易さ** | **◎** 1 つの PR で「コード＋結果＋レポート」をレビュー・マージできる | **△** 2 リポジトリ間の PR 同期が必要 |

### 方針決定
1. **実験基盤は同一リポジトリ内のトップレベルディレクトリ `experiments/` へ集約する**（別リポジトリにはしない）。
2. **論文執筆物（LaTeX 原稿、スライド `.pptx`/`.key`、発表動画等の大容量バイナリ）のみ別リポジトリ**（論文用リポジトリ）に分離する。
3. **論文・スライド用の図表生成スクリプトおよび確定集計 JSON（`*_summary.json`）は `experiments/` 側に保持**し、数値と図表の乖離を防ぐ。

---

## 3. 目標アーキテクチャ（単位完結型ディレクトリ構造）

各実験が **「計画（prereg）→ 仕様（specs）→ 実行コード → 生結果・集計（results）→ 図表・レポート（report / figures）」を 1 つの単位ディレクトリ内で完結** できる構造を目指す。

```text
course-navigator/
├── backend/                        # 本番アプリ本体のみ（src/api, src/agent, src/course_core, tests/）
├── db/                             # 本番・共通 DB 定義
├── ingestion/                      # データ取得・パース・ロード
├── docs/                           # アーキテクチャ・ADR・ロードマップ等（本番設計文書）
└── experiments/                    # ★ 実験用・単位完結基盤（トップレベルへ集約）
    ├── pyproject.toml              # 実験用依存定義（uv workspace で backend を editable 参照）
    ├── compose.eval.yaml           # 隔離評価 DB 環境（旧 db/compose.eval.yaml）
    ├── README.md                   # 実験実行ルール・再現性チェックリスト
    ├── shared/                     # 全実験共通基盤
    │   ├── provenance.py           # Git SHA / dirty check / コーパス SHA-256 自動記録
    │   ├── db_utils.py             # 評価 DB 接続・パリティ検証共通処理
    │   └── metrics_base.py         # 共通ランキング指標（Recall@K, NDCG@K 等）
    ├── exp0_seed_and_nodes/        # 初期シード検索・ノード比較実験（アーカイブ）
    ├── exp1_study1/                # 第1実験（Study 1: 診断 A/B・実行ログ・集計）
    │   ├── prereg.md
    │   ├── tasks.json
    │   ├── run.py / score.py / report.py
    │   └── results/
    ├── exp2_vector_vs_graph/       # 第2実験（Vector vs GraphDB / 関西大 1,029 科目）
    │   ├── prereg.md               # 事前登録（凍結仕様）
    │   ├── specs/                  # kansai_query_specs.json
    │   ├── load_eval_db.py         # 隔離 DB ローダ・パリティ監査
    │   ├── retrievers.py / metrics.py / compare.py
    │   ├── results/                # kansai_eval_runs.jsonl, kansai_eval_summary.json 等
    │   ├── figures/                # 論文・スライド用図表生成スクリプト & 出力（Mermaid/SVG/PNG）
    │   └── report.md               # 実験レポート & 再現検証レポート
    ├── exp3_agent_constraint/      # 第3実験（Agent・制約充足・100問/20問ベンチマーク）
    └── tests/                      # eval 用単体テストを 1 箇所に統合（旧 backend/eval/tests & backend/tests/eval）
```

---

## 4. 技術的実装要件と運用ルール

### 4.1 パッケージング・依存分離（`uv` workspace）
- ルートまたは `experiments/pyproject.toml` にて `course-backend`（`backend/`）を editable 依存として参照し、密結合型実験から `from agent import ...` / `from course_core import ...` を維持する。
- `backend/Dockerfile` のビルドコンテキストには `experiments/` を含めず、本番イメージを軽量・クリーンに保つ。

### 4.2 再現性（Provenance）担保の 4 原則
1. **同一コミット原則（Atomic Commit）**: 実験レポート（`report.md`）をマージする際は、対応する `specs/`, 実行コード, `results/`, `figures/` を**同一ブランチ・同一コミット（または同一 PR）**に含める。ドキュメントのみを先行マージしない。
2. **自動指紋記録（`provenance.py`）**: 実験実行時に以下を JSON メタデータ（`manifest.json`）へ自動記録する。
   - `git_sha` および `is_clean_tree`（未コミット変更の有無）
   - コーパス ID 指紋（`corpus_ids_sha256`）および埋め込みベクトル指紋（`corpus_vectors_sha256`）
   - DB コンテナイメージ・インデックス設定（HNSW `m`, `ef_construction`, `ef_search` 等）
3. **隔離 DB の標準化**: 本番データ（シード 20 科目混在等）による汚染を防ぐため、すべての DB 比較実験は `experiments/compose.eval.yaml` の隔離コンテナ上で実行する。
4. **事前登録（`prereg.md`）の凍結**: 実験開始前に仮説・指標・校正ルールを `prereg.md` に記録し、事後の指標変更と区別する。

---

## 5. 段階的移行計画（ロードマップ）

卒業論文執筆を最優先するため、構造変更は段階的に実施する。

| フェーズ | 内容 | 実施タイミング |
| :--- | :--- | :--- |
| **Step 0（今回）** | 本計画書の策定、タスク一覧への登録、および現行配置のまま第2実験の論文・スライド用図表を先行出力 | **即時（完了）** |
| **Step 1: 基盤新設** | `experiments/` トップレベルディレクトリ、`pyproject.toml`（uv workspace）、`experiments/shared/` を新設 | 論文執筆完了後 |
| **Step 2: テスト統合** | `backend/eval/tests/` と `backend/tests/eval/` を `experiments/tests/` へ統合し、`pytest` 実行を確認 | Step 1 直後 |
| **Step 3: 実験単位移行** | `exp1_study1`, `exp2_vector_vs_graph`, `exp3_agent_constraint` を順次移行し、`docs/experiments/` の該当レポート・`db/compose.eval.yaml` を統合 | Step 2 後 |
| **Step 4: 旧パス整理** | `backend/eval/` の残存参照を解消して削除し、CI（GitHub Actions）のパス設定を更新 | Step 3 完了後 |
