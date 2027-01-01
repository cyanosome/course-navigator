# Course Navigator Experiments (`experiments/`)

Course Navigator の研究・評価・ベンチマーク資産の共通基盤およびアーカイブ索引です（全体設計は [ARCHITECTURE.md](ARCHITECTURE.md) を参照）。

本ブランチ（`main`）は **共通ライブラリ (`shared/`)・Docker 凍結雛形・実験索引** のみに純化されています。
- **開発中（Active）**: `komazawa_gms_2026` は実験用ブランチ **`exp/komazawa-gms-2026`** でコードごと開発しています。
- **完了・凍結済み（Archived）**: Git タグで永続保全し、`main` からはコード・結果ファイルを外しています。

> [!NOTE]
> シラバス原文を含む `data/parsed/` / `data/raw/` は Private（`course-navigator-ingestion` Releases / Private レジストリ）に限定し、Public タグおよび Public Docker イメージには絶対に含めません。

## 実験一覧・索引

### Active（実験用ブランチ管理）

| 実験 | ブランチ | 内容 | 状態 | Docker 凍結 |
| :--- | :--- | :--- | :--- | :--- |
| `komazawa_gms_2026` | `exp/komazawa-gms-2026` | 駒澤大学 GMS 専門科目（GT Cat1〜4 / Exp A・B・C / 制度制約） | Active（設問作成途中） | 完遂後に実施予定（`exp/komazawa-gms-v1`） |

### Archived（Git タグ凍結）

| 実験 | 作成日 | タグ名 | コミット SHA | 内容 | Docker Image |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `seed_and_nodes` | `2026-10-11` | `exp/seed-and-nodes-v1` | `491a1ca` | 初期シード 20 科目ノード構成比較（`S0/S1/M1/M2`）・4 検索方式比較 | TBD |
| `kansai_2026` (v1 原本) | `2026-11-10` | `exp/kansai-2026-v1` | `fbfed83`（実行時 `5d6c870`） | 関西大学 1,029 科目 DB 比較 原本（24問・生結果・manifest） | TBD |
| `kansai_2026` (v2 再構成) | `2026-12-05` | `exp/kansai-2026-v2` | `491a1ca` | 再現検証・Agent 100問 / 制約 20問ベンチマーク | TBD |
| `px_curriculum` | `2026-11-05` | `archive/px-curriculum-order` | `6e973b9` | 関西大学 履修系統図 DAG 構造（PX-2）・LLM 順序再現（PX-1）予備実験（レポートは [px_curriculum/README.md](px_curriculum/README.md)） | TBD |
| `study1_diag_ab` | `2026-11-07` | `exp/study1-diag-ab-v1` | `491a1ca` | Study 1 診断プラン A/B 被験者実験の評価・統計・整合検証 | TBD |

### タグからの復元コマンド例

```bash
# seed_and_nodes
git archive --format=tar.gz exp/seed-and-nodes-v1 experiments/seed_and_nodes > seed_and_nodes_v1.tar.gz

# kansai_2026 v1（2026-11-10 原本）
git archive --format=tar.gz exp/kansai-2026-v1 backend/eval docs/experiments > kansai_2026_v1.tar.gz

# kansai_2026 v2（2026-12-05 再構成検証 + 100/20問）
git archive --format=tar.gz exp/kansai-2026-v2 experiments/kansai_2026 > kansai_2026_v2.tar.gz

# px_curriculum
git archive --format=tar.gz archive/px-curriculum-order backend/eval/px_curriculum docs/experiments > px_curriculum.tar.gz

# study1_diag_ab
git archive --format=tar.gz exp/study1-diag-ab-v1 experiments/study1_diag_ab > study1_diag_ab_v1.tar.gz
```

## 2 層 Docker Image 凍結パイプライン（ADR-0026）

`backend/src/` と実験コードは密結合であるため、**依存パッケージのみのベース層** と **`backend/src/` ごと焼き込む密結合スナップショット層** を分離しています。

1. **依存ベース層**: [Dockerfile.base](Dockerfile.base) → `cn-eval-deps:<lock_hash>`（`backend/src/` や実験コードは含めない）
2. **密結合 Run スナップショット層**: [Dockerfile.run](Dockerfile.run) → `cn-eval-run:<exp>-<run_id>`（対象コミットの `backend/src/` + `experiments/shared/` + `experiments/<exp>/` + 対象 `runs/<run_id>/` + 上流 `outputs/`）
3. **ビルド / dry-run スクリプト**: [scripts/build_run_image.py](scripts/build_run_image.py)

```bash
# 依存ベース層のビルド（uv.lock 変更時のみ）
docker build -f experiments/Dockerfile.base -t cn-eval-deps:<lock_hash> .

# Run 凍結ビルドの dry-run（Docker 不要）
uv run python experiments/scripts/build_run_image.py \
  --experiment <exp_name> \
  --run-id <run_id> \
  --base-tag <lock_hash> \
  --dry-run
```

## 再現手順書・実運用上の注意点（つまずきポイント）

- **`kansai_2026` v2 の人間用・実験再現マニュアル**: [docs/kansai_2026_v2_reproduction_manual.md](docs/kansai_2026_v2_reproduction_manual.md)

実際に再現テストを行う際、以下の 4 点で疎通しやすいため注意してください。

1. **`KANSAI_HOST_DATA_DIR` のパス不一致**: [compose.eval.yaml](compose.eval.yaml) のデフォルトは `../db/loader/data/parsed/university/kansai/2026` ですが、環境によっては実データが **`../ingestion/data/parsed/university/kansai/2026`** にあります。起動前に環境変数で実データパスを明示指定してください。
2. **ローカル Docker イメージ前提**: `compose.eval.yaml` には `build:` 指定が無く、`db-postgres:latest`・`db-neo4j:latest`・`course-navigator-backend:latest` が事前にビルド済みである必要があります。
3. **外部ネットワーク `gateway` と `.env`**: `docker network create gateway` 未実行や、リポジトリ直下 `.env` 不在のまま起動すると失敗（または `.env` の誤マウント）します。
4. **`exp/kansai-2026-v1` と `v2` の違い・Docker 凍結スクリプト境界**:
   - `exp/kansai-2026-v1`（`fbfed83`）は 2026-11-10 の原本（旧 `backend/eval/` 構成）。
   - `exp/kansai-2026-v2`（`491a1ca`）は 2026-12-05 の再構成検証＋100/20 問（`experiments/kansai_2026/` 構成）。
   - [scripts/build_run_image.py](scripts/build_run_image.py) は `runs/<run_id>/run_manifest.json` 形式の実験向けのため、`results/` 直下保存の `kansai_2026` v2 の再現には `compose.eval.yaml` を使用します。

## 隔離評価環境 (`compose.eval.yaml`) の起動

```bash
docker compose -p cn-eval -f experiments/compose.eval.yaml up -d
```

- Postgres (`cn-eval-pgvector`), Neo4j (`cn-eval-neo4j`), Python 実行コンテナ (`cn-eval-runner`) が起動します。

## テストの実行

```bash
cd experiments
uv sync
uv run pytest -q -m "not db and not data and not llm"
```
