# 定性実験 B (`exp_b_qual`) 実施手順書 ＆ 実行ログテンプレート

## 実験メタデータ
- **実施者**: `（記入）`
- **上流 `exp_a_quant` Run ID / SHA-256**: `（自動記録: run_manifest.json 参照）`
- **抽出対象**: `全 100 問 / 各カテゴリ N 問（計 XX 問）`
- **評価者一覧（匿名化後ID）**: `（例: rater_01, rater_02, rater_03）`

## 実行手順チェックリスト

- [ ] **Step 4-0**: `exp_a_quant` の疎通ラン（`smoke_01`）を用いたブラインド HTML/ZIP 生成 ＆ LLM 模擬疎通確認
  ```bash
  python -m experiments.exp04_komazawa_gms_2026.exp_b_qual.runner \
    --run-id smoke_01 --exp-a-run smoke_01 --action smoke --simulate-llm-raters 2
  ```
  > 実施記録: （例: YYYY-MM-DD 実行。ZIP に `blind_key.json` 非同梱を確認、模擬 LLM 評価 JSON × 2 で集計・Spearman 相関出力まで疎通完了）

- [ ] **Step 4-1**: 本番配布用アンケートキット（HTML / ZIP）の生成
  ```bash
  python -m experiments.exp04_komazawa_gms_2026.exp_b_qual.runner \
    --run-id run_01 --action build --per-category 10 --seed 20261216
  ```
  > 実施記録: （例: YYYY-MM-DD 生成。上流 `exp_a_quant:run_01` SHA-256 検証済み。対象設問数 XX 問、`outputs/exp_b_survey_kit.zip` 作成）

- [ ] **Step 4-2**: アンケート配布 ＆ 回収 JSON 格納
  - 配布物: `outputs/exp_b_survey_kit.zip` のみを配布（`internal/blind_key.json` は絶対に共有しない）
  - 回収先: `runs/run_01/inputs/responses/` へ回収した `exp_b_response_*.json` を配置
  > 実施記録: （例: 評価者 X 名へ配布し、X 件の JSON を回収完了）

- [ ] **Step 4-3**: 集計・統計検定・定量結果との統合分析 ＆ Promote
  ```bash
  python -m experiments.exp04_komazawa_gms_2026.exp_b_qual.runner \
    --run-id run_01 --action aggregate --promote
  ```
  > 実施記録: （例: Kendall's W = `...`、`A4` 1位勝率 `XX.X%`、定量 `nDCG@10` vs 人間納得度の Spearman ρ = `...`、`promoted.json` 確定）
