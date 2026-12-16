# 定量実験 A 対 定性実験 B 統合比較レポート

> **[SMOKE SIMULATION]**: 模擬 LLM 評価者による疎通確認スライスの結果です。

- 同一設問スライス（5 問）における定量・定性比較
- 条件間 Spearman 順位相関（人間納得度 Mean Rating vs `nDCG@10`）: `-`
- 条件間 Spearman 順位相関（人間納得度 Mean Rating vs `ToolGrounded`）: `-0.800`

| Condition | Qual Win Rate | Qual Mean Rank | Qual Mean Rating | Quant nDCG@10 | Quant cond nDCG'@10 | Quant ToolGrounded | Avg LLM Calls |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| A1_pure_graph_mcp | 40.0% | 2.30 | 3.70 | 0.000 | 0.000 | 0.849 | 7.20 |
| A2_pure_vector_tool | 30.0% | 1.88 | 4.38 | 0.000 | 0.000 | 0.726 | 4.50 |
| A3_vector_metadata_tool | 30.0% | 2.10 | 4.00 | 0.000 | 0.000 | 0.737 | 6.20 |
| A4_hybrid_graphrag_mcp | 0.0% | 3.12 | 3.00 | 0.000 | 0.000 | 0.829 | 9.50 |

## 1位獲得時に選択された主な理由タグ
- **A1_pure_graph_mcp**: 履修順序・前提の説明が的確 (4), 年次・学期・曜限などの条件に忠実 (4), 根拠となる科目番号が信頼できる (3), 文章が自然で読みやすい (1)
- **A2_pure_vector_tool**: 年次・学期・曜限などの条件に忠実 (3), 履修順序・前提の説明が的確 (2), 一般講義と選抜制ゼミの区別が適切 (2), 文章が自然で読みやすい (1), 根拠となる科目番号が信頼できる (1)
- **A3_vector_metadata_tool**: 履修順序・前提の説明が的確 (3), 年次・学期・曜限などの条件に忠実 (3), 関連科目・代替案の提案が役立つ (2), 文章が自然で読みやすい (1)
- **A4_hybrid_graphrag_mcp**: なし
