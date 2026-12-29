# [ADR-0032] フロントエンドの旧疎通テスト画面群（`/test*`）の完全削除

- **ステータス**: 提案中 (Proposed)
- **起票日**: 2026-12-29
- **決定者 / 議論の場**: cyanosome
- **関連リンク**: `refactor/phase2-frontend-separation` (`1d1697d`), `frontend/src/App.tsx`

---

## 1. 背景と課題 (Context & Problem Statement)

- 開発初期（Phase 0〜疎通検証期）に作成されたテストページ群（`PostgresTest.tsx`, `Neo4jTest.tsx`, `IntegratedTest.tsx`, `AgentTest.tsx`, `McpAgentTest.tsx`, `CypherSearchTest.tsx` 等）が、`frontend/src/` の本番ルート（`/test2-1`〜`/test4-1`, `/test1`〜`/test4`）および上部ナビゲーションバーにそのまま残存していた。
- これらの画面は生 `fetch()` で `/api/test/*` を呼び出す実装であり、Phase 1 で本番環境上の `/api/test/*` を無効化したこと、および API 疎通確認が `backend/tests/` や CLI に移行済みであることから、Web アプリケーション本体に残す理由がなくなっていた。

## 2. 決定の判断基準 (Decision Drivers)

- 本番 Web コードベースの保守性向上（現在稼働中の最新コードのみを保持し、陳腐化するコードを残さない）。
- 過去の疎通テスト実装の参照可能性（必要になった場合に後から確認できること）。
- ビルド・メンテナンス対象外の不要コードを抱え込まないこと。

## 3. 検討した選択肢 (Considered Options)

1. **選択肢 A（代替として `experiments/` に入れる）**: 旧テスト画面群の `.tsx` / `.ts` ファイルを `experiments/` 配下へディレクトリ移動してアーカイブ保管する。
2. **選択肢 B（`experiments/` に入れて Docker Image で焼く）**: `experiments/` 側に移した上で、単独起動できる Vite 環境や Docker Image を用意する。
3. **選択肢 C（すべて削除する）**: `frontend/src/` から旧テスト画面群・フック・スタイル・未使用アセット（`hero.png`）を完全に削除する。

## 4. 決定事項と選定理由 (Decision & Rationale)

**採用**: **[選択肢 C: すべて削除する]**

### 選定理由
- 過去の疎通テスト実装や画面構成を確認したい場合は **GitHub のコミット履歴（Git history）からいつでも辿って参照・復元できる** ため、リポジトリの HEAD 上に死んだコードや別枠の実験イメージを残す必要がない。
- 選択肢 A・B はリポジトリ内にビルドされない（または二重管理が必要な）陳腐化コードを抱え続けることになり、依存更新時の負債となるため見送った。

## 5. 各選択肢の評価 (Pros & Cons)

### 選択肢 C: すべて削除する（採用）
- **メリット (+)**:
  - `frontend/src/` が現在稼働中のコードのみに純化され、保守・型検査・バンドルの見通しが大幅に改善される。
  - GitHub 履歴により過去の経緯は完全に保全される。
- **デメリット・受容するリスク (-)**:
  - ブラウザ上の簡易 UI から `/test*` エンドポイントを手動叩きする導線はなくなる（必要時は Swagger UI（開発環境）または `backend/tests/` / `curl` を使用する）。

### 選択肢 A: 代替として `experiments/` にファイル保管（見送り）
- **デメリット・見送り理由 (-)**:
  - TypeScript の型チェックや依存パッケージの更新対象から外れた死蔵コードが残り、かえって混乱の元になる。

### 選択肢 B: `experiments/` に入れて Docker Image で焼く（見送り）
- **デメリット・見送り理由 (-)**:
  - すでに Backend pytest へ移行済みの旧疎通テストのために、フロントエンドのビルド環境・Docker Image を別途維持するのは過剰なコストとなる。

## 6. 影響と結果 (Consequences)

- **良い影響 (Positive)**:
  - 計 10 ファイル（2,609 行）の旧テスト用コンポーネント・フック・スタイル・画像が削除され、本番 UI と完全に切り離された。
- **次のアクション (Next Actions)**:
  - `refactor/phase2-frontend-separation` の PR レビュー・マージを通じて確定する。
