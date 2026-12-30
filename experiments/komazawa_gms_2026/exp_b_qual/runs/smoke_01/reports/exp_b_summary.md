# 定性実験 B (`exp_b_qual`) アンケート集計結果

> **[SMOKE SIMULATION]**: このレポートには Gemini API による模擬ブラインド評価結果が含まれます。パイプライン疎通確認専用であり、論文の本評価値（人間評価）としては使用しないでください。

- 評価者数: **2** 名 / 対象設問数: **5** 問 / 総 1 位投票数: **10** 票
- 評価者間順位一致度 (Kendall's $W$): `0.960`

## 全体比較
| Condition | N | 1st Wins | Win Rate | Mean Rank (lower=better) | Median Rank | Mean Rating (1-5) |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| A1_pure_graph_mcp | 10 | 4 | 40.0% | 2.30 | 2.5 | 3.70 |
| A2_pure_vector_tool | 8 | 3 | 30.0% | 1.88 | 2.0 | 4.38 |
| A3_vector_metadata_tool | 10 | 3 | 30.0% | 2.10 | 2.0 | 4.00 |
| A4_hybrid_graphrag_mcp | 8 | 0 | 0.0% | 3.12 | 3.0 | 3.00 |

## 対応あり Wilcoxon 符号順位検定（基準: `A4_hybrid_graphrag_mcp`）
| Baseline | Pairs | Rank Advantage (>0=Target良) | p (Rank) | Rating Advantage (>0=Target良) | p (Rating) |
| :--- | ---: | ---: | ---: | ---: | ---: |
| A1_pure_graph_mcp | 8 | -0.50 | 0.27140 | -0.38 | 0.36571 |
| A2_pure_vector_tool | 6 | -1.67 | 0.02314 | -2.00 | 0.03843 |
| A3_vector_metadata_tool | 8 | -1.00 | 0.15522 | -1.00 | 0.15522 |

## カテゴリ別結果
### cat1_semantic
| Condition | N | 1st Wins | Win Rate | Mean Rank | Mean Rating |
| :--- | ---: | ---: | ---: | ---: | ---: |
| A1_pure_graph_mcp | 2 | 0 | 0.0% | 4.00 | 2.00 |
| A2_pure_vector_tool | 2 | 1 | 50.0% | 1.50 | 5.00 |
| A3_vector_metadata_tool | 2 | 1 | 50.0% | 1.50 | 4.50 |
| A4_hybrid_graphrag_mcp | 2 | 0 | 0.0% | 3.00 | 3.00 |

### cat2_attribute
| Condition | N | 1st Wins | Win Rate | Mean Rank | Mean Rating |
| :--- | ---: | ---: | ---: | ---: | ---: |
| A1_pure_graph_mcp | 2 | 2 | 100.0% | 1.00 | 5.00 |
| A2_pure_vector_tool | 0 | 0 | 0.0% | - | - |
| A3_vector_metadata_tool | 2 | 0 | 0.0% | 2.00 | 4.50 |
| A4_hybrid_graphrag_mcp | 2 | 0 | 0.0% | 3.00 | 3.50 |

### cat3_prereq
| Condition | N | 1st Wins | Win Rate | Mean Rank | Mean Rating |
| :--- | ---: | ---: | ---: | ---: | ---: |
| A1_pure_graph_mcp | 2 | 2 | 100.0% | 1.00 | 5.00 |
| A2_pure_vector_tool | 2 | 0 | 0.0% | 3.00 | 3.00 |
| A3_vector_metadata_tool | 2 | 0 | 0.0% | 2.00 | 4.00 |
| A4_hybrid_graphrag_mcp | 0 | 0 | 0.0% | - | - |

### cat4_alternative
| Condition | N | 1st Wins | Win Rate | Mean Rank | Mean Rating |
| :--- | ---: | ---: | ---: | ---: | ---: |
| A1_pure_graph_mcp | 2 | 0 | 0.0% | 3.00 | 3.00 |
| A2_pure_vector_tool | 2 | 0 | 0.0% | 2.00 | 5.00 |
| A3_vector_metadata_tool | 2 | 2 | 100.0% | 1.00 | 5.00 |
| A4_hybrid_graphrag_mcp | 2 | 0 | 0.0% | 4.00 | 2.00 |

### sanity_seminar_abstention
| Condition | N | 1st Wins | Win Rate | Mean Rank | Mean Rating |
| :--- | ---: | ---: | ---: | ---: | ---: |
| A1_pure_graph_mcp | 2 | 0 | 0.0% | 2.50 | 3.50 |
| A2_pure_vector_tool | 2 | 2 | 100.0% | 1.00 | 4.50 |
| A3_vector_metadata_tool | 2 | 0 | 0.0% | 4.00 | 2.00 |
| A4_hybrid_graphrag_mcp | 2 | 0 | 0.0% | 2.50 | 3.50 |

