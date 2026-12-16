# Stage 6 (`exp_constraints`): 駒澤 GMS 制度制約自己推論 評価サマリ

> **モード**: `--smoke-sample`（代表シナリオによる実機システム疎通確認）

- モデル: `gemini-3.8-flash` / temperature: `0.2` / 対象学科: `GM`（駒澤 GMS）
- エラー記録数: **0** 件

## 条件別比較（C0 Baseline vs C1 Proposed）
| Condition | N | DecisionAcc | NumericAcc | ToolUsed | SummarizeUsed | RiskAnnotatedOK | RefusedRate | UnverifiedSum | Avg LLM |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| C0_baseline_restricted | 4 | 0.000 | 0.333 | 0.000 | 0.000 | 0.250 | 1.000 | 0 | 1.50 |
| C1_proposed_constraint_reasoning | 4 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 0.000 | 0 | 7.25 |

## McNemar 正確検定（`C1` 対 `C0` ペア比較）
| Metric | Pairs | C1のみ正答 | C0のみ正答 | 両者正答 | 両者不正答 | p (McNemar exact) |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| decision_ok | 4 | 4 | 0 | 0 | 0 | 0.12500 |
| risk_properly_annotated | 4 | 3 | 0 | 1 | 0 | 0.25000 |
