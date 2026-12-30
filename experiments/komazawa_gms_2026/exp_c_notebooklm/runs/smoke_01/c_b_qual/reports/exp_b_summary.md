# 定性実験 B (`exp_b_qual`) アンケート集計結果

> **[SMOKE SIMULATION]**: このレポートには Gemini API による模擬ブラインド評価結果が含まれます。パイプライン疎通確認専用であり、論文の本評価値（人間評価）としては使用しないでください。

- 評価者数: **2** 名 / 対象設問数: **4** 問 / 総 1 位投票数: **8** 票
- 評価者間順位一致度 (Kendall's $W$): `0.750`

## 全体比較
| Condition | N | 1st Wins | Win Rate | Mean Rank (lower=better) | Median Rank | Mean Rating (1-5) |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| A4_hybrid_graphrag_mcp | 8 | 7 | 87.5% | 1.12 | 1.0 | 4.12 |
| NotebookLM | 8 | 1 | 12.5% | 1.88 | 2.0 | 3.75 |

## 対応あり Wilcoxon 符号順位検定（基準: `A4_hybrid_graphrag_mcp`）
| Baseline | Pairs | Rank Advantage (>0=Target良) | p (Rank) | Rating Advantage (>0=Target良) | p (Rating) |
| :--- | ---: | ---: | ---: | ---: | ---: |
| NotebookLM | 8 | +0.75 | 0.03389 | +0.38 | 0.31731 |

## カテゴリ別結果
### cat1_semantic
| Condition | N | 1st Wins | Win Rate | Mean Rank | Mean Rating |
| :--- | ---: | ---: | ---: | ---: | ---: |
| A4_hybrid_graphrag_mcp | 2 | 1 | 50.0% | 1.50 | 3.50 |
| NotebookLM | 2 | 1 | 50.0% | 1.50 | 4.00 |

### cat2_attribute
| Condition | N | 1st Wins | Win Rate | Mean Rank | Mean Rating |
| :--- | ---: | ---: | ---: | ---: | ---: |
| A4_hybrid_graphrag_mcp | 2 | 2 | 100.0% | 1.00 | 5.00 |
| NotebookLM | 2 | 0 | 0.0% | 2.00 | 5.00 |

### cat4_alternative
| Condition | N | 1st Wins | Win Rate | Mean Rank | Mean Rating |
| :--- | ---: | ---: | ---: | ---: | ---: |
| A4_hybrid_graphrag_mcp | 2 | 2 | 100.0% | 1.00 | 4.00 |
| NotebookLM | 2 | 0 | 0.0% | 2.00 | 3.00 |

### sanity_seminar_abstention
| Condition | N | 1st Wins | Win Rate | Mean Rank | Mean Rating |
| :--- | ---: | ---: | ---: | ---: | ---: |
| A4_hybrid_graphrag_mcp | 2 | 2 | 100.0% | 1.00 | 4.00 |
| NotebookLM | 2 | 0 | 0.0% | 2.00 | 3.00 |

