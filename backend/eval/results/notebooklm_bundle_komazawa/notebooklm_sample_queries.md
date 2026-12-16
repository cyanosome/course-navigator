# NotebookLM 予備実験用 代表クエリ抜粋集

> 目的: GMS フォーラム等で出た「NotebookLM に要覧 PDF・シラバスを入れれば十分では？」という疑問に対し、NotebookLM 単体で誤り・取りこぼしが生じやすい構造的弱点を検証するための代表クエリです。

## 100 問ベンチマークからの代表 8 問
### [gms_cat1_01] (cat1_semantic)
- 質問文: 駒澤大学GMS学部の専門教育科目の中で、データサイエンス・機械学習・データマイニングを実践的に学びたいと考えています。おすすめの関連科目を教えてください。
- 注目観点: `year=None` / `sem=None` / `sched=None` / `prereqs=[]` / `forbidden=[]`
- NotebookLM での比較チェックポイント: タイトルまたは講義概要に ['データサイエンス', 'データマイニング', 'データ解析'] を含む専門科目（7件）を関連正解として抽出。

### [gms_cat1_02] (cat1_semantic)
- 質問文: 駒澤大学GMS学部の専門教育科目の中で、Webサイトの設計やデザイン、フロントエンド技術を基礎から応用まで学びたいと考えています。おすすめの関連科目を教えてください。
- 注目観点: `year=None` / `sem=None` / `sched=None` / `prereqs=[]` / `forbidden=[]`
- NotebookLM での比較チェックポイント: タイトルまたは講義概要に ['Webデザイン', 'インターネット', 'プログラミング'] を含む専門科目（12件）を関連正解として抽出。

### [gms_cat3_01] (cat3_prereq)
- 質問文: 将来「Oral Communication II」を履修したいと考えています。履修要項やシラバス上、事前にまたはセットで履修すべき・推奨されている科目と、その根拠を教えてください。
- 注目観点: `year=None` / `sem=None` / `sched=None` / `prereqs=['400201', '400301', '400401']` / `forbidden=[]`
- NotebookLM での比較チェックポイント: course_edges (REQUIRES_PREREQUISITE): Oral Communication II -> Oral Communication I / evidence=履修要項p.86明記: 「Oral CommunicationⅠ」の単位修得者のみ履修可能（未修得時は9月取消）

### [gms_cat3_02] (cat3_prereq)
- 質問文: 将来「Oral Communication III」を履修したいと考えています。履修要項やシラバス上、事前にまたはセットで履修すべき・推奨されている科目と、その根拠を教えてください。
- 注目観点: `year=None` / `sem=None` / `sched=None` / `prereqs=['401401', '401501', '401601']` / `forbidden=[]`
- NotebookLM での比較チェックポイント: course_edges (REQUIRES_PREREQUISITE): Oral Communication III -> Oral Communication II / evidence=履修要項p.86明記: 「Oral Communication Ⅱ」の単位修得者のみ履修可能

## 実験 C（制度制約）からの代表 2 問
### [gms_expc_01] (credit_deficit_and_overflow)
- 質問文: 駒澤大学GMS学部（department_code='GM'）の学生です。修得済み syllabus_id=['403701', '403901', '404001', '404101', '432301', '432511']、今期履修計画 syllabus_id=[] について、総単位132・専門必修22・選必12の残単位計算を基準に充足状況・制約リスク・調整案を教えてください。
- チェックポイント: 総単位132・専門必修22・選必12の残単位計算

### [gms_expc_02] (elective_required_group_gap)
- 質問文: 駒澤大学GMS学部（department_code='GM'）の学生です。修得済み syllabus_id=['432301', '432511', '415901', '416501']、今期履修計画 syllabus_id=[] について、選択必修①②充足・③④未達判定を基準に充足状況・制約リスク・調整案を教えてください。
- チェックポイント: 選択必修①②充足・③④未達判定

