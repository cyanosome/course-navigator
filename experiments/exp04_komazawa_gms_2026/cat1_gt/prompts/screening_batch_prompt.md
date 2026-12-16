# 異系列 LLM 用 22 科目 × 7 バッチ事前スクリーニング プロンプトテンプレート

評価対象（Gemini）と異なるモデルファミリーの LLM（Claude / GPT 等）を用いて、153 科目を **22 科目 × 7 バッチ × 2 パス（順列反転）** でスクリーニングするためのテンプレートです。
出力された `candidate_subject_keys` は、**スコアや理由を一切見せずに**匿名プールへ統合します（Rubber-Stamp Effect 防止）。

---

```text
You are assisting with **high-recall candidate screening** for an Information Retrieval benchmark on university course advising.
Your ONLY goal is to avoid missing potentially relevant courses. A human domain expert will later judge every candidate blindly.

### Student Query
- Query ID: {question_id}
- Question: {question}
- Evaluation Scope: {nuggets_memo}

### Candidate Batch ({batch_index}/{total_batches}, Pass {pass_index})
Below are {batch_size} regular lecture/skill subjects (each with `subject_key`, `name`, `groups`, `description`, `objectives`):

{courses_block}

### Instructions
Select ALL `subject_key`s from the batch above that are at least **minimally relevant** (Core OR Supportive/Related) to the student's learning goal.
- Exclude courses that merely mention a keyword in passing without actually teaching or supporting the requested topic.
- When in doubt about borderline supportive courses, INCLUDE them (high recall).

Return ONLY valid JSON:
{
  "question_id": "{question_id}",
  "pass_index": {pass_index},
  "batch_index": {batch_index},
  "candidate_subject_keys": ["komazawa:2026:...", "..."]
}
```
