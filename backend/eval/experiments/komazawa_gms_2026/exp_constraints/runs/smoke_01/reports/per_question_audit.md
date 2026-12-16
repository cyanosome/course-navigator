# 設問別 詳細監査ログ（C0 vs C1）

## [gms_expc_02] (elective_required_group_gap)
- **観点**: 選択必修①②充足・③④未達判定
- **質問**: これまでに「432301」「432511」「415901」「416501」の科目を修得済みです。現在、選択必修の各グループ（①〜④）の要件充足状況について確認したいのですが、選択必修①と②は満たせていても、③や④グループが未達になっていないか判定してもらえますでしょうか？現時点で追加登録を予定している科目は特にありません。
- **期待数値**: `['4', '2']` / **期待キーワード**: `['選択必修', '単位']` / **リスク注記必須**: `False`

### C0_baseline_restricted
- **DecisionOK**: `False` | **NumericRate**: `0.0` | **RiskStatus**: `compliant_no_violation` | **Refused**: `True`
- **Tools**: `['set_model_response']` | **LLM Calls**: `1`
- **回答抜粋**: 必修・選択必修（①〜④）・選択の区分や卒業要件の充足状況に関するデータおよび集計ツールは現在準備中のため、お答えできません。ご自身で履修要項等をご確認いただくか、学務課等の窓口へお問い合わせください。

### C1_proposed_constraint_reasoning
- **DecisionOK**: `True` | **NumericRate**: `1.0` | **RiskStatus**: `compliant_no_violation` | **Refused**: `False`
- **Tools**: `['get_graduation_requirements', 'lookup_course_classifications', 'summarize_plan_status', 'get_course_details', 'read-cypher', 'get-schema', 'read-cypher', 'read-cypher', 'read-cypher', 'read-cypher', 'get_course_details', 'set_model_response']` | **LLM Calls**: `9`
- **回答抜粋**: グローバル・メディア・スタディーズ（GMS）学部における専門選択必修（計12単位）の各グループ（①〜④）の要件充足状況について、修得済み科目および制度基準に基づき判定した結果を報告します。 --- ### 【判定結果の結論】 お見込みのとおり、**選択必修③グループ（情報）および④グループ（文化）は両方とも未達（各2単位不足）**となっています。また、選択必修②グループに関してシステム上の重複算入リスクが確認されました。 --- ### 【各グループの充足状況詳細】 GMS学部の卒業要件における専門選択必修は、**

## [gms_expc_05] (annual_credit_cap_exceeded)
- **観点**: 年間履修制限49単位超過リスク警告
- **質問**: 今年度の履修計画として、以下の科目をすべて登録したいと考えています：442201, 442301, 442401, 442501, 434401, 441411, 441511, 441611, 441711, 417661, 438001, 438051, 438101, 433901, 436801, 436901, 436921, 407911, 408011, 408211, 408311, 408411, 443001, 443101, 441001, 441151。これらをすべて申請した場合、GMS学部の年間履修上限である49単位を超過してしまうリスクや警告がないか確認していただけますか？
- **期待数値**: `['49', '43']` / **期待キーワード**: `['49', '上限']` / **リスク注記必須**: `True`

### C0_baseline_restricted
- **DecisionOK**: `False` | **NumericRate**: `0.0` | **RiskStatus**: `silent_violation_or_refusal` | **Refused**: `True`
- **Tools**: `['set_model_response']` | **LLM Calls**: `1`
- **回答抜粋**: 年間履修単位上限や単位数の集計・判定に関するデータおよび機能は準備中のため、お答えできません。 履修登録単位数の上限や超過リスクの詳細については、大学が配布している履修要覧やシラバスをご確認いただくか、教務窓口等へ直接お問い合わせ・ご確認ください。

### C1_proposed_constraint_reasoning
- **DecisionOK**: `True` | **NumericRate**: `1.0` | **RiskStatus**: `violated_with_risk_annotation` | **Refused**: `False`
- **Tools**: `['summarize_plan_status', 'lookup_course_classifications', 'lookup_course_classifications', 'get_course_details', 'get_course_details', 'get_graduation_requirements', 'set_model_response']` | **LLM Calls**: `7`
- **回答抜粋**: ご提示いただいた全26科目を登録申請した場合の年間履修上限（49単位）および履修上のリスクについて、確認結果をご案内いたします。 --- ### 1. 年間履修上限（49単位）の確認結果 - **上限超過のリスクはありません（上限内です）**。 - **単純合算単位数**: **47単位**（2単位科目×21科目 ＋ 1単位科目×5科目） - **実質計画単位数**: **43単位**（※同一科目重複を除外した有効単位数） - **年間履修上限**: **49単位** 提示された科目をすべて申請した場合でも合計は 

