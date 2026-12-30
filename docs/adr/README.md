# Architecture Decision Records (ADR)

本ディレクトリは、「Course Navigator」プロジェクトにおける重要な **アーキテクチャ上の意思決定（技術選定、設計方針、構造変更等）の背景・理由・トレードオフ** を記録・管理する場所です。

---

## 1. ADR を導入する目的

- **「なぜその設計・技術を選んだのか」のブラックボックス化を防ぐ**
  - 数ヶ月後の自分たちや新しいメンバーが「なぜこのライブラリなのか」「なぜこのテーブル構造なのか」を迷わず理解できるようにします。
- **AI エージェント（Antigravity / Claude 等）のコンテキスト理解向上**
  - コーディング支援を行う AI が、過去の設計判断や制約事項を正確に把握した上で適切なコード変更を提案できるようにします。
- **不毛な議論の蒸し返しを防ぐ**
  - 過去に却下された選択肢（Pros/Cons）が記録されているため、同じ検討をゼロから繰り返す無駄を省きます。

---

## 2. ADR の作成ルールと運用フロー

### ① ファイル命名規則

```text
docs/adr/XXXX-kebab-case-title.md
```

- `XXXX` は 4 桁の連番（`0001`, `0002`, ...）
- タイトルは英語のケバブケース（ハイフン区切り）
- 例:
  - `0001-use-neo4j-for-graphrag.md`
  - `0002-prioritize-nagasaki-univ-ingestion-for-prototype.md`

### ② 作成手順

1. [`template.md`](template.md) をコピーして `XXXX-your-title.md` を作成する。
2. 背景、判断基準、検討した選択肢（Pros/Cons）、決定事項を記入する。
3. PR を作成し、チームレビュー・議論を経てステータスを `Accepted` に変更してマージする。

### ③ 不変の原則 (Immutability)

- **一度 Accepted（承認済）になった ADR は、原則として過去の決定内容を直接書き換えてはいけません。**
- 方針を変更・撤回する場合は、**新しい ADR を起票** し、古い ADR のステータスを `Superseded by ADR-XXXX`（後続の ADR により置換）に更新します。

---

## 3. ステータス一覧

| ステータス              | 意味                                                    |
| :---------------------- | :------------------------------------------------------ |
| **Proposed** (提案中)   | 議論・レビュー中。まだ正式決定していない状態。          |
| **Accepted** (承認済)   | 正式に合意・決定され、実装基準として有効な状態。        |
| **Superseded** (置換済) | 後続の新しい ADR によって方針が上書き・変更された状態。 |
| **Deprecated** (廃止)   | 技術や方針が不要となり、使われなくなった状態。          |

---

## 4. ADR 一覧 (Index)

