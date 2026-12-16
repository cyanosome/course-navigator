# Cat 1 Ground Truth 構築 実施手順書 ＆ 実行ログテンプレート

> 本ファイルは `methodology.md` に基づいて実際に実験作業を行った際の**実施記録用テンプレート**です。
> 各ステップ完了後、直下の `> 実施記録:` ブロックに使用したモデル（API / GUI）、日時、出力パス、実測数値をそのまま追記してください。

---

## 実験メタデータ
- **実施者（主担当 / 副担当）**: `（記入）`
- **評価対象エージェント使用モデル**: `gemini-3.8-flash`（例）
- **対象コーパススナップショット**: `153 非ゼミ :Subject / 248 一般 :Course`（7 `:Seminar` ステージ除外）

---

## Phase 0: コーパス確定 ＆ 独立クエリ準備

- [ ] **Step 0-1**: 153 `:Subject` 統一シラバスカード・スナップショット生成
  ```bash
  python -m experiments.exp04_komazawa_gms_2026.cat1_gt.subject_catalog
  ```
  > 実施記録: （例: YYYY-MM-DD 実行。`outputs/subject_catalog.json` に 153 非ゼミ `:Subject` / 248 一般 `:Course` を出力確認）

- [ ] **Step 0-2**: 異系列 LLM（シラバス非開示）による Cat 1 25 問クエリ生成（`prompts/query_gen_cross_family.md`）
  > 実施記録: （例: YYYY-MM-DD、GUI にて `model = claude-3-7-sonnet`（Web 版、シラバス一覧非開示）を使用して 25 問＋言い換え案を生成。人手監査・表現調整のうえ `outputs/queries.json` として確定）

- [ ] **Step 0-3**: クエリ事前観点（Nuggets メモ）確認・Pre-Pooling Seeding HTML 生成
  ```bash
  python -m experiments.exp04_komazawa_gms_2026.cat1_gt.query_pack --validate outputs/queries.json --build-pre-seed-html
  ```
  > 実施記録: （例: YYYY-MM-DD、`outputs/cat1_pre_seeding.html` を生成）

---

## Phase 2: 非循環 Multi-System Blind Pooling

- [ ] **Step 2-1**: 人間の事前直観想起（Pre-Pooling Human Intuition Seeding）
  - 検索結果を一切見ずに `outputs/cat1_pre_seeding.html` で各問 2〜5 件の中核科目を登録 → `outputs/pre_seeds.json` 保存。
  > 実施記録: （例: YYYY-MM-DD、主担当が全 25 問に対し平均 X.X 件の事前シードを登録）

- [ ] **Step 2-2**: 評価対象 4 システム（`A1〜A4`）＋ 独立 BM25 / 言い換え拡張の候補収集
  > 実施記録: （例: YYYY-MM-DD、BM25 Top-15 + 言い換え Top-10 + A1〜A4 Top-15 を `:Subject` 正規化して収集）

- [ ] **Step 2-3**: 異系列 LLM による 22 科目 × 7 バッチ × 2 パス事前スクリーニング
  - API 自動実行または Web GUI 用バッチファイル（`outputs/screening_batches_2pass.json`）を使用。
  > 実施記録: （例: YYYY-MM-DD、GUI / API にて `model = ...` を使用し 2 パス計 350 バッチを処理、結果を `outputs/llm_screening_results.json` に保存）

- [ ] **Step 2-4**: プール統合・ダミー注入・完全盲検 HTML 生成
  ```bash
  python -m experiments.exp04_komazawa_gms_2026.cat1_gt.pooling --build-blind-html
  ```
  > 実施記録: （例: YYYY-MM-DD、プール合計 XXX ペア［平均 XX.X 科目/問］＋ダミー XX 件を混入し、`outputs/cat1_blind_annotation.html` を生成）

---

## Phase 3 & 4: 盲検人手アノテーション ＆ IRR 計測

- [ ] **Step 3-1**: 主担当による盲検 3 段階（`0/1/2`）アノテーション完了 → `outputs/annotations_rater1.json`
  > 実施記録: （例: YYYY-MM-DD、所要時間 X.X 時間。ダミー誤陽性率 X.X%）

- [ ] **Step 3-2**: 副担当による独立アノテーション（全問または最低 10 問）→ `outputs/annotations_rater2.json`
  > 実施記録: （例: YYYY-MM-DD、対象 XX 問・XXX ペア実施）

- [ ] **Step 4-1**: IRR（$P_o$, Cohen's $\kappa$, Gwet's $AC_1 / AC_2$）算出 ＆ 合意形成
  ```bash
  python -m experiments.exp04_komazawa_gms_2026.cat1_gt.irr_metrics --rater1 outputs/annotations_rater1.json --rater2 outputs/annotations_rater2.json
  ```
  > 実施記録: （例: $P_o = ...$, 重み付き $\kappa = ...$, Gwet's $AC_1 = ...$, $AC_2 = ...$。不一致 XX 件を協議し `outputs/gt_final.json` を確定）

---

## Phase 5: 事後監査（LOU・Post-hoc Blind Hole-Filling）

- [ ] **Step 5-1**: Leave-One-Out (LOU) 監査実行
  > 実施記録: （例: `A4_hybrid_graphrag_mcp` 単独供給分除外時の Kendall's $\tau = ...$, スコア変動率 = `X.X%` → `reports/lou_audit.md`）

- [ ] **Step 5-2**: Post-hoc Blind Hole-Filling 実行（`Judged@10 = 1.0`, `Residual@10 = 0.0` 確認）
  > 実施記録: （例: 初回評価で未判定 XX ペアを検出し追判定完了。全システム `Judged@10 = 1.000`, `Residual@10 = 0.000`）
