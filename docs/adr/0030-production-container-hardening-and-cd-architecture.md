# [ADR-0030] 本番コンテナハードニング・ネットワーク分離・3 層分離 CD アーキテクチャの採用

- **ステータス**: 承認済 (Accepted)
- **起票日**: 2026-12-30
- **決定者 / 議論の場**: 開発主導者（本番セキュリティ再監査 2026-12-29 対応）
- **関連リンク**: [ADR-0001](0001-use-traefik-and-gateway-network.md), [ADR-0023](0023-adopt-adminer-for-postgresql-web-management.md), `compose.yaml`, `db/compose.yaml`, `frontend/Dockerfile`, `backend/Dockerfile`, `.github/workflows/deploy.yml`, `scripts/audit_env.sh`

---

## 1. 背景と課題 (Context & Problem Statement)

2026-12-29 の本番セキュリティ再監査で、稼働中のコンテナ構成に以下の課題が確認された。

1. **開発用サーバ・開発用マウントの本番露出**:
   - `frontend` が Vite 開発サーバ（`:5173`）でそのまま配信されており、`/src/*`・`/@fs/*`・`package.json`・`vite.config.ts` が外部から取得可能だった。
   - `backend` が `fastapi dev` かつソース・`.venv`・`research_data` の `:rw` バインドマウント付きで稼働していた。
2. **コンテナ権限・ファイルシステム制限の欠如**:
   - `frontend` / `backend` が `root` 実行、`read_only: false`、`cap_drop`・`no-new-privileges` 未設定だった。
3. **DB・管理 UI のネットワーク未分離と不要ラベル残存**:
   - `postgres`・`neo4j`・`adminer` がリバースプロキシと同一のエッジネットワークに接続されており、`neo4j`（`/neo4j`, `/browser`）および `adminer`（`/adminer/`）に無認証の `entrypoints=web` Traefik ラベルが残存していた。
4. **サーバ固有値の Git 混入リスクと手動デプロイ**:
   - 本番 Traefik は別管理の `server-infra` 側で稼働しているにもかかわらず、アプリリポジトリ側にローカル専用コミットとして実ドメイン・内部ネットワーク名・`vite.config.ts` の `allowedHosts` が残っており、CD・`git pull` と衝突しやすかった。
5. **脆弱性対応**:
   - `Authlib` / `vite` / `cross-spawn` 更新後の再ビルド・Trivy スキャン体制が必要だった。

## 2. 決定の判断基準 (Decision Drivers)

- 外部からのソースコード・テスト API・OpenAPI スキーマ露出の根本排除
- 最小権限・最小攻撃面（非 root、`read_only: true`、`cap_drop: [ALL]`、`internal: true` ネットワーク隔離）
- GitHub リポジトリにサーバ固有値・秘密情報を残さず、CD と安全に両立させること
- 既存の `server-infra` Traefik（TLS / HTTP→HTTPS / CrowdSec / RateLimit / OAuth2 + BasicAuth）を二重管理せず再利用すること
- 既存 DB ボリューム（`postgres_data` / `neo4j_data`）を保持したまま安全に切り替えられること

## 3. 検討した選択肢 (Considered Options)

1. **選択肢 A（採用）**: 汎用テンプレート Compose（3 層分離）+ 本番マルチステージ／ハードニング + CD 案 A（GHCR push → SSH `pull && up -d`）
2. **選択肢 B**: サーバ上での `self-hosted` runner または SSH 経由 `git pull && docker compose up -d --build`
3. **選択肢 C**: アプリリポジトリにローカル専用コミットを保持し続け、本番環境固有値を Git 履歴内で管理する

## 4. 決定事項と選定理由 (Decision & Rationale)

**採用**: **選択肢 A**

### 選定理由
- **Frontend 本番配信**: `node:24-alpine`（Builder）→ `nginxinc/nginx-unprivileged:alpine`（Runtime, `uid=101`, `:8080`）のマルチステージビルドへ移行し、`frontend/nginx.conf` で SPA ルーティング（`try_files $uri $uri/ /index.html;`）・`/healthz`・セキュリティヘッダ・`/src/` / `/@fs/` / 設定ファイル / ドットファイルの明示的 `404` 遮断を行うことで、開発サーバ露出を根本解消できる。
- **Backend 本番起動**: `uv sync --frozen --no-dev` によるマルチステージビルド + `python:3.14-slim-bookworm`（`uid=10001`）+ `fastapi run` へ移行し、`APP_ENV=production` / `ENABLE_TEST_ROUTES=false` / `ENABLE_OPENAPI_DOCS=false` を明示することで、`/api/test/*` と OpenAPI エンドポイントを `404` 遮断できる。`uv run neo4j-mcp-server` の `read_only: true` 動作のため `UV_NO_SYNC=1`, `UV_OFFLINE=1`, `UV_CACHE_DIR=/tmp/uv-cache`, `HOME=/tmp` を設定し、`trace.py` 向けに `COURSE_TRACE_DIR=/tmp/trace` を設定する（`backend` の `/tmp` `tmpfs` には `noexec` を付けない）。
- **コンテナハードニング**: `frontend` / `backend` に非 root 実行、`read_only: true`、`cap_drop: [ALL]`、`security_opt: [no-new-privileges:true]`、`tmpfs`、リソース制限、ログローテーションを適用し、すべての `:rw` ソースマウントおよび `research_data` マウントを廃止する。
- **DB 隔離・管理 UI 無効化**: `postgres` / `neo4j` を `${DB_NETWORK:-db_internal}`（`internal: true`）へ隔離し、ホスト側ポートは `127.0.0.1` 限定を維持する。`neo4j` / `adminer` の無認証 Traefik ラベルを削除し、`adminer` は `profiles: ["tools"]` に限定する（`loader` も `db_internal` のみに接続し `:rw` マウントを削除）。
- **3 層分離と `server-infra` 連携**:
  1. 値差分（`EDGE_NETWORK`, `DB_NETWORK`, `DOMAIN`, `TRAEFIK_ENTRYPOINT`, `CERT_RESOLVER`, `BACKEND_IMAGE`, `FRONTEND_IMAGE`）はサーバ上の `.env` / `db/.env` のみに置く。
  2. 構造差分が必要な場合は `.gitignore` 対象の `compose.override.yaml`（または `server-infra` 側）に置く。
  3. 本番で不要になった差分（`frontend/vite.config.ts` の `allowedHosts`、`research_data` マウント）は削除する。
