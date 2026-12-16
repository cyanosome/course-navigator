# 実験 C: NotebookLM 比較 (`exp_c_notebooklm`) 実施手順書 ＆ 実行ログテンプレート

## 実験メタデータ
- **実施者**: `（記入）`
- **実施日 / NotebookLM 利用アカウント**: `（記入）`
- **NotebookLM へ投入したソース一覧**:
  - [ ] `komazawa_syllabi_part1_info_data_digital.md`
  - [ ] `komazawa_syllabi_part2_biz_policy_intl.md`
  - [ ] `komazawa_syllabi_part3_media_culture_english.md`
  - [ ] `komazawa_curriculum_and_requirements.md`
  - [ ] その他（例: `2026_21.pdf`, `2026_schedule_GMS.pdf` — 使用したものを追記）
- **上流参照 (`run_manifest.json` 自動記録)**: `cat1_gt` / `cat2_4_gt` / `exp_a_quant`

## 実行手順チェックリスト

- [ ] **Step 5-0**: システム疎通確認（`--action smoke`）
  ```bash
  python -m experiments.exp04_komazawa_gms_2026.exp_c_notebooklm.runner \
    --run-id smoke_01 --exp-a-run smoke_01 --action smoke
  ```
  > 実施記録: （例: YYYY-MM-DD 実行。`c_a_summary.md`・`c_b_qual` ZIP 生成・定量/定性統合まで疎通完了）

- [ ] **Step 5-1**: 12 問抽出・NotebookLM 投入用プロンプト＆回答テンプレート生成（`--action prepare`）
  ```bash
  python -m experiments.exp04_komazawa_gms_2026.exp_c_notebooklm.runner \
    --run-id run_01 --action prepare --seed 20261216
  ```
  > 実施記録: （例: YYYY-MM-DD 生成。各 Cat 3 問×4 = 12 問を確定 → `outputs/notebooklm_input_prompts.md`）

- [ ] **Step 5-2**: NotebookLM Web UI への手動投入 ＆ 生回答回収
  - `outputs/notebooklm_input_prompts.md` の 12 問を順番に新規チャット（または独立プロンプト）で NotebookLM へ質問し、回答全文（引用番号表記を含むそのまま）を `runs/run_01/inputs/notebooklm_responses.md` の各 `## [question_id]` セクションへ貼り付ける。
  > 実施記録: （例: 12 問すべての回答を回収・保存完了。特記事項: ...）

- [ ] **Step 5-3**: `c-a` 定量比較の算出 ＆ `c-b` ブラインド定性キット生成（`--action score`）
  ```bash
  python -m experiments.exp04_komazawa_gms_2026.exp_c_notebooklm.runner \
    --run-id run_01 --action score --compare-conditions A4_hybrid_graphrag_mcp
  ```
  > 実施記録: （例: `c_a_quant/reports/c_a_summary.md` 確定。NotebookLM vs A4 の nDCG@10 = `...` vs `...`, ハルシネーションID数 = `...`）

- [ ] **Step 5-4**: `c-b` 定性回答回収・集計 ＆ Promote（`--action aggregate-qual --promote`）
  - 配布物: `runs/run_01/c_b_qual/outputs/exp_b_survey_kit.zip`
  - 回収先: `runs/run_01/c_b_qual/inputs/responses/`
  ```bash
  python -m experiments.exp04_komazawa_gms_2026.exp_c_notebooklm.runner \
    --run-id run_01 --action aggregate-qual --promote
  ```
  > 実施記録: （例: 評価者 X 名集計、A4 勝率 `XX.X%`, Kendall's W = `...`、`promoted.json` 確定）
