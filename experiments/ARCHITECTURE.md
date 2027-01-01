# 実験用・単位完結基盤（Self-Contained Experiment Infrastructure）アーキテクチャ設計書

- **初版作成日**: 2026-12-10
- **集約完了**: 2026-12-16（トップレベル `experiments/` へ集約完了）
- **案 B 分離完了**: 2026-12-31（完了済み実験を Git タグ凍結、開発中実験を `exp/` ブランチへ分離）
- **対象リポジトリ**: `course-navigator`
- **関連文書**:
  - [ADR-0019](../docs/adr/0019-adopt-neo4j-vector-index-and-isolate-pgvector-to-eval-branch.md)
  - [ADR-0026](../docs/adr/0026-experiment-run-docker-packaging-and-data-distribution-governance.md)
  - [ADR-0028](../docs/adr/0028-self-contained-experiments-architecture-and-run-lineage.md)

---

## 1. 背景と方針

`main` ブランチを本番アプリと共通実験基盤・索引のみに純化し、実験コードのライフサイクルを以下で管理する。

- **Active 実験（開発中）**: 実験専用ブランチ（例: `exp/komazawa-gms-2026`）上でコードごと開発する。
- **Archived 実験（完了・凍結）**: Git タグ（`exp/*`, `archive/*`）でソース・仕様・生結果を永続保全し、`main` には [README.md](README.md) の索引のみを残す。
- **実行環境の不変凍結（ADR-0026）**: 実験コードと `backend/src/` は密結合であるため、**依存ベース層 (`cn-eval-deps:<lock_hash>`)** の上に **密結合スナップショット層 (`cn-eval-run:<exp>-<run_id>`)**（当時の `backend/src/` + `experiments/shared/` + `experiments/<exp>/` + `runs/<run_id>/` + 上流 `outputs/`）を重ねて凍結する。
- **著作権・公開境界**: `data/parsed/` / `data/raw/` は Public タグ・Public イメージに絶対に含めない。

---

## 2. `main` ブランチ上のディレクトリ構成

```text
course-navigator/
├── backend/                        # 本番アプリ本体のみ（src/api, src/agent, src/course_core, seed/, tests/）
├── db/                             # 本番・共通 DB 定義・投入ローダー（loader/）
├── docs/                           # アーキテクチャ・ADR・ロードマップ・フロントエンド設計文書
└── experiments/                    # 共通実験基盤・Docker 凍結雛形・アーカイブ索引
    ├── pyproject.toml              # 実験用依存定義（backend を editable 参照）
    ├── conftest.py                 # pytest 共通パス設定
    ├── compose.eval.yaml           # 隔離評価 DB 環境
    ├── Dockerfile.base             # Layer 1: 依存ベース層雛形 (cn-eval-deps:<lock_hash>)
    ├── Dockerfile.run              # Layer 2: 密結合スナップショット層雛形 (cn-eval-run:<exp>-<run_id>)
    ├── .dockerignore               # 非公開データ・不要ファイルの除外設定
    ├── scripts/
    │   └── build_run_image.py      # run_manifest 検証・ステージング・--dry-run / build CLI
    ├── shared/                     # 全実験共通ライブラリ（env, paths, corpus, metrics, run_lineage 等）
    ├── px_curriculum/              # アーカイブ: PX-1/PX-2 予備実験レポート
    ├── tests/                      # 共通基盤・Docker ビルドスクリプトの単体テスト
    ├── ARCHITECTURE.md             # 本設計書
    └── README.md                   # 実験一覧・タグ索引・復元コマンド
```

---

## 3. 技術的実装要件と運用ルール

### 3.1 パッケージング・依存分離
- `experiments/pyproject.toml` にて `course-backend`（`../backend`）を editable 依存として参照し、一方向依存（`experiments -> backend/src`）を強制する。
- `backend/src/` は `experiments/` を一切 import しない。
- `backend/Dockerfile` のビルドコンテキストには `experiments/` を含めず、本番イメージをクリーンに保つ。

### 3.2 再現性（Provenance）担保の 4 原則
1. **同一コミット原則（Atomic Commit）**: 実験レポートを凍結・タグ付けする際は、対応する仕様・実行コード・結果・レポートを同一コミットに含める。
2. **自動指紋・系譜記録（`shared/provenance.py`, `shared/run_lineage.py`）**: 実験実行時に `git_sha`、コードツリー指紋、コーパス／成果物 SHA-256 を `run_manifest.json` へ自動記録する。
3. **隔離 DB の標準化**: すべての DB 比較実験は [compose.eval.yaml](compose.eval.yaml) の隔離コンテナ上で実行し、本番 DB を汚染しない。
4. **事前登録・方法論の凍結**: 実験開始前に仮説・指標・比較条件を `methodology.md` / `prereg_*.md` に固定し、実行記録は `runbook.md` に残す。
