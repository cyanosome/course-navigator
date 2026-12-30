# [ADR-0033] V30 等変種・研究 UI と開発用コードの分離、およびルート導線への `NaviApp` 配置

- **ステータス**: 提案中 (Proposed)
- **起票日**: 2026-12-29
- **決定者 / 議論の場**: cyanosome
- **関連リンク**: `refactor/phase2-frontend-separation` (`9e0103d`, `1b942ec`), `frontend/src/App.tsx`, `frontend/src/components/navi/NaviApp.tsx`, `frontend/src/dev/`

---

## 1. 背景と課題 (Context & Problem Statement)

- これまでのフロントエンドは `/` が仮の `WelcomeScreen` であり、本体である `NaviApp` が `/navi/*` に置かれていたため、一般利用者が `/` から直接履修支援機能を利用できなかった。
- また、被験者実験（Study 1 等）向けの `StudyGate` / `StudyStartScreen` / `StudyEndScreen` や、`V00`〜`V31`（特に `V30` 診断のみ・`V31` 診断＋対話）の変種表・開発用疑似セッション（`devResearch.ts`）・架空フィクスチャ（`fixture*.ts` 5 ファイル）が `frontend/src/navi/` と `frontend/src/components/navi/` に混在していた。
- その結果、通常ビルドのメインチャンクが 503 kB を超え、本番コードと開発用/研究用コードの境界も把握しづらい状態になっていた。

## 2. 決定の判断基準 (Decision Drivers)

- 一般学生向けのプロダクト導線（`/`）を最優先とし、デフォルト UX は `NaviLayout`（検索・時間割の標準構成）とすること。
- 既存のブックマークや被験者配布 URL（`/navi/*`, `/s/:token`）を壊さないこと。
- 開発専用フィクスチャおよび `V00`〜`V31` の静的定義コピーを本番バンドルから物理的・論理的に分離すること。

## 3. 検討した選択肢 (Considered Options)

1. **選択肢 A**: `NaviApp`（既定 `NaviLayout`）を `/` に配置し、`/navi/*` → `/*` および `/s/:token` → `/study/s/:token` の互換リダイレクトを維持する。研究 UI は `React.lazy` でチャンク分離し、`devResearch.ts`・`fixture*.ts` は `frontend/src/dev/` へ移動して `import.meta.env.DEV` ガード下の動的 `import()` 経由のみで読み込む。
2. **選択肢 B**: 研究 UI や `V00`〜`V31` 関連コードをすべて別リポジトリまたは別 SPA アプリへ即時分離する。
3. **選択肢 C**: `App.tsx` のルーティングだけ変更し、ファイル配置やチャンク分割は行わない。

## 4. 決定事項と選定理由 (Decision & Rationale)

**採用**: **[選択肢 A: ルート配置 ＋ 互換リダイレクト ＋ `React.lazy` & `src/dev/` フラグ分離]**

### 選定理由
- `NaviApp` を `/` へ移し、`state.ts`・`history.ts`・`views.ts`・`NaviLayout.tsx` 等の内部遷移を `/` 基準へ統一することで、一般利用者がそのまま本番導線を使える。
- `LegacyNaviRedirect` と `StudyLinkRedirect` により、従来の `/navi/*` や `/s/:token` の URL もすべて新導線へシームレスに遷移できる。
- `StudyGate` / `StudyStartScreen` / `StudyEndScreen` を `React.lazy` + `Suspense` 化したことで、通常ユーザーは研究用画面チャンクを読み込まず、メインバンドルサイズも 439.20 kB へ削減された（500 kB 警告も解消）。
- `devResearch.ts`（`V00`〜`V31` 表と `dev-a1`〜`dev-d4` 疑似 API）と `fixture*.ts` を `frontend/src/dev/` へ移し、`ask.ts` / `dataSource.ts` / `diagnose.ts` / `research.ts` からのみ `import.meta.env.DEV`（および `VITE_NAVI_DATA=fixture` / `dev-` トークン）フラグ分岐で動的 `import()` することで、本番ビルド成果物（`dist/assets/*.js`）への混入を確実に防止できる。

## 5. 各選択肢の評価 (Pros & Cons)

### 選択肢 A: ルート配置 ＋ 互換リダイレクト ＋ 動的/フラグ分離（採用）
- **メリット (+)**:
  - 研究運用（`research` フロー・`/study/s/:token`）の互換性を保ったまま、通常プロダクトの導線とバンドル品質を即座に改善できる。
  - `src/dev/` へのディレクトリ分離により、開発専用コードの範囲が一目で分かる。
- **デメリット・受容するリスク (-)**:
  - `StudyEndScreen.tsx` の一部で `FIXTURE_STUDY_CONFIG` を参照している箇所が残るため、研究仕様の本番データ化を後続で整理する余地がある。

### 選択肢 B: 別 SPA / 別リポジトリへの即時分離（見送り）
- **デメリット・見送り理由 (-)**:
  - Study 1 等の運用が継続中であり、Phase 2 時点で認証・状態共有まで作り直すコストが高い。

### 選択肢 C: ルーティング変更のみ（見送り）
- **デメリット・見送り理由 (-)**:
  - 開発専用フィクスチャと研究画面が通常コードと混在したままとなり、Phase 2 の目的である構造整理が不十分になる。

## 6. 影響と結果 (Consequences)

- **良い影響 (Positive)**:
  - `/` で即座に Course Navigator（`NaviLayout`）が起動し、ルートパス生成の単体テスト（`naviPaths.test.ts`）を含む 13/13 のテストとビルドが通過した。
  - 本番バンドルから `dev-a1` / `fixtureAsk` 等の開発用コードが除外されていることを検証できた。
- **次のアクション (Next Actions)**:
  - Phase 3 以降で Backend のマルチ大学抽象化と並行し、`research` エンドポイントおよび研究画面の本番構成を必要に応じて再設計する。
