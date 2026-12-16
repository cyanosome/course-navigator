# Stage 4: `exp_b_qual`（定性実験 B: ブラインド比較アンケート配布・集計 ＆ 定量統合）

`exp_a_quant` の SHA-256 検証済み E2E 出力（`eval_results.jsonl`）から、手法名（`A1〜A4`）を完全に匿名化したスタンドアロン HTML / ZIP アンケートキットを生成し、複数名の人間評価者から回収した JSON 回答を集計して **定量評価（実験 A）と人間選好（実験 B）の一致・乖離** を分析するステージです（[ROADMAP.md](../ROADMAP.md) 参照）。

## ファイル構成

- `methodology.md`: 定性実験 B の方法書（ブラインド設計・層化抽出・5段階納得度/順位・Kendall's $W$・定量指標との Spearman 相関分析）
- `runbook_template.md`: `--run-id` ごとに `runs/<run_id>/runbook.md` へコピーされる実施記録テンプレート
- `survey_kit.py`: 上流 `exp_a_quant` からの設問抽出・ブラインド鍵隔離 HTML/ZIP キット生成、および疎通確認用の模擬 LLM 評価者生成（`simulate_llm_raters_smoke`）
- `aggregator.py`: 回収 JSON の復号集計・カテゴリ別分析・ペアワイズ勝率・Kendall's $W$・対応あり Wilcoxon 検定・定量/定性統合比較レポート出力
- `runner.py`: Stage 4 CLI（`--run-id`, `--action build|aggregate|smoke`, `--exp-a-run`, `--per-category`, `--simulate-llm-raters`, `--promote`）
- `tests/test_exp_b_qual.py`: キット生成・ブラインド鍵非漏洩・ZIP 構造・集計・Quant-vs-Qual 統合・CLI フローの単体テスト
