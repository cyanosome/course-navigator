# [ADR-0025] Ingestion の別リポジトリ化（`db/loader` 分離・GitHub Releases 配布・`embedding_key` 整合設計）

- **ステータス**: 承認済 (Accepted)
- **起票日**: 2026-12-16
- **決定者 / 議論の場**: cyanosome, Antigravity
- **関連リンク**: [ADR-0008](0008-refactor-uv-workspace-and-separate-ingestion.md), [ADR-0022](0022-eliminate-embedding-mock-fallback-and-enforce-fail-fast.md), `db/loader/`, `compose.yaml`, `backend/src/services/embedding.py`

---

## 1. 背景と課題 (Context & Problem Statement)

- **人手キュレーションの必要性（駒澤大学 GMS 学部）**:
  - 履修要項やシラバスの自然言語記述（例：「〇〇は〇〇を前提とする」）を人間が読解・判断してルールやエッジを構築する工程（`GMS_STRICT_HANDBOOK_EDGES`、`gms_manual_edges.json`、`gms_edge_llm_judgements.json` 等）が発生した。
- **コードのみ共有するモノレポ運用の限界**:
  - 本リポジトリ（`course-navigator`）は Public リポジトリであり、著作権・知財保護のため `ingestion/data/raw/*` および `ingestion/data/parsed/*` を `.gitignore` で除外していた。
  - しかし、人手を挟む Ingestion ではコードのみ共有しても構造化データを再現・DB 投入できず、**データそのものをリポジトリで共有する仕組み**が必須となった。
- **別リポジトリ化に伴うベクトル空間ズレのリスク**:
  - データ生成側（Embedding 生成）と検索側（`backend/src/services/embedding.py`）がモデル名や次元数を独立してハードコードしたままリポジトリを分離すると、片方だけ更新された際にサイレントな類似度劣化や次元不一致が発生する。

---

## 2. 決定事項 (Decision)

1. **Extract / Transform / Data 一式を Private リポジトリへ切り出し**:
   - `fetchers/`, `transformers/`, `services/embedding.py` および `data/raw/`, `data/manual/`, `data/parsed/` をすべて Private リポジトリ `cyanosome/course-navigator-ingestion` へ分離する（Git LFS は現時点では不使用）。
2. **本リポジトリには Loader のみを `db/loader/` として残置**:
   - 旧 `ingestion/` を廃止し、PostgreSQL / Neo4j への投入・検証 CLI と契約スキーマ（`src/schema/canonical_graph.py`）を `db/loader/` へ集約する。
   - `verify/similarity.py` の `test-query` が依存する `google-genai` はオプショナル依存（`[project.optional-dependencies] verify`）とし、未導入時・API キー未設定時はフォールバックせず **Fail-Fast** で終了する。
3. **GitHub Releases による `parsed` データ配布**:
   - `course-navigator-ingestion` の GitHub Releases に `parsed-data-*.tar.gz`（+ `.sha256`）を公開し、`course-navigator` 側では `make fetch-data`（`db/loader/scripts/fetch_data.py`）経由で `.gitignore` 下の `db/loader/data/parsed/` へ展開する。
4. **`embedding_key` の 3 段貫通設計**:
   - `course_embeddings.json`（`embedding_key` + `embedding_spec`）→ `db/loader`（Neo4j `(:EmbeddingSpace)` への永続化と混在時 Fail-Fast）→ `backend/src/services/embedding.py`（`EmbeddingSpace` 参照による自動追従・未対応時 Fail-Fast）を実装する。
