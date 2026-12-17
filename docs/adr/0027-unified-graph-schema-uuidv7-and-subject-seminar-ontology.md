# [ADR-0027] 統一グラフスキーマ（UUIDv7・複合自然キー・`Subject`/`Seminar` 導入・`DiplomaPolicy` 廃止）

- **ステータス**: 提案中 (Proposed)
- **起票日**: 2026-12-17
- **決定者 / 議論の場**: cyanosome / MTG 20261223
- **関連リンク**: Commit `b646a4b`, [ADR-0017](0017-neo4j-curriculum-dag-and-course-loader-architecture.md), [ADR-0024](0024-deterministic-uuidv5-surrogate-key-for-multi-university-ontology.md), `db/loader/src/schema/canonical_graph.py`, `db/loader/src/loaders/graph/schema.py`

---

## 1. 背景と課題 (Context & Problem Statement)

1. **マルチ大学展開における自然キー衝突と ID 体系の確定**:
   - [ADR-0024](0024-deterministic-uuidv5-surrogate-key-for-multi-university-ontology.md)（Proposed）では、大学ごとの `syllabus_id` 衝突を防ぐサロゲートキーとして **UUIDv5**（名前空間＋SHA-1 ベース）が提案されていた。
   - しかし実際のマルチ大学スキーマ実装（Commit `b646a4b`）では、冪等な一意キーとして **複合自然キー `{university_code}:{academic_year}:{syllabus_id}`（`course_key`）** を採用し、サロゲートキーには **RFC 9562 準拠の UUIDv7（`generate_uuidv7()`、SHA-1 非依存・時系列ソート可能）** を採用した。`ADR-0024` との設計差分を明文化し、統一スキーマを正として確定する必要がある。
2. **駒澤大学 GMS 対応に伴うグラフ表現の限界**:
   - 従来の関西大学向けオントロジー（[ADR-0017](0017-neo4j-curriculum-dag-and-course-loader-architecture.md)）には `DiplomaPolicy` ノード（`DP1`〜`DP4`）と `[:CONTRIBUTES_TO]` が含まれていたが、大学・学部横断での汎用性と検索精度の観点から不要となった。
   - また駒澤大学 GMS では、同一科目名に複数開講クラス（複数の `Course` ノード）が存在するため、科目間の前提関係（線）をクラス単位ではなく **論理科目ノード（`:Subject`）** および **教員別ゼミ・演習ノード（`:Seminar`）** で束ねる階層化が必要となった。
3. **前提エッジの根拠（`evidence`）と理由（`reason`）の混在防止**:
   - 要項明記の厳格ルール・シラバス引用・LLM 判定など複数ソースから前提エッジを構築する際、原文根拠と LLM 生成理由が混在すると検証可能性が損なわれる。

---

## 2. 決定の判断基準 (Decision Drivers)

- **大学非依存の冪等性・衝突回避**: 複数大学・複数年度を同一 PostgreSQL / Neo4j に同居させてもキー衝突しないこと。
- **論理科目と開講クラスの分離**: 複数クラスの同一科目に対して重複のない前提関係エッジを張れること。
- **エッジ根拠の監査可能性**: `evidence`（一次資料の引用・規則）と `reason`（推論・要約理由）をスキーマ上で厳格に分離すること。

---

## 3. 検討した選択肢 (Considered Options)

1. **選択肢 A: UUIDv5 のみ + `Course` 直接エッジ + `DiplomaPolicy` 維持（ADR-0024 原案延長）**
   - クラス単位の `Course` 同士にエッジを張るため、同一科目の複数クラス間でエッジが組合せ爆発する。
2. **選択肢 B: 複合自然キー（`course_key`）＋ UUIDv7 ＋ `:Subject`/`:Seminar` 階層化 ＋ `DiplomaPolicy` 廃止（統一スキーマ `canonical_graph.py`）【提案案】**
   - 冪等 `MERGE` は人間可読かつ決定論的な複合自然キー（`course_key`, `subject_key`, `seminar_key`, `group_key`）で行い、サロゲート識別子として `course_uuid`（UUIDv7）を付与する。
   - `DiplomaPolicy` と `CONTRIBUTES_TO` を廃止し、`:Subject`・`:Seminar` および 4 種コースエッジ（`REQUIRES_PREREQUISITE`, `RECOMMENDS_PREREQUISITE`, `COREQUISITE_OR_SERIES`, `INCOMPATIBLE_WITH`）を導入する。

---

## 4. 決定事項と選定理由 (Decision & Rationale)

**提案**: **選択肢 B（統一グラフスキーマ `canonical_graph.py` の正式採用、および `ADR-0024` の置換）**

### 選定理由
- `course_key`（例: `komazawa:2026:406701`）により大学・年度単位の決定論的 `MERGE` が可能となり、PostgreSQL の `COALESCE(courses.course_uuid, EXCLUDED.course_uuid)` と組み合わせて再投入時の UUID 不変性も維持できる。
- `:Subject`（`subject_key = {univ}:{year}:{norm_name}`）と `:Seminar`（`seminar_key = {univ}:{year}:seminar:{instructor}`）の導入により、153 論理科目やゼミ系列の前提構造が簡潔に表現できる。
- `CanonicalCourseEdge` で `evidence` と `reason` および `source_origin` を分離することで、人間による監査・GT 検証が容易になる。

---

## 5. 各選択肢の評価 (Pros & Cons)

### 選択肢 B（採用・提案案）
- **メリット (+)**:
  - 関西大学・駒澤大学 GMS の双方を単一の `CanonicalCurriculumGraph` / `CanonicalCourseRecord` 契約で投入可能。
  - SHA-1 を使う UUIDv5 を排し、Python 3.14 標準/互換の UUIDv7 により生成・インデックス効率と可読キーの両立を実現。
- **デメリット・受容するリスク (-)**:
  - `verify_graph.py` など `DiplomaPolicy == 3` を前提とした旧来の検証アサーションは新スキーマに合わせて更新が必要。

---

## 6. 影響と結果 (Consequences)

- **良い影響 (Positive)**:
  - `db/loader` の `Neo4jCurriculumLoader` および `PostgresCourseLoader` が大学非依存で動作する基盤が確立された（Commit `b646a4b`）。
- **留意点・次のアクション (Next Actions)**:
  - 12/23 MTG での承認をもって本 ADR を `Accepted` とし、[ADR-0024](0024-deterministic-uuidv5-surrogate-key-for-multi-university-ontology.md) のステータスを `Superseded by ADR-0027` へ更新する。
  - `db/loader/src/loaders/graph/verify_graph.py` に残る `DiplomaPolicy == 3` チェックを統一スキーマ準拠へ修正する。

---

## 7. 参考資料 (References)

- Commit `b646a4b` (`feat(ingestion): add Komazawa GMS detail pipeline, edge builder, and unified graph schema`)
- `db/loader/src/schema/canonical_graph.py`
- `db/loader/tests/test_unified_graph_schema.py`
