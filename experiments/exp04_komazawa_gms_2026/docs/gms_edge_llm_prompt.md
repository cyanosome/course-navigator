# 駒澤大学 GMS「線（エッジ）」GUI LLM タスク投入用プロンプト集

[gms_edge_candidates_for_llm.md](file:///c:/dev/course-navigator/experiments/exp04_komazawa_gms_2026/docs/gms_edge_candidates_for_llm.md) と [gms_edge_labeling_guide.md](file:///c:/dev/course-navigator/experiments/exp04_komazawa_gms_2026/docs/gms_edge_labeling_guide.md) を GUI 上の LLM に添付（または貼り付け）し、下記のプロンプトをそのまま投げて JSON を取得してください。

> [!TIP]
> **出力トークン上限への対策**
> - Layer 2 は **186 ペア**、Layer 3 は **850 ペア** あります。1回の出力で JSON が途切れるのを防ぐため、**Layer 2（1〜100 / 101〜186）と Layer 3 を分けて実行**し、**`NONE` 以外の意味のあるエッジのみ出力**させることを推奨します（`gms_graph_builder.py` は `edge_type != "NONE"` のみをグラフへ取り込むため完全に互換性があります）。

---

## 1. Layer 2（シラバス他科目引用候補 186件）用プロンプト

以下をそのままコピーして GUI の LLM に送信してください（必要に応じ `L2-001 〜 L2-100` 等に範囲指定してください）。

````text
あなたは大学の履修カリキュラム設計およびシラバス解析の専門家です。
添付の `gms_edge_labeling_guide.md` のラベル定義・境界ルールに厳密に従い、
`gms_edge_candidates_for_llm.md` の **Layer 2（L2-001 〜 L2-186）** に記載された全ペアについて、
担当教員の履修上の意図を判定し、指定の JSON 形式のみを出力してください。

### 判定上の厳守ルール
1. **ラベルは必ず次の5種類のいずれか1つを選ぶこと**:
   - `REQUIRES_PREREQUISITE`（必須前提：〜を履修済みの者に限る、〜の単位修得者のみ 等）
   - `RECOMMENDS_PREREQUISITE`（推奨前提：〜を履修していることが望ましい、併せて履修を勧める 等）
   - `COREQUISITE_OR_SERIES`（同時履修・セット設計・前期→後期の継続シリーズ）
   - `INCOMPATIBLE_WITH`（同時履修不可・重複履修不可・単位取得不可）
   - `NONE`（単なる並列注意書き・話題言及であり履修エッジではない）
2. **禁止・重複の誤判定ガード**:
   - 「同時履修NG」「履修できない」「内容が重複するため単位を取得できない」という文脈は、絶対に `RECOMMENDS_PREREQUISITE` や `COREQUISITE_OR_SERIES` にせず、必ず `INCOMPATIBLE_WITH` とすること。
   - ただし、その禁止記述が「別の旧科目」に関するもので、`source_title` ↔ `target_title` 自体には別の文で推奨やセットが書かれている場合は、**対象ペア（`source_title` と `target_title`）に直接該当する文のみ**を根拠に判定すること。
3. **向き（`source_title` → `target_title`）を維持すること**:
   - 見出しの `L2-XXX: source_title → 言及先 target_title` の順序を変えずそのまま出力すること。
4. **出力サイズ最適化**:
   - 出力 JSON が長くなりすぎないよう、**`NONE` と判定したペアは出力配列から除外**し、意味のある関係（`REQUIRES_PREREQUISITE` / `RECOMMENDS_PREREQUISITE` / `COREQUISITE_OR_SERIES` / `INCOMPATIBLE_WITH`）が認められるペアのみを `judgments` に含めること。
5. **Markdown のコードブロック（```json ... ```）で有効な JSON のみを出力し、前後の解説文は書かないこと**。

### 出力 JSON フォーマット
```json
{
  "model": "gui-llm",
  "judgments": [
    {
      "candidate_id": "L2:Webデザイン応用->Webデザイン基礎",
      "layer": "layer2_syllabus_citation",
      "source_title": "Webデザイン応用",
      "target_title": "Webデザイン基礎",
      "edge_type": "RECOMMENDS_PREREQUISITE",
      "confidence": 0.95,
      "reason": "単位修得済みまたは同年度履修が望ましいと明記されているため",
      "evidence": "「プログラミング基礎」と「Webデザイン基礎」を単位修得済み、または同年度に履修することが望ましい。",
      "same_instructor": true
    }
  ]
}
```
````

---

## 2. Layer 3（同一教員 × 前期/後期 × シラバス文章重なり候補 850件）用プロンプト

Layer 3 は件数が多いため、3-gram Jaccard が高いものや前期・後期で内容が明確に連続・発展するペアだけを抽出するプロンプトです。

````text
あなたは大学の履修カリキュラム設計の専門家です。
添付の `gms_edge_labeling_guide.md` を参照し、`gms_edge_candidates_for_llm.md` の **Layer 3（L3-001 〜）** に記載された「同一教員 × 前期科目 → 後期科目」ペアのうち、
**制度上は半期単体で履修可能であっても、シラバス概要・共通文言から見て「前期科目を受けてから後期科目を受ける（実質的な連続・発展シリーズ）」または「前期の知識を推奨前提とする」と明確に判断できるペアのみ**を抽出し、指定の JSON 形式で出力してください。

### 判定上の厳守ルール
1. **採用基準（慎重に厳選すること）**:
   - 単なる同一教員の別テーマ授業（共通するのは授業ルール・成績評価の定型文のみ等）はすべて `NONE` とみなし、**出力から除外**すること。
   - 前期→後期で「I/II や 1/2・3/4 の発展関係」「前期で基礎概念、後期で応用・実践」「同一テーマの継続（例：異なるトピックで継続発表）」と読み取れる場合のみ採用すること。
2. **ラベル候補**:
   - `COREQUISITE_OR_SERIES`: 実質的な前期→後期連続シリーズ（セット・継続推奨）
   - `RECOMMENDS_PREREQUISITE`: 前期科目の事前履修が望ましいと内容上強く言える場合
3. **向き（`source_title` → `target_title`）の厳守**:
   - 後期科目を `source_title`、前期科目を `target_title` として出力すること（例：`source_title`: 後期科目, `target_title`: 前期科目）。
4. **Markdown のコードブロック（```json ... ```）で有効な JSON のみを出力すること**。

### 出力 JSON フォーマット
```json
{
  "model": "gui-llm",
  "judgments": [
    {
      "candidate_id": "L3:教員名:前期科目->後期科目",
      "layer": "layer3_same_instructor_semester_overlap",
      "source_title": "後期科目名",
      "target_title": "前期科目名",
      "edge_type": "COREQUISITE_OR_SERIES",
      "confidence": 0.85,
      "reason": "同一教員が前期基礎・後期応用として連続設計しているため",
      "evidence": "3-gram=0.XXXX / 前期概要と後期概要の継続性",
      "same_instructor": true
    }
  ]
}
```
````

---

## 3. 取得後の反映手順

1. GUI で取得した Layer 2・Layer 3 の `judgments` を 1 つの `{"model": "gui-llm", "judgments": [...]}` にまとめ、以下に保存します：
   - `ingestion/data/parsed/university/komazawa/2026/gms_edge_llm_judgments.json`
2. 以下のコマンド（Docker 内）でスキーマ検証と統合グラフ（`curriculum_group_graph.json`）の再生成を行います：
   ```bash
   docker run --rm -v "${PWD}:/repo" -w /repo/ingestion course-navigator-backend:latest bash -c "
     uv run --no-sync --with pydantic --with httpx python -c \"import json; from pathlib import Path; from src.transformers.komazawa.gms_edge_llm_classifier import validate_judgments_payload; b = validate_judgments_payload(json.loads(Path('data/parsed/university/komazawa/2026/gms_edge_llm_judgments.json').read_text('utf-8'))); print('Validated:', len(b.judgments))\" && \
     uv run --no-sync --with pypdf --with pdfplumber python -m src.transformers.komazawa.gms_graph_builder
   "
   ```
