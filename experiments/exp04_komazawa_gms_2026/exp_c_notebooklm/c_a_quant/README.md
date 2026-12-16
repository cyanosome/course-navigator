# `exp_c_notebooklm / c_a_quant`（実験 C-a：NotebookLM 定量比較）

- **入力**: `cat1_gt/promoted.json`（3 問）+ `cat2_4_gt/promoted.json`（Cat 2/3/4 各 3 問）から SHA-256 検証付きでサンプリングした **12 問**、および NotebookLM から手動回収した応答テキスト。
- **評価内容**: 応答中の推薦科目を `:Subject` / `:Course` へ名寄せし、`Recall@10`・`nDCG@10`・前提/履修不可違反率・`:Seminar` 誤推薦率を `exp_a_quant`（同 12 問スライス）と定量比較する。
