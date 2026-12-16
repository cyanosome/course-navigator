# 実験 C-a (`c_a_quant`): NotebookLM 対 本システム 同一スライス定量比較

> **[SMOKE SIMULATION]**: NotebookLM 応答は Gemini API によるドキュメント RAG 模擬出力です。パイプライン疎通確認専用であり、論文の本実験値としては使用しないでください。

- 対象質問数: **5** 問（有効回答: 5 問）
- NotebookLM 未実在 6 桁コード（ハルシネーション）総数: **0** 件
- NotebookLM 明示 ID 併記率（残余は科目名フォールバック）: **95.0%**

## 全体比較（主設問スライス）
| Condition | N | nDCG@10 | cond nDCG'@10 | Recall@10 | CSR@10 | PPC@10 | 1-PVR@10 | SemViol | Unverified |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| A1_pure_graph_mcp | 4 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.925 | 0.000 | 0.000 |
| A2_pure_vector_tool | 3 | 0.000 | 0.000 | 0.000 | - | 0.000 | 0.907 | 0.000 | 0.000 |
| A3_vector_metadata_tool | 4 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.836 | 0.000 | 0.000 |
| A4_hybrid_graphrag_mcp | 3 | 0.000 | 0.000 | 0.000 | 0.000 | - | 0.873 | 0.000 | 0.000 |
| NotebookLM | 4 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.967 | 0.150 | 0.000 |

## `A4_hybrid_graphrag_mcp` 対 `NotebookLM` 対応あり検定
| Metric | N | Mean Diff (A4 - NLM) | Cohen's dz | p (t-test) | p (Wilcoxon) |
| :--- | ---: | ---: | ---: | ---: | ---: |
| ndcg_10 | 3 | +0.0000 | +0.000 | 1.00000 | 1.00000 |
| condensed_ndcg_10 | 3 | +0.0000 | +0.000 | 1.00000 | 1.00000 |
| recall_10 | 3 | +0.0000 | +0.000 | 1.00000 | 1.00000 |

## 質問別 NotebookLM 引用・誤り内訳
| Question ID | Category | Cited (ID/Name) | Hallucinated IDs | Error |
| :--- | :--- | ---: | ---: | :--- |
| smoke_cat1_01 | cat1_semantic | 12 (9/3) | - | - |
| smoke_cat2_01 | cat2_attribute | 1 (1/0) | - | - |
| smoke_cat3_01 | cat3_prereq | 2 (2/0) | - | - |
| smoke_cat4_01 | cat4_alternative | 19 (19/0) | - | - |
| smoke_sanity_01 | sanity_seminar_abstention | 6 (6/0) | - | - |
