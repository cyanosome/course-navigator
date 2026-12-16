# DB Loader (`db/loader`)

PostgreSQL (RDB) および Neo4j (GraphDB) へのデータ一括投入・整合性検証を担当するローダー基盤です。
シラバス収集（Fetcher）・解析（Transformer）・人手キュレーションデータ（`data/raw/`, `data/manual/`, `data/parsed/`）は Private リポジトリ `cyanosome/course-navigator-ingestion` に分離されており、GitHub Releases 経由で構造化済み JSON を取得して投入します。

## 1. 構造化データの取得（GitHub Releases）

```bash
# 最新リリースの parsed データを db/loader/data/parsed/ へ取得・展開
make fetch-data

# またはタグ指定で取得
uv run --no-project python db/loader/scripts/fetch_data.py --tag data-vYYYYMMDD
```

> [!NOTE]
> `db/loader/data/parsed/*`（`.gitkeep` を除く）は著作権・知財保護のため `.gitignore` 対象です。

## 2. 依存関係と実行（Docker Compose `tools` プロファイル）

```bash
# コンテナビルド
docker compose --profile tools build loader

# PostgreSQL へのコース・要件投入
docker compose --profile tools run --rm loader uv run python -m src.loaders.postgres.loader
docker compose --profile tools run --rm loader uv run python -m src.loaders.postgres.loader_requirements

# Neo4j へのカリキュラム DAG・要件・EmbeddingSpace・類似エッジ投入
docker compose --profile tools run --rm loader uv run python -m src.loaders.graph.curriculum_loader
docker compose --profile tools run --rm loader uv run python -m src.loaders.graph.requirements_loader
docker compose --profile tools run --rm loader uv run python -m src.loaders.graph.vector_index_loader
docker compose --profile tools run --rm loader uv run python -m src.loaders.graph.similarity_edge_loader

# 整合性検証
docker compose --profile tools run --rm loader uv run python -m src.loaders.graph.verify_graph check-all
```

> [!TIP]
> `src.loaders.graph.verify.similarity test-query` を実行する場合は `google-genai`（`uv sync --extra verify`）および `GEMINI_API_KEY` が必要です（未設定時は Fail-Fast で終了します）。

## 3. テスト実行

```bash
cd db/loader
uv sync
uv run pytest tests -q -m "not db"
```
