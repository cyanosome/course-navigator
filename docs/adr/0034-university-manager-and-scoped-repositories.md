# [ADR-0034] 複合自然キーによる Repository スコープ分離と `UniversityManager` 導入

- **ステータス**: 提案中 (Proposed)
- **起票日**: 2026-12-29
- **決定者 / 議論の場**: cyanosome
- **関連リンク**: `refactor/phase3-backend-abstraction` (`02942fc`, `6046099`), `backend/src/course_core/university/`, `backend/src/course_core/repositories/`, `db/loader/src/loaders/postgres/schema.py`

---

## 1. 背景と課題 (Context & Problem Statement)

- これまでの PostgreSQL スキーマ・Repository（`postgres_courses_repo.py`, `postgres_requirements_repo.py`, `postgres_diagnose_repo.py`）は `courses` の主キーを `syllabus_id` 単体とし、検索やカウントも `academic_year` のみに依存する単一大学前提の設計だった。そのため複数大学を同一 DB に投入すると、異大学間で同一 `syllabus_id` が衝突したり、他大学の科目件数・区分が混入する問題（`test_catalog_db.py` での件数不一致等）が発生していた。
- また、学科解決が静的ファイル `departments.json`（1 学科固定）に依存し、さらに `constraint_tools.py`（`dept_code == "GM"` 分岐・単位数ハードコード）、`diagnose/source.py`（関西大 1 文字略号 `startswith`）、`mcp_agent.py`（`kansai_answer.md` 固定）、`navi.py`（`university="関西大学"` 直書き）など、大学固有ロジックが各層に散在していた。

## 2. 決定の判断基準 (Decision Drivers)

- DB と API / Frontend / Agent の間で識別子の変換ロジックを増やさず、障害時の原因追跡（404/422・DB エラー文脈）を容易に保つこと。
- 複数大学・複数年度のデータを同一 PostgreSQL / Neo4j で衝突・混入なく共存させること。
- 新規大学追加時にコアの Repository・Agent コードを書き換えずに拡張でき、未対応大学に対してはサイレントにフォールバックせず Fail-Fast で停止すること。

## 3. 検討した選択肢 (Considered Options)

1. **選択肢 A（合成文字列 `course_key` 主キー化）**: PostgreSQL に `course_key` 列（`"{univ}:{year}:{syllabus_id}"`）を新設して主キー・外部キーとし、API 境界や各所で `syllabus_id` と変換する。
2. **選択肢 B（複合自然キー方式 ＋ DB 駆動 `departments` ＋ `UniversityManager`）**: 合成列 `course_key` は導入せず、既存列の複合自然キー `(university_code, academic_year, syllabus_id)` を PostgreSQL 主キー／複合外部キー・Repository スコープに統一する。学科マスタは PostgreSQL `departments` テーブルへ移行し、大学固有の振る舞いは `UniversityManager`（Fail-Fast レジストリ）＋ `UniversityPolicy`（Strategy パターン）に集約する。

## 4. 決定事項と選定理由 (Decision & Rationale)

**採用**: **[選択肢 B: 複合自然キーによる Repository スコープ分離 ＋ DB 駆動 `departments` ＋ `UniversityManager`]**

### 選定理由
- **変換コードの排除**: 複合自然キー `(university_code, academic_year, syllabus_id)` をそのまま主キー・外部キー・Repository 引数・エラー文脈に用いることで、文字列合成/分解によるバグや変換コストを排除し、API 契約上の `syllabus_id` とも自然に整合する。
- **サイレント上書き防止**: `db/loader` 側で `ON CONFLICT (university_code, academic_year, syllabus_id) DO UPDATE` 実行前に重複キー検査と `university_code` 形式検査（`^[a-z0-9_]+$`）を強制し、データ不備を即座に検知できる。
- **完全 DB 駆動とポリシー分離**: `departments` マスタテーブル（`resolve_departments`）で学科の接続キーを DB 駆動とし、大学ごとの差異（学期表記正規化、自学部判定、超過単位配分、プロンプトパス解決）を `UniversityManager.get(university_code)` に閉じ込めることで、既存の `if dept_code == "GM":` 等のハードコードを一掃できた。
- **Fail-Fast**: 未登録または不正形式の `university_code` に対して汎用デフォルトへフォールバックせず `ValueError` / `KeyError` で停止する。

## 5. 各選択肢の評価 (Pros & Cons)

### 選択肢 B: 複合自然キー ＋ `UniversityManager`（採用）
- **メリット (+)**:
  - スキーマ・Repository・エラーメッセージ間で識別子の表現が一致し可読性・保守性が高い。
  - 異大学・同 `syllabus_id` が衝突せず共存し、JOIN・検索で他大学データが混入しない。
  - 第 3 大学追加時は `UniversityPolicy` 実装の登録と `department_manifest.json` 投入のみで対応できる。
- **デメリット・受容するリスク (-)**:
  - 既存 PostgreSQL テーブルは主キー変更を伴うため、`db/loader` からのテーブル再構築・データ再投入が必要となる。

### 選択肢 A: 合成文字列 `course_key` 主キー化（見送り）
- **デメリット・見送り理由 (-)**:
  - DB と API/Frontend/Agent の間で `course_key` ↔ `syllabus_id` の変換コードが増え、結合やデバッグが複雑化する。

## 6. 影響と結果 (Consequences)

- **良い影響 (Positive)**:
  - `backend`（682 passed）・`db/loader`（38 passed）の全単体テストおよび OpenAPI 契約チェックが通過し、複数大学共存時の分離保証基盤が整った。
- **次のアクション (Next Actions)**:
  - `course-navigator-ingestion` 側へ `docs/ingestion_handoff_prompt.md` に沿った `department_manifest.json` 出力対応を依頼し、実 DB への 2 大学再投入・統合テストを実施する。
