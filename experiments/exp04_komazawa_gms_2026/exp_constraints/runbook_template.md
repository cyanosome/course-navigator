# 制度制約自己推論 (`exp_constraints`) 実施手順書 ＆ 実行ログテンプレート

## 実験メタデータ
- **実施者**: `（記入）`
- **評価対象モデル / Temperature**: `gemini-3.8-flash` / `0.2`
- **対象学科コード**: `GM`（駒澤大学 GMS 学部 2026）

## 実行手順チェックリスト

- [ ] **Step 6-0**: 実機 E2E 疎通確認（`--smoke-sample`, 4 問 × 2 条件 = 8 ラン）
  ```bash
  python -m experiments.exp04_komazawa_gms_2026.exp_constraints.runner \
    --run-id smoke_01 --data-dir /tmp/komazawa_data --smoke-sample --generate-smoke-queries --budget 120
  ```
  > 実施記録: （例: YYYY-MM-DD 実行。C0/C1 計 8 ラン完走、`reports/constraints_summary.md` 確認）

- [ ] **Step 6-1**: 本番 20 問テスト実行（20 問 × 2 条件 = 40 ラン）＆ Promote
  ```bash
  python -m experiments.exp04_komazawa_gms_2026.exp_constraints.runner \
    --run-id run_01 --data-dir /tmp/komazawa_data --limit 20 --budget 600 --resume --promote
  ```
  > 実施記録: （例: YYYY-MM-DD 実行。`C0` vs `C1`: DecisionAcc `...` vs `...`、RiskAnnotatedOK `...` vs `...`、`promoted.json` 確定）
