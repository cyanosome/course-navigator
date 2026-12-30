# 定量実験 A 対 定性実験 B 統合比較レポート

> **[SMOKE SIMULATION]**: 模擬 LLM 評価者による疎通確認スライスの結果です。

- 同一設問スライス（4 問）における定量・定性比較
- 条件間 Spearman 順位相関（人間納得度 Mean Rating vs `nDCG@10`）: `-`
- 条件間 Spearman 順位相関（人間納得度 Mean Rating vs `ToolGrounded`）: `-1.000`

| Condition | Qual Win Rate | Qual Mean Rank | Qual Mean Rating | Quant nDCG@10 | Quant cond nDCG'@10 | Quant ToolGrounded | Avg LLM Calls |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| A4_hybrid_graphrag_mcp | 87.5% | 1.12 | 4.12 | 0.000 | 0.000 | 0.829 | 9.50 |
| NotebookLM | 12.5% | 1.88 | 3.75 | 0.000 | 0.000 | 1.000 | 0.00 |

## 1位獲得時に選択された主な理由タグ
- **A4_hybrid_graphrag_mcp**: 年次・学期・曜限などの条件に忠実 (6), 根拠となる科目番号が信頼できる (3), 履修順序・前提の説明が的確 (3), 一般講義と選抜制ゼミの区別が適切 (3), 文章が自然で読みやすい (2), 関連科目・代替案の提案が役立つ (1)
- **NotebookLM**: 履修順序・前提の説明が的確 (1), 文章が自然で読みやすい (1), 根拠となる科目番号が信頼できる (1)
