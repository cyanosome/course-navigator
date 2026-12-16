# Stage 5: `exp_c_notebooklm`（NotebookLM 比較実験：`c-a` 定量 / `c-b` 定性）

確定済み GT（`cat1_gt/promoted.json` + `cat2_4_gt/promoted.json`）から **カテゴリごとに 3 問ずつ抽出した計 12 問** を用い、汎用ドキュメント RAG ツール（Google NotebookLM）と本システム（Course Navigator: `A4_hybrid_graphrag_mcp` 等）を **定量（`c_a_quant`）と定性（`c_b_qual`）の両面**から比較するステージです（[ROADMAP.md](../ROADMAP.md) 参照）。

## 12 問設計の根拠

1. **人手操作ボトルネック**: NotebookLM は Web UI 上で 1 問ずつ投入・回答取得を行う必要があり、100 問全件の手動回収は現実的でないため各カテゴリ代表 3 問 × 4 カテゴリ＝**12 問**に絞ります。
2. **本質的な非再現性（ブラックボックス性）**: NotebookLM は内部検索手法・チャンク分割・プロンプト・ベースモデルバージョンを固定できないため再現性実験は原理的に不可能です。そのため **「背景・動機付けおよび実践的限界を示す比較実験」** として位置づけ、システム名を伏せた同一 12 問スライスで比較します。

## ファイル構成

- `methodology.md`: 実験 C の方法書（12 問層化抽出・自由記述からの科目コード/名称抽出とハルシネーション定義・定量/定性評価プロトコル・妥当性への脅威）
- `runbook_template.md`: `--run-id` ごとに `runs/<run_id>/runbook.md` へコピーされる実施記録テンプレート
- `sample_12.py`: 上流 GT の SHA-256 検証付き 12 問層化抽出、NotebookLM 投入用プロンプト集・回答テンプレート生成、ソースバンドル確認
- `parser_and_scorer.py`: `c_a_quant` 用エンジン（NotebookLM 回答テキストからの 6 桁コード・科目名抽出、未実在コード＝ハルシネーション検出、`exp_a_quant` 同一 12 問スライスとの定量・統計比較）
- `qual_compare.py`: `c_b_qual` 用エンジン（`exp_b_qual` 基盤を再利用した NotebookLM 対本システムのブラインド HTML/ZIP 生成・回収 JSON 集計）
- `runner.py`: Stage 5 CLI（`--run-id`, `--action prepare|score|aggregate-qual|smoke`, `--promote`）
- `tests/test_exp_c_notebooklm.py`: 単体テスト一式

## 典型的な実行手順

```bash
# 1) 12 問抽出 + NotebookLM 投入用プロンプト / 回答テンプレート生成
python -m experiments.exp04_komazawa_gms_2026.exp_c_notebooklm.runner \
  --run-id run_01 --action prepare

# 2) NotebookLM Web UI へ 12 問を投入し、回答を runs/run_01/inputs/notebooklm_responses.md へ貼付後、
#    C-a 定量比較レポート + C-b ブラインド定性アンケート ZIP を生成
python -m experiments.exp04_komazawa_gms_2026.exp_c_notebooklm.runner \
  --run-id run_01 --action score --compare-conditions A4_hybrid_graphrag_mcp

# 3) 回収した人間定性評価 JSON を C-b 集計 & Promote
python -m experiments.exp04_komazawa_gms_2026.exp_c_notebooklm.runner \
  --run-id run_01 --action aggregate-qual --promote
```
