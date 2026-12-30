# [ADR-0030] API 境界分離と本番環境におけるテスト/OpenAPI 無効化ゲート

- **ステータス**: 提案中 (Proposed)
- **起票日**: 2026-12-29
- **決定者 / 議論の場**: cyanosome
- **関連リンク**: `refactor/phase1-boundaries` (`e7c8415`, `3bd1610`), `backend/src/api/main.py`, `backend/src/course_core/config.py`, `backend/scripts/export_openapi.py`, `frontend/src/navi/httpClient.ts`

---

## 1. 背景と課題 (Context & Problem Statement)

- 2026-12-29 の本番環境セキュリティ再監査において、Traefik アクセスログ上で `/api/openapi.json`（`200`）および `/api/test/postgres`（`200`）、`/api/test/agent/mcp`（`499`/`500`）への外部アクセスが観測された。
- `backend/src/api/main.py` では本番用ルーターと初期疎通テスト用ルーター（`postgres`, `neo4j`, `integrated`, `agent`）が区別なく `ALL_ROUTERS` に登録されており、OpenAPI スキーマ公開も常に有効化されていた。
- 一方で、Phase 1 では Backend の Pydantic スキーマと Frontend の型定義の乖離を防ぐ API 契約チェック、および `api.ts` と `research.ts` で二重実装されていた通信処理の統一も求められていた。

## 2. 決定の判断基準 (Decision Drivers)

- 本番環境における攻撃対象面（Attack Surface）の最小化（テストエンドポイントおよびスキーマ定義の非公開化）。
- CI 環境では DB/LLM なしで OpenAPI 契約差分テストを実行可能にすること。
- Frontend 側の通信エラー処理・契約ヘッダ（`X-Navi-Contract`）検証の重複排除。

## 3. 検討した選択肢 (Considered Options)

1. **選択肢 A**: Backend ルーターを `PROD_ROUTERS` / `TEST_ROUTERS` に分離し、`APP_ENV=production` 時に `TEST_ROUTERS` と OpenAPI/Docs を無効化する。CI 向けの契約検証はオフライン抽出スクリプト（`export_openapi.py`）で行う。
2. **選択肢 B**: `/api/openapi.json` や `/api/test/*` をアプリ側で残したまま、Traefik / リバースプロキシのルーティングルールのみで遮断する。
3. **選択肢 C**: テスト用ルーターをコードベースから即時全削除する。

## 4. 決定事項と選定理由 (Decision & Rationale)

**採用**: **[選択肢 A: ルーター分離 ＋ 環境変数ゲート ＋ オフライン OpenAPI 抽出]**

### 選定理由
- アプリケーション自身の起動設定（`APP_ENV=production`、既定で `ENABLE_TEST_ROUTES=false`, `ENABLE_OPENAPI_DOCS=false`）として無効化することで、プロキシ設定ミスや直接アクセス時にも安全性を担保（Fail-Closed）できる。
- `export_openapi.py` により `import api.main` のみ（DB 不要）で `PROD_ROUTERS` の OpenAPI スキーマと TypeScript 型（`apiSchema.ts`）を抽出できるため、本番の `/openapi.json` 非公開と CI 上の契約差分テストを両立できる。
- 開発環境（`APP_ENV=development`）では既存どおりテストルーターと Swagger UI を利用できるため、段階的な移行が可能。
- あわせて Frontend の `api.ts` と `research.ts` の共通通信基盤を `frontend/src/navi/httpClient.ts` に統一した。

### 補足: `export_openapi.py` における専用 TypeScript 型ジェネレータの採用
- 当初は `openapi-typescript`（`7.13.0`）の導入を検討したが、`frontend` が `typescript@6.0.3` を採用しているのに対し `openapi-typescript` が `peer typescript@"^5.x"` を要求して `npm ci` / `ERESOLVE` 競合を起こすため不採用とした。
- 代わりに `backend/scripts/export_openapi.py` 内で OpenAPI スキーマの `components.schemas` と `paths` から直接 TypeScript 型定義（`frontend/src/navi/generated/apiSchema.ts`）を生成・`--check` 検証する方式を採用した（追加の npm 依存や CI 時の外部ダウンロードが不要）。

## 5. 各選択肢の評価 (Pros & Cons)

### 選択肢 A: ルーター分離 ＋ 環境変数ゲート ＋ オフライン抽出（採用）
- **メリット (+)**:
  - 本番環境で `/api/test/*` と `/api/openapi.json` が完全に 404 となり、セキュリティ監査の高優先度指摘を解消できる。
  - `test_api_boundaries.py` により無効化仕様を自動テストで回帰防止できる。
- **デメリット・受容するリスク (-)**:
  - 本番環境変数 `APP_ENV=production` の設定漏れを防ぐため、本番 Compose / CD 構築時の必須要件として管理する必要がある。

### 選択肢 B: プロキシ（Traefik）のみで遮断（見送り）
- **デメリット・見送り理由 (-)**:
  - パスルール変更や Traefik 設定漏れで即座に再露出するリスクがあり、Defense-in-Depth に反する。

### 選択肢 C: テスト用ルーターの即時全削除（見送り）
- **デメリット・見送り理由 (-)**:
  - 既存のテストや開発時疎通確認の参照先が失われるため、Phase 1 ではゲート分離にとどめる。

## 6. 影響と結果 (Consequences)

- **良い影響 (Positive)**:
  - 本番環境での不要 API・OpenAPI 露出リスクが解消され、Frontend の通信層も一元化された。
- **留意点・トレードオフ (Negative / Neutral)**:
  - `research.router` は Study 1 等の運用継続のため Phase 1 では `PROD_ROUTERS` に残置しており、Phase 2 以降のフロントエンド分離と合わせて再評価する。
- **次のアクション (Next Actions)**:
  - 本番環境構築時（CD 引き継ぎ）に `APP_ENV=production` を必ず指定する。
