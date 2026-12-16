# 定量実験 A (`exp_a_quant`) 実施手順書 ＆ 実行ログテンプレート

## 実験メタデータ
- **実施者**: `（記入）`
- **評価対象モデル / Temperature**: `gemini-3.8-flash` / `0.2`
- **上流 GT 参照元**: `cat1_gt:<run_id>` / `cat2_4_gt:<run_id>`

## 実行手順チェックリスト

- [ ] **Step 3-0**: LLM サンプルクエリによる実機 E2E 疎通確認（`--smoke-sample`）
  ```bash
  python -m experiments.exp04_komazawa_gms_2026.exp_a_quant.runner \
    --run-id smoke_01 --smoke-sample --conditions A1,A2,A3,A4 --budget 120
  ```
  > 実施記録: （例: YYYY-MM-DD 実行。A1〜A4 × 5問 = 20件エラー0、ツール呼出・グラウンディング正常確認 → `reports/eval_summary.md`）

- [ ] **Step 3-1**: 100 問＋サニティ 5 問の本番 E2E 実行（400+20 ラン）
  ```bash
  python -m experiments.exp04_komazawa_gms_2026.exp_a_quant.runner \
    --run-id run_01 --conditions A1,A2,A3,A4 --budget 3500 --per-run-cap 8 --resume
  ```
  > 実施記録: （例: YYYY-MM-DD 実行。消費 LLM コール数 XXX / 3500、エラー件数 X 件）

- [ ] **Step 3-2**: Post-hoc Blind Hole-Filling 確認・追判定（`Judged@10 < 1.0` の場合）
  > 実施記録: （例: 未判定 XX 件を `outputs/hole_filling.html` にて盲検追判定後、`--re-score` で `Judged@10 = 1.000, Residual@10 = 0.000` 達成）

- [ ] **Step 3-3**: LOU 監査・統計検定サマリ確認 ＆ Promote
  ```bash
  python -m experiments.exp04_komazawa_gms_2026.exp_a_quant.runner --run-id run_01 --re-score --promote
  ```
  > 実施記録: （例: `A4 vs A1/A2/A3` 全体 nDCG@10 = `...`、LOU 変動率 `X.X%`、`promoted.json` 確定）
