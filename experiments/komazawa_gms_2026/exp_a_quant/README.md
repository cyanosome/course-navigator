# Stage 3: `exp_a_quant`（定量実験 A: A1〜A4 × 100問 E2E 比較）

Stage 1 (`cat1_gt`) および Stage 2 (`cat2_4_gt`) の SHA-256 検証済み GT に対し、4 条件直交 Agent（`A1_pure_graph_mcp`, `A2_pure_vector_tool`, `A3_vector_metadata_tool`, `A4_hybrid_graphrag_mcp`）を実行・評価・監査するディレクトリです。

## ファイル構成

- `methodology.md`: 定量実験 A の方法書（4条件直交設計・評価粒度・不完全判定指標・統計検定・LOU/Hole-Filling）
- `runbook_template.md`: `--run-id` ごとに `runs/<run_id>/runbook.md` へコピーされる実施記録テンプレート
- `benchmark_loader.py`: 上流 `cat1_gt` / `cat2_4_gt` のハッシュ検証付き 100問＋サニティ 5問統合、および疎通テスト用 LLM サンプルクエリ管理
- `metrics.py`: `:Subject` 重複排除（Cat 1/3/4）、`:Course` 精密属性（Cat 2）、`condensed nDCG'@10`、`Judged@10`、`Residual@10`、`seminar_violation_rate`
- `stats_and_audit.py`: 対応あり t 検定・Wilcoxon・Cohen's $d_z$・Bootstrap 95% CI、Hole-Filling 抽出、LOU 監査
- `runner.py`: E2E 実行 CLI（`--run-id`, `--smoke-sample`, `--resume`, `--re-score`, `--promote`）
- `tests/test_exp_a_quant.py`: 単体テスト一式
