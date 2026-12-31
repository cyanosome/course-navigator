# `experiments/` アーカイブ凍結 ＆ Docker Image 固定化 引き継ぎ要件定義書兼指示書

本ドキュメントは、`refactor/experiments-simplicity`（PR #65）完了後の次期ブランチ作業として採用された **「案 A（進行中実験のみ `main` 保持・完了済み実験の Git タグ凍結＆整理）＋ ADR-0026 に基づく 2 層 Docker Image 凍結」** を実施するための要件定義書兼 Agent 向け指示書です。

---

## 1. 背景と決定方針
- **進行中実験（Active: `komazawa_gms_2026` 等）**: `main` に保持し、`backend/src` の変更と連動して CI（`pytest -q -m "not db and not data and not llm"`）で継続検証する。
- **完了・凍結済み実験（Archived）**:
  - ソースコード・事前登録・集計スクリプト・`outputs/` は **Git タグ** で永続保全する（論文記載時の査読用・ソース参照先）。
  - 実行環境・依存・`run_manifest.json`・`--re-score` 再現性は **2 層 Docker Image**（[ADR-0026](adr/0026-experiment-run-docker-packaging-and-data-distribution-governance.md)）で不変凍結する。
  - `main` ブランチからは完了済み実験のコード・結果ファイルを外し、[experiments/README.md](../experiments/README.md) に **タグ名・コミット SHA・Docker Image タグ・再現コマンドの索引** のみを残す。
- **著作権・公開境界**: シラバス原文を含む `data/parsed/` は Private（`course-navigator-ingestion` Releases / Private レジストリ）に限定し、Public タグおよび Public イメージには絶対に含めない。

---

## 2. 次期ブランチ作業用 Agent 指示プロンプト

新しいブランチ（例: `chore/archive-completed-experiments`）を作成し、以下のプロンプトをそのまま作業 Agent に渡してください。

```markdown
`course-navigator` の `experiments/` について、決定済みの「案 A（完了済み実験の Git タグ凍結＋`main` からのアーカイブ整理）＋ 2 層 Docker Image 凍結（ADR-0026）」を実装してください。

## 1. 完了済み実験の Git タグ凍結 & `main` 整理
対象は以下の完了済みアーカイブ実験です（`px_curriculum` は `archive/px-curriculum-order` / `6e973b9` で凍結済み）：
- `experiments/seed_and_nodes/` → タグ `exp/seed-and-nodes-v1`
- `experiments/study1_diag_ab/` → タグ `exp/study1-diag-ab-v1`
- `experiments/kansai_2026/` → タグ `exp/kansai-2026-v1`

実施事項：
1. 上記 3 実験のコード・テスト・結果が含まれる現在の `main` コミットに対して、各タグを作成しリモートへプッシュすること（または各ディレクトリの最終更新コミットを確認してタグ付け）。
2. 新しい作業ブランチ上で、`experiments/seed_and_nodes/`, `experiments/study1_diag_ab/`, `experiments/kansai_2026/` を削除し、`experiments/pyproject.toml` の `testpaths` および `[tool.hatch.build.targets.wheel] packages` から外すこと（Active な `komazawa_gms_2026` と `shared` のみを残す）。
3. `experiments/README.md` および `experiments/ARCHITECTURE.md` の一覧表を更新し、削除した 3 実験（および `px_curriculum`）について **タグ名・コミット SHA・Docker Image タグ・`git archive` 復元コマンド** を索引として明記すること。
4. `experiments/shared/` のうち Active 実験（`komazawa_gms_2026`）や共通基盤で不要になった古い補助モジュールがあれば整理・削除し、`pytest -q -m "not db and not data and not llm"` が全件通過することを確認すること。

## 2. 2 層 Docker Image 凍結パイプラインの実装（ADR-0026 準拠）
1. **共通ベースイメージ (`cn-eval-base:<git_sha>`)**:
   - `backend/` と `experiments/` の Python 依存（`uv sync --frozen`）を含めた Dockerfile（例: `experiments/Dockerfile.base`）を作成すること。
   - `.dockerignore` で `.venv` や `data/parsed/` 等の不要・非公開データを含めないこと。
2. **Run スナップショットイメージ (`cn-eval-run:<exp>-<run_id>`)**:
   - `experiments/shared/run_lineage.py` が記録する `run_manifest.json`（`upstream_dependencies` の SHA-256）を読み取り、対象実験コード・対象 `runs/<run_id>/`・依存上流 `outputs/` のみをベースイメージ上にレイヤー追加してビルドするスクリプト（例: `experiments/scripts/build_run_image.py` または `Makefile` ターゲット）を実装すること。
   - シラバス解析データ（`data/parsed/`）はイメージ内に焼き込まず、実行時にマウントまたは Private Release 経由で供給する境界を維持すること。
3. **再現性検証**:
   - ビルドした Run イメージ単体で `--re-score`（オフライン集計・監査スクリプト）を実行し、既存 `outputs/` / `run_manifest.json` と同一のスコアが再現されることを確認すること。
   - `komazawa_gms_2026` の論文掲載対象 Run について、Git タグ（`exp/komazawa-gms-v1`）と Run イメージタグの対応表を `experiments/komazawa_gms_2026/README.md` に記録すること。

## 3. 完了条件（CI・回帰テスト）
- `experiments`: `uv run pytest -q -m "not db and not data and not llm"` が PASS
- `backend`: `uv run pytest tests -q -m "not db and not llm"` が PASS
- `docs`: `uv run --no-project python docs/roadmap/build.py --check` が PASS
```
