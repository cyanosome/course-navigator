# `course-navigator-ingestion` 開発 Agent 向け 引き継ぎプロンプト（Phase 3 完全 DB 駆動対応）

別リポジトリ `course-navigator-ingestion` のパーサー・エクスポーターを更新する際は、以下のプロンプトをそのまま開発 Agent に渡してください。

---

```markdown
`course-navigator` 本体側の Phase 3（マルチ大学共通 DB スキーマ化・完全 DB 駆動の学科レジストリ移行）に対応するため、`course-navigator-ingestion` の出力データ（`data/parsed/university/<univ>/<year>/` および GitHub Releases アーカイブ）を以下の要件に準拠させてください。

## 1. `university_code` の標準化（必須・表記揺れ禁止）
- すべての出力ファイルおよびメタデータにおいて、`university_code` を **小文字英数字とアンダースコアのみ（`^[a-z0-9_]+$`）** に統一してください（例: `"kansai"`, `"komazawa"`）。
- `courses_detail.json` の各レコードに `"university_code"` と `"academic_year"`（整数）を必ず含めてください。
- `bulletin_*_requirements.json` のトップレベルまたは `graduation_requirement` オブジェクト内に `"university_code"` を必ず含めてください。

## 2. 複合自然キー `(university_code, academic_year, syllabus_id)` の一意性保証
- `course-navigator` 本体の PostgreSQL `courses` テーブルの主キーは **`PRIMARY KEY (university_code, academic_year, syllabus_id)`** に統一されました。
- `courses_detail.json` 内で `(university_code, academic_year, syllabus_id)` が重複しないこと、`course_requirements`（`matched_syllabus_ids`）に同一 `(university_code, academic_year, syllabus_id, department_code)` の重複が出ないことを出力前バリデーションで保証してください（重複があればサイレント上書きせず Fail-Fast で例外停止させてください）。

## 3. `department_manifest.json` の出力（新規必須要件）
`backend/src/course_core/catalog/departments.json` の静的ハードコードを廃止し、PostgreSQL の `departments` マスタテーブルから完全 DB 駆動で学科一覧・DB 接続キーを解決する構成に移行しました。
各大学・年度・学科の `data/parsed/university/<univ>/<year>/` 配下に **`department_manifest.json`**（1 学科オブジェクトまたは配列）を出力し、GitHub Releases の配布アーカイブにも同梱してください：

```json
{
  "id": "kansai-enechem-2026",
  "university_code": "kansai",
  "university": "関西大学",
  "faculty": "環境都市工学部",
  "name": "エネルギー・環境工学科",
  "syllabus_year": 2026,
  "data_version": "2026-12-29",
  "pg": {
    "academic_year": 2026,
    "faculty_code": "320",
    "department_code": "031"
  },
  "neo4j": {
    "faculty": "環境都市工学部",
    "department": "エネルギー・環境工学科"
  }
}
```

### 各フィールドの整合要件
- `id`: `<university_code>-<dept_slug>-<year>` 形式の一意な文字列。
- `pg.faculty_code` / `pg.department_code`: `graduation_requirements` および `course_requirements` の `faculty_code` / `department_code` と完全一致させること。
- `neo4j.faculty` / `neo4j.department`: `curriculum_group_graph.json` 内の `CourseGroup` ノードの `faculty` / `department` プロパティと完全一致させること。

## 4. 駒澤大学 GMS 等の既存出力の補完
- `komazawa/2026/` についても上記 `department_manifest.json`（`university_code: "komazawa"`, `pg.department_code: "GM"` 等）を追加し、`courses_detail.json`・`graduation_requirements` の `university_code` 欠損を補完した上で新しい Release タグを作成してください。
```
