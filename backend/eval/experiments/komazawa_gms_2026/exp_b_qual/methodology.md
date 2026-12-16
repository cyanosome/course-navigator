# 定性実験 B (`exp_b_qual`) 実験方法書（Methodology）

## 1. 実験目的とブラインド比較設計
定量実験 A（`exp_a_quant`）の自動指標（`nDCG@10`, `CSR@10`, `PPC@10`, `1-PVR@10`）だけでは捉えきれない **回答の説明納得感・履修順序アドバイスとしての実用性・文章の読みやすさ・根拠提示の信頼性** を人間評価で検証し、定量順位と人間の選好の一致・乖離を明らかにする。

- **入力データの完全連結**: `run_lineage.record_upstream_dependency()` により、`exp_a_quant` の `promoted.json`（または明示指定の `--exp-a-run`）から `eval_results.jsonl` の SHA-256 ハッシュを検証した上で読み込む。
- **二重ブラインド化（順序・ラベル非開示）**:
  - 4 条件（`A1_pure_graph_mcp`, `A2_pure_vector_tool`, `A3_vector_metadata_tool`, `A4_hybrid_graphrag_mcp`）の実名は一切 HTML/ZIP に含めない。
  - 設問ごとに決定的擬似乱数（`Random(f"{seed}:{question_id}")`）で並び替え、`Method A` / `Method B` / `Method C` / `Method D` として提示する。
  - 対応表 `blind_key.json` は `runs/<run_id>/internal/blind_key.json` に隔離保存し、配布用ディレクトリ・ZIP には絶対に含めない。

## 2. 評価対象設問の抽出ルール
- 原則として主設問 100 問（`cat1_semantic`, `cat2_attribute`, `cat3_prereq`, `cat4_alternative`）を対象とし、選抜ゼミ除外確認用のサニティチェック設問（`is_sanity=True`）は `--include-sanity` 指定時（および `--smoke-sample` 疎通テスト時）を除き除外する。
- 全 4 条件で正常回答（`error == None`）が得られている設問のみを含める（`--min-conditions` 既定 `4`、部分欠損データや疎通検証では `3` 以上を指定可能）。
- 評価負荷を調整する場合、`--per-category N` により 4 カテゴリから均等に $N$ 問ずつ層化サンプリング（例: 各 5 問 = 計 20 問、または各 10 問 = 計 40 問）して配布できる。全問評価する場合は `--per-category` を未指定（全 100 問）とする。

## 3. 評価プロトコル・回収手順
1. 配布された `exp_b_survey_kit.zip` を解凍し、`index.html` をブラウザで開く（オフライン動作、`localStorage` 自動保存）。
2. 各設問で `Method A〜D` の回答本文・引用科目番号・状況メモ（既修得科目制約等）を読み比べ、以下を入力する：
   - **納得度スコア（1〜5 Likert）**: 各手法ごとに独立採点（1: 不満 〜 5: 大変満足）
   - **総合ランキング（1位〜4位）**: 手法間の排他的順位付け
   - **選定理由タグ（任意・複数可）** ＋ **自由コメント**
3. 完了後、「回答データを JSON で保存」から `exp_b_response_<evaluator_id>.json` を出力し、JSON ファイルのみを回収する。

## 4. 集計指標・統計検定・定量結果との統合
- **条件別指標**: 1位獲得数 (`wins_1st`)・1位勝率 (`win_rate`)・平均順位 (`mean_rank`, 低いほど優秀)・順位中央値 (`median_rank`)・平均納得度 (`mean_rating`)・選定理由タグ分布。カテゴリ別（Cat 1〜4）でも同様に集計する。
- **評価者間一致度**: 複数名（$\ge 2$ 名）が全手法に順位を付けた設問集合に対して **Kendall's $W$（調和係数）** を算出する。
- **条件間差の検定**: 同一設問・同一評価者のペアごとに、`A4_hybrid_graphrag_mcp` 対 `A1 / A2 / A3` の順位差および納得度差に対して **対応あり Wilcoxon 符号順位検定** を実施する。
- **定量結果との統合（Quant vs Qual Alignment）**: 回収した評価設問スライス上の `exp_a_quant` 定量指標（`nDCG@10`, `condensed nDCG'@10`, `CSR@10`, `1-PVR@10`, `ToolGrounded`）を再集計し、条件別の定量順位と人間評価順位の **Spearman 順位相関係数 $\rho$** および一致・乖離（例：「ベクトルは網羅的だが前提順序が欠ける」「Pure Graph は正確だが検索漏れで納得度が下がる」等）をレポート化する。

## 5. 疎通確認（Smoke Check）方針
本番の人間評価者へ配布する前に、`exp_a_quant` の `--smoke-sample` 実行結果（LLM 生成テストクエリ群）を用いて、**HTML/ZIP 生成 → ブラインドキー隔離検証 → Gemini API による模擬ブラインド評価者 JSON 生成 → 集計・定量統合レポート出力** までの E2E パイプライン疎通を `--action smoke` で検証する（※模擬評価者結果は実験データとしては使用せず、`[SMOKE SIMULATION]` を明記して隔離する）。
