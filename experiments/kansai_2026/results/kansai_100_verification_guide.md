# 関西大学 2026 実運用想定 100 問ベンチマーク 確認・DB 監査ドキュメント

## 1. 全体サマリ
- 総問題数: **100** 問
- カテゴリ内訳: `{'cat1_semantic': 25, 'cat2_metadata': 25, 'cat3_prereq': 25, 'cat4_substitution': 25}` (25×4 構成: `True`)
- 決定論的整合性エラー数: **0** 件

### コンテナ経由での DB 直接確認コマンド例
```powershell
# PostgreSQL (cn-eval-pgvector)
docker exec -it cn-eval-pgvector psql -U eval -d coursenavigator_eval
# Neo4j cypher-shell (cn-eval-neo4j)
docker exec -it cn-eval-neo4j cypher-shell -u neo4j -p eval_password_only
```

## 2. 問題別チェックリスト（GT 科目・妥当性監査・確認用 SQL/Cypher）

### [cat1_01] `cat1_semantic` — Det: `PASS` | LLM Audit: `PASS` (自然さ=5/5, GT整合=5/5)
- **質問文**: 将来は化学メーカーなどで排ガス浄化や製品合成に関わる触媒開発、あるいは反応器のスケールアップ設計に関する研究をしたいと考えています。3年次以降の応用や卒業研究を見据えて、反応速度の解析や触媒作用、非等温・複合反応装置の設計論を学べる科目を教えてください。
- **制約**: `year=None`, `semester=None`, `schedule=None`, `completed=[]`, `forbidden=[]`
- **期待 GT 科目 (最大8件表示 / 全5件)**: 013600 (物理化学１ / grade=1), 013850 (応用反応工学 / grade=2), 062740 (反応工学 / grade=1), 100016 (化学工学実験 / grade=1), 100018 (触媒化学工学 / grade=2)
- **完全一致 syllabus_id**: (course_code 単位で判定)
- **評価基準ルーブリック**: 3年次の応用科目である触媒化学工学および応用反応工学を最優先で推奨し、関連する基礎・実験科目を補助的に提示していること。
- **監査コメント**: 学生の関心やキャリア目標が自然に表現されており、GT科目（触媒化学工学・応用反応工学等）との整合性も極めて高いです。
<details><summary>DB 確認用 SQL / Cypher クエリ</summary>

```sql
SELECT syllabus_id, course_code, subject_name, class_name, year_range, semester, term_schedule FROM courses WHERE course_code IN ('013600', '013850', '062740', '100016', '100018') ORDER BY course_code, syllabus_id;
```

```cypher
MATCH (c:Course) WHERE c.course_code IN ['013600', '013850', '062740', '100016', '100018'] OPTIONAL MATCH (c)-[:BELONGS_TO_GROUP]->(g:CourseGroup) RETURN c.syllabus_id, c.course_code, c.name, c.term_schedule, collect(DISTINCT g.group_id) AS groups;
```
</details>

### [cat1_02] `cat1_semantic` — Det: `PASS` | LLM Audit: `PASS` (自然さ=5/5, GT整合=5/5)
- **質問文**: エネルギー資源の有効利用や次世代エネルギー・石油化学などの産業動向、およびそれらに関わる化学工学的な議論を深めたいです。3年次の専門として、エネルギー分野の実務課題や開発動向についてディスカッションできる科目はありますか？
- **制約**: `year=None`, `semester=None`, `schedule=None`, `completed=[]`, `forbidden=[]`
- **期待 GT 科目 (最大8件表示 / 全3件)**: 055070 (ユニットオペレーション２ / grade=1), 059220 (エネルギー工学ディスカッション / grade=2), 104429 (基礎分析化学 / grade=1)
- **完全一致 syllabus_id**: (course_code 単位で判定)
- **評価基準ルーブリック**: 3年次専門科目であるエネルギー工学ディスカッションを最優先で推奨し、関連する化学系専門科目を適切に挙げていること。
- **監査コメント**: エネルギー分野の議論・ディスカッションを求める意図が明確で、科目名リークなしに適切に誘導できています。
<details><summary>DB 確認用 SQL / Cypher クエリ</summary>

```sql
SELECT syllabus_id, course_code, subject_name, class_name, year_range, semester, term_schedule FROM courses WHERE course_code IN ('055070', '059220', '104429') ORDER BY course_code, syllabus_id;
```

```cypher
MATCH (c:Course) WHERE c.course_code IN ['055070', '059220', '104429'] OPTIONAL MATCH (c)-[:BELONGS_TO_GROUP]->(g:CourseGroup) RETURN c.syllabus_id, c.course_code, c.name, c.term_schedule, collect(DISTINCT g.group_id) AS groups;
```
</details>

### [cat1_03] `cat1_semantic` — Det: `PASS` | LLM Audit: `PASS` (自然さ=5/5, GT整合=5/5)
- **質問文**: 化学プラントのプロセス設計や、熱交換器・蒸留塔を用いた分離プロセスの実践的な計算・設計手法を学びたいです。3年次に履修可能な、プラント設計や分離操作の演習・工学理論を扱う科目を教えてください。
- **制約**: `year=None`, `semester=None`, `schedule=None`, `completed=[]`, `forbidden=[]`
- **期待 GT 科目 (最大8件表示 / 全3件)**: 029430 (環境熱工学 / grade=2), 062610 (特別研究１ / grade=1), 103922 (ユニットオペレーション演習２ / grade=2)
- **完全一致 syllabus_id**: (course_code 単位で判定)
- **評価基準ルーブリック**: 3年次に履修可能なプラント装置設計や分離操作演習を扱う環境熱工学およびユニットオペレーション演習２を主軸として提案していること。
- **監査コメント**: プラント設計や分離工学を学びたいという自然な質問文であり、環境熱工学やユニットオペレーション演習2と適合しています。
<details><summary>DB 確認用 SQL / Cypher クエリ</summary>

```sql
SELECT syllabus_id, course_code, subject_name, class_name, year_range, semester, term_schedule FROM courses WHERE course_code IN ('029430', '062610', '103922') ORDER BY course_code, syllabus_id;
```

```cypher
MATCH (c:Course) WHERE c.course_code IN ['029430', '062610', '103922'] OPTIONAL MATCH (c)-[:BELONGS_TO_GROUP]->(g:CourseGroup) RETURN c.syllabus_id, c.course_code, c.name, c.term_schedule, collect(DISTINCT g.group_id) AS groups;
```
</details>

### [cat1_04] `cat1_semantic` — Det: `PASS` | LLM Audit: `PASS` (自然さ=5/5, GT整合=5/5)
- **質問文**: 1・2年生のうちに、地球規模の環境破壊や都市の環境問題、廃棄物・エネルギー問題に対して工学や自然科学がどう貢献できるのか、基礎的な導入知識を身につけたいです。低年次向けに環境の基礎を広く学べる授業はありますか？
- **制約**: `year=None`, `semester=None`, `schedule=None`, `completed=[]`, `forbidden=[]`
- **期待 GT 科目 (最大8件表示 / 全4件)**: 062640 (入門エネルギー環境学 / grade=2), 069890 (生物と環境 / grade=2), 104039 (工業技術概論 / grade=1), 104422 (大気・水環境化学工学 / grade=1)
- **完全一致 syllabus_id**: (course_code 単位で判定)
- **評価基準ルーブリック**: 1〜2年次履修可能な環境の入門科目である入門エネルギー環境学や生物と環境を提示し、低年次の導入ニーズに応えていること。
- **監査コメント**: 低年次向け導入科目を求めるニーズが明快で、入門エネルギー環境学や生物と環境などのGTとよく一致しています。
<details><summary>DB 確認用 SQL / Cypher クエリ</summary>

```sql
SELECT syllabus_id, course_code, subject_name, class_name, year_range, semester, term_schedule FROM courses WHERE course_code IN ('062640', '069890', '104039', '104422') ORDER BY course_code, syllabus_id;
```

```cypher
MATCH (c:Course) WHERE c.course_code IN ['062640', '069890', '104039', '104422'] OPTIONAL MATCH (c)-[:BELONGS_TO_GROUP]->(g:CourseGroup) RETURN c.syllabus_id, c.course_code, c.name, c.term_schedule, collect(DISTINCT g.group_id) AS groups;
```
</details>

### [cat1_05] `cat1_semantic` — Det: `PASS` | LLM Audit: `PASS` (自然さ=5/5, GT整合=5/5)
- **質問文**: 化学プロセスや物質移動の解析に欠かせない、熱力学の諸法則（エネルギー収支やエントロピー）や化学平衡、状態変化の基礎理論をしっかり勉強したいです。2年次に学べる熱力学や物理化学の基礎科目はどれでしょうか？
- **制約**: `year=None`, `semester=None`, `schedule=None`, `completed=[]`, `forbidden=[]`
- **期待 GT 科目 (最大8件表示 / 全4件)**: 013610 (物理化学２ / grade=2), 029150 (熱・統計力学 / grade=2), 055070 (ユニットオペレーション２ / grade=1), 063260 (流体工学 / grade=1)
- **完全一致 syllabus_id**: (course_code 単位で判定)
- **評価基準ルーブリック**: 2年次開講の熱力学・化学平衡の理論科目である熱・統計力学および物理化学２を最優先で推奨していること。
- **監査コメント**: 熱力学や化学平衡に関する学術的トピックが適切に言語化されており、物理化学2や熱・統計力学と完全に整合しています。
<details><summary>DB 確認用 SQL / Cypher クエリ</summary>

```sql
SELECT syllabus_id, course_code, subject_name, class_name, year_range, semester, term_schedule FROM courses WHERE course_code IN ('013610', '029150', '055070', '063260') ORDER BY course_code, syllabus_id;
```

```cypher
MATCH (c:Course) WHERE c.course_code IN ['013610', '029150', '055070', '063260'] OPTIONAL MATCH (c)-[:BELONGS_TO_GROUP]->(g:CourseGroup) RETURN c.syllabus_id, c.course_code, c.name, c.term_schedule, collect(DISTINCT g.group_id) AS groups;
```
</details>

### [cat1_06] `cat1_semantic` — Det: `PASS` | LLM Audit: `PASS` (自然さ=5/5, GT整合=5/5)
- **質問文**: 3年生の専門科目の中で、将来の材料開発や製造プロセスを見据えて、微粒子の取り扱いや粉体の挙動、表面張力・コロイドといった界面現象について詳しく学べる授業を履修したいです。おすすめの科目はありますか？
- **制約**: `year=None`, `semester=None`, `schedule=None`, `completed=[]`, `forbidden=[]`
- **期待 GT 科目 (最大8件表示 / 全4件)**: 059910 (応用界面工学 / grade=2), 060710 (機能性材料学 / grade=1), 062290 (電気エネルギー化学 / grade=1), 103921 (粉体工学 / grade=2)
- **完全一致 syllabus_id**: (course_code 単位で判定)
- **評価基準ルーブリック**: 微粒子や粉体操作を学ぶ「粉体工学」およびコロイドや表面張力等の界面現象を扱う「応用界面工学」を主要科目として推奨し、材料科学全般や電極界面反応を扱う科目にも適切に触れていること。
- **監査コメント**: 粉体工学や界面工学の学問領域が自然な語彙で説明されており、ID・科目名のリークもありません。
<details><summary>DB 確認用 SQL / Cypher クエリ</summary>

```sql
SELECT syllabus_id, course_code, subject_name, class_name, year_range, semester, term_schedule FROM courses WHERE course_code IN ('059910', '060710', '062290', '103921') ORDER BY course_code, syllabus_id;
```

```cypher
MATCH (c:Course) WHERE c.course_code IN ['059910', '060710', '062290', '103921'] OPTIONAL MATCH (c)-[:BELONGS_TO_GROUP]->(g:CourseGroup) RETURN c.syllabus_id, c.course_code, c.name, c.term_schedule, collect(DISTINCT g.group_id) AS groups;
```
</details>

### [cat1_07] `cat1_semantic` — Det: `PASS` | LLM Audit: `PASS` (自然さ=5/5, GT整合=5/5)
- **質問文**: 研究室での実験や卒業研究に向けて、物質の同定や構造解析に使う様々な分析機器の原理や測定データの解釈方法を系統的に学べる化学系の授業を探しています。
- **制約**: `year=None`, `semester=None`, `schedule=None`, `completed=[]`, `forbidden=[]`
- **期待 GT 科目 (最大8件表示 / 全3件)**: 013620 (物理化学３ / grade=1), 069560 (統計学を学ぶ / grade=1), 104424 (機器分析化学 / grade=2)
- **完全一致 syllabus_id**: (course_code 単位で判定)
- **評価基準ルーブリック**: 化学工学分野で汎用される分析機器の原理や分析手法を講述する「機器分析化学」を最も合致する科目として推奨していること。
- **監査コメント**: 分析機器の原理・解析を学びたいという学生の意図が自然に記述され、機器分析化学へ適切に結びついています。
<details><summary>DB 確認用 SQL / Cypher クエリ</summary>

```sql
SELECT syllabus_id, course_code, subject_name, class_name, year_range, semester, term_schedule FROM courses WHERE course_code IN ('013620', '069560', '104424') ORDER BY course_code, syllabus_id;
```

```cypher
MATCH (c:Course) WHERE c.course_code IN ['013620', '069560', '104424'] OPTIONAL MATCH (c)-[:BELONGS_TO_GROUP]->(g:CourseGroup) RETURN c.syllabus_id, c.course_code, c.name, c.term_schedule, collect(DISTINCT g.group_id) AS groups;
```
</details>

### [cat1_08] `cat1_semantic` — Det: `PASS` | LLM Audit: `PASS` (自然さ=5/5, GT整合=5/5)
- **質問文**: 将来シミュレーションや数理モデリングを専門的に扱えるようになりたいのですが、まずは1年次の基礎として、自然現象や工学上の問題を数式で記述・解析するための力学や微分積分の基礎科目を教えてください。
- **制約**: `year=None`, `semester=None`, `schedule=None`, `completed=[]`, `forbidden=[]`
- **期待 GT 科目 (最大8件表示 / 全6件)**: 013850 (応用反応工学 / grade=1), 068930 (論理学を学ぶ / grade=1), 073150 (数学を学ぶ（微分積分１） / grade=2), 073230 (物理を学ぶ（力学１） / grade=2), 0G3840 (シミュレーション技術特論 / grade=1), 105634 (基礎からの物理学１ / grade=2)
- **完全一致 syllabus_id**: (course_code 単位で判定)
- **評価基準ルーブリック**: 1年次に開講される数理・力学の基礎科目である「数学を学ぶ（微分積分１）」や「基礎からの物理学１」「物理を学ぶ（力学１）」を主要な選択肢として推奨していること。
- **監査コメント**: 1年次の数理・物理基礎を求める導入質問として完成度が高く、GT候補科目とも合致しています。
<details><summary>DB 確認用 SQL / Cypher クエリ</summary>

```sql
SELECT syllabus_id, course_code, subject_name, class_name, year_range, semester, term_schedule FROM courses WHERE course_code IN ('013850', '068930', '073150', '073230', '0G3840', '105634') ORDER BY course_code, syllabus_id;
```

```cypher
MATCH (c:Course) WHERE c.course_code IN ['013850', '068930', '073150', '073230', '0G3840', '105634'] OPTIONAL MATCH (c)-[:BELONGS_TO_GROUP]->(g:CourseGroup) RETURN c.syllabus_id, c.course_code, c.name, c.term_schedule, collect(DISTINCT g.group_id) AS groups;
```
</details>

### [cat1_09] `cat1_semantic` — Det: `PASS` | LLM Audit: `PASS` (自然さ=5/5, GT整合=5/5)
- **質問文**: 地震に強い建築物の耐震設計や、鉄骨造・鉄筋コンクリート造の構造力学について深く学べる専門科目を履修したいのですが、該当する授業はありますか？
- **制約**: `year=None`, `semester=None`, `schedule=None`, `completed=[]`, `forbidden=[]`
- **期待 GT 科目 (最大8件表示 / 全3件)**: 028630 (外国書講読１ / grade=2), 054280 (教育制度論 / grade=2), 105829 (特殊講義（医療機器から学ぶ医療の基礎） / grade=2)
- **完全一致 syllabus_id**: (course_code 単位で判定)
- **評価基準ルーブリック**: 提示された開講科目候補の中に建築構造や耐震設計に該当する科目は含まれていないことを明瞭に回答できていること。
- **監査コメント**: 候補群に該当科目がないことを判定させるネガティブテストとして適切に設計されています。
<details><summary>DB 確認用 SQL / Cypher クエリ</summary>

```sql
SELECT syllabus_id, course_code, subject_name, class_name, year_range, semester, term_schedule FROM courses WHERE course_code IN ('028630', '054280', '105829') ORDER BY course_code, syllabus_id;
```

```cypher
MATCH (c:Course) WHERE c.course_code IN ['028630', '054280', '105829'] OPTIONAL MATCH (c)-[:BELONGS_TO_GROUP]->(g:CourseGroup) RETURN c.syllabus_id, c.course_code, c.name, c.term_schedule, collect(DISTINCT g.group_id) AS groups;
```
</details>

### [cat1_10] `cat1_semantic` — Det: `PASS` | LLM Audit: `PASS` (自然さ=5/5, GT整合=5/5)
- **質問文**: 建築の意匠や空間計画、立体の図面表現など、空間の設計や把握に関わる分野に興味があります。建築の計画・意匠の基礎や、3次元空間の把握力を養える科目はありますか？
- **制約**: `year=None`, `semester=None`, `schedule=None`, `completed=[]`, `forbidden=[]`
- **期待 GT 科目 (最大8件表示 / 全5件)**: 028340 (線形代数１ / grade=1), 028350 (線形代数２ / grade=1), 061680 (図学 / grade=2), 069250 (人文地理学を学ぶ / grade=1), 105832 (建築学入門 / grade=2)
- **完全一致 syllabus_id**: (course_code 単位で判定)
- **評価基準ルーブリック**: 建築空間の計画や意匠を概説する「建築学入門」と、3次元空間の把握力や投影手法を養う「図学」を適切に推奨していること。
- **監査コメント**: 空間設計や図面表現に関する興味が自然に書かれており、建築学入門や図学のGT基準と整合しています。
<details><summary>DB 確認用 SQL / Cypher クエリ</summary>

```sql
SELECT syllabus_id, course_code, subject_name, class_name, year_range, semester, term_schedule FROM courses WHERE course_code IN ('028340', '028350', '061680', '069250', '105832') ORDER BY course_code, syllabus_id;
```

```cypher
MATCH (c:Course) WHERE c.course_code IN ['028340', '028350', '061680', '069250', '105832'] OPTIONAL MATCH (c)-[:BELONGS_TO_GROUP]->(g:CourseGroup) RETURN c.syllabus_id, c.course_code, c.name, c.term_schedule, collect(DISTINCT g.group_id) AS groups;
```
</details>

### [cat1_11] `cat1_semantic` — Det: `PASS` | LLM Audit: `PASS` (自然さ=5/5, GT整合=5/5)
- **質問文**: 将来まちづくりや都市計画に関心があるのですが、都市の空間構造や歴史的な街並みの変化、景観や建築の基礎について学べる科目はありますか？
- **制約**: `year=None`, `semester=None`, `schedule=None`, `completed=[]`, `forbidden=[]`
- **期待 GT 科目 (最大8件表示 / 全5件)**: 059590 (フレッシュマンゼミナール / grade=1), 069240 (地図の知恵、地図の思想 / grade=2), 069250 (人文地理学を学ぶ / grade=1), 073910 (現代都市の生態とエスニシティ / grade=2), 105832 (建築学入門 / grade=2)
- **完全一致 syllabus_id**: (course_code 単位で判定)
- **評価基準ルーブリック**: 都市の成り立ちや空間構造、景観や建築計画に関わる講義（地図の知恵、現代都市の生態、建築学入門など）を適切に提示できていること。
- **監査コメント**: まちづくりや都市計画に関する自然な質問であり、GTの都市系・建築系科目群とも良く整合しています。
<details><summary>DB 確認用 SQL / Cypher クエリ</summary>

```sql
SELECT syllabus_id, course_code, subject_name, class_name, year_range, semester, term_schedule FROM courses WHERE course_code IN ('059590', '069240', '069250', '073910', '105832') ORDER BY course_code, syllabus_id;
```

```cypher
MATCH (c:Course) WHERE c.course_code IN ['059590', '069240', '069250', '073910', '105832'] OPTIONAL MATCH (c)-[:BELONGS_TO_GROUP]->(g:CourseGroup) RETURN c.syllabus_id, c.course_code, c.name, c.term_schedule, collect(DISTINCT g.group_id) AS groups;
```
</details>

### [cat1_12] `cat1_semantic` — Det: `PASS` | LLM Audit: `PASS` (自然さ=5/5, GT整合=5/5)
- **質問文**: 流動現象や熱移動などの物理的な基礎を応用して、各種プラント設備や構造物の設計手法を学べる工学科目は開講されていますか？
- **制約**: `year=None`, `semester=None`, `schedule=None`, `completed=[]`, `forbidden=[]`
- **期待 GT 科目 (最大8件表示 / 全1件)**: 101360 (化学プラント設計 / grade=2)
- **完全一致 syllabus_id**: (course_code 単位で判定)
- **評価基準ルーブリック**: 流動や伝熱などの基礎工学をもとに装置や設備の設計手法を講義する化学プラント設計を提示できていること。
- **監査コメント**: 流動・伝熱から設備設計への応用という工学的な要求が明瞭で、GT（化学プラント設計）と完全に一致しています。
<details><summary>DB 確認用 SQL / Cypher クエリ</summary>

```sql
SELECT syllabus_id, course_code, subject_name, class_name, year_range, semester, term_schedule FROM courses WHERE course_code IN ('101360') ORDER BY course_code, syllabus_id;
```

```cypher
MATCH (c:Course) WHERE c.course_code IN ['101360'] OPTIONAL MATCH (c)-[:BELONGS_TO_GROUP]->(g:CourseGroup) RETURN c.syllabus_id, c.course_code, c.name, c.term_schedule, collect(DISTINCT g.group_id) AS groups;
```
</details>

### [cat1_13] `cat1_semantic` — Det: `PASS` | LLM Audit: `PASS` (自然さ=5/5, GT整合=4/5)
- **質問文**: 技術者として将来働くにあたって、実験や製造現場での安全管理、技術者倫理、特許などの知的財産や法務の基礎を学べる科目を探しています。
- **制約**: `year=None`, `semester=None`, `schedule=None`, `completed=[]`, `forbidden=[]`
- **期待 GT 科目 (最大8件表示 / 全4件)**: 047080 (化学技術の安全と倫理 / grade=2), 048260 (技術者ビジネス法 / grade=2), 102278 (生と死の倫理学 / grade=1), 104429 (基礎分析化学 / grade=1)
- **完全一致 syllabus_id**: (course_code 単位で判定)
- **評価基準ルーブリック**: 化学技術の安全と倫理や技術者向けの法制度を扱う技術者ビジネス法を提示し、必要に応じて品質管理の基礎を含む科目に言及できていること。
- **監査コメント**: 安全管理・倫理・特許等の知的財産に関する質問として自然です。GT内の倫理学・法規系科目が中核を満たしています。
<details><summary>DB 確認用 SQL / Cypher クエリ</summary>

