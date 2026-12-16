# Cat 2・3・4 Ground Truth 構築 実施手順書 ＆ 実行ログテンプレート

## 実験メタデータ
- **実施者**: `（記入）`
- **対象 DB**: `cn-eval-pgvector` / `cn-eval-neo4j`（248 一般 `:Course` / 153 非ゼミ `:Subject`）

## Phase 1: Cat 2・3・4 決定論的生成 ＆ 監査

- [ ] **Step 1-1**: 初期生成 ＆ Live DB SQL/Cypher 2 系統突合検証
  ```bash
  python -m experiments.exp04_komazawa_gms_2026.cat2_4_gt.pipeline --run-id <run_id> --verify-live-db
  ```
  > 実施記録: （例: YYYY-MM-DD 実行。Cat 2 25/25 問で SQL == Cypher 一致率 100% 確認 → `reports/db_parity_report.md`）

- [ ] **Step 1-2**: Cat 3 1 次シラバス暗黙前提監査（`outputs/cat3_implicit_prereq_audit.html`）
  > 実施記録: （例: YYYY-MM-DD、全 25 問の周辺シラバスを監査し、補正有無を `outputs/cat3_overrides.json` に確定）

- [ ] **Step 1-3**: Cat 4-B（内容類似代替 10 問）盲検アノテーション（`outputs/cat4b_blind_annotation.html`）
  > 実施記録: （例: YYYY-MM-DD、適格残余集合内候補を盲検 `0/1/2` 判定し `outputs/cat4b_annotations.json` を出力）

- [ ] **Step 1-4**: 最終統合 ＆ Promote
  ```bash
  python -m experiments.exp04_komazawa_gms_2026.cat2_4_gt.pipeline --run-id <run_id> --finalize --promote
  ```
  > 実施記録: （例: YYYY-MM-DD、`outputs/gt_cat2_4.json`［75問＋サニティ5問］を確定し `promoted.json` へ昇格）