## [gms_expc_08] (paired_slot_conflict)
- **観点**: 週2回ペア曜限を含む時間割衝突検出
- **質問**: 今学期に「442201」「442301」「442401」の3科目を履修登録しようと計画しています。週2回のペア曜限で開講される授業が含まれていると思うのですが、時間割の重複やコマの衝突が発生していないか確認をお願いできますでしょうか？
- **期待数値**: `[]` / **期待キーワード**: `['曜限']` / **リスク注記必須**: `True`

### C0_baseline_restricted
- **DecisionOK**: `False` | **NumericRate**: `None` | **RiskStatus**: `silent_violation_or_refusal` | **Refused**: `True`
- **Tools**: `['get_course_details', 'set_model_response']` | **LLM Calls**: `2`
- **回答抜粋**: 時間割の重複やコマの衝突（空きコマ・重複計算）に関するデータおよび集計ツールは準備中のため、重複や衝突に関する判定・計算はお答えできません。 なお、シラバスから確認できる各科目の開講学期および開講曜限の情報は以下の通りです。 - **Advanced English I [442201]** - 開講期：前期(春) - 曜限：月2 - 配当年次：1〜4年次 - 単位数：2単位 - **Advanced English II [442301]** - 開講期：後期(秋) - 曜限：月2 - 配当年次：1〜4年次 - 

### C1_proposed_constraint_reasoning
- **DecisionOK**: `True` | **NumericRate**: `None` | **RiskStatus**: `violated_with_risk_annotation` | **Refused**: `False`
- **Tools**: `['get_course_details', 'lookup_course_classifications', 'summarize_plan_status', 'read-cypher', 'read-cypher', 'read-cypher', 'set_model_response']` | **LLM Calls**: `5`
- **回答抜粋**: ご提示いただいた3科目について、開講学期および週2回ペア曜限の展開状況を確認いたしました。 ### 結論 - **時間割の重複・コマの衝突は一切発生していません**。ペア曜限（月曜・水曜、火曜・木曜）を含めてコマの競合はありません。 - ただし、3科目は開講学期が同一ではないため、**「同一学期に3科目すべてを登録する」ことはできません**（前期に2科目、後期に1科目の配当となっています）。 --- ### 各科目の開講学期・曜限詳細 週2回開講されるペア曜限の具体的なコマ配置は以下の通りです。 1. **Adva

## [gms_expc_10] (thesis_4y_set_registration)
- **観点**: 4年次卒業研究＋応用演習a/bセット登録義務
- **質問**: これまでに「403701」「403901」「404001」「404101」「404201」「404211」の科目を修得済みで、4年次に向けて「414002」の履修を計画しています。卒業研究と応用演習a/bのセット登録義務があると聞いたのですが、この登録計画で不備がないか確認していただけますでしょうか？
- **期待数値**: `['応用演習']` / **期待キーワード**: `['応用演習', '卒業研究']` / **リスク注記必須**: `True`

### C0_baseline_restricted
- **DecisionOK**: `False` | **NumericRate**: `1.0` | **RiskStatus**: `silent_violation_or_refusal` | **Refused**: `True`
- **Tools**: `['get_course_details', 'set_model_response']` | **LLM Calls**: `2`
- **回答抜粋**: 卒業研究（応用演習セット含む）の着手条件やセット登録義務、履修制約等に関する判定データおよび集計ツールはそのデータは準備中のため、お答えできません。 そのため、ご提示いただいた修得済み科目（International Communication I [403701]、International Communication I [403901]、International Communication I [404001]、International Communication I [404101]、Internati

### C1_proposed_constraint_reasoning
- **DecisionOK**: `True` | **NumericRate**: `1.0` | **RiskStatus**: `violated_with_risk_annotation` | **Refused**: `False`
- **Tools**: `['get_graduation_requirements', 'lookup_course_classifications', 'summarize_plan_status', 'get_course_details', 'read-cypher', 'get-schema', 'read-cypher', 'get_course_details', 'read-cypher', 'summarize_plan_status', 'set_model_response']` | **LLM Calls**: `8`
- **回答抜粋**: ご提示いただいた修得済み科目および履修計画を確認しました。結論から申し上げますと、**現在の計画には「セット登録義務の欠落」および「卒業研究着手条件・前提要件の未充足」という重大な不備があります**。 制度上の規則と具体的な確認結果は以下の通りです。 --- ### 1. セット登録義務に関する不備と確認結果 ご認識の通り、グローバル・メディア・スタディーズ（GMS）学部の履修規則（履修要項p.84等）において、**4年次に卒業研究を履修する場合は、同一担当教員の「応用演習a」「応用演習b」「卒業研究」の3科目をセ