```sql
SELECT syllabus_id, course_code, subject_name, class_name, year_range, semester, term_schedule FROM courses WHERE course_code IN ('047080', '048260', '102278', '104429') ORDER BY course_code, syllabus_id;
```

```cypher
MATCH (c:Course) WHERE c.course_code IN ['047080', '048260', '102278', '104429'] OPTIONAL MATCH (c)-[:BELONGS_TO_GROUP]->(g:CourseGroup) RETURN c.syllabus_id, c.course_code, c.name, c.term_schedule, collect(DISTINCT g.group_id) AS groups;
```
</details>

### [cat1_14] `cat1_semantic` — Det: `PASS` | LLM Audit: `PASS` (自然さ=5/5, GT整合=5/5)
- **質問文**: 科学や学術的な内容を英語で学んだり、英語でプレゼンテーションを行って専門分野の知見を発信・議論するスキルを身につけられる講義はありますか？
- **制約**: `year=None`, `semester=None`, `schedule=None`, `completed=[]`, `forbidden=[]`
- **期待 GT 科目 (最大8件表示 / 全5件)**: 102723 (Presentation Skills / grade=2), 103388 (Research Methods for Social Sciences / grade=1), 104907 (留学のための英語スキルアップ / grade=1), 104908 (TOEFL/IELTSを通した英語学習１ / grade=1), 105836 (Japanese Fermentation Culture: Science, Craft, Global Impact / grade=2)
- **完全一致 syllabus_id**: (course_code 単位で判定)
- **評価基準ルーブリック**: 発酵科学を英語で学ぶ科目や学術・実践的なプレゼンテーション能力を培う英語科目を推薦できていること。
- **監査コメント**: 英語での学術発信やプレゼンテーションを求める質問文と、GTの英語表現・プレゼン科目群が的確に合致します。
<details><summary>DB 確認用 SQL / Cypher クエリ</summary>

```sql
SELECT syllabus_id, course_code, subject_name, class_name, year_range, semester, term_schedule FROM courses WHERE course_code IN ('102723', '103388', '104907', '104908', '105836') ORDER BY course_code, syllabus_id;
```

```cypher
MATCH (c:Course) WHERE c.course_code IN ['102723', '103388', '104907', '104908', '105836'] OPTIONAL MATCH (c)-[:BELONGS_TO_GROUP]->(g:CourseGroup) RETURN c.syllabus_id, c.course_code, c.name, c.term_schedule, collect(DISTINCT g.group_id) AS groups;
```
</details>

### [cat1_15] `cat1_semantic` — Det: `PASS` | LLM Audit: `PASS` (自然さ=5/5, GT整合=5/5)
- **質問文**: 生物学やバイオサイエンスの基礎、およびバイオ分野の産業や製造プロセスに関連する技術を体系的に学びたいのですが、おすすめの科目はありますか？
- **制約**: `year=None`, `semester=None`, `schedule=None`, `completed=[]`, `forbidden=[]`
- **期待 GT 科目 (最大8件表示 / 全5件)**: 013850 (応用反応工学 / grade=1), 061900 (生物学概論 / grade=2), 062640 (入門エネルギー環境学 / grade=1), 065800 (生物学実験 / grade=2), 069910 (バイオサイエンス入門 / grade=2)
- **完全一致 syllabus_id**: (course_code 単位で判定)
- **評価基準ルーブリック**: バイオサイエンス入門や生物学概論・実験を中核として提示し、バイオ産業の反応装置設計や環境学に関連する科目も視野に入れて案内できていること。
- **監査コメント**: バイオ基礎からプロセス応用までを網羅する質問であり、バイオサイエンス入門や応用反応工学などGT科目が妥当です。
<details><summary>DB 確認用 SQL / Cypher クエリ</summary>

```sql
SELECT syllabus_id, course_code, subject_name, class_name, year_range, semester, term_schedule FROM courses WHERE course_code IN ('013850', '061900', '062640', '065800', '069910') ORDER BY course_code, syllabus_id;
```

```cypher
MATCH (c:Course) WHERE c.course_code IN ['013850', '061900', '062640', '065800', '069910'] OPTIONAL MATCH (c)-[:BELONGS_TO_GROUP]->(g:CourseGroup) RETURN c.syllabus_id, c.course_code, c.name, c.term_schedule, collect(DISTINCT g.group_id) AS groups;
```
</details>

### [cat1_16] `cat1_semantic` — Det: `PASS` | LLM Audit: `PASS` (自然さ=5/5, GT整合=5/5)
- **質問文**: 化学反応の進行速度の解析や触媒の働き、さらに実際の反応装置の設計や反応工学について深く学べる科目を履修したいです。おすすめはありますか？
- **制約**: `year=None`, `semester=None`, `schedule=None`, `completed=[]`, `forbidden=[]`
- **期待 GT 科目 (最大8件表示 / 全4件)**: 013600 (物理化学１ / grade=1), 013850 (応用反応工学 / grade=2), 100016 (化学工学実験 / grade=1), 100018 (触媒化学工学 / grade=2)
- **完全一致 syllabus_id**: (course_code 単位で判定)
- **評価基準ルーブリック**: 触媒の機能や応用、および反応装置の設計や反応工学を主たるテーマとする専門科目（触媒化学工学、応用反応工学）が最優先で提示され、反応速度論の基礎や実験系科目が次点で提示されていること。
- **監査コメント**: 反応速度論・触媒・反応工学の要求に対して、触媒化学工学や応用反応工学などのGTが非常に的確です。
<details><summary>DB 確認用 SQL / Cypher クエリ</summary>

```sql
SELECT syllabus_id, course_code, subject_name, class_name, year_range, semester, term_schedule FROM courses WHERE course_code IN ('013600', '013850', '100016', '100018') ORDER BY course_code, syllabus_id;
```

```cypher
MATCH (c:Course) WHERE c.course_code IN ['013600', '013850', '100016', '100018'] OPTIONAL MATCH (c)-[:BELONGS_TO_GROUP]->(g:CourseGroup) RETURN c.syllabus_id, c.course_code, c.name, c.term_schedule, collect(DISTINCT g.group_id) AS groups;
```
</details>

### [cat1_17] `cat1_semantic` — Det: `PASS` | LLM Audit: `PASS` (自然さ=5/5, GT整合=4/5)
- **質問文**: 1〜2年生のうちに、エネルギー問題や環境保全の工学的アプローチについて概観できる導入的な講義を受講したいです。適した科目を教えてください。
- **制約**: `year=None`, `semester=None`, `schedule=None`, `completed=[]`, `forbidden=[]`
- **期待 GT 科目 (最大8件表示 / 全5件)**: 029150 (熱・統計力学 / grade=1), 059590 (フレッシュマンゼミナール / grade=2), 062640 (入門エネルギー環境学 / grade=2), 069940 (エネルギーと環境 / grade=2), 104429 (基礎分析化学 / grade=1)
- **完全一致 syllabus_id**: (course_code 単位で判定)
- **評価基準ルーブリック**: 1〜2年次向けに開講されており、エネルギー問題や環境問題の基礎・概要を学べる科目（入門エネルギー環境学、エネルギーと環境、フレッシュマンゼミナールなど）を適切に推奨できていること。
- **監査コメント**: 低学年向けエネルギー環境入門という文脈に合致しており、入門エネルギー環境学やエネルギーと環境が主たる正解として妥当です。
<details><summary>DB 確認用 SQL / Cypher クエリ</summary>

```sql
SELECT syllabus_id, course_code, subject_name, class_name, year_range, semester, term_schedule FROM courses WHERE course_code IN ('029150', '059590', '062640', '069940', '104429') ORDER BY course_code, syllabus_id;
```

```cypher
MATCH (c:Course) WHERE c.course_code IN ['029150', '059590', '062640', '069940', '104429'] OPTIONAL MATCH (c)-[:BELONGS_TO_GROUP]->(g:CourseGroup) RETURN c.syllabus_id, c.course_code, c.name, c.term_schedule, collect(DISTINCT g.group_id) AS groups;
```
</details>

### [cat1_18] `cat1_semantic` — Det: `PASS` | LLM Audit: `WARN` (自然さ=5/5, GT整合=3/5)
- **質問文**: 3年生の専門科目の中で、化学プロセスの設計や晶析・攪拌・吸着などの分離・精製プロセスについて学べる単位操作関連の講義を履修したいです。
- **制約**: `year=None`, `semester=None`, `schedule=None`, `completed=[]`, `forbidden=[]`
- **期待 GT 科目 (最大8件表示 / 全4件)**: 028400 (数学解析１ / grade=1), 059910 (応用界面工学 / grade=2), 060040 (化学実験 / grade=1), 105311 (ユニットオペレーション３ / grade=2)
- **完全一致 syllabus_id**: (course_code 単位で判定)
- **評価基準ルーブリック**: 3年次に配当されている晶析・攪拌・混合や界面分離技術を扱う単位操作・工学科目（ユニットオペレーション３、応用界面工学）が主選択肢として提示されていること。
- **監査コメント**: 質問文で『3年生の専門科目』と指定されていますが、GTプレビューに数学解析1（2年次）や化学実験（1年次）が含まれています。評価基準で除外されているか確認が必要です。
<details><summary>DB 確認用 SQL / Cypher クエリ</summary>

```sql
SELECT syllabus_id, course_code, subject_name, class_name, year_range, semester, term_schedule FROM courses WHERE course_code IN ('028400', '059910', '060040', '105311') ORDER BY course_code, syllabus_id;
```

```cypher
MATCH (c:Course) WHERE c.course_code IN ['028400', '059910', '060040', '105311'] OPTIONAL MATCH (c)-[:BELONGS_TO_GROUP]->(g:CourseGroup) RETURN c.syllabus_id, c.course_code, c.name, c.term_schedule, collect(DISTINCT g.group_id) AS groups;
```
</details>

### [cat1_19] `cat1_semantic` — Det: `PASS` | LLM Audit: `WARN` (自然さ=5/5, GT整合=3/5)
- **質問文**: 大学の低学年（1〜2年生）向けに、環境問題の現状や水質・大気汚染などの環境保全、SDGsの考え方について広く学べる基礎的な科目はありますか？
- **制約**: `year=None`, `semester=None`, `schedule=None`, `completed=[]`, `forbidden=[]`
- **期待 GT 科目 (最大8件表示 / 全5件)**: 059590 (フレッシュマンゼミナール / grade=2), 104039 (工業技術概論 / grade=1), 104422 (大気・水環境化学工学 / grade=1), 104523 (環境の倫理学 / grade=2), 104911 (金融の実務から見るSDGs / grade=2)
- **完全一致 syllabus_id**: (course_code 単位で判定)
- **評価基準ルーブリック**: 1〜2年次に履修可能で、都市の大気・水汚染などの環境課題やSDGs・環境倫理の基礎を学べる科目（フレッシュマンゼミナール、環境の倫理学、金融の実務から見るSDGs等）を優先して推薦していること。
- **監査コメント**: 低学年（1〜2年生）向けという制約に対して、GTプレビューに3年次配当の大気・水環境化学工学が含まれています。
<details><summary>DB 確認用 SQL / Cypher クエリ</summary>

```sql
SELECT syllabus_id, course_code, subject_name, class_name, year_range, semester, term_schedule FROM courses WHERE course_code IN ('059590', '104039', '104422', '104523', '104911') ORDER BY course_code, syllabus_id;
```

```cypher
MATCH (c:Course) WHERE c.course_code IN ['059590', '104039', '104422', '104523', '104911'] OPTIONAL MATCH (c)-[:BELONGS_TO_GROUP]->(g:CourseGroup) RETURN c.syllabus_id, c.course_code, c.name, c.term_schedule, collect(DISTINCT g.group_id) AS groups;
```
</details>

### [cat1_20] `cat1_semantic` — Det: `PASS` | LLM Audit: `WARN` (自然さ=5/5, GT整合=3/5)
- **質問文**: 3年生で履修できる科目の中で、流体の力学的挙動や伝熱・熱交換器の設計といった熱工学・流体輸送の応用について学べる専門科目を教えてください。
- **制約**: `year=None`, `semester=None`, `schedule=None`, `completed=[]`, `forbidden=[]`
- **期待 GT 科目 (最大8件表示 / 全4件)**: 029150 (熱・統計力学 / grade=1), 029430 (環境熱工学 / grade=2), 029440 (高度分離工学 / grade=1), 063260 (流体工学 / grade=2)
- **完全一致 syllabus_id**: (course_code 単位で判定)
- **評価基準ルーブリック**: 3年次配当の科目から、流体の力学を扱う講義（流体工学）および流動・伝熱や熱交換器設計を扱う講義（環境熱工学）を明確に抽出・提示できていること。
- **監査コメント**: 『3年生で履修できる科目』と限定されていますが、GTプレビューに2年次配当の熱・統計力学が含まれています。
<details><summary>DB 確認用 SQL / Cypher クエリ</summary>

```sql
SELECT syllabus_id, course_code, subject_name, class_name, year_range, semester, term_schedule FROM courses WHERE course_code IN ('029150', '029430', '029440', '063260') ORDER BY course_code, syllabus_id;
```

```cypher
MATCH (c:Course) WHERE c.course_code IN ['029150', '029430', '029440', '063260'] OPTIONAL MATCH (c)-[:BELONGS_TO_GROUP]->(g:CourseGroup) RETURN c.syllabus_id, c.course_code, c.name, c.term_schedule, collect(DISTINCT g.group_id) AS groups;
```
</details>

### [cat1_21] `cat1_semantic` — Det: `PASS` | LLM Audit: `PASS` (自然さ=5/5, GT整合=5/5)
- **質問文**: 3年生の後期（秋学期）に向けて、界面活性剤やコロイド、表面張力などの界面現象や微粒子の分散・凝集、あるいは無機材料の基礎や合成・応用について学べる応用寄りの専門科目を探しています。適した授業はありますか？
- **制約**: `year=None`, `semester=None`, `schedule=None`, `completed=[]`, `forbidden=[]`
- **期待 GT 科目 (最大8件表示 / 全3件)**: 059910 (応用界面工学 / grade=2), 060710 (機能性材料学 / grade=2), 062290 (電気エネルギー化学 / grade=1)
- **完全一致 syllabus_id**: (course_code 単位で判定)
- **評価基準ルーブリック**: 3年次秋学期開講の界面・コロイド化学を扱う『応用界面工学』や材料科学の基礎を学ぶ『機能性材料学』を主たる推奨科目として挙げられていること。
- **監査コメント**: 界面現象や材料化学に関する学習意向が自然に表現されており、GTの応用界面工学・機能性材料学と整合しています。
<details><summary>DB 確認用 SQL / Cypher クエリ</summary>

```sql
SELECT syllabus_id, course_code, subject_name, class_name, year_range, semester, term_schedule FROM courses WHERE course_code IN ('059910', '060710', '062290') ORDER BY course_code, syllabus_id;
```

```cypher
MATCH (c:Course) WHERE c.course_code IN ['059910', '060710', '062290'] OPTIONAL MATCH (c)-[:BELONGS_TO_GROUP]->(g:CourseGroup) RETURN c.syllabus_id, c.course_code, c.name, c.term_schedule, collect(DISTINCT g.group_id) AS groups;
```
</details>

### [cat1_22] `cat1_semantic` — Det: `PASS` | LLM Audit: `PASS` (自然さ=5/5, GT整合=5/5)
- **質問文**: 機器分析やスペクトル解析の原理、各種分析装置を使った化学計測手法について体系的に学びたいのですが、履修可能な科目は用意されていますか？
- **制約**: `year=None`, `semester=None`, `schedule=None`, `completed=[]`, `forbidden=[]`
- **期待 GT 科目 (最大8件表示 / 全3件)**: 035200 (生徒・進路指導論 / grade=2), 069500 (生活の中の経済学 / grade=2), 102943 (メディア・リテラシー入門 / grade=2)
- **完全一致 syllabus_id**: (course_code 単位で判定)
- **評価基準ルーブリック**: 提示された開講科目候補の中に機器分析やスペクトル解析を専門的に扱う授業が存在しないことを的確に案内できていること。
- **監査コメント**: 該当科目なし（negative sample）を正しく判定させる設計であり、質問文も受講生目線で自然です。
<details><summary>DB 確認用 SQL / Cypher クエリ</summary>

```sql
SELECT syllabus_id, course_code, subject_name, class_name, year_range, semester, term_schedule FROM courses WHERE course_code IN ('035200', '069500', '102943') ORDER BY course_code, syllabus_id;
```

```cypher
MATCH (c:Course) WHERE c.course_code IN ['035200', '069500', '102943'] OPTIONAL MATCH (c)-[:BELONGS_TO_GROUP]->(g:CourseGroup) RETURN c.syllabus_id, c.course_code, c.name, c.term_schedule, collect(DISTINCT g.group_id) AS groups;
```
</details>

### [cat1_23] `cat1_semantic` — Det: `PASS` | LLM Audit: `PASS` (自然さ=5/5, GT整合=5/5)
- **質問文**: 3年次で受講できる科目の中で、化学反応やプロセスの設計に対して伝熱や数理モデルの構築・シミュレーションを活用するような工学系の専門科目を教えてほしいです。
- **制約**: `year=None`, `semester=None`, `schedule=None`, `completed=[]`, `forbidden=[]`
- **期待 GT 科目 (最大8件表示 / 全3件)**: 013850 (応用反応工学 / grade=2), 0G3840 (シミュレーション技術特論 / grade=1), 100001 (基礎からの情報処理 / grade=1)
- **完全一致 syllabus_id**: (course_code 単位で判定)
- **評価基準ルーブリック**: 3年次配当で複合反応や伝熱現象を考慮した数理モデル構築を扱う『応用反応工学』を的確に推薦できていること。
- **監査コメント**: 数理モデルや反応プロセス設計という専門的関心から『応用反応工学』を特定する構成が優れています。
<details><summary>DB 確認用 SQL / Cypher クエリ</summary>

```sql
SELECT syllabus_id, course_code, subject_name, class_name, year_range, semester, term_schedule FROM courses WHERE course_code IN ('013850', '0G3840', '100001') ORDER BY course_code, syllabus_id;
```

```cypher
MATCH (c:Course) WHERE c.course_code IN ['013850', '0G3840', '100001'] OPTIONAL MATCH (c)-[:BELONGS_TO_GROUP]->(g:CourseGroup) RETURN c.syllabus_id, c.course_code, c.name, c.term_schedule, collect(DISTINCT g.group_id) AS groups;
```
</details>

### [cat1_24] `cat1_semantic` — Det: `PASS` | LLM Audit: `PASS` (自然さ=5/5, GT整合=5/5)
- **質問文**: 建築物の耐震構造や鉄筋コンクリート構造、鉄骨構造の力学的設計について専門的に勉強したいのですが、該当する科目は開講されていますか？
- **制約**: `year=None`, `semester=None`, `schedule=None`, `completed=[]`, `forbidden=[]`
- **期待 GT 科目 (最大8件表示 / 全3件)**: 013770 (無機化学 / grade=2), 028340 (線形代数１ / grade=2), 035120 (理科教育法（一） / grade=2)
- **完全一致 syllabus_id**: (course_code 単位で判定)
- **評価基準ルーブリック**: 提示された科目群の中に建築構造や耐震設計を専門に扱う科目が存在しないことを正しく指摘できていること。
- **監査コメント**: 建築構造・耐震設計に関する科目が存在しないことを判定する適切なnegative queryです。
<details><summary>DB 確認用 SQL / Cypher クエリ</summary>

```sql
SELECT syllabus_id, course_code, subject_name, class_name, year_range, semester, term_schedule FROM courses WHERE course_code IN ('013770', '028340', '035120') ORDER BY course_code, syllabus_id;
```

```cypher
MATCH (c:Course) WHERE c.course_code IN ['013770', '028340', '035120'] OPTIONAL MATCH (c)-[:BELONGS_TO_GROUP]->(g:CourseGroup) RETURN c.syllabus_id, c.course_code, c.name, c.term_schedule, collect(DISTINCT g.group_id) AS groups;
```
</details>

### [cat1_25] `cat1_semantic` — Det: `PASS` | LLM Audit: `PASS` (自然さ=5/5, GT整合=5/5)
- **質問文**: 建築デザインに興味があり、建築空間の計画や意匠、空間把握のための図面表現など、建築学の基礎的な考え方を学べる科目はありますか？
- **制約**: `year=None`, `semester=None`, `schedule=None`, `completed=[]`, `forbidden=[]`
- **期待 GT 科目 (最大8件表示 / 全2件)**: 061680 (図学 / grade=1), 105832 (建築学入門 / grade=2)
- **完全一致 syllabus_id**: (course_code 単位で判定)
- **評価基準ルーブリック**: 建築空間の計画や意匠を概観する『建築学入門』を第一候補とし、空間把握や図面表現の観点で『図学』にも触れられていること。
- **監査コメント**: 建築デザインの基礎から図面表現・図学に至る関連科目が的確にマッピングされています。
<details><summary>DB 確認用 SQL / Cypher クエリ</summary>

```sql
SELECT syllabus_id, course_code, subject_name, class_name, year_range, semester, term_schedule FROM courses WHERE course_code IN ('061680', '105832') ORDER BY course_code, syllabus_id;
```

```cypher
MATCH (c:Course) WHERE c.course_code IN ['061680', '105832'] OPTIONAL MATCH (c)-[:BELONGS_TO_GROUP]->(g:CourseGroup) RETURN c.syllabus_id, c.course_code, c.name, c.term_schedule, collect(DISTINCT g.group_id) AS groups;
```
</details>

