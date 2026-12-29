# [ADR-0031] CI パイプライン整備・契約差分テスト導入とテストマーカー分離方針

- **ステータス**: 提案中 (Proposed)
- **起票日**: 2026-12-29
- **決定者 / 議論の場**: cyanosome
- **関連リンク**: `refactor/phase1-boundaries` (`37c2033`, `6a73757`, `dab8bab`), `.github/workflows/ci.yml`, `experiments/pyproject.toml`

---

## 1. 背景と課題 (Context & Problem Statement)

- リファクタリング開始前の `main` ブランチでは、GitHub Actions CI（`ci.yml`）の `experiments` ジョブが失敗していた。
  - 原因 1: `.gitignore` 対象の実データ（`db/loader/data/parsed/university/kansai/2026/courses_detail.json`）に依存する 4 テストが CI ランナー上で `FileNotFoundError` となっていた。
  - 原因 2: `experiments/pyproject.toml` が `course-backend` と同一の依存パッケージを重複宣言しており、`uv.lock` のない `experiments` 側で `google-adk` の解決版が揺れると `shared/llm_meter.py` の `final_payload` 判定が失敗する可能性があった。
- また、`frontend` ジョブでは `npm test` が未実行であり、Backend と Frontend の OpenAPI 契約差分テストも CI に組み込まれていなかった。
- 一方、CD（本番自動デプロイ）については研究室サーバーおよび GitHub 側の環境構成を別途確認する必要がある。

## 2. 決定の判断基準 (Decision Drivers)

- GitHub Actions のクラウドランナー（DB・LLM・Private データなし）上で全 CI ジョブが決定論的に PASS すること。
- 依存関係の二重管理（`backend` と `experiments`）と脆弱性（`Authlib`, `vite`, `cross-spawn`）を同時に解消すること。
- CD 構築へそのまま接続できる CI ゲート（品質・契約検証）を先に完成させること。

## 3. 検討した選択肢 (Considered Options)

1. **選択肢 A**: CI は DB/実データ/LLM 不要のテスト（`-m "not db and not data and not llm"`）＋ `frontend`（lint / test / build）＋ `api-contract`（OpenAPI 一致・TS ビルド検証）で完結させ、CD 用テンプレート実装は研究室サーバー確認後の引き継ぎプロンプトとして分離する。
2. **選択肢 B**: CI 上でダミーの `courses_detail.json` やコンテナ DB を毎回立ち上げて `db`/`data` テストまで常時実行する。
3. **選択肢 C**: `experiments` ジョブ自体を CI から除外する。

## 4. 決定事項と選定理由 (Decision & Rationale)

**採用**: **[選択肢 A: マーカーによるテスト境界分離 ＋ `api-contract` ジョブ導入 ＋ CD 引き継ぎ分離]**

### 選定理由
- `experiments/pyproject.toml` に `data` マーカーを追加し、実データ依存の 4 テストへ `@pytest.mark.data` を付与することで、コードの整合性検証（189 テスト）を CI で維持しつつ実データ不在による失敗を防げる。
- `experiments/pyproject.toml` の重複依存を削除して `course-backend` 依存に一元化し、`shared/llm_meter.py` の `final_payload` も堅牢化した。
- `ci.yml` に `frontend` の `npm test` と `api-contract` ジョブ（`export_openapi.py --check` + `npm run build`）を追加し、契約ずれを PR 時点で遮断できるようになった。
- セキュリティパッチとして `Authlib`（`1.8.0` → `1.10.0`）、`vite`（`8.0.16` → `8.4.6`）、`cross-spawn`（`7.0.6` → `7.1.2`）を更新した。

## 5. 各選択肢の評価 (Pros & Cons)

### 選択肢 A: マーカー分離 ＋ 契約テスト ＋ CD 引き継ぎ分離（採用）
- **メリット (+)**:
  - CI が外部シークレットや Private データなしで高速かつ安定して通過する。
  - CD 側では、DB テストはデプロイ後スモーク、`data` テストはデータ投入時、`llm` テストは手動/定期実行と役割分担できる。
- **デメリット・受容するリスク (-)**:
  - `db` / `data` / `llm` マーカー付きテストは通常の PR CI ではスキップされるため、ローカル Docker やデータ投入時の検証運用と併用する必要がある。

### 選択肢 B: CI での毎回 DB/ダミーデータ起動（見送り）
- **デメリット・見送り理由 (-)**:
  - 実行時間が大幅に増加し、著作権上の理由で Private 管理している実データの代替維持コストが高い。

### 選択肢 C: `experiments` ジョブの CI 除外（見送り）
- **デメリット・見送り理由 (-)**:
  - `experiments` と `backend/src` の間の破壊的変更を検知できなくなる。

## 6. 影響と結果 (Consequences)

- **良い影響 (Positive)**:
  - `frontend`, `backend`, `experiments`, `loader`, `docs`, `api-contract` の全 6 ジョブが自己完結で動作する CI 基盤が整った。
- **次のアクション (Next Actions)**:
  - PR 作成後に GitHub Actions 上で全 6 ジョブの通過を確認し、研究室サーバー確認後に CD 引き継ぎ要件に従って本番構成を実装する。