| 番号                                                                       | タイトル                                                                                                                                            | ステータス |   決定日   | 概要                                                                                                                                                     |
| :------------------------------------------------------------------------- | :-------------------------------------------------------------------------------------------------------------------------------------------------- | :--------: | :--------: | :------------------------------------------------------------------------------------------------------------------------------------------------------- |
| [0000](template.md)                                                        | (テンプレート)                                                                                                                                      |     -      |     -      | ADR 作成用テンプレート                                                                                                                                   |
| [0001](0001-use-traefik-and-gateway-network.md)                            | [Traefik v3 によるリバースプロキシ導入と外部ネットワーク gateway を介したマルチコンテナ疎通アーキテクチャ](0001-use-traefik-and-gateway-network.md) |  Accepted  | 2026-06-20 | 開発/本番環境差異の排除、Docker ラベル動的ルーティング、疎結合なマルチ Compose 連携                                                                      |
| [0002](0002-use-polyglot-persistence-postgres-and-neo4j.md)                | [PostgreSQL と Neo4j による Polyglot Persistence（複合DB）構成の採用](0002-use-polyglot-persistence-postgres-and-neo4j.md)                          |  Accepted  | 2026-06-20 | RDB（整合性・メタデータ）と GraphDB（関係性・GraphRAG・Vector）の明確な役割分担                                                                          |
| [0003](0003-use-uv-package-manager-and-python-3-14.md)                     | [Python パッケージマネージャとしての uv 採用と Python 3.14 への追従](0003-use-uv-package-manager-and-python-3-14.md)                                |  Accepted  | 2026-06-18 | 高速な依存解決・Docker 公式イメージ利用・pyproject.toml/uv.lock による再現性確保                                                                         |
| [0004](0004-use-vite-react19-spa-and-docker-polling.md)                    | [フロントエンドにおける Vite + React 19 SPA の選定と Docker ポーリング監視](0004-use-vite-react19-spa-and-docker-polling.md)                        |  Accepted  | 2026-06-19 | SSR排除によるインフラ軽量化、最新スタック統一、Windows DockerでのHMRポーリング解決                                                                       |
| [0005](0005-graph-traversal-contract-and-envelope-pattern.md)              | [グラフ多段探索モジュール (traversal.py) の合意契約と Envelope パターンの採用](0005-graph-traversal-contract-and-envelope-pattern.md)               |  Proposed  | 2026-08-12 | 並列開発のためのシグネチャ固定、Envelope例外吸収、探索上限3段固定、決定論的ソート保証                                                                    |
| [0006](0006-deterministic-intent-parser-and-golden-tests.md)               | [意図パーサと Evidence 生成の純関数設計および Golden テスト駆動開発](0006-deterministic-intent-parser-and-golden-tests.md)                          |  Proposed  | 2026-08-18 | ハルシネーションによるグラフ探索誤爆の防止、LLMへのコード直接出力禁止、DB/LLM不要の高速CI                                                                |
| [0007](0007-adopt-google-adk-for-agent-orchestration.md)                   | [Agent オーケストレーション基盤としての Google ADK (Agent Development Kit) 採用](0007-adopt-google-adk-for-agent-orchestration.md)                  |  Proposed  | 2026-08-24 | 明示的な DAG ワークフロー定義、関数ノードによる段階的通電、Python 3.14/MCP 互換性確保                                                                    |
| [0008](0008-refactor-uv-workspace-and-separate-ingestion.md)               | [uv ワークスペース分割の試行とルート直下 Ingestion 分離への再編](0008-refactor-uv-workspace-and-separate-ingestion.md)                              |  Accepted  | 2026-09-02 | Alpine/Debianランタイム不整合の解消、Neo4j/APOCバッチ責務の独立、Backend構造の簡素化                                                                     |
| [0009](0009-prioritize-nagasaki-univ-ingestion-for-prototype.md)           | [最速プロトタイプ検証のための長崎大学データ先行 Ingestion への方針転換](0009-prioritize-nagasaki-univ-ingestion-for-prototype.md)                   | Superseded | 2026-09-09 | PDF入手性、サークル連携テストベッド、後期登録時期、新設学部アクセスの利点を活かした先行実証（ADR-0011 により代替）                                       |
| [0010](0010-ci-test-isolation-strategy-for-db-and-llm.md)                  | [CI（GitHub Actions）における DB / LLM 依存テストの分離実行戦略](0010-ci-test-isolation-strategy-for-db-and-llm.md)                                 |  Proposed  | 2026-08-24 | pytest マーカー（not db and not llm）による高速 CI（1分以内完走）、API コスト/Flaky 排除、テストダブル活用                                               |
| [0011](0011-pivot-from-nagasaki-to-komazawa-ingestion.md)                  | [専門科目シラバス非公開に伴う長崎大学 Ingestion の一時停止と駒澤大学データへのピボット](0011-pivot-from-nagasaki-to-komazawa-ingestion.md)          |  Accepted  | 2026-10-08 | 長崎大学専門科目PDF非公開に伴いパイプラインを一時停止、駒澤大学シラバスデータによる Ingestion へピボット                                                 |
| [0012](0012-adopt-neo4j-mcp-server-with-stdio-transport.md)                | [Neo4j MCP サーバーの Backend 同居（stdio）方式の採用と動的探索基盤の確立](0012-adopt-neo4j-mcp-server-with-stdio-transport.md)                     |  Proposed  | 2026-09-12 | コンテナ増ゼロ（Backend同居+stdio）、ADK標準MCPToolset活用、Debian移行によるmanylinux互換性確保                                                          |
| [0013](0013-disable-auto-seeding-for-ingestion-environments.md)            | [Ingestion 運用環境における Backend 自動シード投入の停止とオプトイン化](0013-disable-auto-seeding-for-ingestion-environments.md)                    |  Proposed  | 2026-10-10 | 実シラバスデータへのダミー講義混入を防ぐため、AUTO_SEED_DATA 環境変数による起動時自動投入の停止（デフォルト無効）と手動 CLI の維持                       |
| [0014](0014-dual-pipeline-for-syllabus-summary-and-detail.md)              | [シラバス情報パーサーにおけるサマリー版・詳細版の2系統アーキテクチャとスキーマ互換設計](0014-dual-pipeline-for-syllabus-summary-and-detail.md)      | Superseded | 2026-10-10 | 生JS文字列の限界（見出し脱落・境界曖昧性）の克服と高速CI/日常開発の両立（ADR-0017/0025/0027 により詳細JSON統一スキーマへ置換）                         |
| [0015](0015-pivot-from-komazawa-to-kansai-ingestion.md)                    | [公式Web停止に伴う駒澤大学 Ingestion の一時停止と関西大学データへのピボット](0015-pivot-from-komazawa-to-kansai-ingestion.md)                       |  Proposed  | 2026-10-29 | 駒澤大Web停止（PHP2SHELL）とKONECO凍結リスクへの対策、完全公開静的HTML・履修系統図DAGを有する関西大学シラバスデータへのピボット                          |
| [0016](0016-postgres-schema-and-verification-tool-for-course-ingestion.md) | [シラバス詳細データの PostgreSQL スキーマ設計とロード検証ツールの先行導入](0016-postgres-schema-and-verification-tool-for-course-ingestion.md)      |  Proposed  | 2026-10-30 | 1,029件の無欠損永続化のためのハイブリッドスキーマ（TEXT[] + JSONB）設計と、投入品質・観測性を担保する専用CLI検証ツールの先行導入                         |
| [0017](0017-neo4j-curriculum-dag-and-course-loader-architecture.md)        | [履修系統図DAG・コースデータのNeo4jオントロジー設計とクロスDB検証アーキテクチャ](0017-neo4j-curriculum-dag-and-course-loader-architecture.md)       |  Accepted  | 2026-10-31 | 単一JSON入力・純粋Cypherバッチローディングによる決定論的オントロジーの確立、推測技術・ハルシネーションの排除、およびPostgreSQLとのクロスDB検証基盤の導入 |
| [0018](0018-neo4j-cypher-three-mode-search-engine-and-api-contract.md)        | [Neo4j Cypher による3モード直交探索エンジンとAPIコントラクトの策定](0018-neo4j-cypher-three-mode-search-engine-and-api-contract.md)               |  Accepted  | 2026-11-05 | 意味適合性（Vector）とカリキュラム制約（Graph）を直交結合する3モード（Pure Graph/Similarity/Hybrid）CypherとFastAPI/Navi統合APIの策定         |
| [0019](0019-adopt-neo4j-vector-index-and-isolate-pgvector-to-eval-branch.md)  | [本番検索における Neo4j Vector Index 採用と pgvector 実験ブランチ分離方針](0019-adopt-neo4j-vector-index-and-isolate-pgvector-to-eval-branch.md)   |  Accepted  | 2026-11-02 | 本番検索を単一Cypherで完結するNeo4j Vector Indexへ一本化し、pgvectorによるPure Vector検索はDBS論文比較実験ブランチへ分離                     |
| [0020](0020-graduation-requirements-hybrid-modeling-and-handbook-pipeline.md) | [大学要覧PDFスプリットによる卒業要件・必修区分のハイブリッドモデリング](0020-graduation-requirements-hybrid-modeling-and-handbook-pipeline.md)     |  Accepted  | 2026-10-31 | 大学要覧PDFの学部スプリット・表解析により必修区分と卒業要件を抽出、Postgres集計検算とNeo4jオントロジーのハイブリッド格納パイプライン確立         |
| [0021](0021-adopt-official-google-genai-sdk-and-deprecate-rest-requests.md)   | [Google Generative AI APIにおける公式SDK採用とREST直呼び出しの廃止](0021-adopt-official-google-genai-sdk-and-deprecate-rest-requests.md)            |  Accepted  | 2026-11-06 | 直接HTTP RESTリクエストを廃止し、Google公式SDK（google-genai）へ一本化。新形式キー（AQ.）対応、503リトライ、診断CLIツールの導入              |
| [0022](0022-eliminate-embedding-mock-fallback-and-enforce-fail-fast.md)       | [シラバスEmbedding生成におけるモック代替の完全撤廃とFail-Fast方針](0022-eliminate-embedding-mock-fallback-and-enforce-fail-fast.md)                |  Accepted  | 2026-11-06 | 評価データの整合性を担保するため、ハッシュダミーベクトル等のモック代替を本番コードから削除し、例外送出（Fail-Fast）を適用                      |
| [0023](0023-adopt-adminer-for-postgresql-web-management.md)                  | [PostgreSQL Web管理ツールとしてのAdminerの導入](0023-adopt-adminer-for-postgresql-web-management.md)                                                |  Accepted  | 2026-10-25 | 研究室サーバーのサブドメイン固定制約に対応するため、Traefik /adminerサブパス配下で動作する省リソース（10〜30MB）・単一コンテナのWeb GUIを導入 |
| [0024](0024-deterministic-uuidv5-surrogate-key-for-multi-university-ontology.md) | [マルチ大学展開・学術オントロジー統合に向けた決定論的 UUIDv5 サロゲートキー基盤の策定](0024-deterministic-uuidv5-surrogate-key-for-multi-university-ontology.md) |  Proposed  | 2026-11-10 | 大学ローカル採番規則からの抽象化、再投入時の冪等性（再現性）担保、Postgres/Neo4j双方向結合のための名前空間UUIDv5サロゲートキー基盤の提案 |
| [0025](0025-separate-ingestion-repo-and-embedding-key-contract.md) | [Ingestion の別リポジトリ化（db/loader 分離・GitHub Releases 配布・embedding_key 整合設計）](0025-separate-ingestion-repo-and-embedding-key-contract.md) |  Accepted  | 2026-12-16 | GMS人手キュレーションに伴うPrivateリポ分離、db/loader純化、GitHub Releasesデータ配布、embedding_key 3段貫通設計 |
| [0026](0026-experiment-run-docker-packaging-and-data-distribution-governance.md) | [実験 Run 単位の Docker イメージ化およびシラバス解析データの配布・著作権ガバナンス](0026-experiment-run-docker-packaging-and-data-distribution-governance.md) |  Proposed  | 2026-12-17 | 2層Runnerイメージ方式によるRun固定化の実現性評価、Private Releases認証境界とシラバス解析データ再配布の著作権ガバナンス |
| [0027](0027-unified-graph-schema-uuidv7-and-subject-seminar-ontology.md) | [統一グラフスキーマ（UUIDv7・複合自然キー・Subject/Seminar 導入・DiplomaPolicy 廃止）](0027-unified-graph-schema-uuidv7-and-subject-seminar-ontology.md) |  Proposed  | 2026-12-17 | 複合自然キー＋UUIDv7採用（ADR-0024置換案）、DiplomaPolicy廃止、Subject/Seminar階層化、evidence/reason分離 |
| [0028](0028-self-contained-experiments-architecture-and-run-lineage.md) | [experiments/ 単位完結型アーキテクチャ・一方向依存・Run 系譜管理](0028-self-contained-experiments-architecture-and-run-lineage.md) |  Proposed  | 2026-12-17 | 分散していた評価資産のexperiments/集約、experiments→backend/src一方向依存、run_lineage.pyによるSHA-256系譜追跡 |
| [0029](0029-multi-university-graduation-requirements-and-constraint-tools.md) | [マルチ大学対応に向けた卒業要件スキーマ拡張と constraint_tools 抽象化](0029-multi-university-graduation-requirements-and-constraint-tools.md) |  Proposed  | 2026-12-17 | 年間/オンライン上限・選択必修群JSONへの要件スキーマ拡張、0.0保持・NFKC正規化による決定論的制約計算の大学横断抽象化 |
| [0030](0030-api-boundary-separation-and-production-gates.md) | [API 境界分離と本番環境におけるテスト/OpenAPI 無効化ゲート](0030-api-boundary-separation-and-production-gates.md) |  Proposed  | 2026-12-29 | `PROD_ROUTERS`/`TEST_ROUTERS`分離、`APP_ENV=production`ゲート、オフラインOpenAPI抽出、`httpClient.ts`統一 |
| [0031](0031-ci-pipeline-hardening-and-contract-checks.md) | [CI パイプライン整備・契約差分テスト導入とテストマーカー分離方針](0031-ci-pipeline-hardening-and-contract-checks.md) |  Proposed  | 2026-12-29 | `api-contract`ジョブ・`npm test`追加、`data`マーカー分離、依存重複解消・脆弱性更新、CD引き継ぎ分離 |
| [0032](0032-delete-legacy-frontend-test-pages.md) | [フロントエンドの旧疎通テスト画面群（`/test*`）の完全削除](0032-delete-legacy-frontend-test-pages.md) |  Proposed  | 2026-12-29 | Git履歴で追跡可能・APIテスト移行済みのため、`experiments/`退避やイメージ化を行わず全削除を決定 |
| [0033](0033-separate-v30-variants-study-ui-and-dev-fixtures.md) | [V30 等変種・研究 UI と開発用コードの分離、およびルート導線への `NaviApp` 配置](0033-separate-v30-variants-study-ui-and-dev-fixtures.md) |  Proposed  | 2026-12-29 | `/`の`NaviLayout`化、`/navi/*`・`/s/:token`互換維持、研究UIの`React.lazy`分離と`src/dev/`フラグ分離 |
| [0034](0034-university-manager-and-scoped-repositories.md) | [複合自然キーによる Repository スコープ分離と `UniversityManager` 導入](0034-university-manager-and-scoped-repositories.md) |  Proposed  | 2026-12-29 | `(university_code, academic_year, syllabus_id)`複合主キー/外部キー統一、DB駆動`departments`、`UniversityManager`導入 |
| [0035](0035-production-container-hardening-and-cd-architecture.md) | [本番コンテナハードニング・ネットワーク分離・3 層分離 CD アーキテクチャの採用](0035-production-container-hardening-and-cd-architecture.md) |  Accepted  | 2026-12-30 | FrontendマルチステージNginx配信、Backend本番起動、非root/read_only/cap_drop ALL、DB内部網隔離、3層分離テンプレート、GHCR+SSH CD |
| [0036](0036-github-actions-supply-chain-hardening-and-static-auditing.md) | [GitHub Actions のサプライチェーン対策・フル SHA 固定・静的監査ゲート導入](0036-github-actions-supply-chain-hardening-and-static-auditing.md) |  Accepted  | 2026-12-30 | trivy/actionlint/zizmorのdigest固定直接実行、全usesの40桁SHA固定、ジョブ最小permissions、workflow_run厳格化、Dependabot cooldown 7d |