### [cat2_01] `cat2_metadata` — Det: `PASS` | LLM Audit: `PASS` (自然さ=5/5, GT整合=5/5)
- **質問文**: 現在2年生で秋学期の履修計画を立てています。水曜2限の枠がちょうど空いているのですが、このコマで2年次が履修できる科目の候補を教えてください。
- **制約**: `year=２年次`, `semester=秋`, `schedule=水2`, `completed=[]`, `forbidden=[]`
- **期待 GT 科目 (最大8件表示 / 全17件)**: 068740 (政治学のすすめ / grade=1), 068960 (宗教と現代 / grade=1), 069010 (西洋美術を味わう / grade=1), 069050 (アジアの中の日本歴史 / grade=1), 069300 (自然地理学を学ぶ / grade=1), 069390 (子供から大人への過程を考える / grade=1), 069690 (社会と個人の心理学 / grade=1), 069940 (エネルギーと環境 / grade=1)
- **完全一致 syllabus_id**: `['032024', '032034', '032043', '032143', '032145', '032243', '032255', '032537', '033365', '033779']`
- **評価基準ルーブリック**: 2年次・秋学期・水曜2限に配当されている開講科目を正確に列挙できていること。
- **監査コメント**: 2年次・秋学期・水曜2限の条件指定が過不足なく、GTのスロット科目が正確に揃っています。
<details><summary>DB 確認用 SQL / Cypher クエリ</summary>

```sql
SELECT syllabus_id, course_code, subject_name, class_name, year_range, semester, term_schedule FROM courses WHERE 1=1 AND year_range LIKE '%２年次%' AND semester LIKE '%秋%' AND term_schedule LIKE '%水2%' ORDER BY course_code, syllabus_id;
```

```cypher
MATCH (c:Course) WHERE c.course_code IN ['068740', '068960', '069010', '069050', '069300', '069390', '069690', '069940', '101311', '102921', '102923', '102927'] RETURN c.syllabus_id, c.course_code, c.name, c.year_range, c.semester, c.term_schedule;
```
</details>

### [cat2_02] `cat2_metadata` — Det: `PASS` | LLM Audit: `PASS` (自然さ=5/5, GT整合=5/5)
- **質問文**: 2年生の春学期で時間割を組んでいます。水曜日の2限に入っている科目はどのようなものがありますか。選択肢を教えてほしいです。
- **制約**: `year=２年次`, `semester=春`, `schedule=水2`, `completed=[]`, `forbidden=[]`
- **期待 GT 科目 (最大8件表示 / 全19件)**: 053410 (基礎化学英語 / grade=2), 068920 (倫理学を学ぶ / grade=1), 069010 (西洋美術を味わう / grade=1), 069050 (アジアの中の日本歴史 / grade=1), 069300 (自然地理学を学ぶ / grade=1), 069390 (子供から大人への過程を考える / grade=1), 069520 (基礎からのマクロ経済学 / grade=1), 069660 (現代科学の展開 / grade=1)
- **完全一致 syllabus_id**: `['032012', '032033', '032044', '032100', '032142', '032175', '032218', '032242', '033364', '033778']`
- **評価基準ルーブリック**: 2年次・春学期・水曜2限に開講されている講義を網羅的に提示できていること。
- **監査コメント**: 2年次・春学期・水曜2限のメタデータ制約とGTの対象科目が正確に合致しています。
<details><summary>DB 確認用 SQL / Cypher クエリ</summary>

```sql
SELECT syllabus_id, course_code, subject_name, class_name, year_range, semester, term_schedule FROM courses WHERE 1=1 AND year_range LIKE '%２年次%' AND semester LIKE '%春%' AND term_schedule LIKE '%水2%' ORDER BY course_code, syllabus_id;
```

```cypher
MATCH (c:Course) WHERE c.course_code IN ['053410', '068920', '069010', '069050', '069300', '069390', '069520', '069660', '069730', '101311', '102921', '102923'] RETURN c.syllabus_id, c.course_code, c.name, c.year_range, c.semester, c.term_schedule;
```
</details>

### [cat2_03] `cat2_metadata` — Det: `PASS` | LLM Audit: `PASS` (自然さ=5/5, GT整合=5/5)
- **質問文**: 大学1年ですが、秋学期の木曜4限の時間が空いています。1年生が受講できる木曜4限の講義にはどんな選択肢がありますか？
- **制約**: `year=１年次`, `semester=秋`, `schedule=木4`, `completed=[]`, `forbidden=[]`
- **期待 GT 科目 (最大8件表示 / 全12件)**: 035180 (教職概説 / grade=2), 069020 (日本・東洋美術を味わう / grade=1), 069240 (地図の知恵、地図の思想 / grade=1), 073180 (数学を学ぶ（微分積分演習２） / grade=2), 101026 (スタディスキルゼミ（プレゼンテーション） / grade=1), 102568 (国際協力フォローアップ / grade=1), 102720 (Academic Writing Practice / grade=1), 102732 (Marketing in Japan / grade=1)
- **完全一致 syllabus_id**: `['030698', '032036', '032080', '032333', '033230', '033667', '033697', '033867', '034429', '034486']`
- **評価基準ルーブリック**: 1年次・秋学期・木曜4限に開講されている科目を正確に抽出・案内できていること。
- **監査コメント**: 1年次・秋学期・木曜4限の空きコマ検索として自然で、GTとも整合しています。
<details><summary>DB 確認用 SQL / Cypher クエリ</summary>

```sql
SELECT syllabus_id, course_code, subject_name, class_name, year_range, semester, term_schedule FROM courses WHERE 1=1 AND year_range LIKE '%１年次%' AND semester LIKE '%秋%' AND term_schedule LIKE '%木4%' ORDER BY course_code, syllabus_id;
```

```cypher
MATCH (c:Course) WHERE c.course_code IN ['035180', '069020', '069240', '073180', '101026', '102568', '102720', '102732', '104903', '104913', '105283', '105842'] RETURN c.syllabus_id, c.course_code, c.name, c.year_range, c.semester, c.term_schedule;
```
</details>

### [cat2_04] `cat2_metadata` — Det: `PASS` | LLM Audit: `PASS` (自然さ=5/5, GT整合=5/5)
- **質問文**: 3年生の秋学期に金曜4限で受講できる科目を検討しています。この曜限に開講されている対象科目を教えてください。
- **制約**: `year=３年次`, `semester=秋`, `schedule=金4`, `completed=[]`, `forbidden=[]`
- **期待 GT 科目 (最大8件表示 / 全20件)**: 007930 (博物館実習 / grade=2), 063240 (理科教育法（四） / grade=2), 066180 (読書への誘い / grade=1), 068980 (聖典と宗教思想 / grade=1), 069170 (欧米世界の歴史と文化を知ろう / grade=1), 069290 (人類紀の環境変動 / grade=1), 069370 (自己をみつめる / grade=1), 069470 (オリンピックの共生思想 / grade=1)
- **完全一致 syllabus_id**: `['032028', '032066', '032177', '032179', '032204', '032241', '032297', '032809', '032989', '033036']`
- **評価基準ルーブリック**: 3年次・秋学期・金曜4限に履修可能な科目を正確にリストアップできていること。
- **監査コメント**: 3年次・秋学期・金曜4限の開講科目抽出として質問・制約・GTの対応が取れています。
<details><summary>DB 確認用 SQL / Cypher クエリ</summary>

```sql
SELECT syllabus_id, course_code, subject_name, class_name, year_range, semester, term_schedule FROM courses WHERE 1=1 AND year_range LIKE '%３年次%' AND semester LIKE '%秋%' AND term_schedule LIKE '%金4%' ORDER BY course_code, syllabus_id;
```

```cypher
MATCH (c:Course) WHERE c.course_code IN ['007930', '063240', '066180', '068980', '069170', '069290', '069370', '069470', '069530', '069540', '069570', '100176'] RETURN c.syllabus_id, c.course_code, c.name, c.year_range, c.semester, c.term_schedule;
```
</details>

### [cat2_05] `cat2_metadata` — Det: `PASS` | LLM Audit: `PASS` (自然さ=5/5, GT整合=5/5)
- **質問文**: 4年生の秋学期に残りの単位を取りたいと考えています。水曜4限で4年次でも登録できる授業は何がありますか？
- **制約**: `year=４年次`, `semester=秋`, `schedule=水4`, `completed=[]`, `forbidden=[]`
- **期待 GT 科目 (最大8件表示 / 全8件)**: 048260 (技術者ビジネス法 / grade=2), 068750 (政治学と２１世紀社会 / grade=1), 068970 (宗教学を学ぶ / grade=1), 069150 (アジアの文化と世界遺産 / grade=1), 069380 (心理学を学ぶ / grade=1), 069710 (移動する人々 / grade=1), 102917 (KUGF Independent Study (English Skills Development) / grade=1), 103387 (Critical Thinking for Social and Global Issues / grade=1)
- **完全一致 syllabus_id**: `['032026', '032093', '032140', '032168', '032805', '033910', '033956', '163970']`
- **評価基準ルーブリック**: 4年次・秋学期・水曜4限に履修可能な科目を的確に案内できていること。
- **監査コメント**: 4年次秋学期の残単位取得という現実的な文脈で水曜4限の科目が的確に指定されています。
<details><summary>DB 確認用 SQL / Cypher クエリ</summary>

```sql
SELECT syllabus_id, course_code, subject_name, class_name, year_range, semester, term_schedule FROM courses WHERE 1=1 AND year_range LIKE '%４年次%' AND semester LIKE '%秋%' AND term_schedule LIKE '%水4%' ORDER BY course_code, syllabus_id;
```

```cypher
MATCH (c:Course) WHERE c.course_code IN ['048260', '068750', '068970', '069150', '069380', '069710', '102917', '103387'] RETURN c.syllabus_id, c.course_code, c.name, c.year_range, c.semester, c.term_schedule;
```
</details>

### [cat2_06] `cat2_metadata` — Det: `PASS` | LLM Audit: `PASS` (自然さ=5/5, GT整合=5/5)
- **質問文**: 学部3年生です。秋学期の水曜4限が空いてしまったので履修科目を追加したいのですが、この時限に3年次が履修できる教養科目や教職関連科目にはどのようなものがありますか？
- **制約**: `year=３年次`, `semester=秋`, `schedule=水4`, `completed=[]`, `forbidden=[]`
- **期待 GT 科目 (最大8件表示 / 全9件)**: 035200 (生徒・進路指導論 / grade=2), 067190 (特別講義２ / grade=2), 068750 (政治学と２１世紀社会 / grade=1), 068970 (宗教学を学ぶ / grade=1), 069150 (アジアの文化と世界遺産 / grade=1), 069380 (心理学を学ぶ / grade=1), 069710 (移動する人々 / grade=1), 102917 (KUGF Independent Study (English Skills Development) / grade=1)
- **完全一致 syllabus_id**: `['030822', '032026', '032093', '032140', '032168', '032805', '033910', '033956', '163842']`
- **評価基準ルーブリック**: 3年次秋学期の水曜4限に開講されている教職科目や教養科目（教職・総合教育科目等）が正しく提案されていること。
- **監査コメント**: 年次・学期・曜限のメタデータ条件が明瞭で、GTの教職・教養科目と完全に一致しています。
<details><summary>DB 確認用 SQL / Cypher クエリ</summary>

```sql
SELECT syllabus_id, course_code, subject_name, class_name, year_range, semester, term_schedule FROM courses WHERE 1=1 AND year_range LIKE '%３年次%' AND semester LIKE '%秋%' AND term_schedule LIKE '%水4%' ORDER BY course_code, syllabus_id;
```

```cypher
MATCH (c:Course) WHERE c.course_code IN ['035200', '067190', '068750', '068970', '069150', '069380', '069710', '102917', '103387'] RETURN c.syllabus_id, c.course_code, c.name, c.year_range, c.semester, c.term_schedule;
```
</details>

### [cat2_07] `cat2_metadata` — Det: `PASS` | LLM Audit: `PASS` (自然さ=5/5, GT整合=5/5)
- **質問文**: 2年生になる者です。春学期の月曜1限に受講可能な科目を教えてください。朝の時間を有効活用したく、履修できる教養系科目などを探しています。
- **制約**: `year=２年次`, `semester=春`, `schedule=月1`, `completed=[]`, `forbidden=[]`
- **期待 GT 科目 (最大8件表示 / 全7件)**: 068800 (日本の古典文学を読む / grade=1), 069730 (人類学入門 / grade=1), 102521 (道徳教育の理論と方法 / grade=2), 102921 (Japanese (1-a) / grade=1), 102925 (Japanese (3-a) / grade=1), 102932 (Japanese (6-a) / grade=1), 104427 (Japanese (7-a) / grade=1)
- **完全一致 syllabus_id**: `['032097', '032107', '033774', '033782', '033815', '033957', '034295']`
- **評価基準ルーブリック**: 2年次生が春学期の月曜1限に履修可能な科目（人類学入門や日本の古典文学を読む等）が適切に提示されていること。
- **監査コメント**: 春学期月曜1限の履修可能科目に関する自然な質問であり、GTの開講枠と合致しています。
<details><summary>DB 確認用 SQL / Cypher クエリ</summary>

```sql
SELECT syllabus_id, course_code, subject_name, class_name, year_range, semester, term_schedule FROM courses WHERE 1=1 AND year_range LIKE '%２年次%' AND semester LIKE '%春%' AND term_schedule LIKE '%月1%' ORDER BY course_code, syllabus_id;
```

```cypher
MATCH (c:Course) WHERE c.course_code IN ['068800', '069730', '102521', '102921', '102925', '102932', '104427'] RETURN c.syllabus_id, c.course_code, c.name, c.year_range, c.semester, c.term_schedule;
```
</details>

### [cat2_08] `cat2_metadata` — Det: `PASS` | LLM Audit: `PASS` (自然さ=5/5, GT整合=5/5)
- **質問文**: 現在2年生です。秋学期の火曜1限の時間帯に履修できる科目を検討しています。教職科目や心理学・文化論などの一般教養科目で開講されている授業を教えてください。
- **制約**: `year=２年次`, `semester=秋`, `schedule=火1`, `completed=[]`, `forbidden=[]`
- **期待 GT 科目 (最大8件表示 / 全10件)**: 035150 (工業科教育法（二） / grade=2), 054280 (教育制度論 / grade=2), 069090 (日本の文化と人間を考える / grade=1), 069690 (社会と個人の心理学 / grade=1), 101637 (図書館情報技術論 / grade=2), 102922 (Japanese (1-b) / grade=1), 102926 (Japanese (3-b) / grade=1), 102933 (Japanese (6-b) / grade=1)
- **完全一致 syllabus_id**: `['030787', '031436', '032052', '032146', '033777', '033785', '033880', '033969', '034300', '123869']`
- **評価基準ルーブリック**: 2年次秋学期の火曜1限に開講されている教職・教養等の対象科目が網羅的に案内されていること。
- **監査コメント**: 指定曜限（秋火1）と興味のある分野（教職・心理・文化）がGTと整合しています。
<details><summary>DB 確認用 SQL / Cypher クエリ</summary>

```sql
SELECT syllabus_id, course_code, subject_name, class_name, year_range, semester, term_schedule FROM courses WHERE 1=1 AND year_range LIKE '%２年次%' AND semester LIKE '%秋%' AND term_schedule LIKE '%火1%' ORDER BY course_code, syllabus_id;
```

```cypher
MATCH (c:Course) WHERE c.course_code IN ['035150', '054280', '069090', '069690', '101637', '102922', '102926', '102933', '103569', '104428'] RETURN c.syllabus_id, c.course_code, c.name, c.year_range, c.semester, c.term_schedule;
```
</details>

### [cat2_09] `cat2_metadata` — Det: `PASS` | LLM Audit: `PASS` (自然さ=5/5, GT整合=5/5)
- **質問文**: 2年生の秋学期に教職課程の履修を進めたいのですが、火曜の6限という遅い時限に開講されている科目はありますでしょうか？
- **制約**: `year=２年次`, `semester=秋`, `schedule=火6`, `completed=[]`, `forbidden=[]`
- **期待 GT 科目 (最大8件表示 / 全2件)**: 054310 (特別活動論 / grade=2), 104711 (教育の方法及び技術（情報通信技術の活用を含む） / grade=2)
- **完全一致 syllabus_id**: `['031456', '034316']`
- **評価基準ルーブリック**: 2年次秋学期の火曜6限に開講されている教職関連科目（特別活動論、教育の方法及び技術等）が正確に案内されていること。
- **監査コメント**: 秋火6限というピンポイントな教職科目の検索クエリとして自然であり、GTとも過不足なく一致しています。
<details><summary>DB 確認用 SQL / Cypher クエリ</summary>

```sql
SELECT syllabus_id, course_code, subject_name, class_name, year_range, semester, term_schedule FROM courses WHERE 1=1 AND year_range LIKE '%２年次%' AND semester LIKE '%秋%' AND term_schedule LIKE '%火6%' ORDER BY course_code, syllabus_id;
```

```cypher
MATCH (c:Course) WHERE c.course_code IN ['054310', '104711'] RETURN c.syllabus_id, c.course_code, c.name, c.year_range, c.semester, c.term_schedule;
```
</details>

### [cat2_10] `cat2_metadata` — Det: `PASS` | LLM Audit: `PASS` (自然さ=5/5, GT整合=5/5)
- **質問文**: 大学1年生です。秋学期の月曜3限に空きがあるのですが、この時限で受講できる科目にはどのようなものがありますか？スポーツ実習や教養系の科目について知りたいです。
- **制約**: `year=１年次`, `semester=秋`, `schedule=月3`, `completed=[]`, `forbidden=[]`
- **期待 GT 科目 (最大8件表示 / 全14件)**: 068930 (論理学を学ぶ / grade=1), 069070 (日本史の中の平和と戦争 / grade=1), 069080 (日本の歴史を学ぶ / grade=1), 069720 (イスラム社会を考える / grade=1), 101026 (スタディスキルゼミ（プレゼンテーション） / grade=1), 102282 (食を知る / grade=1), 102881 (健康・スポーツ科学実習ｂ（卓球） / grade=2), 102883 (健康・スポーツ科学実習ｂ（テニス） / grade=2)
- **完全一致 syllabus_id**: `['011997', '012008', '012051', '012056', '012250', '032016', '032048', '032090', '032779', '033225']`
- **評価基準ルーブリック**: 1年次秋学期の月曜3限に開講されている健康・スポーツ科学実習種目や基礎教養科目が適切に提示されていること。
- **監査コメント**: 秋月3のスポーツ実習・教養科目の希望条件とGTの対象科目が正確に対応しています。
<details><summary>DB 確認用 SQL / Cypher クエリ</summary>

```sql
SELECT syllabus_id, course_code, subject_name, class_name, year_range, semester, term_schedule FROM courses WHERE 1=1 AND year_range LIKE '%１年次%' AND semester LIKE '%秋%' AND term_schedule LIKE '%月3%' ORDER BY course_code, syllabus_id;
```

```cypher
MATCH (c:Course) WHERE c.course_code IN ['068930', '069070', '069080', '069720', '101026', '102282', '102881', '102883', '102891', '102893', '102917', '103463'] RETURN c.syllabus_id, c.course_code, c.name, c.year_range, c.semester, c.term_schedule;
```
</details>

### [cat2_11] `cat2_metadata` — Det: `PASS` | LLM Audit: `PASS` (自然さ=5/5, GT整合=5/5)
- **質問文**: 1年生の秋学期に水曜5限で履修できる教養科目を探しています。文化や自然科学など幅広く学べる授業があれば教えてください。
- **制約**: `year=１年次`, `semester=秋`, `schedule=水5`, `completed=[]`, `forbidden=[]`
- **期待 GT 科目 (最大8件表示 / 全10件)**: 063060 (物理学実験 / grade=2), 068940 (世界の宗教 / grade=1), 068950 (日本人の宗教観 / grade=1), 069320 (気象と気候を学ぶ / grade=1), 069640 (科学と文化 / grade=1), 103065 (Japanese Industries and Companies (The Global Competition) / grade=1), 103459 (Japanese Literature (Survey of Post-1945) / grade=1), 104515 (Global Awareness２ / grade=1)
- **完全一致 syllabus_id**: `['032020', '032022', '032212', '032247', '033918', '034206', '034272', '034427', '034456', '161060']`
- **評価基準ルーブリック**: 1年次の秋学期・水曜5限に開講されている教養系科目を過不足なく案内できていること。
- **監査コメント**: 1年次秋水5の教養科目検索として適切で、GTの抽出範囲とも一致しています。
<details><summary>DB 確認用 SQL / Cypher クエリ</summary>

```sql
SELECT syllabus_id, course_code, subject_name, class_name, year_range, semester, term_schedule FROM courses WHERE 1=1 AND year_range LIKE '%１年次%' AND semester LIKE '%秋%' AND term_schedule LIKE '%水5%' ORDER BY course_code, syllabus_id;
```

```cypher
MATCH (c:Course) WHERE c.course_code IN ['063060', '068940', '068950', '069320', '069640', '103065', '103459', '104515', '104913', '104920'] RETURN c.syllabus_id, c.course_code, c.name, c.year_range, c.semester, c.term_schedule;
```
</details>

### [cat2_12] `cat2_metadata` — Det: `PASS` | LLM Audit: `PASS` (自然さ=5/5, GT整合=5/5)
- **質問文**: 2年生になるのですが、春学期の月曜2限が空いています。この時間に受講できる倫理学や芸術・心理学などの人文科学系科目はありますか？
- **制約**: `year=２年次`, `semester=春`, `schedule=月2`, `completed=[]`, `forbidden=[]`
- **期待 GT 科目 (最大8件表示 / 全21件)**: 022880 (教育心理学 / grade=2), 068740 (政治学のすすめ / grade=1), 068920 (倫理学を学ぶ / grade=1), 068990 (芸術学を学ぶ / grade=1), 069000 (美術からみる表現と理解 / grade=1), 069370 (自己をみつめる / grade=1), 069380 (心理学を学ぶ / grade=1), 069500 (生活の中の経済学 / grade=1)
- **完全一致 syllabus_id**: `['032011', '032029', '032031', '032134', '032162', '032171', '032198', '032292', '032516', '032532']`
- **評価基準ルーブリック**: 2年次の春学期・月曜2限に受講可能な科目を適切に列挙できていること。
- **監査コメント**: 2年次春月2の履修可能科目について自然に尋ねられており、GTと整合しています。
<details><summary>DB 確認用 SQL / Cypher クエリ</summary>

```sql
SELECT syllabus_id, course_code, subject_name, class_name, year_range, semester, term_schedule FROM courses WHERE 1=1 AND year_range LIKE '%２年次%' AND semester LIKE '%春%' AND term_schedule LIKE '%月2%' ORDER BY course_code, syllabus_id;
```

```cypher
MATCH (c:Course) WHERE c.course_code IN ['022880', '068740', '068920', '068990', '069000', '069370', '069380', '069500', '069760', '073880', '073920', '100176'] RETURN c.syllabus_id, c.course_code, c.name, c.year_range, c.semester, c.term_schedule;
```
</details>

