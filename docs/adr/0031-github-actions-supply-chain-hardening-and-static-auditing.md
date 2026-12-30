# [ADR-0031] GitHub Actions のサプライチェーン対策・フル SHA 固定・静的監査ゲート導入

- **ステータス**: 承認済 (Accepted)
- **起票日**: 2026-12-30
- **決定者 / 議論の場**: 開発主導者（初回 CD 実行エラーおよびサプライチェーン監査対応）
- **関連リンク**: [ADR-0030](0030-production-container-hardening-and-cd-architecture.md), `.github/workflows/ci.yml`, `.github/workflows/deploy.yml`, `.github/dependabot.yml`

---

## 1. 背景と課題 (Context & Problem Statement)

1. **初回 CD 実行時の失敗**:
   - `.github/workflows/deploy.yml` の `aquasecurity/trivy-action@0.28.0` が、`v` プレフィックス欠落のため `Unable to resolve action` で失敗した。
2. **サプライチェーン侵害の教訓**:
   - 2026-03-19 に `aquasecurity/trivy-action` 等がサプライチェーン侵害を受け、バージョンタグが強制プッシュで差し替えられシークレット窃取ペイロードが仕込まれるインシデントが発生している。
   - `server-infra` 側の Trivy イメージスキャンは「ビルド済み成果物の中身」を検査するものであり、**「ビルドする工場（`.github/workflows/*.yml` やサードパーティ Action）」は守備範囲外**だった。
3. **既存ワークフローの監査で見つかった課題**:
   - `ci.yml` / `deploy.yml` の全 8 種類の `uses:` が mutable タグ参照のまま。
   - `deploy.yml` がトップレベルで `permissions: packages: write` を持ち、`deploy` ジョブにも不要な権限が渡っていた。
   - `ci.yml` にトップレベル `permissions:` が未定義。
   - `actions/checkout` に `persist-credentials: false` が未指定。
   - `deploy.yml` の `run:` 内に `${{ ... }}` 直接展開が残っていた。
   - ワークフローの静的監査（`actionlint` / `zizmor`）および依存・Action の定期更新（`Dependabot`）が未導入だった。

## 2. 決定の判断基準 (Decision Drivers)

- サードパーティ Action のタグ差し替え・侵害によるシークレット窃取・イメージ改ざんの防止
- 最小権限原則（ジョブ単位の `permissions` 分離・`persist-credentials: false`・`workflow_run` 実行条件の厳格化）
- PR 段階でワークフローの構文・シェルスクリプト・セキュリティリスクを自動ブロックできること
- 更新漏れを防ぎつつ、公開直後の悪意あるリリースを踏みにくい定期更新運用

## 3. 検討した選択肢 (Considered Options)

1. **選択肢 A（採用）**: サードパーティ Scanner Action を廃止し、公式コンテナ（`trivy` / `actionlint` / `zizmor`）の `@sha256` ダイジェスト固定 + 全 `uses:` の 40 桁 SHA 固定 + `Dependabot`（`cooldown: 7d`）を導入
2. **選択肢 B**: `aquasecurity/trivy-action` を最新タグ（`v0.36.0` 等）へ修正して利用継続
3. **選択肢 C**: `actionlint` / `zizmor` を GitHub Actions から都度バイナリインストールして実行

## 4. 決定事項と選定理由 (Decision & Rationale)

**採用**: **選択肢 A**

### 選定理由
1. **公式コンテナ `@sha256` ダイジェスト固定（`docker run` 直接実行）**:
   - `aquasec/trivy@sha256:6c905f47039ccead7e05e9c452b9a880e02d5a410d7eb6b70fa71fd9f7f54a36`
   - `rhysd/actionlint@sha256:b1934ee5f1c509618f2508e6eb47ee0d3520686341fec936f3b79331f9315667`（`actionlint 1.7.12`、**`shellcheck 0.11.0` 同梱** を確認済み）
   - `ghcr.io/zizmorcore/zizmor@sha256:7f345fd799c6c70a228d2e32e36cd5cf679fd622bc4431bc9cd8a8c02cda27c3`（`zizmor 1.34.0`）
   - ワークスペースは原則 read-only（`-v "${GITHUB_WORKSPACE}:/repo:ro"`）でマウントし、`trivy` 出力は標準出力リダイレクトで書き込むことで権限トラブルと変更リスクを避ける。
2. **全 8 種類の `uses:` を実コミット 40 桁 SHA でピン留め**:
   - `git ls-remote` で annotated tag の `^{}` 解決後の実コミット SHA（例: `astral-sh/setup-uv@v3` → `caf0cab7a618c569241d31dcd442f54681755d39`）を確認し、`# vX` コメントを併記。
