# 実験 C: NotebookLM 比較実験 (`exp_c_notebooklm`) 実験方法書（Methodology）

## 1. 実験の位置づけと研究設問
GMS フォーラム等で挙がった「既存の汎用 AI（NotebookLM 等）に履修要覧 PDF やシラバスを読み込ませれば履修相談ができるのではないか？」という問いに対し、以下の 2 つのサブトラックで本システム（GraphRAG + 厳密スキーマ/ツール接地）との差異を実証する。

- **C-a (`c_a_quant` 定量比較)**: 同一の 12 問において、汎用 RAG（NotebookLM）は「存在しない授業番号の生成（ハルシネーション）」「時間割・開講条件の誤混同（低い CSR@10）」「選抜制ゼミの誤推薦（SemViol）」「前提順序の見落とし（PPC@10 低下・PVR@10 悪化）」をどの程度起こすか。
- **C-b (`c_b_qual` 定性比較)**: 回答元（NotebookLM / 本システム）を完全に伏せたブラインド比較で、人間の評価者はどちらの説明を「履修判断の根拠として信頼できる・納得できる」と評価するか。

## 2. 入力ソースと 12 問の公正な抽出
- **NotebookLM 投入ソース（一次資料の同等化）**:
  - `experiments/exp04_komazawa_gms_2026/sources/notebooklm_bundle/` に出力した駒澤 GMS 2026 シラバス分割 Markdown（3 部：計 382 講座）およびカリキュラム系統図・卒業要件 Markdown（必要に応じて一次 PDF `2026_21.pdf`, `2026_schedule_GMS.pdf` も投入可とし、投入した構成を `runbook.md` に記録する）。
- **12 問の層化抽出**:
  - `cat1_gt/promoted.json`（Cat 1）および `cat2_4_gt/promoted.json`（Cat 2/3/4）を `run_lineage.py` で SHA-256 検証した上で、決定的乱数シードにより各カテゴリ **3 問 × 4 カテゴリ = 12 問** を抽出する。
  - `exp_a_quant` の `eval_results.jsonl`（SHA-256 検証済み）からも **同一の 12 問スライス** を切り出して比較し、質問難易度のズレを排除する。

## 3. 自由記述（NotebookLM 応答）からの引用科目抽出と評価ルール
NotebookLM は `set_model_response` のような構造化 JSON 出力を持たないため、以下の決定的かつ公正なパーサ規則を適用する：
1. **6 桁シラバス ID 抽出**: 応答本文に出現する 6 桁数字（`\b\d{6}\b`）のうち、駒澤 GMS マスタ 382 件に存在するものを **verified citation**、存在しないものを **hallucinated / unverified ID** として計上する（例：似た番号への書き換えや架空コード生成を定量化）。
2. **科目名フォールバック同定**: ID が併記されず科目名のみで言及された場合に備え、153 非ゼミ `:Subject` 名（正規化済み、長い名称優先）との照合も補助的に行う（※「〜は含めません」「〜を除く」等の除外文脈行はゼミ違反誤検出を防ぐため配慮し、ID 付き言及と区別して `matched_by_id_count` / `matched_by_name_count` を別記録する）。
3. **共通評価指標**: `exp_a_quant/metrics.py` の `score_exp_a_run` をそのまま呼び出し、Cat 1/3/4 は `:Subject` 重複排除、Cat 2 は `:Course` 単位で `Recall@10`, `nDCG@10`, `condensed nDCG'@10`, `CSR@10`, `PPC@10`, `1-PVR@10`, `ForbiddenMean`, `SemViol`, `UnverifiedRate` を算出する。

## 4. `c-b` 定性ブラインド比較プロトコル
- `exp_b_qual` のスタンドアロン HTML/ZIP 基盤を再利用し、NotebookLM の回答と `exp_a_quant` 対象条件（既定: `A4_hybrid_graphrag_mcp`）の回答を `Method A` / `Method B` 等へランダム配置（`blind_key.json` は `internal/` 隔離）して評価する。
- 指標: 1 位勝率・平均順位・5 段階納得度・理由タグ・Kendall's $W$・対応あり Wilcoxon 検定。

## 5. 妥当性への脅威（Threats to Validity）と運用方針
- **非再現性**: NotebookLM は外部ブラックボックス SaaS であるため、同一クエリでも再実行時に出力が変動し得る。実施日時・投入ソースファイル一覧・実際の生回答原文を `runs/<run_id>/inputs/notebooklm_responses.md` にそのまま保全し、`run_manifest.json` へ SHA-256 記録する。
- **システム疎通（`--action smoke`）**: 本番投入前に、`exp_a_quant` の `smoke_01` を用いて、模擬 Gemini ドキュメント RAG 応答 → `c_a_quant` 採点比較 → `c_b_qual` ブラインド HTML/ZIP 生成 → 模擬盲検評価集計までのパイプライン疎通を検証する（※`[SMOKE SIMULATION]` を明記し本番値には含めない）。