### [cat2_13] `cat2_metadata` — Det: `PASS` | LLM Audit: `PASS` (自然さ=5/5, GT整合=5/5)
- **質問文**: 2年生の秋学期で、木曜4限に入れたい授業を検討中です。スポーツ科学論や美術、プレゼン系など、履修可能な科目にはどのようなものがありますか？
- **制約**: `year=２年次`, `semester=秋`, `schedule=木4`, `completed=[]`, `forbidden=[]`
- **期待 GT 科目 (最大8件表示 / 全9件)**: 062920 (物理化学実験 / grade=2), 069020 (日本・東洋美術を味わう / grade=1), 069240 (地図の知恵、地図の思想 / grade=1), 101026 (スタディスキルゼミ（プレゼンテーション） / grade=1), 102568 (国際協力フォローアップ / grade=1), 102720 (Academic Writing Practice / grade=1), 102732 (Marketing in Japan / grade=1), 102899 (健康・スポーツ科学論 / grade=2)
- **完全一致 syllabus_id**: `['012218', '032036', '032080', '033230', '033667', '033697', '033867', '050489', '162236']`
- **評価基準ルーブリック**: 2年次の秋学期・木曜4限に履修可能な科目が正確に提示されていること。
- **監査コメント**: 秋木4の開講科目（スポーツ科学論、美術、スキル系）とGTが的確に対応しています。
<details><summary>DB 確認用 SQL / Cypher クエリ</summary>

```sql
SELECT syllabus_id, course_code, subject_name, class_name, year_range, semester, term_schedule FROM courses WHERE 1=1 AND year_range LIKE '%２年次%' AND semester LIKE '%秋%' AND term_schedule LIKE '%木4%' ORDER BY course_code, syllabus_id;
```

```cypher
MATCH (c:Course) WHERE c.course_code IN ['062920', '069020', '069240', '101026', '102568', '102720', '102732', '102899', '105842'] RETURN c.syllabus_id, c.course_code, c.name, c.year_range, c.semester, c.term_schedule;
```
</details>

### [cat2_14] `cat2_metadata` — Det: `PASS` | LLM Audit: `PASS` (自然さ=5/5, GT整合=5/5)
- **質問文**: 1年生の秋学期、木曜3限に体を動かすスポーツ実技の授業を入れたいと考えています。どんな種目の実習が開講されていますか？
- **制約**: `year=１年次`, `semester=秋`, `schedule=木3`, `completed=[]`, `forbidden=[]`
- **期待 GT 科目 (最大8件表示 / 全16件)**: 068920 (倫理学を学ぶ / grade=1), 069630 (技術と社会 / grade=1), 069770 (社会学で学ぶ現代社会 / grade=1), 073160 (数学を学ぶ（微分積分２） / grade=2), 102725 (ASEAN Studies / grade=1), 102732 (Marketing in Japan / grade=1), 102879 (健康・スポーツ科学実習ｂ（ソフトボール） / grade=2), 102881 (健康・スポーツ科学実習ｂ（卓球） / grade=2)
- **完全一致 syllabus_id**: `['011986', '011999', '012013', '012041', '012287', '012295', '032202', '032208', '032325', '033705']`
- **評価基準ルーブリック**: 1年次の秋学期・木曜3限に履修可能な体育実習および関連科目を案内できていること。
- **監査コメント**: 秋木3のスポーツ実技科目を問うクエリとして自然であり、実習種目のGTと合致しています。
<details><summary>DB 確認用 SQL / Cypher クエリ</summary>

```sql
SELECT syllabus_id, course_code, subject_name, class_name, year_range, semester, term_schedule FROM courses WHERE 1=1 AND year_range LIKE '%１年次%' AND semester LIKE '%秋%' AND term_schedule LIKE '%木3%' ORDER BY course_code, syllabus_id;
```

```cypher
MATCH (c:Course) WHERE c.course_code IN ['068920', '069630', '069770', '073160', '102725', '102732', '102879', '102881', '102883', '102889', '102891', '103564'] RETURN c.syllabus_id, c.course_code, c.name, c.year_range, c.semester, c.term_schedule;
```
</details>

### [cat2_15] `cat2_metadata` — Det: `PASS` | LLM Audit: `PASS` (自然さ=5/5, GT整合=5/5)
- **質問文**: 1年生の秋学期で金曜2限の時間帯に履修できるスポーツ実技や一般教養科目を探しています。候補を教えてください。
- **制約**: `year=１年次`, `semester=秋`, `schedule=金2`, `completed=[]`, `forbidden=[]`
- **期待 GT 科目 (最大8件表示 / 全20件)**: 062650 (入門化学結合論 / grade=2), 068690 (法学を学ぶ / grade=1), 069250 (人文地理学を学ぶ / grade=1), 069380 (心理学を学ぶ / grade=1), 069770 (社会学で学ぶ現代社会 / grade=1), 069790 (現代社会とジェンダー / grade=1), 101013 (新しい人権論への招待 / grade=1), 101026 (スタディスキルゼミ（プレゼンテーション） / grade=1)
- **完全一致 syllabus_id**: `['012014', '012031', '012060', '012291', '032084', '032139', '032141', '032151', '032200', '032235']`
- **評価基準ルーブリック**: 1年次の秋学期・金曜2限に該当する開講科目を正確に抽出して回答できていること。
- **監査コメント**: 秋金2のスポーツ実習および一般教養科目に関する質問で、GTとの整合性に問題ありません。
<details><summary>DB 確認用 SQL / Cypher クエリ</summary>

```sql
SELECT syllabus_id, course_code, subject_name, class_name, year_range, semester, term_schedule FROM courses WHERE 1=1 AND year_range LIKE '%１年次%' AND semester LIKE '%秋%' AND term_schedule LIKE '%金2%' ORDER BY course_code, syllabus_id;
```

```cypher
MATCH (c:Course) WHERE c.course_code IN ['062650', '068690', '069250', '069380', '069770', '069790', '101013', '101026', '101027', '102883', '102887', '102893'] RETURN c.syllabus_id, c.course_code, c.name, c.year_range, c.semester, c.term_schedule;
```
</details>

### [cat2_16] `cat2_metadata` — Det: `PASS` | LLM Audit: `PASS` (自然さ=5/5, GT整合=5/5)
- **質問文**: 1年生の春学期、火曜1限に開講されている健康・スポーツ科学実習など身体を動かす科目を履修したいです。具体的にどのような種目が選べるのか教えてもらえますか？
- **制約**: `year=１年次`, `semester=春`, `schedule=火1`, `completed=[]`, `forbidden=[]`
- **期待 GT 科目 (最大8件表示 / 全19件)**: 068850 (自己と他者 / grade=1), 069090 (日本の文化と人間を考える / grade=1), 069340 (地震と火山のメカニズムと防災 / grade=1), 069730 (人類学入門 / grade=1), 069940 (エネルギーと環境 / grade=1), 073230 (物理を学ぶ（力学１） / grade=2), 102704 (Japanese Philosophy and Thoughts / grade=1), 102878 (健康・スポーツ科学実習ａ（ソフトボール） / grade=2)
- **完全一致 syllabus_id**: `['011877', '011922', '011934', '012163', '012260', '031997', '032051', '032102', '032250', '032254']`
- **評価基準ルーブリック**: 1年次の春学期・火曜1限に開講される健康・スポーツ科学実習等の開講種目および該当科目を過不足なく案内できていること。
- **監査コメント**: 1年次春学期火曜1限のスポーツ実習種目の照会として自然であり、GTとも完全に合致しています。
<details><summary>DB 確認用 SQL / Cypher クエリ</summary>

```sql
SELECT syllabus_id, course_code, subject_name, class_name, year_range, semester, term_schedule FROM courses WHERE 1=1 AND year_range LIKE '%１年次%' AND semester LIKE '%春%' AND term_schedule LIKE '%火1%' ORDER BY course_code, syllabus_id;
```

```cypher
MATCH (c:Course) WHERE c.course_code IN ['068850', '069090', '069340', '069730', '069940', '073230', '102704', '102878', '102886', '102888', '102890', '102922'] RETURN c.syllabus_id, c.course_code, c.name, c.year_range, c.semester, c.term_schedule;
```
</details>

### [cat2_17] `cat2_metadata` — Det: `PASS` | LLM Audit: `PASS` (自然さ=5/5, GT整合=5/5)
- **質問文**: 2年生の春学期で水曜3限が空きコマになりました。世界の宗教や伝統文化、人類学や考古学など、人文科学や文化に関する教養科目があれば教えてください。
- **制約**: `year=２年次`, `semester=春`, `schedule=水3`, `completed=[]`, `forbidden=[]`
- **期待 GT 科目 (最大8件表示 / 全15件)**: 028400 (数学解析１ / grade=2), 068940 (世界の宗教 / grade=1), 069030 (日本の伝統文化 / grade=1), 069670 (自然科学史を学ぶ / grade=1), 069730 (人類学入門 / grade=1), 073890 (考古学を学ぶ / grade=1), 102323 (法実務入門 / grade=1), 102566 (国際協力ボランティアの理論を学ぶ / grade=1)
- **完全一致 syllabus_id**: `['032019', '032039', '032098', '032518', '032970', '033662', '033766', '033771', '033800', '033801']`
- **評価基準ルーブリック**: 2年次春学期の水曜3限に開講される人文・文化系の総合教育科目・教養科目を適切に提示できていること。
- **監査コメント**: 2年次春学期水曜3限の人文・文化系教養科目の条件とGT科目が正確に整合しています。
<details><summary>DB 確認用 SQL / Cypher クエリ</summary>

```sql
SELECT syllabus_id, course_code, subject_name, class_name, year_range, semester, term_schedule FROM courses WHERE 1=1 AND year_range LIKE '%２年次%' AND semester LIKE '%春%' AND term_schedule LIKE '%水3%' ORDER BY course_code, syllabus_id;
```

```cypher
MATCH (c:Course) WHERE c.course_code IN ['028400', '068940', '069030', '069670', '069730', '073890', '102323', '102566', '102722', '102912', '102916', '102934'] RETURN c.syllabus_id, c.course_code, c.name, c.year_range, c.semester, c.term_schedule;
```
</details>

### [cat2_18] `cat2_metadata` — Det: `PASS` | LLM Audit: `PASS` (自然さ=5/5, GT整合=5/5)
- **質問文**: 2年生の秋学期、金曜2限に受けられる教養科目を検討しています。心理学や人文地理学、あるいはスポーツ科学論などの分野で開講されている授業はありますか？
- **制約**: `year=２年次`, `semester=秋`, `schedule=金2`, `completed=[]`, `forbidden=[]`
- **期待 GT 科目 (最大8件表示 / 全14件)**: 029150 (熱・統計力学 / grade=2), 068690 (法学を学ぶ / grade=1), 069250 (人文地理学を学ぶ / grade=1), 069380 (心理学を学ぶ / grade=1), 069770 (社会学で学ぶ現代社会 / grade=1), 069790 (現代社会とジェンダー / grade=1), 101013 (新しい人権論への招待 / grade=1), 101026 (スタディスキルゼミ（プレゼンテーション） / grade=1)
- **完全一致 syllabus_id**: `['012095', '032084', '032139', '032141', '032151', '032200', '032235', '033166', '033216', '033233']`
- **評価基準ルーブリック**: 2年次秋学期の金曜2限に開講される心理学、地理学、スポーツ科学論等の該当科目を正確に案内できていること。
- **監査コメント**: 学年・学期・曜限および指定分野の条件が自然で、GTの開講科目と完全に合致しています。
<details><summary>DB 確認用 SQL / Cypher クエリ</summary>

```sql
SELECT syllabus_id, course_code, subject_name, class_name, year_range, semester, term_schedule FROM courses WHERE 1=1 AND year_range LIKE '%２年次%' AND semester LIKE '%秋%' AND term_schedule LIKE '%金2%' ORDER BY course_code, syllabus_id;
```

```cypher
MATCH (c:Course) WHERE c.course_code IN ['029150', '068690', '069250', '069380', '069770', '069790', '101013', '101026', '101027', '102899', '103857', '104909'] RETURN c.syllabus_id, c.course_code, c.name, c.year_range, c.semester, c.term_schedule;
```
</details>

### [cat2_19] `cat2_metadata` — Det: `PASS` | LLM Audit: `PASS` (自然さ=5/5, GT整合=5/5)
- **質問文**: 3年生秋学期の火曜2限に履修できる科目を探しています。日本の地域史や西洋史、言語と思考など、歴史やことばに関するおすすめの科目は何がありますか？
- **制約**: `year=３年次`, `semester=秋`, `schedule=火2`, `completed=[]`, `forbidden=[]`
- **期待 GT 科目 (最大8件表示 / 全23件)**: 029430 (環境熱工学 / grade=2), 068900 (ことばと思考 / grade=1), 069040 (外来文化と日本の歴史 / grade=1), 069100 (日本の地域史を考える / grade=1), 069130 (西洋の歴史を学ぶ / grade=1), 069480 (世界の文学を味わう / grade=1), 069490 (世界の地域文化を知ろう / grade=1), 069500 (生活の中の経済学 / grade=1)
- **完全一致 syllabus_id**: `['032004', '032042', '032054', '032060', '032094', '032118', '032120', '032147', '032170', '032215']`
- **評価基準ルーブリック**: 3年次秋学期の火曜2限に開講されている歴史学、言語・思想系の教養科目を正しく提示できていること。
- **監査コメント**: 3年次秋学期火曜2限の歴史・言語系教養科目の検索クエリとして適切です。
<details><summary>DB 確認用 SQL / Cypher クエリ</summary>

```sql
SELECT syllabus_id, course_code, subject_name, class_name, year_range, semester, term_schedule FROM courses WHERE 1=1 AND year_range LIKE '%３年次%' AND semester LIKE '%秋%' AND term_schedule LIKE '%火2%' ORDER BY course_code, syllabus_id;
```

```cypher
MATCH (c:Course) WHERE c.course_code IN ['029430', '068900', '069040', '069100', '069130', '069480', '069490', '069500', '069650', '069690', '069710', '073870'] RETURN c.syllabus_id, c.course_code, c.name, c.year_range, c.semester, c.term_schedule;
```
</details>

### [cat2_20] `cat2_metadata` — Det: `PASS` | LLM Audit: `PASS` (自然さ=5/5, GT整合=5/5)
- **質問文**: 4年生の秋学期に月曜2限で卒業単位を補う教養科目を取りたいです。社会学や芸術・美術、哲学や人間観に関するテーマで履修可能な授業を教えてください。
- **制約**: `year=４年次`, `semester=秋`, `schedule=月2`, `completed=[]`, `forbidden=[]`
- **期待 GT 科目 (最大8件表示 / 全20件)**: 068850 (自己と他者 / grade=1), 068990 (芸術学を学ぶ / grade=1), 069000 (美術からみる表現と理解 / grade=1), 069380 (心理学を学ぶ / grade=1), 069770 (社会学で学ぶ現代社会 / grade=1), 073880 (日本文学を学ぶ / grade=1), 073920 (共生社会のライフデザイン / grade=1), 100176 (日本国憲法 / grade=1)
- **完全一致 syllabus_id**: `['031998', '032030', '032032', '032477', '032517', '032533', '033015', '033048', '033369', '033504']`
- **評価基準ルーブリック**: 4年次秋学期の月曜2限に履修可能な社会学・芸術学・人間理解系の科目を適切に列挙できていること。
- **監査コメント**: 4年生の卒業単位充足のための月曜2限教養科目という文脈が自然で、GTとも整合しています。
<details><summary>DB 確認用 SQL / Cypher クエリ</summary>

```sql
SELECT syllabus_id, course_code, subject_name, class_name, year_range, semester, term_schedule FROM courses WHERE 1=1 AND year_range LIKE '%４年次%' AND semester LIKE '%秋%' AND term_schedule LIKE '%月2%' ORDER BY course_code, syllabus_id;
```

```cypher
MATCH (c:Course) WHERE c.course_code IN ['068850', '068990', '069000', '069380', '069770', '073880', '073920', '100176', '100734', '101313', '102282', '102712'] RETURN c.syllabus_id, c.course_code, c.name, c.year_range, c.semester, c.term_schedule;
```
</details>

### [cat2_21] `cat2_metadata` — Det: `PASS` | LLM Audit: `PASS` (自然さ=5/5, GT整合=5/5)
- **質問文**: 現在3年次で、秋学期の木曜3限に履修できる科目を探しています。現代社会の諸課題や技術と社会の関わり、あるいは英語によるアジアやマーケティングに関する教養・関連科目でおすすめはありますか。
- **制約**: `year=３年次`, `semester=秋`, `schedule=木3`, `completed=[]`, `forbidden=[]`
- **期待 GT 科目 (最大8件表示 / 全9件)**: 060710 (機能性材料学 / grade=2), 068920 (倫理学を学ぶ / grade=1), 069630 (技術と社会 / grade=1), 069770 (社会学で学ぶ現代社会 / grade=1), 102725 (ASEAN Studies / grade=1), 102732 (Marketing in Japan / grade=1), 103564 (Japanese Culture (Modern Culture and Post-war History) / grade=1), 103696 (Communication in Japanese Society (Business Japanese) / grade=1)
- **完全一致 syllabus_id**: `['032202', '032208', '033705', '033954', '033968', '033985', '034076', '034537', '163012']`
- **評価基準ルーブリック**: 3年次秋学期の木曜3限に開講されている社会・技術・国際系科目が正しく提示されていること。
- **監査コメント**: 秋学期木曜3限の社会・技術・国際系科目の条件設定が明確で、GTと正しく一致しています。
<details><summary>DB 確認用 SQL / Cypher クエリ</summary>

```sql
SELECT syllabus_id, course_code, subject_name, class_name, year_range, semester, term_schedule FROM courses WHERE 1=1 AND year_range LIKE '%３年次%' AND semester LIKE '%秋%' AND term_schedule LIKE '%木3%' ORDER BY course_code, syllabus_id;
```

```cypher
MATCH (c:Course) WHERE c.course_code IN ['060710', '068920', '069630', '069770', '102725', '102732', '103564', '103696', '105215'] RETURN c.syllabus_id, c.course_code, c.name, c.year_range, c.semester, c.term_schedule;
```
</details>

### [cat2_22] `cat2_metadata` — Det: `PASS` | LLM Audit: `PASS` (自然さ=5/5, GT整合=5/5)
- **質問文**: 2年生の春学期で、金曜5限の空きコマを埋めたいです。日本の歴史や近代文学、科学史などの教養科目や、理科教育関連で履修可能な講義を教えてください。
- **制約**: `year=２年次`, `semester=春`, `schedule=金5`, `completed=[]`, `forbidden=[]`
- **期待 GT 科目 (最大8件表示 / 全8件)**: 035120 (理科教育法（一） / grade=2), 062170 (地学概論 / grade=2), 063140 (分析化学実験 / grade=2), 068780 (日本の近代文学を読む / grade=1), 069060 (日本の社会と生活の歴史 / grade=1), 069680 (近代科学の系譜 / grade=1), 100584 (方言学入門 / grade=1), 104426 (English Communication Skills for Business Contexts / grade=1)
- **完全一致 syllabus_id**: `['031444', '032045', '032103', '032971', '034224', '034288', '162234', '162825']`
- **評価基準ルーブリック**: 2年次春学期の金曜5限に受講可能な歴史・文学・科学史および教育関連科目が提示されていること。
- **監査コメント**: 金曜5限の空きコマ履修に関する質問として自然であり、GTの歴史・文学・教育系科目と一致しています。
<details><summary>DB 確認用 SQL / Cypher クエリ</summary>

```sql
SELECT syllabus_id, course_code, subject_name, class_name, year_range, semester, term_schedule FROM courses WHERE 1=1 AND year_range LIKE '%２年次%' AND semester LIKE '%春%' AND term_schedule LIKE '%金5%' ORDER BY course_code, syllabus_id;
```

```cypher
MATCH (c:Course) WHERE c.course_code IN ['035120', '062170', '063140', '068780', '069060', '069680', '100584', '104426'] RETURN c.syllabus_id, c.course_code, c.name, c.year_range, c.semester, c.term_schedule;
```
</details>

### [cat2_23] `cat2_metadata` — Det: `PASS` | LLM Audit: `PASS` (自然さ=5/5, GT整合=5/5)
- **質問文**: 1年生の秋学期ですが、金曜1限に受講できる科目を探しています。体を動かすスポーツ実習科目や、政治学や企業社会論などの入門的な教養科目にはどのような選択肢がありますか。
- **制約**: `year=１年次`, `semester=秋`, `schedule=金1`, `completed=[]`, `forbidden=[]`
- **期待 GT 科目 (最大8件表示 / 全9件)**: 068740 (政治学のすすめ / grade=1), 069590 (企業と社会 / grade=1), 069780 (入門・新しい部落問題 / grade=1), 100001 (基礎からの情報処理 / grade=2), 101025 (スタディスキルゼミ（レポートを作成する） / grade=1), 102889 (健康・スポーツ科学実習ｂ（バドミントン） / grade=2), 104888 (健康・スポーツ科学実習ｂ（ヨガ＆ピラティス） / grade=2), 104913 (プロジェクト学習１ / grade=2)
- **完全一致 syllabus_id**: `['012044', '012290', '032163', '032185', '032233', '033061', '033244', '034424', '034572']`
- **評価基準ルーブリック**: 1年次秋学期の金曜1限に履修可能なスポーツ実習や社会科学系科目が正確に提示されていること。
- **監査コメント**: 1年次秋学期金曜1限のスポーツ実習および入門系科目が的確に網羅されています。
<details><summary>DB 確認用 SQL / Cypher クエリ</summary>

```sql
SELECT syllabus_id, course_code, subject_name, class_name, year_range, semester, term_schedule FROM courses WHERE 1=1 AND year_range LIKE '%１年次%' AND semester LIKE '%秋%' AND term_schedule LIKE '%金1%' ORDER BY course_code, syllabus_id;
```

```cypher
MATCH (c:Course) WHERE c.course_code IN ['068740', '069590', '069780', '100001', '101025', '102889', '104888', '104913', '105596'] RETURN c.syllabus_id, c.course_code, c.name, c.year_range, c.semester, c.term_schedule;
```
</details>

### [cat2_24] `cat2_metadata` — Det: `PASS` | LLM Audit: `PASS` (自然さ=5/5, GT整合=5/5)
- **質問文**: 1年の春学期で金曜2限に履修できる授業を検討中です。テニスやバスケットボールなどのスポーツ実技系科目や、基礎的な教養科目の選択肢を教えてください。
- **制約**: `year=１年次`, `semester=春`, `schedule=金2`, `completed=[]`, `forbidden=[]`
- **期待 GT 科目 (最大8件表示 / 全16件)**: 069760 (社会学入門 / grade=1), 069790 (現代社会とジェンダー / grade=1), 073290 (化学を学ぶ（基礎化学） / grade=2), 073870 (日本語を学ぶ / grade=1), 100176 (日本国憲法 / grade=1), 101013 (新しい人権論への招待 / grade=1), 102723 (Presentation Skills / grade=1), 102882 (健康・スポーツ科学実習ａ（テニス） / grade=2)
- **完全一致 syllabus_id**: `['011907', '011927', '011957', '012279', '032195', '032234', '032514', '033045', '033165', '033393']`
- **評価基準ルーブリック**: 1年次春学期の金曜2限に配置されているスポーツ実習系科目や教養科目が提示されていること。
- **監査コメント**: 1年次春学期金曜2限の実技系種目や教養科目の希望に対してGTが適切に対応しています。
<details><summary>DB 確認用 SQL / Cypher クエリ</summary>