3. **最小権限・実行境界の厳格化**:
   - `ci.yml`: トップレベル `permissions: contents: read`、全 `actions/checkout` に `persist-credentials: false`。
   - `deploy.yml`: トップレベル `permissions: {}`、`build-and-scan` のみ `contents: read` / `packages: write`、`deploy` は `permissions: {}`（専用 PAT `GHCR_READ_TOKEN` を使うため `GITHUB_TOKEN` 権限不要）。
   - `deploy.yml` の `workflow_run` は `if:` で `event == 'push'`, `head_branch == 'main'`, `head_repository.full_name == github.repository`, `conclusion == 'success'` を強制（フォーク PR 由来コードを `DEPLOY_SSH_KEY` が参照できる文脈で実行させない）。
   - `meta`・Trivy・push ステップの `${{ ... }}` 直接展開を `env:` 経由化し、`shellcheck` の `SC2129` も解消。
4. **オフライン静的監査ゲート（`ci.yml` の `workflows` ジョブ）**:
   - `actionlint`（`shellcheck` 含む）と `zizmor --no-online-audits --persona=regular --min-severity medium .github/workflows` を初期からゲート化（FAIL させる）。
   - オンライン監査が必要な場合は不安定化を避けるため定期実行（`schedule`）等に分離する。
   - やむを得ず `# zizmor: ignore[...]` や `.github/zizmor.yml` で抑止する場合は、**理由コメントの記載とレビュー承認を必須** とする。今回抑止したのは `deploy.yml` の `workflow_run`（`dangerous-triggers`）1 件のみ。
5. **Dependabot の導入（`.github/dependabot.yml`）**:
   - 対象: `github-actions`, `docker`（`/backend`, `/frontend`, `/db/postgres`, `/db/neo4j`）, `npm`（`/frontend`）, `uv`（`/backend`, `/db/loader`）。
   - 通常更新は `weekly` + `cooldown: default-days: 7` + `groups`（minor/patch まとめ）。セキュリティ更新 PR には cooldown を適用せず即時作成させる。
   - 初期は自動マージせず、CI（テスト・`actionlint`・`zizmor`）通過後に人間が SHA とタグコメントの整合を確認してマージする。
6. **スコープ分離**:
   - `ci.yml` の `frontend` ジョブにある `npm test` 重複実行は本変更に含めず、別コミット／別 PR で分離する。

## 5. 各選択肢の評価 (Pros & Cons)

### 選択肢 A: 公式コンテナ `@sha256` 固定 + フル SHA 固定 + Dependabot（採用）
- **メリット (+)**:
  - サードパーティ Action のタグ差し替えリスクを構造的に排除できる。
  - ローカル検証と CI 実行の完全一致（`docker run` コマンドをそのまま再現可能）。
  - `actionlint` + `shellcheck` + `zizmor` により、今後の PR で同種ミスを自動検知できる。
- **デメリット・受容するリスク (-)**:
  - `run:` 内の `docker run ...@sha256:...` は Dependabot の自動更新対象外のため、定期監査（四半期ごと等）で手動更新が必要。

### 選択肢 B: `trivy-action` タグ修正のみ（見送り）
- **デメリット・見送り理由 (-)**:
  - 2026-03 のタグ差し替え侵害と同型の再発リスクが残り、`ci.yml` 側の権限・SHA 固定・監査欠如も解消されない。

### 選択肢 C: バイナリの都度インストール（見送り）
- **デメリット・見送り理由 (-)**:
  - 取得元検証スクリプトが増え、コンテナ digest 固定に比べて実行環境の一貫性・保守性が劣る。

## 6. 影響と結果 (Consequences)

- **良い影響 (Positive)**:
  - `actionlint`（`shellcheck 0.11.0` 含む）: 指摘 **0 件**。
  - `zizmor 1.34.0`（`--no-online-audits --persona=regular --min-severity medium`）: **No findings to report (1 ignored, 14 suppressed)**。
  - `deploy.yml` の `workflow_run` 条件厳格化により、PR・フォーク由来の `CI` で自動 CD が発火しなくなった（手動実行は `workflow_dispatch` で継続可能）。
- **留意点・トレードオフ (Negative / Neutral)**:
  - `run:` 内の `@sha256` ダイジェスト（`trivy` / `actionlint` / `zizmor`）は Dependabot が自動更新しないため、ワークフローコメントと運用手順書に従い定期更新する。
- **次のアクション (Next Actions)**:
  - GitHub リポジトリ Settings の手動対応:
    - `Settings → Actions → General → Workflow permissions` を `Read repository contents and packages permissions` に設定。
    - `Settings → Actions → General → Actions permissions` で `Allow select actions and reusable workflows` を有効化（許可元: `actions/*`, `docker/*`, `astral-sh/*`, `appleboy/ssh-action@*`）。
    - 利用可能な場合、`Require actions to be pinned to a full-length commit SHA` を有効化。
    - `Settings → Environments → production` の許可ブランチを `main` に制限。
    - `Settings → Code security` で Dependabot alerts / security updates を有効化。

---

## 7. 参考資料 (References)

- `zizmor` ドキュメント（https://docs.zizmor.sh/）
- `actionlint`（https://github.com/rhysd/actionlint）
- 2026-03-19 `aquasecurity/trivy-action` サプライチェーン侵害インシデント
- [ADR-0030](0030-production-container-hardening-and-cd-architecture.md)