- **CD 案 A（GHCR + SSH）**: GitHub Actions（`CI` 成功後）で `backend` / `frontend` をビルド・Trivy スキャン・`ghcr.io`（Private）へプッシュし、SSH 経由で `docker compose pull && docker compose up -d --no-build` を実行する。`read:packages` 専用の期限付き Classic PAT（`GHCR_READ_TOKEN`）を採用し、`GITHUB_TOKEN`（`packages: write`）を SSH 先へ渡さない。
- **監査ツール**: 秘密値を一切表示せずに `.env` / `db/.env` のキー有無（`SET` / `EMPTY`）と override ファイル有無を検査する `scripts/audit_env.sh` を導入する。

## 5. 各選択肢の評価 (Pros & Cons)

### 選択肢 A: 汎用テンプレート + GHCR + SSH（採用）
- **メリット (+)**:
  - サーバ固有値・秘密情報が Git 履歴に残らない。
  - GitHub Actions 側でビルド・スキャン・タグ付け（`:sha-<7桁>`）が一元化され、切り戻しが容易。
  - `server-infra` の既存 Traefik 設定と二重管理にならない。
- **デメリット・受容するリスク (-)**:
  - `GHCR_READ_TOKEN`（Classic PAT）の有効期限管理と、GitHub Secrets / Environment の初期整備が必要。
  - `db-neo4j` / `db-postgres` / `frontend` に残存する OS・ベースイメージ由来 `CRITICAL` CVE は自動 `upgrade` せず、別途判断が必要。

### 選択肢 B: `self-hosted` runner / SSH 上での `git pull && build`（見送り）
- **メリット (+)**:
  - GHCR の認証管理が不要。
- **デメリット・見送り理由 (-)**:
  - 大学サーバ上で毎回ビルド負荷が発生し、GitHub Actions 上での事前スキャン・イメージ不変性（digest 照合）が担保しにくい。

### 選択肢 C: ローカル専用コミットで本番値を保持（見送り）
- **デメリット・見送り理由 (-)**:
  - `git pull` / CD のたびにコンフリクトしやすく、誤 `push` でドメイン・内部ネットワーク名が Git 履歴に残るリスクが高い。

## 6. 影響と結果 (Consequences)

- **良い影響 (Positive)**:
  - `frontend`（`uid=101`, `read_only`）で `/navi/` 等は `200`、`/src/*`・`/@fs/*`・`/package.json`・`/vite.config.ts` は `404`。
  - `backend`（`uid=10001`, `read_only`）で `/api/test/*`・`/api/openapi.json`・`/docs`・`/redoc` はすべて `404`。
  - Trivy スキャン（`HIGH,CRITICAL --ignore-unfixed`）で `course-navigator-backend` が `HIGH: 439 -> 31`, `CRITICAL: 11 -> 0` まで改善。
  - DB コンテナがエッジネットワークから隔離され、無認証 Traefik ラベルによる誤公開リスクが排除された。
- **留意点・トレードオフ (Negative / Neutral)**:
  - `backend/Dockerfile` の `builder`（Python 3.14.2）と `runtime`（Python 3.14.11）のパッチ差による `uv run` 警告が残っている（動作影響なし。将来的にベースタグ統一を検討）。
  - 残存 `CRITICAL` CVE（`frontend` の `brotli-libs` 1 件、`db-postgres` の `gosu` 内 Go `stdlib` 1 件、`db-neo4j` の `netty-handler` 1 件 + Debian OS 7 件）は自動更新せず、運用判断待ち。
  - `.env.sample` / `db/.env.sample` には固有値を記載せず、サーバ `.env` 側で設定する運用を守る必要がある。
- **次のアクション (Next Actions)**:
  - 大学サーバ側の `db/compose.override.yaml` 削除（完了済み）・`.env` / `db/.env` へのキー追記・DB / アプリの初回切り替え。
  - GitHub Environment `production` と Secrets（`DEPLOY_*`, `GHCR_*`）の登録、初回 CD 実行と監査手順書に沿った digest / ハードニング / `curl` 照合。

---

## 7. 参考資料 (References)

- `server-infra/security/reports/course-navigator-audit-20261229.md`（2026-12-29 本番セキュリティ再監査レポート）
- `server-infra/proxy/compose.yaml`, `server-infra/proxy/traefik.yaml`
- [ADR-0001](0001-use-traefik-and-gateway-network.md), [ADR-0023](0023-adopt-adminer-for-postgresql-web-management.md)