```sql
SELECT syllabus_id, course_code, subject_name, class_name, year_range, semester, term_schedule FROM courses WHERE 1=1 AND year_range LIKE '%１年次%' AND semester LIKE '%春%' AND term_schedule LIKE '%金2%' ORDER BY course_code, syllabus_id;
```

```cypher
MATCH (c:Course) WHERE c.course_code IN ['069760', '069790', '073290', '073870', '100176', '101013', '102723', '102882', '102886', '102892', '103857', '104716'] RETURN c.syllabus_id, c.course_code, c.name, c.year_range, c.semester, c.term_schedule;
```
</details>

### [cat2_25] `cat2_metadata` — Det: `PASS` | LLM Audit: `PASS` (自然さ=5/5, GT整合=5/5)
- **質問文**: 4年生の春学期に水曜4限で卒業要件を満たす教養科目を追加したいです。宗教や人類学、現代政治、アジアの文化遺産などを扱っている講義はありますか。
- **制約**: `year=４年次`, `semester=春`, `schedule=水4`, `completed=[]`, `forbidden=[]`
- **期待 GT 科目 (最大8件表示 / 全7件)**: 068750 (政治学と２１世紀社会 / grade=1), 068970 (宗教学を学ぶ / grade=1), 069150 (アジアの文化と世界遺産 / grade=1), 069730 (人類学入門 / grade=1), 101389 (教育実習（二） / grade=2), 103388 (Research Methods for Social Sciences / grade=1), 104909 (TOEFL/IELTSを通した英語学習２ / grade=1)
- **完全一致 syllabus_id**: `['032025', '032099', '032167', '032804', '033595', '033911', '034369']`
- **評価基準ルーブリック**: 4年次春学期の水曜4限に履修可能な宗教学、人類学、文化・政治系の教養科目が提示されていること。
- **監査コメント**: 4年次春学期水曜4限の人文・政治・文化系科目への関心が自然に表現されており、GTと完全に一致しています。
<details><summary>DB 確認用 SQL / Cypher クエリ</summary>

```sql
SELECT syllabus_id, course_code, subject_name, class_name, year_range, semester, term_schedule FROM courses WHERE 1=1 AND year_range LIKE '%４年次%' AND semester LIKE '%春%' AND term_schedule LIKE '%水4%' ORDER BY course_code, syllabus_id;
```

```cypher
MATCH (c:Course) WHERE c.course_code IN ['068750', '068970', '069150', '069730', '101389', '103388', '104909'] RETURN c.syllabus_id, c.course_code, c.name, c.year_range, c.semester, c.term_schedule;
```
</details>

### [cat3_01] `cat3_prereq` — Det: `PASS` | LLM Audit: `WARN` (自然さ=5/5, GT整合=4/5)
- **質問文**: 卒業研究の後期にあたる「特別研究２」を履修したいと考えていますが、事前に単位を修得していなければならない科目はありますか？
- **制約**: `year=None`, `semester=None`, `schedule=None`, `completed=[]`, `forbidden=[]`
- **期待 GT 科目 (最大8件表示 / 全2件)**: 062610 (特別研究１ / grade=2), 062620 (特別研究２ / grade=1)
- **完全一致 syllabus_id**: (course_code 単位で判定)
- **評価基準ルーブリック**: 特別研究２の履修要件として「特別研究１」の単位修得が必須であることを明確に提示できていること。
- **監査コメント**: 質問文は極めて自然ですが、事前修得科目を聞く質問に対してGT previewに対象科目自身（特別研究２）が含まれています。正解判定時の集合定義を確認してください。
<details><summary>DB 確認用 SQL / Cypher クエリ</summary>

```sql
SELECT syllabus_id, course_code, subject_name, year_range, semester FROM courses WHERE course_code IN ('062610', '062620') ORDER BY year_range, course_code;
```

```cypher
MATCH (c:Course {course_code: '062620'})-[:BELONGS_TO_GROUP]->(g:CourseGroup) OPTIONAL MATCH (pre:CourseGroup)-[:PREREQUISITE_FOR*1..3]->(g) OPTIONAL MATCH (c)-[r:REQUIRES_PREREQUISITE]->(req:Course) RETURN c.name, g.group_id, collect(DISTINCT pre.group_id) AS prereq_groups, collect(DISTINCT req.name) AS direct_prereqs;
```
</details>

### [cat3_02] `cat3_prereq` — Det: `PASS` | LLM Audit: `WARN` (自然さ=5/5, GT整合=4/5)
- **質問文**: 4年生で「特別研究１」に着手するために必要な実験科目の要件を確認したいです。履修しておくべき指定の実験科目は何でしょうか？
- **制約**: `year=None`, `semester=None`, `schedule=None`, `completed=[]`, `forbidden=[]`
- **期待 GT 科目 (最大8件表示 / 全2件)**: 062610 (特別研究１ / grade=1), 100016 (化学工学実験 / grade=2)
- **完全一致 syllabus_id**: (course_code 単位で判定)
- **評価基準ルーブリック**: 特別研究１の着手要件として「化学工学実験」の単位修得が必要であることが明記されていること。
- **監査コメント**: 質問文は自然ですが、前提科目を聞く設問に対してGT previewに対象科目（特別研究１）が含まれています。
<details><summary>DB 確認用 SQL / Cypher クエリ</summary>

```sql
SELECT syllabus_id, course_code, subject_name, year_range, semester FROM courses WHERE course_code IN ('062610', '100016') ORDER BY year_range, course_code;
```

```cypher
MATCH (c:Course {course_code: '062610'})-[:BELONGS_TO_GROUP]->(g:CourseGroup) OPTIONAL MATCH (pre:CourseGroup)-[:PREREQUISITE_FOR*1..3]->(g) OPTIONAL MATCH (c)-[r:REQUIRES_PREREQUISITE]->(req:Course) RETURN c.name, g.group_id, collect(DISTINCT pre.group_id) AS prereq_groups, collect(DISTINCT req.name) AS direct_prereqs;
```
</details>

### [cat3_03] `cat3_prereq` — Det: `PASS` | LLM Audit: `WARN` (自然さ=5/5, GT整合=4/5)
- **質問文**: 特別研究１を始めるための前提条件になっている学生実験について知りたいです。履修しておく必要がある有機化学系の実験科目を教えてください。
- **制約**: `year=None`, `semester=None`, `schedule=None`, `completed=[]`, `forbidden=[]`
- **期待 GT 科目 (最大8件表示 / 全2件)**: 062610 (特別研究１ / grade=1), 101358 (有機化学実験 / grade=2)
- **完全一致 syllabus_id**: (course_code 単位で判定)
- **評価基準ルーブリック**: 特別研究１の着手要件として「有機化学実験」の単位修得が必要であることが案内されていること。
- **監査コメント**: 履修前提の実験科目を問う質問ですが、GT previewに対象科目（特別研究１）が含まれているため照合仕様の確認が推奨されます。
<details><summary>DB 確認用 SQL / Cypher クエリ</summary>

```sql
SELECT syllabus_id, course_code, subject_name, year_range, semester FROM courses WHERE course_code IN ('062610', '101358') ORDER BY year_range, course_code;
```

```cypher
MATCH (c:Course {course_code: '062610'})-[:BELONGS_TO_GROUP]->(g:CourseGroup) OPTIONAL MATCH (pre:CourseGroup)-[:PREREQUISITE_FOR*1..3]->(g) OPTIONAL MATCH (c)-[r:REQUIRES_PREREQUISITE]->(req:Course) RETURN c.name, g.group_id, collect(DISTINCT pre.group_id) AS prereq_groups, collect(DISTINCT req.name) AS direct_prereqs;
```
</details>

### [cat3_04] `cat3_prereq` — Det: `PASS` | LLM Audit: `PASS` (自然さ=5/5, GT整合=5/5)
- **質問文**: 「外国書講読１」の単位を既に修得したのですが、この科目の修得を前提として次に進むことができる後続の科目は何がありますか？
- **制約**: `year=None`, `semester=None`, `schedule=None`, `completed=['028630']`, `forbidden=['028630']`
- **期待 GT 科目 (最大8件表示 / 全1件)**: 028640 (外国書講読２ / grade=2)
- **完全一致 syllabus_id**: (course_code 単位で判定)
- **評価基準ルーブリック**: 外国書講読１を修得した後に進むべき後続科目として「外国書講読２」を提示できていること。
- **監査コメント**: 既修得科目から後続科目を探索する質問として自然で、GTおよび制約も整合しています。
<details><summary>DB 確認用 SQL / Cypher クエリ</summary>

```sql
SELECT syllabus_id, course_code, subject_name, year_range, semester FROM courses WHERE course_code IN ('028640') ORDER BY year_range, course_code;
```

```cypher
MATCH (c:Course {course_code: '028630'})-[:BELONGS_TO_GROUP]->(g:CourseGroup) OPTIONAL MATCH (pre:CourseGroup)-[:PREREQUISITE_FOR*1..3]->(g) OPTIONAL MATCH (c)-[r:REQUIRES_PREREQUISITE]->(req:Course) RETURN c.name, g.group_id, collect(DISTINCT pre.group_id) AS prereq_groups, collect(DISTINCT req.name) AS direct_prereqs;
```
</details>

### [cat3_05] `cat3_prereq` — Det: `PASS` | LLM Audit: `PASS` (自然さ=5/5, GT整合=5/5)
- **質問文**: 英語で専門書を読む「外国書講読２」を履修したいのですが、受講するために事前に単位を取っておかなければならない科目はどれですか？
- **制約**: `year=None`, `semester=None`, `schedule=None`, `completed=[]`, `forbidden=[]`
- **期待 GT 科目 (最大8件表示 / 全2件)**: 028630 (外国書講読１ / grade=2), 053410 (基礎化学英語 / grade=1)
- **完全一致 syllabus_id**: (course_code 単位で判定)
- **評価基準ルーブリック**: 外国書講読２の履修前提として「外国書講読１」の修得が必要であること（関連推奨として化学英語等）を回答していること。
- **監査コメント**: 前提科目を問う設問として自然であり、GTの科目リストも妥当です。
<details><summary>DB 確認用 SQL / Cypher クエリ</summary>

```sql
SELECT syllabus_id, course_code, subject_name, year_range, semester FROM courses WHERE course_code IN ('028630', '053410') ORDER BY year_range, course_code;
```

```cypher
MATCH (c:Course {course_code: '028640'})-[:BELONGS_TO_GROUP]->(g:CourseGroup) OPTIONAL MATCH (pre:CourseGroup)-[:PREREQUISITE_FOR*1..3]->(g) OPTIONAL MATCH (c)-[r:REQUIRES_PREREQUISITE]->(req:Course) RETURN c.name, g.group_id, collect(DISTINCT pre.group_id) AS prereq_groups, collect(DISTINCT req.name) AS direct_prereqs;
```
</details>

### [cat3_06] `cat3_prereq` — Det: `PASS` | LLM Audit: `PASS` (自然さ=5/5, GT整合=5/5)
- **質問文**: 無機化学や化学実験といった基礎的な化学系の科目を履修したいと考えています。これらの科目を学ぶにあたって、事前に修得しておくべき共通教育や基礎科目の要件にはどのようなものがありますか？
- **制約**: `year=None`, `semester=None`, `schedule=None`, `completed=[]`, `forbidden=[]`
- **期待 GT 科目 (最大8件表示 / 全4件)**: 073230 (物理を学ぶ（力学１） / grade=2), 073250 (物理を学ぶ（電磁気学１） / grade=2), 073290 (化学を学ぶ（基礎化学） / grade=2), 100001 (基礎からの情報処理 / grade=2)
- **完全一致 syllabus_id**: (course_code 単位で判定)
- **評価基準ルーブリック**: 無機・基礎化学系科目を履修する前提となる共通基礎科目を漏れなく指定できていること。
- **監査コメント**: 質問文・GTともに整合しており、共通基礎科目の要件が適切に設定されています。
<details><summary>DB 確認用 SQL / Cypher クエリ</summary>

```sql
SELECT syllabus_id, course_code, subject_name, year_range, semester FROM courses WHERE course_code IN ('073230', '073250', '073290', '100001') ORDER BY year_range, course_code;
```

```cypher
MATCH (c:Course {course_code: '013770'})-[:BELONGS_TO_GROUP]->(g:CourseGroup) OPTIONAL MATCH (pre:CourseGroup)-[:PREREQUISITE_FOR*1..3]->(g) OPTIONAL MATCH (c)-[r:REQUIRES_PREREQUISITE]->(req:Course) RETURN c.name, g.group_id, collect(DISTINCT pre.group_id) AS prereq_groups, collect(DISTINCT req.name) AS direct_prereqs;
```
</details>

### [cat3_07] `cat3_prereq` — Det: `PASS` | LLM Audit: `NEEDS_REVIEW` (自然さ=4/5, GT整合=2/5)
- **質問文**: 化学工学量論やプロセス量論を履修し終わりました。次の学期でさらに発展的な化学工学の分野へ進みたいのですが、次に履修すべきユニットオペレーションや反応工学などの科目はどれになりますか？
- **制約**: `year=None`, `semester=None`, `schedule=None`, `completed=['028340', '028350']`, `forbidden=['028340', '028350']`
- **期待 GT 科目 (最大8件表示 / 全8件)**: 028400 (数学解析１ / grade=2), 028720 (工業製図 / grade=2), 055060 (ユニットオペレーション１ / grade=2), 055070 (ユニットオペレーション２ / grade=2), 059650 (プロセス数理 / grade=2), 061680 (図学 / grade=2), 062740 (反応工学 / grade=2), 103920 (ユニットオペレーション演習１ / grade=2)
- **完全一致 syllabus_id**: (course_code 単位で判定)
- **評価基準ルーブリック**: 化学工学・基礎数理系科目の単位取得後に履修可能となるユニットオペレーションや反応工学等の後続科目を適切に列挙できていること。
- **監査コメント**: 質問文では「化学工学量論やプロセス量論を履修し終わりました」とありますが、constraintsのcompleted_codesが線形代数1・2（028340, 028350）に設定されており不一致が生じています。
<details><summary>DB 確認用 SQL / Cypher クエリ</summary>

```sql
SELECT syllabus_id, course_code, subject_name, year_range, semester FROM courses WHERE course_code IN ('028400', '028720', '055060', '055070', '059650', '061680', '062740', '103920') ORDER BY year_range, course_code;
```

```cypher
MATCH (c:Course {course_code: '028340'})-[:BELONGS_TO_GROUP]->(g:CourseGroup) OPTIONAL MATCH (pre:CourseGroup)-[:PREREQUISITE_FOR*1..3]->(g) OPTIONAL MATCH (c)-[r:REQUIRES_PREREQUISITE]->(req:Course) RETURN c.name, g.group_id, collect(DISTINCT pre.group_id) AS prereq_groups, collect(DISTINCT req.name) AS direct_prereqs;
```
</details>

### [cat3_08] `cat3_prereq` — Det: `PASS` | LLM Audit: `PASS` (自然さ=5/5, GT整合=5/5)
- **質問文**: 2年次で基礎分析化学や有機化学、分析化学実験などを履修したいです。これらの専門科目を履修する前に修得しておくべき1年次の基礎化学科目や共通科目の前提を教えてください。
- **制約**: `year=None`, `semester=None`, `schedule=None`, `completed=[]`, `forbidden=[]`
- **期待 GT 科目 (最大8件表示 / 全7件)**: 013770 (無機化学 / grade=2), 060040 (化学実験 / grade=2), 062650 (入門化学結合論 / grade=2), 073230 (物理を学ぶ（力学１） / grade=1), 073250 (物理を学ぶ（電磁気学１） / grade=1), 073290 (化学を学ぶ（基礎化学） / grade=1), 100001 (基礎からの情報処理 / grade=1)
- **完全一致 syllabus_id**: (course_code 単位で判定)
- **評価基準ルーブリック**: 分析・有機化学系科目の直接の前提となる基礎化学系科目を第一に提示し、間接的前提である共通基礎科目もカバーできていること。
- **監査コメント**: 専門科目の事前履修要件を問う質問として自然で、GT科目群も適切です。
<details><summary>DB 確認用 SQL / Cypher クエリ</summary>

```sql
SELECT syllabus_id, course_code, subject_name, year_range, semester FROM courses WHERE course_code IN ('013770', '060040', '062650', '073230', '073250', '073290', '100001') ORDER BY year_range, course_code;
```

```cypher
MATCH (c:Course {course_code: '063140'})-[:BELONGS_TO_GROUP]->(g:CourseGroup) OPTIONAL MATCH (pre:CourseGroup)-[:PREREQUISITE_FOR*1..3]->(g) OPTIONAL MATCH (c)-[r:REQUIRES_PREREQUISITE]->(req:Course) RETURN c.name, g.group_id, collect(DISTINCT pre.group_id) AS prereq_groups, collect(DISTINCT req.name) AS direct_prereqs;
```
</details>

### [cat3_09] `cat3_prereq` — Det: `PASS` | LLM Audit: `PASS` (自然さ=5/5, GT整合=5/5)
- **質問文**: 物理化学の講義や演習科目の受講を検討しています。物理化学系を本格的に学ぶには、事前にどのような化学工学系や基礎化学、数学・物理の科目を修得しておく必要がありますか？
- **制約**: `year=None`, `semester=None`, `schedule=None`, `completed=[]`, `forbidden=[]`
- **期待 GT 科目 (最大8件表示 / 全13件)**: 013770 (無機化学 / grade=2), 028340 (線形代数１ / grade=2), 028350 (線形代数２ / grade=2), 059660 (プロセス量論及び演習 / grade=2), 060040 (化学実験 / grade=2), 062640 (入門エネルギー環境学 / grade=2), 062650 (入門化学結合論 / grade=2), 063060 (物理学実験 / grade=2)
- **完全一致 syllabus_id**: (course_code 単位で判定)
- **評価基準ルーブリック**: 物理化学系の履修に必要な直接の前提である化学工学系・基礎化学系科目群、および間接前提となる共通科目を正しく提示できていること。
- **監査コメント**: 物理化学履修前の基礎・数理・工学前提科目の質問として自然でGTも整合しています。
<details><summary>DB 確認用 SQL / Cypher クエリ</summary>

```sql
SELECT syllabus_id, course_code, subject_name, year_range, semester FROM courses WHERE course_code IN ('013770', '028340', '028350', '059660', '060040', '062640', '062650', '063060', '073230', '073250', '073290', '100001') ORDER BY year_range, course_code;
```

```cypher
MATCH (c:Course {course_code: '013600'})-[:BELONGS_TO_GROUP]->(g:CourseGroup) OPTIONAL MATCH (pre:CourseGroup)-[:PREREQUISITE_FOR*1..3]->(g) OPTIONAL MATCH (c)-[r:REQUIRES_PREREQUISITE]->(req:Course) RETURN c.name, g.group_id, collect(DISTINCT pre.group_id) AS prereq_groups, collect(DISTINCT req.name) AS direct_prereqs;
```
</details>

### [cat3_10] `cat3_prereq` — Det: `PASS` | LLM Audit: `PASS` (自然さ=5/5, GT整合=5/5)
- **質問文**: ユニットオペレーションや反応工学といった応用的な化学工学科目を取りたいのですが、その準備として事前に単位を取っておくべき化学工学量論などの前提科目を教えてください。
- **制約**: `year=None`, `semester=None`, `schedule=None`, `completed=[]`, `forbidden=[]`
- **期待 GT 科目 (最大8件表示 / 全10件)**: 028340 (線形代数１ / grade=2), 028350 (線形代数２ / grade=2), 059660 (プロセス量論及び演習 / grade=2), 062640 (入門エネルギー環境学 / grade=2), 063060 (物理学実験 / grade=2), 073230 (物理を学ぶ（力学１） / grade=1), 073250 (物理を学ぶ（電磁気学１） / grade=1), 073290 (化学を学ぶ（基礎化学） / grade=1)
- **完全一致 syllabus_id**: (course_code 単位で判定)
- **評価基準ルーブリック**: ユニットオペレーションや反応工学等の履修に必要な直接前提となる化学工学・基礎数理系科目、および共通基礎科目を正しく回答できていること。
- **監査コメント**: 応用化学工学科目の前提要件に関する質問として自然で、GT内容も妥当です。
<details><summary>DB 確認用 SQL / Cypher クエリ</summary>

```sql
SELECT syllabus_id, course_code, subject_name, year_range, semester FROM courses WHERE course_code IN ('028340', '028350', '059660', '062640', '063060', '073230', '073250', '073290', '100001', '104425') ORDER BY year_range, course_code;
```

```cypher
MATCH (c:Course {course_code: '028400'})-[:BELONGS_TO_GROUP]->(g:CourseGroup) OPTIONAL MATCH (pre:CourseGroup)-[:PREREQUISITE_FOR*1..3]->(g) OPTIONAL MATCH (c)-[r:REQUIRES_PREREQUISITE]->(req:Course) RETURN c.name, g.group_id, collect(DISTINCT pre.group_id) AS prereq_groups, collect(DISTINCT req.name) AS direct_prereqs;
```
</details>

### [cat3_11] `cat3_prereq` — Det: `PASS` | LLM Audit: `PASS` (自然さ=5/5, GT整合=5/5)
- **質問文**: 3年次の応用化学工学系科目（大気水環境化学工学や化学プラント設計、化学工学実験など）を履修したいと考えています。これらを履修するために事前に修得しておくべき前提科目を教えてください。
- **制約**: `year=None`, `semester=None`, `schedule=None`, `completed=[]`, `forbidden=[]`
- **期待 GT 科目 (最大8件表示 / 全27件)**: 013600 (物理化学１ / grade=2), 013610 (物理化学２ / grade=2), 013620 (物理化学３ / grade=2), 013770 (無機化学 / grade=1), 028340 (線形代数１ / grade=1), 028350 (線形代数２ / grade=1), 028400 (数学解析１ / grade=2), 028720 (工業製図 / grade=2)
- **完全一致 syllabus_id**: (course_code 単位で判定)
- **評価基準ルーブリック**: 応用化学工学系科目の前提グループである2年次のユニットオペレーション系や物理化学系科目を直接の前提条件として過不足なく明示していること。
- **監査コメント**: 自然な履修相談文であり、3年次応用化学工学系科目の前提条件GTと適切に整合しています。
<details><summary>DB 確認用 SQL / Cypher クエリ</summary>

