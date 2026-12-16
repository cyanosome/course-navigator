# 異系列 LLM 用 Cat 1 クエリ独立生成プロンプト（シラバス非開示）

以下のプロンプトを、評価対象モデル（Gemini）とは**異なるモデルファミリーの LLM（Claude / GPT 等）** にそのまま投入し、出力 JSON を `outputs/queries.json` の原案として保存してください。

> [!NOTE]
> このプロンプトには具体的なシラバス科目名一覧を**意図的に含めていません**（コーパスへの逆適合・リーク防止）。

---

```text
You are helping design an unbiased evaluation benchmark for a university academic advising system.

### Context (High-Level Faculty Scope ONLY)
Target Faculty: College of Global Media Studies (GMS), Komazawa University (Japan).
The department covers broad, interdisciplinary undergraduate topics across:
- Media & Communication Studies (journalism, broadcasting, digital/visual/audio content production, social media, media literacy, media law/policy)
- Information Technology & Data Science (programming, web design/development, databases, cloud, AI/data mining, statistics, UX/HCI)
- Global Business & Economics (marketing, e-commerce, corporate strategy, micro/macro economics, career design)
- International Relations & Culture (global governance, international law, cross-cultural communication, area studies)
- Practical Academic English & Global Communication

(Note: Do NOT assume or invent exact syllabus course codes or exact course titles; focus strictly on realistic student learning goals and advising needs.)

### Task
Generate **25 diverse, realistic Japanese academic advising queries** from undergraduate students (1st to 3rd year) asking what lecture/skill courses they should take to explore a theme, build practical skills, or prepare for a career direction.

Requirements for each query:
1. **Natural Student Voice**: Vary the tone and specificity across queries (e.g., career-oriented, skill-building, interdisciplinary curiosity, vague beginners vs. slightly focused 2nd/3rd-year students). Avoid repetitive template phrasing.
2. **No Selective Seminars**: Students are asking about regular lecture/skill courses to take, NOT asking which professor's selective seminar (ゼミ) or graduation thesis lab to join.
3. **Paraphrases (User Query Variation)**: Provide 2 natural Japanese paraphrases representing how a different student might ask the same underlying need.
4. **Evaluation Nuggets Memo**: Provide a concise 1-2 sentence criterion describing what makes a course a "Core (2)" vs "Related (1)" recommendation for this query.

### Output Format
Return ONLY a valid JSON array of 25 objects matching this exact schema:
[
  {
    "question_id": "gms_cat1_01",
    "topic_area": "short domain tag",
    "student_persona": "e.g. 2年次・データ分析に興味を持ち始めた学生",
    "question": "自然な日本語の履修相談質問文",
    "paraphrases": [
      "同じ意図の言い換え質問1",
      "同じ意図の言い換え質問2"
    ],
    "nuggets_memo": "中核(2)と補助(1)を分ける評価観点メモ"
  }
]
```
