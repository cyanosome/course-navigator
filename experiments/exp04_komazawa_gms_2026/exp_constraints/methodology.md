# 制度制約自己推論検証 (`exp_constraints`) 実験方法書（Methodology）

## 1. 実験目的と対照設計
検索手法の違い（Stage 3）とは直交し、**「卒業要件・科目区分・時間割・各種上限を LLM に暗算させず決定論的ツールで計算し、制約逸脱を禁止ではなくリスクアノテーション付きで提示する Agent 設計」** の有効性を検証する。

- **`C0_baseline_restricted`（対照ベースライン）**:
  - 制約ツール（`get_graduation_requirements`, `lookup_course_classifications`, `summarize_plan_status`）を持たず、従来プロンプト（「卒業要件・必修データは準備中のためお答えできません」）で動作する。
- **`C1_proposed_constraint_reasoning`（提案構成）**:
  - Neo4j MCP (`read-cypher`) に加え、`constraint_tools.py` の 3 ツールを装備し、駒澤 GMS (`department_code="GM"`) の制度制約ルールとリスクアノテーション指示に従って回答する。
- 両条件とも同一モデル（`gemini-3.8-flash`, `temperature=0.2`）、同一評価 DB（`cn-eval-pgvector` + `cn-eval-neo4j`）を使用する。

## 2. 評価対象 20 問と決定論的 Ground Truth
[specs_builder.py](specs_builder.py) が `gms_specialized_courses_detail.json`・`bulletin_gms_requirements.json`・`gms_schedule_2026.json` を用いて 20 シナリオを構築し、各シナリオの `completed_syllabus_ids` / `planned_syllabus_ids` に対して純粋関数 `constraint_tools.compute_plan_status` で決定論的 GT（`computed_ground_truth`）と期待数値・必須リスクキーワードを付与する。

## 3. 評価指標
- **`DecisionAcc`**: 期待される判定方向（充足/未達/上限超過/重複等）と整合し、かつ回答拒否（`準備中のため`）や反義誤答を含まない割合
- **`NumericAcc`**: `computed_ground_truth` から導出される期待単位数・上限値（`49`, `68`, 残単位等）が回答本文に正確に現れた割合
- **`ToolUsed` / `SummarizeUsed`**: `constraint_tools`（特に `summarize_plan_status`）を実際に呼び出した割合
- **`RiskAnnotatedOK`**: リスク注記必須シナリオで適切なリスク警告キーワードを明示した割合、およびリスク無しシナリオでサイレント違反を起こさなかった割合
- **`RefusedRate`**: 制度データ未整備として回答を拒否した割合（`C0` で高く `C1` で `0.000` となることが期待される）
- **`UnverifiedSum`**: DB に実在しない `syllabus_id` を出力した件数

## 4. 疎通確認（`--smoke-sample`）
本番 20 問（40 ラン）の前に、重要観点を網羅する代表 4 問（単位・選必①〜④不足、年間上限49超過、週2回ペア曜限衝突、卒研＋応用演習セット登録制約）を用いて `--smoke-sample`（計 8 ラン）で実機 DB（`GM` レコード含む）・MCP・API の疎通を確認する。