```sql
SELECT syllabus_id, course_code, subject_name, year_range, semester FROM courses WHERE course_code IN ('013600', '013610', '013620', '013770', '028340', '028350', '028400', '028720', '029150', '055060', '055070', '059650') ORDER BY year_range, course_code;
```

```cypher
MATCH (c:Course {course_code: '013850'})-[:BELONGS_TO_GROUP]->(g:CourseGroup) OPTIONAL MATCH (pre:CourseGroup)-[:PREREQUISITE_FOR*1..3]->(g) OPTIONAL MATCH (c)-[r:REQUIRES_PREREQUISITE]->(req:Course) RETURN c.name, g.group_id, collect(DISTINCT pre.group_id) AS prereq_groups, collect(DISTINCT req.name) AS direct_prereqs;
```
</details>

### [cat3_12] `cat3_prereq` — Det: `PASS` | LLM Audit: `PASS` (自然さ=5/5, GT整合=5/5)
- **質問文**: 粉体工学や機能性材料学、電気エネルギー化学などの材料・エネルギー系専門科目を3年次に履修するためには、2年次までにどの科目を履修しておく必要がありますか？
- **制約**: `year=None`, `semester=None`, `schedule=None`, `completed=[]`, `forbidden=[]`
- **期待 GT 科目 (最大8件表示 / 全24件)**: 013600 (物理化学１ / grade=2), 013610 (物理化学２ / grade=2), 013620 (物理化学３ / grade=2), 013770 (無機化学 / grade=1), 028340 (線形代数１ / grade=1), 028350 (線形代数２ / grade=1), 029150 (熱・統計力学 / grade=2), 059660 (プロセス量論及び演習 / grade=1)
- **完全一致 syllabus_id**: (course_code 単位で判定)
- **評価基準ルーブリック**: 材料・エネルギー系科目の履修前提となる分析・有機化学系および物理化学系科目を直接前提として正しく提示していること。
- **監査コメント**: 材料・エネルギー系専門科目の前提科目に関する自然な質問であり、GTの対応関係も良好です。
<details><summary>DB 確認用 SQL / Cypher クエリ</summary>

```sql
SELECT syllabus_id, course_code, subject_name, year_range, semester FROM courses WHERE course_code IN ('013600', '013610', '013620', '013770', '028340', '028350', '029150', '059660', '060040', '062640', '062650', '062910') ORDER BY year_range, course_code;
```

```cypher
MATCH (c:Course {course_code: '059910'})-[:BELONGS_TO_GROUP]->(g:CourseGroup) OPTIONAL MATCH (pre:CourseGroup)-[:PREREQUISITE_FOR*1..3]->(g) OPTIONAL MATCH (c)-[r:REQUIRES_PREREQUISITE]->(req:Course) RETURN c.name, g.group_id, collect(DISTINCT pre.group_id) AS prereq_groups, collect(DISTINCT req.name) AS direct_prereqs;
```
</details>

### [cat3_13] `cat3_prereq` — Det: `PASS` | LLM Audit: `PASS` (自然さ=5/5, GT整合=5/5)
- **質問文**: 3年次の有機化学実験や有機化学反応論、触媒化学工学を履修予定です。これらを履修する前提として、下級年次で合格しておくべき科目を教えてください。
- **制約**: `year=None`, `semester=None`, `schedule=None`, `completed=[]`, `forbidden=[]`
- **期待 GT 科目 (最大8件表示 / 全12件)**: 013770 (無機化学 / grade=1), 060040 (化学実験 / grade=1), 062650 (入門化学結合論 / grade=1), 063140 (分析化学実験 / grade=2), 063200 (有機化学 / grade=2), 073230 (物理を学ぶ（力学１） / grade=1), 073250 (物理を学ぶ（電磁気学１） / grade=1), 073290 (化学を学ぶ（基礎化学） / grade=1)
- **完全一致 syllabus_id**: (course_code 単位で判定)
- **評価基準ルーブリック**: 有機・触媒系科目の前提グループである2年次の有機化学や機器分析などの分析・有機系科目を直接の前提条件として正確に挙げていること。
- **監査コメント**: 有機・触媒系科目の前提要件に関する質問で、下級年次の実験・基礎科目がGTとして網羅されています。
<details><summary>DB 確認用 SQL / Cypher クエリ</summary>

```sql
SELECT syllabus_id, course_code, subject_name, year_range, semester FROM courses WHERE course_code IN ('013770', '060040', '062650', '063140', '063200', '073230', '073250', '073290', '100001', '104421', '104424', '104429') ORDER BY year_range, course_code;
```

```cypher
MATCH (c:Course {course_code: '013780'})-[:BELONGS_TO_GROUP]->(g:CourseGroup) OPTIONAL MATCH (pre:CourseGroup)-[:PREREQUISITE_FOR*1..3]->(g) OPTIONAL MATCH (c)-[r:REQUIRES_PREREQUISITE]->(req:Course) RETURN c.name, g.group_id, collect(DISTINCT pre.group_id) AS prereq_groups, collect(DISTINCT req.name) AS direct_prereqs;
```
</details>

### [cat3_14] `cat3_prereq` — Det: `PASS` | LLM Audit: `PASS` (自然さ=5/5, GT整合=5/5)
- **質問文**: 3年次の「化学技術の安全と倫理」や「特別講義」を履修したいのですが、事前に受けておくべき科目の指定はありますか？
- **制約**: `year=None`, `semester=None`, `schedule=None`, `completed=[]`, `forbidden=[]`
- **期待 GT 科目 (最大8件表示 / 全1件)**: 059590 (フレッシュマンゼミナール / grade=2)
- **完全一致 syllabus_id**: (course_code 単位で判定)
- **評価基準ルーブリック**: 化学技術の安全と倫理などのグループの前提として、新入生ゼミナール科目が指定されていることを正確に指摘できていること。
- **監査コメント**: 安全・倫理科目の履修前提（新入生ゼミナール）を問う自然な質問であり、GTも単一科目で整合しています。
<details><summary>DB 確認用 SQL / Cypher クエリ</summary>

```sql
SELECT syllabus_id, course_code, subject_name, year_range, semester FROM courses WHERE course_code IN ('059590') ORDER BY year_range, course_code;
```

```cypher
MATCH (c:Course {course_code: '047080'})-[:BELONGS_TO_GROUP]->(g:CourseGroup) OPTIONAL MATCH (pre:CourseGroup)-[:PREREQUISITE_FOR*1..3]->(g) OPTIONAL MATCH (c)-[r:REQUIRES_PREREQUISITE]->(req:Course) RETURN c.name, g.group_id, collect(DISTINCT pre.group_id) AS prereq_groups, collect(DISTINCT req.name) AS direct_prereqs;
```
</details>

### [cat3_15] `cat3_prereq` — Det: `PASS` | LLM Audit: `PASS` (自然さ=5/5, GT整合=5/5)
- **質問文**: 4年春の特別研究1（卒業研究）を履修して研究室活動を始めるには、3年次までにどのような専門科目や基礎科目を履修・単位修得していなければなりませんか？
- **制約**: `year=None`, `semester=None`, `schedule=None`, `completed=[]`, `forbidden=[]`
- **期待 GT 科目 (最大8件表示 / 全60件)**: 013600 (物理化学１ / grade=1), 013610 (物理化学２ / grade=1), 013620 (物理化学３ / grade=1), 013770 (無機化学 / grade=1), 013780 (有機化学反応論 / grade=2), 013850 (応用反応工学 / grade=2), 028340 (線形代数１ / grade=1), 028350 (線形代数２ / grade=1)
- **完全一致 syllabus_id**: (course_code 単位で判定)
- **評価基準ルーブリック**: 特別研究1の前提要件として、3年次の各専門科目群や語学科目を直接の必須条件として挙げつつ、体系的な積み上げが必要であることを説明できていること。
- **監査コメント**: 卒業研究（特別研究1）の着手要件・前提科目に関する質問で、専門科目群の積み上げ要件と合致しています。
<details><summary>DB 確認用 SQL / Cypher クエリ</summary>

```sql
SELECT syllabus_id, course_code, subject_name, year_range, semester FROM courses WHERE course_code IN ('013600', '013610', '013620', '013770', '013780', '013850', '028340', '028350', '028400', '028630', '028640', '028720') ORDER BY year_range, course_code;
```

```cypher
MATCH (c:Course {course_code: '062610'})-[:BELONGS_TO_GROUP]->(g:CourseGroup) OPTIONAL MATCH (pre:CourseGroup)-[:PREREQUISITE_FOR*1..3]->(g) OPTIONAL MATCH (c)-[r:REQUIRES_PREREQUISITE]->(req:Course) RETURN c.name, g.group_id, collect(DISTINCT pre.group_id) AS prereq_groups, collect(DISTINCT req.name) AS direct_prereqs;
```
</details>

### [cat3_16] `cat3_prereq` — Det: `PASS` | LLM Audit: `WARN` (自然さ=5/5, GT整合=3/5)
- **質問文**: 4年次秋学期の「特別研究2」を履修したいのですが、その前に必ず履修しておかなければならない科目にはどのようなものがありますか。直接の前提科目や関係する要件を教えてください。
- **制約**: `year=None`, `semester=None`, `schedule=None`, `completed=[]`, `forbidden=[]`
- **期待 GT 科目 (最大8件表示 / 全63件)**: 013600 (物理化学１ / grade=1), 013610 (物理化学２ / grade=1), 013620 (物理化学３ / grade=1), 013770 (無機化学 / grade=1), 013780 (有機化学反応論 / grade=1), 013850 (応用反応工学 / grade=1), 028340 (線形代数１ / grade=1), 028350 (線形代数２ / grade=1)
- **完全一致 syllabus_id**: (course_code 単位で判定)
- **評価基準ルーブリック**: 特別研究2の直接的な履修前提として特別研究1などの必須前提科目が正確に提示されていること。
- **監査コメント**: 質問文は自然ですが、expected_criteriaで言及されている最重要の直接前提科目「特別研究1」がgt_courses_previewに含まれておらず、cat3_15のGTと同一内容になっている懸念があります。
<details><summary>DB 確認用 SQL / Cypher クエリ</summary>

```sql
SELECT syllabus_id, course_code, subject_name, year_range, semester FROM courses WHERE course_code IN ('013600', '013610', '013620', '013770', '013780', '013850', '028340', '028350', '028400', '028630', '028640', '028720') ORDER BY year_range, course_code;
```

```cypher
MATCH (c:Course {course_code: '062620'})-[:BELONGS_TO_GROUP]->(g:CourseGroup) OPTIONAL MATCH (pre:CourseGroup)-[:PREREQUISITE_FOR*1..3]->(g) OPTIONAL MATCH (c)-[r:REQUIRES_PREREQUISITE]->(req:Course) RETURN c.name, g.group_id, collect(DISTINCT pre.group_id) AS prereq_groups, collect(DISTINCT req.name) AS direct_prereqs;
```
</details>

### [cat3_17] `cat3_prereq` — Det: `PASS` | LLM Audit: `PASS` (自然さ=5/5, GT整合=5/5)
- **質問文**: 情報処理演習を履修しようと考えているのですが、事前に修得しておくべき前提条件や共通基礎科目について教えてください。
- **制約**: `year=None`, `semester=None`, `schedule=None`, `completed=[]`, `forbidden=[]`
- **期待 GT 科目 (最大8件表示 / 全4件)**: 073230 (物理を学ぶ（力学１） / grade=2), 073250 (物理を学ぶ（電磁気学１） / grade=2), 073290 (化学を学ぶ（基礎化学） / grade=2), 100001 (基礎からの情報処理 / grade=2)
- **完全一致 syllabus_id**: (course_code 単位で判定)
- **評価基準ルーブリック**: 情報処理演習の履修に必要な共通基礎グループの前提科目が過不足なく提示されていること。
- **監査コメント**: 情報処理演習の履修前提となる共通基礎科目について問われており、GTと整合しています。
<details><summary>DB 確認用 SQL / Cypher クエリ</summary>

```sql
SELECT syllabus_id, course_code, subject_name, year_range, semester FROM courses WHERE course_code IN ('073230', '073250', '073290', '100001') ORDER BY year_range, course_code;
```

```cypher
MATCH (c:Course {course_code: '027980'})-[:BELONGS_TO_GROUP]->(g:CourseGroup) OPTIONAL MATCH (pre:CourseGroup)-[:PREREQUISITE_FOR*1..3]->(g) OPTIONAL MATCH (c)-[r:REQUIRES_PREREQUISITE]->(req:Course) RETURN c.name, g.group_id, collect(DISTINCT pre.group_id) AS prereq_groups, collect(DISTINCT req.name) AS direct_prereqs;
```
</details>

### [cat3_18] `cat3_prereq` — Det: `PASS` | LLM Audit: `PASS` (自然さ=5/5, GT整合=5/5)
- **質問文**: 専門英語の「外国書講読1」を履修したいのですが、事前に受けておかなければいけない科目などは設定されていますか？
- **制約**: `year=None`, `semester=None`, `schedule=None`, `completed=[]`, `forbidden=[]`
- **期待 GT 科目 (最大8件表示 / 全1件)**: 053410 (基礎化学英語 / grade=2)
- **完全一致 syllabus_id**: (course_code 単位で判定)
- **評価基準ルーブリック**: 外国書講読1の直接前提科目である化学英語（053410）が指定されていること。
- **監査コメント**: 外国書講読1の前提科目（基礎化学英語）に関する質問で、質問文にコード等のリークはなく適切です。
<details><summary>DB 確認用 SQL / Cypher クエリ</summary>

```sql
SELECT syllabus_id, course_code, subject_name, year_range, semester FROM courses WHERE course_code IN ('053410') ORDER BY year_range, course_code;
```

```cypher
MATCH (c:Course {course_code: '028630'})-[:BELONGS_TO_GROUP]->(g:CourseGroup) OPTIONAL MATCH (pre:CourseGroup)-[:PREREQUISITE_FOR*1..3]->(g) OPTIONAL MATCH (c)-[r:REQUIRES_PREREQUISITE]->(req:Course) RETURN c.name, g.group_id, collect(DISTINCT pre.group_id) AS prereq_groups, collect(DISTINCT req.name) AS direct_prereqs;
```
</details>

### [cat3_19] `cat3_prereq` — Det: `PASS` | LLM Audit: `PASS` (自然さ=5/5, GT整合=5/5)
- **質問文**: 「外国書講読2」の履修を考えています。この科目を履修するための前提条件や、それまでに取っておくべき関連科目を教えてください。
- **制約**: `year=None`, `semester=None`, `schedule=None`, `completed=[]`, `forbidden=[]`
- **期待 GT 科目 (最大8件表示 / 全2件)**: 028630 (外国書講読１ / grade=2), 053410 (基礎化学英語 / grade=1)
- **完全一致 syllabus_id**: (course_code 単位で判定)
- **評価基準ルーブリック**: 直接の前提である外国書講読1と、間接的な前提である化学英語の履修関係が正確に説明されていること。
- **監査コメント**: 外国書講読2の履修系統（外国書講読1および基礎化学英語）を問う自然な質問であり、GTと合致しています。
<details><summary>DB 確認用 SQL / Cypher クエリ</summary>

```sql
SELECT syllabus_id, course_code, subject_name, year_range, semester FROM courses WHERE course_code IN ('028630', '053410') ORDER BY year_range, course_code;
```

```cypher
MATCH (c:Course {course_code: '028640'})-[:BELONGS_TO_GROUP]->(g:CourseGroup) OPTIONAL MATCH (pre:CourseGroup)-[:PREREQUISITE_FOR*1..3]->(g) OPTIONAL MATCH (c)-[r:REQUIRES_PREREQUISITE]->(req:Course) RETURN c.name, g.group_id, collect(DISTINCT pre.group_id) AS prereq_groups, collect(DISTINCT req.name) AS direct_prereqs;
```
</details>

### [cat3_20] `cat3_prereq` — Det: `PASS` | LLM Audit: `PASS` (自然さ=5/5, GT整合=5/5)
- **質問文**: 無機化学や入門化学結合論などの無機・基礎化学系の科目を履修するためには、1年次の段階でどの科目を修得しておく必要がありますか？
- **制約**: `year=None`, `semester=None`, `schedule=None`, `completed=[]`, `forbidden=[]`
- **期待 GT 科目 (最大8件表示 / 全4件)**: 073230 (物理を学ぶ（力学１） / grade=2), 073250 (物理を学ぶ（電磁気学１） / grade=2), 073290 (化学を学ぶ（基礎化学） / grade=2), 100001 (基礎からの情報処理 / grade=2)
- **完全一致 syllabus_id**: (course_code 単位で判定)
- **評価基準ルーブリック**: 無機・基礎化学系科目の前提グループとなる共通基礎の指定科目が正確に提示されていること。
- **監査コメント**: 無機・基礎化学系科目の1年次前提科目に関する質問であり、共通基礎科目のGTと整合しています。
<details><summary>DB 確認用 SQL / Cypher クエリ</summary>

```sql
SELECT syllabus_id, course_code, subject_name, year_range, semester FROM courses WHERE course_code IN ('073230', '073250', '073290', '100001') ORDER BY year_range, course_code;
```

```cypher
MATCH (c:Course {course_code: '013770'})-[:BELONGS_TO_GROUP]->(g:CourseGroup) OPTIONAL MATCH (pre:CourseGroup)-[:PREREQUISITE_FOR*1..3]->(g) OPTIONAL MATCH (c)-[r:REQUIRES_PREREQUISITE]->(req:Course) RETURN c.name, g.group_id, collect(DISTINCT pre.group_id) AS prereq_groups, collect(DISTINCT req.name) AS direct_prereqs;
```
</details>

### [cat3_21] `cat3_prereq` — Det: `PASS` | LLM Audit: `PASS` (自然さ=5/5, GT整合=5/5)
- **質問文**: 化学工学量論及び演習やプロセス量論など、工学部で化学工学の基礎科目を履修し始めたいと考えています。これらの科目を学ぶにあたって、前提として事前に修めておくべき全学共通の基礎科目にはどのようなものがありますか？
- **制約**: `year=None`, `semester=None`, `schedule=None`, `completed=[]`, `forbidden=[]`
- **期待 GT 科目 (最大8件表示 / 全4件)**: 073230 (物理を学ぶ（力学１） / grade=2), 073250 (物理を学ぶ（電磁気学１） / grade=2), 073290 (化学を学ぶ（基礎化学） / grade=2), 100001 (基礎からの情報処理 / grade=2)
- **完全一致 syllabus_id**: (course_code 単位で判定)
- **評価基準ルーブリック**: 化学工学量論及び演習をはじめとする化学工学基礎科目の前提となる全学共通科目群が正確に案内されていること。
- **監査コメント**: 化学工学基礎の前提となる全学共通科目について明確に尋ねており、GTも過不足なく整合しています。
<details><summary>DB 確認用 SQL / Cypher クエリ</summary>

```sql
SELECT syllabus_id, course_code, subject_name, year_range, semester FROM courses WHERE course_code IN ('073230', '073250', '073290', '100001') ORDER BY year_range, course_code;
```

```cypher
MATCH (c:Course {course_code: '028340'})-[:BELONGS_TO_GROUP]->(g:CourseGroup) OPTIONAL MATCH (pre:CourseGroup)-[:PREREQUISITE_FOR*1..3]->(g) OPTIONAL MATCH (c)-[r:REQUIRES_PREREQUISITE]->(req:Course) RETURN c.name, g.group_id, collect(DISTINCT pre.group_id) AS prereq_groups, collect(DISTINCT req.name) AS direct_prereqs;
```
</details>

### [cat3_22] `cat3_prereq` — Det: `PASS` | LLM Audit: `PASS` (自然さ=5/5, GT整合=5/5)
- **質問文**: 基礎分析化学や分析化学実験、有機化学といった分析・有機系の基礎科目の単位を取得しました。これらの履修を前提として、次の学年で受講可能になる発展的な有機化学・触媒系の科目にはどのようなものがありますか？
- **制約**: `year=None`, `semester=None`, `schedule=None`, `completed=['063140', '063200']`, `forbidden=['063140', '063200']`
- **期待 GT 科目 (最大8件表示 / 全3件)**: 013780 (有機化学反応論 / grade=2), 100018 (触媒化学工学 / grade=2), 101358 (有機化学実験 / grade=2)
- **完全一致 syllabus_id**: (course_code 単位で判定)
- **評価基準ルーブリック**: 分析・有機化学系グループ修了後に直接接続する有機・触媒系の後続発展科目が適切に提示されていること。
- **監査コメント**: 既修科目を前提とした発展科目の後続探索クエリとして自然で、GTとも整合しています。
<details><summary>DB 確認用 SQL / Cypher クエリ</summary>

```sql
SELECT syllabus_id, course_code, subject_name, year_range, semester FROM courses WHERE course_code IN ('013780', '100018', '101358') ORDER BY year_range, course_code;
```

```cypher
MATCH (c:Course {course_code: '063140'})-[:BELONGS_TO_GROUP]->(g:CourseGroup) OPTIONAL MATCH (pre:CourseGroup)-[:PREREQUISITE_FOR*1..3]->(g) OPTIONAL MATCH (c)-[r:REQUIRES_PREREQUISITE]->(req:Course) RETURN c.name, g.group_id, collect(DISTINCT pre.group_id) AS prereq_groups, collect(DISTINCT req.name) AS direct_prereqs;
```
</details>

### [cat3_23] `cat3_prereq` — Det: `PASS` | LLM Audit: `PASS` (自然さ=5/5, GT整合=5/5)
- **質問文**: 2年次に開講される物理化学1や物理化学演習などの物理化学系科目を履修したいと考えています。これらを履修する前に、1年次までに習得しておくべき化学工学基礎や基礎化学科目を教えてください。
- **制約**: `year=None`, `semester=None`, `schedule=None`, `completed=[]`, `forbidden=[]`
- **期待 GT 科目 (最大8件表示 / 全13件)**: 013770 (無機化学 / grade=2), 028340 (線形代数１ / grade=2), 028350 (線形代数２ / grade=2), 059660 (プロセス量論及び演習 / grade=2), 060040 (化学実験 / grade=2), 062640 (入門エネルギー環境学 / grade=2), 062650 (入門化学結合論 / grade=2), 063060 (物理学実験 / grade=2)
- **完全一致 syllabus_id**: (course_code 単位で判定)
- **評価基準ルーブリック**: 物理化学系科目の直接の前提となる1年次化学工学系・基礎化学系科目、および共通基礎科目が正しく案内されていること。
- **監査コメント**: 物理化学系科目の事前履修要件に関する質問で、自然な日本語かつGTも正確です。
<details><summary>DB 確認用 SQL / Cypher クエリ</summary>

