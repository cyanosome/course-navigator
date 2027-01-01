# DB Loader (`db/loader`)

PostgreSQL (RDB) および Neo4j (GraphDB) へのデータ一括投入・整合性検証を担当するローダー基盤です。
シラバス収集（Fetcher）・解析（Transformer）・人手キュレーションデータ（`data/raw/`, `data/manual/`, `data/parsed/`）は Private リポジトリ `cyanosome/course-navigator-ingestion` に分離されており、GitHub Releases 経由で構造化済み JSON を取得して投入します。

> [!IMPORTANT]
> `cyanosome/course-navigator-ingestion` は Private リポジトリです。GitHub Releases から実データ（`parsed-data-*.tar.gz*`）を取得するには、事前に **`cyanosome` の承認（リポジトリへのアクセス権限付与）が必要** です。

## 1. 構造化データの取得（ローカル開発環境）

### 方法 A: `gh` CLI を使う場合（推奨）

```bash
# 最新リリースの parsed データを db/loader/data/parsed/ へ取得・展開
make fetch-data

# またはタグ指定で取得
uv run --no-project python db/loader/scripts/fetch_data.py --tag data-vYYYYMMDD
```

### 方法 B: 手動でアーカイブを取得・展開する場合

1. GitHub Releases（`cyanosome/course-navigator-ingestion`）から `parsed-data-*.tar.gz` と `.sha256` をダウンロードし、`db/loader/data/` へ配置する。
2. ハッシュ検証後、`db/loader/data/` へ展開する（アーカイブ内に `parsed/` ディレクトリが含まれているため、`-C db/loader/data/` を指定する）。

```bash
# SHA-256 検証（例）
(cd db/loader/data && sha256sum -c parsed-data-data-vYYYYMMDD.tar.gz.sha256)

# 展開（db/loader/data/parsed/ 配下に配置される）
tar -xzf db/loader/data/parsed-data-data-vYYYYMMDD.tar.gz -C db/loader/data/
```

> [!NOTE]
> `db/loader/data/parsed/*`（`.gitkeep` を除く）および `db/loader/data/parsed-data-*.tar.gz*` は著作権・知財保護のため `.gitignore` 対象です。

## 2. コンテナへ実データを投入する手順（ローカル開発環境）

現在の `compose.yaml` は `loader` コンテナにソース・データディレクトリを常時マウントしていないため、実行時に `db/loader/data/parsed` を `:ro` で一時マウントし、接続先（`-e DB_HOST=postgres` / `-e NEO4J_URI=bolt://neo4j:7687`）を明示して実行します。

### 前提
- `.env` と `db/.env` の `POSTGRES_DB` / `POSTGRES_USER` / `POSTGRES_PASSWORD` / `NEO4J_USER` / `NEO4J_PASSWORD` / `DB_NETWORK` が一致していること
- `postgres` と `neo4j` が起動済みであること（Neo4j の初回起動は Bolt ポート開放まで約 20〜30 秒かかります）

```bash
# 0. loader イメージをビルド
docker compose --profile tools build loader

# 1. PostgreSQL: departments テーブル（関西大 / 駒澤大）
docker compose --profile tools run --rm -e DB_HOST=postgres \
  -v "$(pwd)/db/loader/data/parsed:/loader_app/data/parsed:ro" \
  loader uv run python -m src.loaders.postgres.loader_departments \
  --json /loader_app/data/parsed/university/kansai/2026/department_manifest.json && \
docker compose --profile tools run --rm -e DB_HOST=postgres \
  -v "$(pwd)/db/loader/data/parsed:/loader_app/data/parsed:ro" \
  loader uv run python -m src.loaders.postgres.loader_departments \
  --json /loader_app/data/parsed/university/komazawa/2026/department_manifest.json

# 2. PostgreSQL: courses / requirements（既定は kansai/2026。他大学は --json を明示指定）
docker compose --profile tools run --rm -e DB_HOST=postgres \
  -v "$(pwd)/db/loader/data/parsed:/loader_app/data/parsed:ro" \
  loader uv run python -m src.loaders.postgres.loader && \
docker compose --profile tools run --rm -e DB_HOST=postgres \
  -v "$(pwd)/db/loader/data/parsed:/loader_app/data/parsed:ro" \
  loader uv run python -m src.loaders.postgres.loader_requirements && \
docker compose --profile tools run --rm -e DB_HOST=postgres \
  -v "$(pwd)/db/loader/data/parsed:/loader_app/data/parsed:ro" \
  loader uv run python -m src.loaders.postgres.loader \
  --json /loader_app/data/parsed/university/komazawa/2026/courses_detail.json && \
docker compose --profile tools run --rm -e DB_HOST=postgres \
  -v "$(pwd)/db/loader/data/parsed:/loader_app/data/parsed:ro" \
  loader uv run python -m src.loaders.postgres.loader_requirements \
  --json /loader_app/data/parsed/university/komazawa/2026/bulletin_gms_requirements.json

# 3. Neo4j: カリキュラム DAG（kansai/2026・komazawa/2026）・要件・EmbeddingSpace・類似エッジ
docker compose --profile tools run --rm -e NEO4J_URI=bolt://neo4j:7687 \
  -v "$(pwd)/db/loader/data/parsed:/loader_app/data/parsed:ro" \
  loader uv run python -m src.loaders.graph.curriculum_loader && \
docker compose --profile tools run --rm -e NEO4J_URI=bolt://neo4j:7687 \
  -v "$(pwd)/db/loader/data/parsed:/loader_app/data/parsed:ro" \
  loader uv run python -m src.loaders.graph.curriculum_loader \
  --courses /loader_app/data/parsed/university/komazawa/2026/courses_detail.json \
  --tree /loader_app/data/parsed/university/komazawa/2026/curriculum_group_graph.json \
  --faculty "グローバル・メディア・スタディーズ学部" \
  --department "グローバル・メディア学科" && \
docker compose --profile tools run --rm -e NEO4J_URI=bolt://neo4j:7687 \
  -v "$(pwd)/db/loader/data/parsed:/loader_app/data/parsed:ro" \
  loader uv run python -m src.loaders.graph.requirements_loader && \
docker compose --profile tools run --rm -e NEO4J_URI=bolt://neo4j:7687 \
  -v "$(pwd)/db/loader/data/parsed:/loader_app/data/parsed:ro" \
  loader uv run python -m src.loaders.graph.vector_index_loader && \
docker compose --profile tools run --rm -e NEO4J_URI=bolt://neo4j:7687 \
  -v "$(pwd)/db/loader/data/parsed:/loader_app/data/parsed:ro" \
  loader uv run python -m src.loaders.graph.similarity_edge_loader

# 4. クロス DB 整合性検証（PostgreSQL と Neo4j の両方へ接続）
docker compose --profile tools run --rm \
  -e DB_HOST=postgres \
  -e NEO4J_URI=bolt://neo4j:7687 \
  -v "$(pwd)/db/loader/data/parsed:/loader_app/data/parsed:ro" \
  loader uv run python -m src.loaders.graph.verify_graph check-all
```

> [!TIP]
> `loader` の `DB_HOST` / `NEO4J_URI` の既定値はホスト直接実行向けの `127.0.0.1` のため、コンテナ内実行では上記の `-e` 指定が必要です。
> `src.loaders.graph.verify.similarity test-query` を実行する場合は `google-genai`（`uv sync --extra verify`）および `GEMINI_API_KEY` が必要です（未設定時は Fail-Fast で終了します）。

## 3. テスト実行

```bash
cd db/loader
uv sync
uv run pytest tests -q -m "not db"
```