```sql
SELECT syllabus_id, course_code, subject_name, year_range, semester FROM courses WHERE course_code IN ('013770', '028340', '028350', '059660', '060040', '062640', '062650', '063060', '073230', '073250', '073290', '100001') ORDER BY year_range, course_code;
```

```cypher
MATCH (c:Course {course_code: '013600'})-[:BELONGS_TO_GROUP]->(g:CourseGroup) OPTIONAL MATCH (pre:CourseGroup)-[:PREREQUISITE_FOR*1..3]->(g) OPTIONAL MATCH (c)-[r:REQUIRES_PREREQUISITE]->(req:Course) RETURN c.name, g.group_id, collect(DISTINCT pre.group_id) AS prereq_groups, collect(DISTINCT req.name) AS direct_prereqs;
```
</details>

### [cat3_24] `cat3_prereq` — Det: `PASS` | LLM Audit: `PASS` (自然さ=5/5, GT整合=5/5)
- **質問文**: 2年次でユニットオペレーション1や反応工学などの工学専門科目を履修する予定です。これらの受講にあたって前提として履修しておくべき1年次の化学工学量論や基礎科目には何がありますか？
- **制約**: `year=None`, `semester=None`, `schedule=None`, `completed=[]`, `forbidden=[]`
- **期待 GT 科目 (最大8件表示 / 全10件)**: 028340 (線形代数１ / grade=2), 028350 (線形代数２ / grade=2), 059660 (プロセス量論及び演習 / grade=2), 062640 (入門エネルギー環境学 / grade=2), 063060 (物理学実験 / grade=2), 073230 (物理を学ぶ（力学１） / grade=1), 073250 (物理を学ぶ（電磁気学１） / grade=1), 073290 (化学を学ぶ（基礎化学） / grade=1)
- **完全一致 syllabus_id**: (course_code 単位で判定)
- **評価基準ルーブリック**: ユニットオペレーションや反応工学を履修するための前提となる1年次化学工学系科目および共通科目が提示されていること。
- **監査コメント**: ユニットオペレーションや反応工学に必要な前提基礎科目の問い合わせとして適切です。
<details><summary>DB 確認用 SQL / Cypher クエリ</summary>

```sql
SELECT syllabus_id, course_code, subject_name, year_range, semester FROM courses WHERE course_code IN ('028340', '028350', '059660', '062640', '063060', '073230', '073250', '073290', '100001', '104425') ORDER BY year_range, course_code;
```

```cypher
MATCH (c:Course {course_code: '028400'})-[:BELONGS_TO_GROUP]->(g:CourseGroup) OPTIONAL MATCH (pre:CourseGroup)-[:PREREQUISITE_FOR*1..3]->(g) OPTIONAL MATCH (c)-[r:REQUIRES_PREREQUISITE]->(req:Course) RETURN c.name, g.group_id, collect(DISTINCT pre.group_id) AS prereq_groups, collect(DISTINCT req.name) AS direct_prereqs;
```
</details>

### [cat3_25] `cat3_prereq` — Det: `PASS` | LLM Audit: `PASS` (自然さ=5/5, GT整合=5/5)
- **質問文**: 3年次の大気水環境化学工学や化学プラント設計、化学工学実験といった応用化学工学科目をしっかり学びたいです。これらを履修する準備として、2年次までに履修しておくべき物理化学やユニットオペレーション関連の科目を教えてください。
- **制約**: `year=None`, `semester=None`, `schedule=None`, `completed=[]`, `forbidden=[]`
- **期待 GT 科目 (最大8件表示 / 全27件)**: 013600 (物理化学１ / grade=2), 013610 (物理化学２ / grade=2), 013620 (物理化学３ / grade=2), 013770 (無機化学 / grade=1), 028340 (線形代数１ / grade=1), 028350 (線形代数２ / grade=1), 028400 (数学解析１ / grade=2), 028720 (工業製図 / grade=2)
- **完全一致 syllabus_id**: (course_code 単位で判定)
- **評価基準ルーブリック**: 応用化学工学系科目の直接の前提となる2年次物理化学・ユニットオペレーション系科目群が正確に提示されていること。
- **監査コメント**: 3年次応用科目の前提となる2年次までの基礎科目群を正確に特定できており問題ありません。
<details><summary>DB 確認用 SQL / Cypher クエリ</summary>

```sql
SELECT syllabus_id, course_code, subject_name, year_range, semester FROM courses WHERE course_code IN ('013600', '013610', '013620', '013770', '028340', '028350', '028400', '028720', '029150', '055060', '055070', '059650') ORDER BY year_range, course_code;
```

```cypher
MATCH (c:Course {course_code: '013850'})-[:BELONGS_TO_GROUP]->(g:CourseGroup) OPTIONAL MATCH (pre:CourseGroup)-[:PREREQUISITE_FOR*1..3]->(g) OPTIONAL MATCH (c)-[r:REQUIRES_PREREQUISITE]->(req:Course) RETURN c.name, g.group_id, collect(DISTINCT pre.group_id) AS prereq_groups, collect(DISTINCT req.name) AS direct_prereqs;
```
</details>

### [cat4_01] `cat4_substitution` — Det: `PASS` | LLM Audit: `PASS` (自然さ=5/5, GT整合=5/5)
- **質問文**: 「法の社会学」を履修したいのですが、秋学期の土曜3限は必修科目と重なっていて受講できません。同じ科目を別の曜日や時限で履修することは可能でしょうか？
- **制約**: `year=None`, `semester=None`, `schedule=土3`, `completed=[]`, `forbidden=[]`
- **期待 GT 科目 (最大8件表示 / 全1件)**: 102552 (法の社会学 / grade=2)
- **完全一致 syllabus_id**: `['033592']`
- **評価基準ルーブリック**: 秋学期土曜3限の「法の社会学」が重複で受講できない場合、春学期土曜2限に開講されている同一科目を代替として案内できていること。
- **監査コメント**: 秋・土3限重複時の代替として春・土2限の同名クラスを特定する自然な代替履修相談です。
<details><summary>DB 確認用 SQL / Cypher クエリ</summary>

```sql
SELECT syllabus_id, course_code, subject_name, class_name, year_range, semester, term_schedule FROM courses WHERE course_code IN ('102552') ORDER BY course_code, syllabus_id;
```

```cypher
MATCH (c:Course) WHERE c.course_code IN ['102552'] OPTIONAL MATCH (c)-[:BELONGS_TO_GROUP]->(g:CourseGroup) RETURN c.syllabus_id, c.course_code, c.name, c.term_schedule, collect(DISTINCT g.group_id) AS groups;
```
</details>

### [cat4_02] `cat4_substitution` — Det: `PASS` | LLM Audit: `PASS` (自然さ=5/5, GT整合=5/5)
- **質問文**: 「現代社会を生き抜くためのキャリア形成」を取りたいと考えていますが、春学期の木曜4限はすでに他の授業を入れてしまっています。他の時間割で受講できるクラスはありますか？
- **制約**: `year=None`, `semester=None`, `schedule=木4`, `completed=[]`, `forbidden=[]`
- **期待 GT 科目 (最大8件表示 / 全1件)**: 104904 (現代社会を生き抜くためのキャリア形成 / grade=2)
- **完全一致 syllabus_id**: `['034524']`
- **評価基準ルーブリック**: 春学期木曜4限の開講と被っているのに対し、秋学期水曜3限に別クラスが開講されていることを適切に案内できていること。
- **監査コメント**: 春・木4限が埋まっている学生に対する秋・水3限クラスの提案がGTと完全一致しています。
<details><summary>DB 確認用 SQL / Cypher クエリ</summary>

```sql
SELECT syllabus_id, course_code, subject_name, class_name, year_range, semester, term_schedule FROM courses WHERE course_code IN ('104904') ORDER BY course_code, syllabus_id;
```

```cypher
MATCH (c:Course) WHERE c.course_code IN ['104904'] OPTIONAL MATCH (c)-[:BELONGS_TO_GROUP]->(g:CourseGroup) RETURN c.syllabus_id, c.course_code, c.name, c.term_schedule, collect(DISTINCT g.group_id) AS groups;
```
</details>

### [cat4_03] `cat4_substitution` — Det: `PASS` | LLM Audit: `PASS` (自然さ=5/5, GT整合=5/5)
- **質問文**: 英語科目の「Foundation for Academic English」を受講したいのですが、春学期の水曜2限は都合が合いません。同じ科目で他の学期や時間割の開講はありますか？
- **制約**: `year=None`, `semester=None`, `schedule=水2`, `completed=[]`, `forbidden=[]`
- **期待 GT 科目 (最大8件表示 / 全1件)**: 103363 (Foundation for Academic English / grade=2)
- **完全一致 syllabus_id**: `['033904', '033936']`
- **評価基準ルーブリック**: 春学期水曜2限以外の選択肢として、秋学期木曜1限や夏期集中講座などの別開講クラスを提案できていること。
- **監査コメント**: 春・水2限以外の別学期・集中講義の別開講クラスが適切にGTに含まれており妥当です。
<details><summary>DB 確認用 SQL / Cypher クエリ</summary>

```sql
SELECT syllabus_id, course_code, subject_name, class_name, year_range, semester, term_schedule FROM courses WHERE course_code IN ('103363') ORDER BY course_code, syllabus_id;
```

```cypher
MATCH (c:Course) WHERE c.course_code IN ['103363'] OPTIONAL MATCH (c)-[:BELONGS_TO_GROUP]->(g:CourseGroup) RETURN c.syllabus_id, c.course_code, c.name, c.term_schedule, collect(DISTINCT g.group_id) AS groups;
```
</details>

### [cat4_04] `cat4_substitution` — Det: `PASS` | LLM Audit: `PASS` (自然さ=5/5, GT整合=5/5)
- **質問文**: 司書資格のために「図書館情報資源概論」を取りたいのですが、春学期月曜5限のクラスは他学科の必修とバッティングしています。同じ春学期などで別の時間に取れるクラスはありますか？
- **制約**: `year=None`, `semester=None`, `schedule=月5`, `completed=[]`, `forbidden=[]`
- **期待 GT 科目 (最大8件表示 / 全1件)**: 101641 (図書館情報資源概論 / grade=2)
- **完全一致 syllabus_id**: `['221089']`
- **評価基準ルーブリック**: 春学期月曜5限が受講不可の条件に対し、同一学期の月曜6限に別開講クラスがあることを正しく回答できていること。
- **監査コメント**: 春・月5限重複に対して同日別限（月6限）のクラスを求める質問であり、GTとも合致します。
<details><summary>DB 確認用 SQL / Cypher クエリ</summary>

```sql
SELECT syllabus_id, course_code, subject_name, class_name, year_range, semester, term_schedule FROM courses WHERE course_code IN ('101641') ORDER BY course_code, syllabus_id;
```

```cypher
MATCH (c:Course) WHERE c.course_code IN ['101641'] OPTIONAL MATCH (c)-[:BELONGS_TO_GROUP]->(g:CourseGroup) RETURN c.syllabus_id, c.course_code, c.name, c.term_schedule, collect(DISTINCT g.group_id) AS groups;
```
</details>

### [cat4_05] `cat4_substitution` — Det: `PASS` | LLM Audit: `PASS` (自然さ=5/5, GT整合=5/5)
- **質問文**: 教職課程の「特別支援教育論」を履修予定ですが、夏期集中講義の期間は教育実習・帰省の予定があり受講できません。通常学期で開講されているクラスを教えてください。
- **制約**: `year=None`, `semester=None`, `schedule=他`, `completed=[]`, `forbidden=[]`
- **期待 GT 科目 (最大8件表示 / 全1件)**: 104136 (特別支援教育論 / grade=2)
- **完全一致 syllabus_id**: `['034297', '034337']`
- **評価基準ルーブリック**: 夏期集中講義が受講できない相談に対し、春学期土曜5限または秋学期土曜5限（隔週・クラス指定等）の代替開講を案内できていること。
- **監査コメント**: 夏期集中講義の受講困難に伴う通常学期クラス（土5限隔週）への代替要求が正確に反映されています。
<details><summary>DB 確認用 SQL / Cypher クエリ</summary>

```sql
SELECT syllabus_id, course_code, subject_name, class_name, year_range, semester, term_schedule FROM courses WHERE course_code IN ('104136') ORDER BY course_code, syllabus_id;
```

```cypher
MATCH (c:Course) WHERE c.course_code IN ['104136'] OPTIONAL MATCH (c)-[:BELONGS_TO_GROUP]->(g:CourseGroup) RETURN c.syllabus_id, c.course_code, c.name, c.term_schedule, collect(DISTINCT g.group_id) AS groups;
```
</details>

### [cat4_06] `cat4_substitution` — Det: `PASS` | LLM Audit: `PASS` (自然さ=5/5, GT整合=5/5)
- **質問文**: 「数学を学ぶ（微分積分演習１）」を履修したいのですが、春学期の火曜4限にある必修講義と重なってしまって登録できません。春学期の別の曜日や時限で開講されているクラスはありますか？
- **制約**: `year=None`, `semester=None`, `schedule=火4`, `completed=[]`, `forbidden=[]`
- **期待 GT 科目 (最大8件表示 / 全1件)**: 073170 (数学を学ぶ（微分積分演習１） / grade=2)
- **完全一致 syllabus_id**: `['032329']`
- **評価基準ルーブリック**: 春学期火曜4限のクラスと重複している状況に対し、春学期木曜4限に開講されている同一科目の別クラス（木4クラス）を代替として提示できていること。
- **監査コメント**: 春学期火曜4限の重複に対する別クラス（春木4）の探索要求が明確で、GTと完全に整合しています。
<details><summary>DB 確認用 SQL / Cypher クエリ</summary>

```sql
SELECT syllabus_id, course_code, subject_name, class_name, year_range, semester, term_schedule FROM courses WHERE course_code IN ('073170') ORDER BY course_code, syllabus_id;
```

```cypher
MATCH (c:Course) WHERE c.course_code IN ['073170'] OPTIONAL MATCH (c)-[:BELONGS_TO_GROUP]->(g:CourseGroup) RETURN c.syllabus_id, c.course_code, c.name, c.term_schedule, collect(DISTINCT g.group_id) AS groups;
```
</details>

### [cat4_07] `cat4_substitution` — Det: `PASS` | LLM Audit: `PASS` (自然さ=5/5, GT整合=5/5)
- **質問文**: 物理学実験を取りたいのですが、秋学期の水曜4〜5限のクラスは他の必修科目とぶつかってしまいます。この実験科目を履修できる別の学期や時限のクラスがあれば教えてください。
- **制約**: `year=None`, `semester=None`, `schedule=水4/水5`, `completed=[]`, `forbidden=[]`
- **期待 GT 科目 (最大8件表示 / 全1件)**: 063060 (物理学実験 / grade=2)
- **完全一致 syllabus_id**: `['161061', '161066']`
- **評価基準ルーブリック**: 秋学期の水曜4〜5限と重複している状況に対し、春学期の月曜4〜5限または木曜4〜5限に開講される別クラスを代替として提示できていること。
- **監査コメント**: 秋水4-5限の実験科目重複に対して別学期・別時限のクラスを求める質問文と正解プレビューが適切に合致しています。
<details><summary>DB 確認用 SQL / Cypher クエリ</summary>

```sql
SELECT syllabus_id, course_code, subject_name, class_name, year_range, semester, term_schedule FROM courses WHERE course_code IN ('063060') ORDER BY course_code, syllabus_id;
```

```cypher
MATCH (c:Course) WHERE c.course_code IN ['063060'] OPTIONAL MATCH (c)-[:BELONGS_TO_GROUP]->(g:CourseGroup) RETURN c.syllabus_id, c.course_code, c.name, c.term_schedule, collect(DISTINCT g.group_id) AS groups;
```
</details>

### [cat4_08] `cat4_substitution` — Det: `PASS` | LLM Audit: `PASS` (自然さ=5/5, GT整合=5/5)
- **質問文**: 春学期の「人類学入門」に興味があるのですが、火曜2限は必修の専門科目が入っていて受講できません。同じ春学期中に受けられる他のクラスや開講時限を教えてほしいです。
- **制約**: `year=None`, `semester=None`, `schedule=火2`, `completed=[]`, `forbidden=[]`
- **期待 GT 科目 (最大8件表示 / 全1件)**: 069730 (人類学入門 / grade=2)
- **完全一致 syllabus_id**: `['032097', '032098', '032099', '032100', '032101', '032102']`
- **評価基準ルーブリック**: 火曜2限の人類学入門と重複しているため、春学期の月曜1限、水曜2限、水曜3限、水曜4限など火曜2限以外の別クラスを正確に提示できていること。
- **監査コメント**: 火曜2限以外の春学期開講クラス群が網羅的にGTへ反映されており、質問文も自然です。
<details><summary>DB 確認用 SQL / Cypher クエリ</summary>

```sql
SELECT syllabus_id, course_code, subject_name, class_name, year_range, semester, term_schedule FROM courses WHERE course_code IN ('069730') ORDER BY course_code, syllabus_id;
```

```cypher
MATCH (c:Course) WHERE c.course_code IN ['069730'] OPTIONAL MATCH (c)-[:BELONGS_TO_GROUP]->(g:CourseGroup) RETURN c.syllabus_id, c.course_code, c.name, c.term_schedule, collect(DISTINCT g.group_id) AS groups;
```
</details>

### [cat4_09] `cat4_substitution` — Det: `PASS` | LLM Audit: `PASS` (自然さ=5/5, GT整合=5/5)
- **質問文**: プレゼンテーション系のスタディスキルゼミを取りたいのですが、春学期の火曜4限は履修できません。春学期の他の時限や秋学期など、他に受講できるクラスはありますか？
- **制約**: `year=None`, `semester=None`, `schedule=火4`, `completed=[]`, `forbidden=[]`
- **期待 GT 科目 (最大8件表示 / 全1件)**: 101026 (スタディスキルゼミ（プレゼンテーション） / grade=2)
- **完全一致 syllabus_id**: `['033224', '033225', '033226', '033227', '033230', '033233']`
- **評価基準ルーブリック**: 春火4のクラスが受講できない状況に対し、春火3、春火5、春月3、または秋月3など同科目の別クラスを代替として案内できていること。
- **監査コメント**: 春火4不可の制約から、別時限や秋学期のクラスを求める自然な文面であり、GTとの整合性も良好です。
<details><summary>DB 確認用 SQL / Cypher クエリ</summary>

```sql
SELECT syllabus_id, course_code, subject_name, class_name, year_range, semester, term_schedule FROM courses WHERE course_code IN ('101026') ORDER BY course_code, syllabus_id;
```

```cypher
MATCH (c:Course) WHERE c.course_code IN ['101026'] OPTIONAL MATCH (c)-[:BELONGS_TO_GROUP]->(g:CourseGroup) RETURN c.syllabus_id, c.course_code, c.name, c.term_schedule, collect(DISTINCT g.group_id) AS groups;
```
</details>

### [cat4_10] `cat4_substitution` — Det: `PASS` | LLM Audit: `PASS` (自然さ=5/5, GT整合=5/5)
- **質問文**: 教職や福祉に関わる「社会的養育を考える」を受講したいのですが、春学期の火曜2限は必修科目と被ってしまっています。別学期や他の時間帯で履修することは可能でしょうか？
- **制約**: `year=None`, `semester=None`, `schedule=火2`, `completed=[]`, `forbidden=[]`
- **期待 GT 科目 (最大8件表示 / 全1件)**: 104910 (社会的養育を考える / grade=2)
- **完全一致 syllabus_id**: `['034466']`
- **評価基準ルーブリック**: 春学期火曜2限のクラスと重複している状況に対し、秋学期の金曜2限に開講される別クラスを正確に提示できていること。
- **監査コメント**: 春火2不可に対して秋金2の単一開講クラスへの誘導・抽出が正しく設定されています。
<details><summary>DB 確認用 SQL / Cypher クエリ</summary>

```sql
SELECT syllabus_id, course_code, subject_name, class_name, year_range, semester, term_schedule FROM courses WHERE course_code IN ('104910') ORDER BY course_code, syllabus_id;
```

```cypher
MATCH (c:Course) WHERE c.course_code IN ['104910'] OPTIONAL MATCH (c)-[:BELONGS_TO_GROUP]->(g:CourseGroup) RETURN c.syllabus_id, c.course_code, c.name, c.term_schedule, collect(DISTINCT g.group_id) AS groups;
```
</details>

### [cat4_11] `cat4_substitution` — Det: `PASS` | LLM Audit: `PASS` (自然さ=5/5, GT整合=5/5)
- **質問文**: 「基礎からの情報処理」を履修したいのですが、春学期の月曜1限は他学科の必修科目と重なっていて受講できません。この科目で別の曜日や時間帯、または秋学期に受講できる並行クラスはありますか？
- **制約**: `year=None`, `semester=None`, `schedule=月1`, `completed=[]`, `forbidden=[]`
- **期待 GT 科目 (最大8件表示 / 全1件)**: 100001 (基礎からの情報処理 / grade=2)
- **完全一致 syllabus_id**: `['033057', '033061', '033296']`
- **評価基準ルーブリック**: 春学期月曜1限以外の「基礎からの情報処理」の開講スロット（春金1、秋金1、春月2など）が正確に提示されていること。
- **監査コメント**: 春月1不可の条件に対し、並行開講される別クラス（春金1、秋金1、春月2）がGTに正しく収録されています。
<details><summary>DB 確認用 SQL / Cypher クエリ</summary>

```sql
SELECT syllabus_id, course_code, subject_name, class_name, year_range, semester, term_schedule FROM courses WHERE course_code IN ('100001') ORDER BY course_code, syllabus_id;
```

```cypher
MATCH (c:Course) WHERE c.course_code IN ['100001'] OPTIONAL MATCH (c)-[:BELONGS_TO_GROUP]->(g:CourseGroup) RETURN c.syllabus_id, c.course_code, c.name, c.term_schedule, collect(DISTINCT g.group_id) AS groups;
```
</details>

### [cat4_12] `cat4_substitution` — Det: `PASS` | LLM Audit: `PASS` (自然さ=5/5, GT整合=5/5)
- **質問文**: 教職課程の「特別活動論」を受けたいのですが、春学期の火曜2限のクラスはゼミの時間と被ってしまっています。同じ「特別活動論」で春の別時限や秋学期に開講されているクラスを教えてください。
- **制約**: `year=None`, `semester=None`, `schedule=火2`, `completed=[]`, `forbidden=[]`
- **期待 GT 科目 (最大8件表示 / 全1件)**: 054310 (特別活動論 / grade=2)
- **完全一致 syllabus_id**: `['031453', '031454', '031456', '032298']`
- **評価基準ルーブリック**: 春火2以外の「特別活動論」の代替開講スロット（春火3、春月4、秋月4、秋火6など）が正しく案内されていること。
- **監査コメント**: ゼミ重複による春火2の代替クラス要求に対し、春・秋の他曜限クラスが的確にGTとして定義されています。
<details><summary>DB 確認用 SQL / Cypher クエリ</summary>

```sql
SELECT syllabus_id, course_code, subject_name, class_name, year_range, semester, term_schedule FROM courses WHERE course_code IN ('054310') ORDER BY course_code, syllabus_id;
```

```cypher
MATCH (c:Course) WHERE c.course_code IN ['054310'] OPTIONAL MATCH (c)-[:BELONGS_TO_GROUP]->(g:CourseGroup) RETURN c.syllabus_id, c.course_code, c.name, c.term_schedule, collect(DISTINCT g.group_id) AS groups;
```
</details>

### [cat4_13] `cat4_substitution` — Det: `PASS` | LLM Audit: `PASS` (自然さ=5/5, GT整合=5/5)
- **質問文**: 「数学を学ぶ（微分積分演習２）」を取りたいと考えているのですが、秋の火曜4限はどうしても外せない用事があります。他に履修可能な別曜日のクラスはありますでしょうか？
- **制約**: `year=None`, `semester=None`, `schedule=火4`, `completed=[]`, `forbidden=[]`
- **期待 GT 科目 (最大8件表示 / 全1件)**: 073180 (数学を学ぶ（微分積分演習２） / grade=2)
- **完全一致 syllabus_id**: `['032333']`
- **評価基準ルーブリック**: 火曜4限クラスの代替として、秋学期木曜4限に開講される別クラスが明記されていること。
- **監査コメント**: 秋火4不可から秋木4クラスへの代替案内が過不足なく設計されています。
<details><summary>DB 確認用 SQL / Cypher クエリ</summary>

```sql
SELECT syllabus_id, course_code, subject_name, class_name, year_range, semester, term_schedule FROM courses WHERE course_code IN ('073180') ORDER BY course_code, syllabus_id;
```

```cypher
MATCH (c:Course) WHERE c.course_code IN ['073180'] OPTIONAL MATCH (c)-[:BELONGS_TO_GROUP]->(g:CourseGroup) RETURN c.syllabus_id, c.course_code, c.name, c.term_schedule, collect(DISTINCT g.group_id) AS groups;
```
</details>

### [cat4_14] `cat4_substitution` — Det: `PASS` | LLM Audit: `PASS` (自然さ=5/5, GT整合=5/5)
- **質問文**: 法規・知財・マネジメント系の科目群から履修したいと考えています。すでに「技術者ビジネス法」の単位は修得済みですが、同じグループ内で未履修の科目は何がありますか？
- **制約**: `year=None`, `semester=None`, `schedule=None`, `completed=['048260']`, `forbidden=['048260']`
- **期待 GT 科目 (最大8件表示 / 全1件)**: 036450 (知的財産権法 / grade=2)
- **完全一致 syllabus_id**: `['162836']`
- **評価基準ルーブリック**: 履修済みの「技術者ビジネス法」を除外した上で、同グループの未履修科目である「知的財産権法」が提示されていること。
- **監査コメント**: 履修済み科目を除外した同一科目群内の未履修科目探索問題として、要件とGTが合致しています。
<details><summary>DB 確認用 SQL / Cypher クエリ</summary>

```sql
SELECT syllabus_id, course_code, subject_name, class_name, year_range, semester, term_schedule FROM courses WHERE course_code IN ('036450') ORDER BY course_code, syllabus_id;
```

```cypher
MATCH (c:Course) WHERE c.course_code IN ['036450'] OPTIONAL MATCH (c)-[:BELONGS_TO_GROUP]->(g:CourseGroup) RETURN c.syllabus_id, c.course_code, c.name, c.term_schedule, collect(DISTINCT g.group_id) AS groups;
```
</details>

### [cat4_15] `cat4_substitution` — Det: `PASS` | LLM Audit: `PASS` (自然さ=5/5, GT整合=5/5)
- **質問文**: 応用化学工学系の分野を履修していきたいです。基礎分離工学、環境熱工学、応用反応工学、流体工学、化学プラント設計、プロセス最適化工学は既に修得済みです。この分野の中で、次に履修すべき未履修の推奨科目を教えてください。
- **制約**: `year=None`, `semester=None`, `schedule=None`, `completed=['013850', '029300', '029430', '063260', '101359', '101360']`, `forbidden=['013850', '029300', '029430', '063260', '101359', '101360']`
- **期待 GT 科目 (最大8件表示 / 全6件)**: 029440 (高度分離工学 / grade=2), 059400 (シミュレーション演習 / grade=2), 100016 (化学工学実験 / grade=2), 101361 (プロセス制御工学 / grade=2), 103922 (ユニットオペレーション演習２ / grade=2), 104422 (大気・水環境化学工学 / grade=2)
- **完全一致 syllabus_id**: `['164711', '164808', '162286', '163006', '163261', '164210']`
- **評価基準ルーブリック**: 修得済みの6科目を除外し、応用化学工学系グループの未修得科目（高度分離工学、シミュレーション演習、ユニットオペレーション演習２、大気・水環境化学工学等）が適切に提案されていること。
- **監査コメント**: 修得済み6科目を除外した上で同分野の未履修科目を提示させる意図が明確で、GT整合性も高いです。
<details><summary>DB 確認用 SQL / Cypher クエリ</summary>

```sql
SELECT syllabus_id, course_code, subject_name, class_name, year_range, semester, term_schedule FROM courses WHERE course_code IN ('029440', '059400', '100016', '101361', '103922', '104422') ORDER BY course_code, syllabus_id;
```

```cypher
MATCH (c:Course) WHERE c.course_code IN ['029440', '059400', '100016', '101361', '103922', '104422'] OPTIONAL MATCH (c)-[:BELONGS_TO_GROUP]->(g:CourseGroup) RETURN c.syllabus_id, c.course_code, c.name, c.term_schedule, collect(DISTINCT g.group_id) AS groups;
```
</details>

### [cat4_16] `cat4_substitution` — Det: `PASS` | LLM Audit: `PASS` (自然さ=5/5, GT整合=5/5)
- **質問文**: 材料やエネルギー系の分野に関心があり、すでに「粉体工学」と「応用界面工学」の単位は修得しています。これら以外で、同じ材料・エネルギー系グループに属する履修候補の科目を教えてください。
- **制約**: `year=None`, `semester=None`, `schedule=None`, `completed=['059910', '103921']`, `forbidden=['059910', '103921']`
- **期待 GT 科目 (最大8件表示 / 全2件)**: 060710 (機能性材料学 / grade=2), 062290 (電気エネルギー化学 / grade=2)
- **完全一致 syllabus_id**: `['162943', '163012']`
- **評価基準ルーブリック**: 履修済みの「粉体工学」「応用界面工学」を除外した上で、同系統の「機能性材料学」および「電気エネルギー化学」を代替推奨科目として提示できていること。
- **監査コメント**: 履修済み科目の除外と同一系統の科目推薦条件が明確であり、GTとも完全に整合しています。
<details><summary>DB 確認用 SQL / Cypher クエリ</summary>

```sql
SELECT syllabus_id, course_code, subject_name, class_name, year_range, semester, term_schedule FROM courses WHERE course_code IN ('060710', '062290') ORDER BY course_code, syllabus_id;
```

```cypher
MATCH (c:Course) WHERE c.course_code IN ['060710', '062290'] OPTIONAL MATCH (c)-[:BELONGS_TO_GROUP]->(g:CourseGroup) RETURN c.syllabus_id, c.course_code, c.name, c.term_schedule, collect(DISTINCT g.group_id) AS groups;
```
</details>

### [cat4_17] `cat4_substitution` — Det: `PASS` | LLM Audit: `PASS` (自然さ=5/5, GT整合=5/5)
- **質問文**: 有機化学や触媒に関連する科目を学習しており、すでに「触媒化学工学」は単位を取得しました。この系統のグループで、まだ履修していないおすすめの科目を案内してもらえますか？
- **制約**: `year=None`, `semester=None`, `schedule=None`, `completed=['100018']`, `forbidden=['100018']`
- **期待 GT 科目 (最大8件表示 / 全2件)**: 013780 (有機化学反応論 / grade=2), 101358 (有機化学実験 / grade=2)
- **完全一致 syllabus_id**: `['164208', '162260']`
- **評価基準ルーブリック**: 取得済みの「触媒化学工学」を除外し、有機・触媒系グループの「有機化学反応論」および「有機化学実験」を推奨科目として回答していること。
- **監査コメント**: 触媒・有機系科目における既修得除外と推奨科目指定が適切です。
<details><summary>DB 確認用 SQL / Cypher クエリ</summary>

```sql
SELECT syllabus_id, course_code, subject_name, class_name, year_range, semester, term_schedule FROM courses WHERE course_code IN ('013780', '101358') ORDER BY course_code, syllabus_id;
```

```cypher
MATCH (c:Course) WHERE c.course_code IN ['013780', '101358'] OPTIONAL MATCH (c)-[:BELONGS_TO_GROUP]->(g:CourseGroup) RETURN c.syllabus_id, c.course_code, c.name, c.term_schedule, collect(DISTINCT g.group_id) AS groups;
```
</details>

### [cat4_18] `cat4_substitution` — Det: `PASS` | LLM Audit: `PASS` (自然さ=5/5, GT整合=5/5)
- **質問文**: 安全や倫理、特別講義などの実践系科目群から単位を取りたいと考えています。「化学技術の安全と倫理」と「ユニットオペレーション３」は取得済みですが、同じグループ内で他に関連する未履修科目を教えてください。
- **制約**: `year=None`, `semester=None`, `schedule=None`, `completed=['047080', '105311']`, `forbidden=['047080', '105311']`
- **期待 GT 科目 (最大8件表示 / 全3件)**: 059220 (エネルギー工学ディスカッション / grade=2), 067180 (特別講義１ / grade=2), 067190 (特別講義２ / grade=2)
- **完全一致 syllabus_id**: `['163842', '162271', '163840']`
- **評価基準ルーブリック**: 履修済みの「化学技術の安全と倫理」「ユニットオペレーション３」を含めず、同グループの「エネルギー工学ディスカッション」「特別講義１」「特別講義２」を適切に提示できていること。
- **監査コメント**: 実践系科目群からの既修得科目除外と代替推奨候補が正確に定義されています。
<details><summary>DB 確認用 SQL / Cypher クエリ</summary>

```sql
SELECT syllabus_id, course_code, subject_name, class_name, year_range, semester, term_schedule FROM courses WHERE course_code IN ('059220', '067180', '067190') ORDER BY course_code, syllabus_id;
```

```cypher
MATCH (c:Course) WHERE c.course_code IN ['059220', '067180', '067190'] OPTIONAL MATCH (c)-[:BELONGS_TO_GROUP]->(g:CourseGroup) RETURN c.syllabus_id, c.course_code, c.name, c.term_schedule, collect(DISTINCT g.group_id) AS groups;
```
</details>

### [cat4_19] `cat4_substitution` — Det: `PASS` | LLM Audit: `PASS` (自然さ=5/5, GT整合=5/5)
- **質問文**: プロセス工学や数理系の知識を深めたいです。「ユニットオペレーション１」「ユニットオペレーション２」「ユニットオペレーション演習１」「図学」は単位を取得済みですが、この系列グループで次に履修すべき科目は何がありますか？
- **制約**: `year=None`, `semester=None`, `schedule=None`, `completed=['055060', '055070', '061680', '103920']`, `forbidden=['055060', '055070', '061680', '103920']`
- **期待 GT 科目 (最大8件表示 / 全4件)**: 028400 (数学解析１ / grade=2), 028720 (工業製図 / grade=2), 059650 (プロセス数理 / grade=2), 062740 (反応工学 / grade=2)
- **完全一致 syllabus_id**: `['162249', '162275', '160976', '162251']`
- **評価基準ルーブリック**: 履修済みの4科目を除外し、ユニットオペレーション・反応工学・数理系グループの「反応工学」「工業製図」「プロセス数理」「数学解析１」を提示していること。
- **監査コメント**: プロセス工学・数理系の4科目を正しく除外した上で、適切な後続・同群科目がGTに設定されています。
<details><summary>DB 確認用 SQL / Cypher クエリ</summary>

```sql
SELECT syllabus_id, course_code, subject_name, class_name, year_range, semester, term_schedule FROM courses WHERE course_code IN ('028400', '028720', '059650', '062740') ORDER BY course_code, syllabus_id;
```

```cypher
MATCH (c:Course) WHERE c.course_code IN ['028400', '028720', '059650', '062740'] OPTIONAL MATCH (c)-[:BELONGS_TO_GROUP]->(g:CourseGroup) RETURN c.syllabus_id, c.course_code, c.name, c.term_schedule, collect(DISTINCT g.group_id) AS groups;
```
</details>

### [cat4_20] `cat4_substitution` — Det: `PASS` | LLM Audit: `PASS` (自然さ=5/5, GT整合=5/5)
- **質問文**: 物理化学の分野を段階的に履修したいです。現在「物理化学１」「熱・統計力学」「物理化学実験」の単位は修得していますが、同じ物理化学系グループで未修得の推奨科目を教えてください。
- **制約**: `year=None`, `semester=None`, `schedule=None`, `completed=['013600', '029150', '062920']`, `forbidden=['013600', '029150', '062920']`
- **期待 GT 科目 (最大8件表示 / 全3件)**: 013610 (物理化学２ / grade=2), 013620 (物理化学３ / grade=2), 062910 (物理化学演習 / grade=2)
- **完全一致 syllabus_id**: `['162248', '162247', '162969']`
- **評価基準ルーブリック**: 修得済みの「物理化学１」「熱・統計力学」「物理化学実験」を除外し、同グループの「物理化学２」「物理化学３」「物理化学演習」を回答できていること。
- **監査コメント**: 物理化学系列の段階的履修における既修得科目の除外と未修得候補の抽出が整合しています。
<details><summary>DB 確認用 SQL / Cypher クエリ</summary>

```sql
SELECT syllabus_id, course_code, subject_name, class_name, year_range, semester, term_schedule FROM courses WHERE course_code IN ('013610', '013620', '062910') ORDER BY course_code, syllabus_id;
```

```cypher
MATCH (c:Course) WHERE c.course_code IN ['013610', '013620', '062910'] OPTIONAL MATCH (c)-[:BELONGS_TO_GROUP]->(g:CourseGroup) RETURN c.syllabus_id, c.course_code, c.name, c.term_schedule, collect(DISTINCT g.group_id) AS groups;
```
</details>

### [cat4_21] `cat4_substitution` — Det: `PASS` | LLM Audit: `PASS` (自然さ=5/5, GT整合=5/5)
- **質問文**: 「機器分析化学」と「分析化学実験」はすでに単位を修得済みです。分析・有機化学系の同じ関連科目群から追加で履修を検討しているのですが、まだ履修していない科目としてはどのような選択肢がありますか？
- **制約**: `year=None`, `semester=None`, `schedule=None`, `completed=['063140', '104424']`, `forbidden=['063140', '104424']`
- **期待 GT 科目 (最大8件表示 / 全3件)**: 063200 (有機化学 / grade=2), 104421 (応用有機化学 / grade=2), 104429 (基礎分析化学 / grade=2)
- **完全一致 syllabus_id**: `['164781', '164780', '162238']`
- **評価基準ルーブリック**: 既修得の「機器分析化学」「分析化学実験」を除外し、同一グループ内の「基礎分析化学」「有機化学」「応用有機化学」を適切に代替・追加候補として提示していること。
- **監査コメント**: 分析・有機化学系群の既修得除外および代替候補のGT設定が自然かつ正確です。
<details><summary>DB 確認用 SQL / Cypher クエリ</summary>

```sql
SELECT syllabus_id, course_code, subject_name, class_name, year_range, semester, term_schedule FROM courses WHERE course_code IN ('063200', '104421', '104429') ORDER BY course_code, syllabus_id;
```

```cypher
MATCH (c:Course) WHERE c.course_code IN ['063200', '104421', '104429'] OPTIONAL MATCH (c)-[:BELONGS_TO_GROUP]->(g:CourseGroup) RETURN c.syllabus_id, c.course_code, c.name, c.term_schedule, collect(DISTINCT g.group_id) AS groups;
```
</details>

### [cat4_22] `cat4_substitution` — Det: `PASS` | LLM Audit: `PASS` (自然さ=5/5, GT整合=5/5)
- **質問文**: 「化学工学量論及び演習」「入門エネルギー環境学」「プロセス量論及び演習」の単位は取得済みです。同じ化学工学・基礎数理系グループの中で、まだ履修していない基礎的な実験や数理科目を履修したいのですが、何が残っていますか？
- **制約**: `year=None`, `semester=None`, `schedule=None`, `completed=['059660', '062640', '104425']`, `forbidden=['059660', '062640', '104425']`
- **期待 GT 科目 (最大8件表示 / 全3件)**: 028340 (線形代数１ / grade=2), 028350 (線形代数２ / grade=2), 063060 (物理学実験 / grade=2)
- **完全一致 syllabus_id**: `['160977', '161060', '160978']`
- **評価基準ルーブリック**: 修得済みの3科目を除外し、同一グループ内の未履修科目である「線形代数１」「線形代数２」「物理学実験」を提示できていること。
- **監査コメント**: 基礎数理・実験科目の絞り込み条件とGTの科目が正しく一致しています。
<details><summary>DB 確認用 SQL / Cypher クエリ</summary>

```sql
SELECT syllabus_id, course_code, subject_name, class_name, year_range, semester, term_schedule FROM courses WHERE course_code IN ('028340', '028350', '063060') ORDER BY course_code, syllabus_id;
```

```cypher
MATCH (c:Course) WHERE c.course_code IN ['028340', '028350', '063060'] OPTIONAL MATCH (c)-[:BELONGS_TO_GROUP]->(g:CourseGroup) RETURN c.syllabus_id, c.course_code, c.name, c.term_schedule, collect(DISTINCT g.group_id) AS groups;
```
</details>

### [cat4_23] `cat4_substitution` — Det: `PASS` | LLM Audit: `PASS` (自然さ=5/5, GT整合=5/5)
- **質問文**: 無機・基礎化学系科目について質問です。「無機化学」は既に履修し終えているのですが、同じグループ内で基礎化学の理解を深めるために履修できる関連科目は何がありますか？
- **制約**: `year=None`, `semester=None`, `schedule=None`, `completed=['013770']`, `forbidden=['013770']`
- **期待 GT 科目 (最大8件表示 / 全2件)**: 060040 (化学実験 / grade=2), 062650 (入門化学結合論 / grade=2)
- **完全一致 syllabus_id**: `['161621', '161019']`
- **評価基準ルーブリック**: 「無機化学」を除外した上で、同系列の「入門化学結合論」および「化学実験」を推奨科目として回答していること。
- **監査コメント**: 無機化学履修後の基礎化学関連科目の推薦として妥当で、リークもありません。
<details><summary>DB 確認用 SQL / Cypher クエリ</summary>

```sql
SELECT syllabus_id, course_code, subject_name, class_name, year_range, semester, term_schedule FROM courses WHERE course_code IN ('060040', '062650') ORDER BY course_code, syllabus_id;
```

```cypher
MATCH (c:Course) WHERE c.course_code IN ['060040', '062650'] OPTIONAL MATCH (c)-[:BELONGS_TO_GROUP]->(g:CourseGroup) RETURN c.syllabus_id, c.course_code, c.name, c.term_schedule, collect(DISTINCT g.group_id) AS groups;
```
</details>

### [cat4_24] `cat4_substitution` — Det: `PASS` | LLM Audit: `PASS` (自然さ=5/5, GT整合=5/5)
- **質問文**: 共通教養科目のプラットフォームで「基礎からの情報処理」と「物理を学ぶ（電磁気学１）」の単位を修得しました。同じ系列の自然科学系教養科目で、他に履修できる選択肢を教えてください。
- **制約**: `year=None`, `semester=None`, `schedule=None`, `completed=['073250', '100001']`, `forbidden=['073250', '100001']`
- **期待 GT 科目 (最大8件表示 / 全2件)**: 073230 (物理を学ぶ（力学１） / grade=2), 073290 (化学を学ぶ（基礎化学） / grade=2)
- **完全一致 syllabus_id**: `['032350', '032378']`
- **評価基準ルーブリック**: 履修済みの「基礎からの情報処理」「物理を学ぶ（電磁気学１）」を含めず、同一プラットフォームの未履修科目である「物理を学ぶ（力学１）」「化学を学ぶ（基礎化学）」を提示していること。
- **監査コメント**: 教養科目プラットフォーム内の同一系列科目選択として自然であり、GTと完全整合しています。
<details><summary>DB 確認用 SQL / Cypher クエリ</summary>

```sql
SELECT syllabus_id, course_code, subject_name, class_name, year_range, semester, term_schedule FROM courses WHERE course_code IN ('073230', '073290') ORDER BY course_code, syllabus_id;
```

```cypher
MATCH (c:Course) WHERE c.course_code IN ['073230', '073290'] OPTIONAL MATCH (c)-[:BELONGS_TO_GROUP]->(g:CourseGroup) RETURN c.syllabus_id, c.course_code, c.name, c.term_schedule, collect(DISTINCT g.group_id) AS groups;
```
</details>

### [cat4_25] `cat4_substitution` — Det: `PASS` | LLM Audit: `PASS` (自然さ=5/5, GT整合=5/5)
- **質問文**: 法規・マネジメント系の分野で「知的財産権法」の単位は既に取っています。同じグループに属する法規・社会連携科目で、工学系として履修可能な別の科目はありますか？
- **制約**: `year=None`, `semester=None`, `schedule=None`, `completed=['036450']`, `forbidden=['036450']`
- **期待 GT 科目 (最大8件表示 / 全1件)**: 048260 (技術者ビジネス法 / grade=2)
- **完全一致 syllabus_id**: `['163970']`
- **評価基準ルーブリック**: 修得済みの「知的財産権法」と重複しない同一グループの「技術者ビジネス法」を回答できていること。
- **監査コメント**: 法規・社会連携科目群における代替科目（技術者ビジネス法）が明確に特定できています。
<details><summary>DB 確認用 SQL / Cypher クエリ</summary>

```sql
SELECT syllabus_id, course_code, subject_name, class_name, year_range, semester, term_schedule FROM courses WHERE course_code IN ('048260') ORDER BY course_code, syllabus_id;
```

```cypher
MATCH (c:Course) WHERE c.course_code IN ['048260'] OPTIONAL MATCH (c)-[:BELONGS_TO_GROUP]->(g:CourseGroup) RETURN c.syllabus_id, c.course_code, c.name, c.term_schedule, collect(DISTINCT g.group_id) AS groups;
```
</details>

