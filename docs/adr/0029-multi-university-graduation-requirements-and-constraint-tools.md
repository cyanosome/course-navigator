# [ADR-0029] マルチ大学対応に向けた卒業要件スキーマ拡張と `constraint_tools` 抽象化

- **ステータス**: 提案中 (Proposed)
- **起票日**: 2026-12-17
- **決定者 / 議論の場**: cyanosome / MTG 20261223
- **関連リンク**: Commit `1c8d8c7`, `1211ab9`, [ADR-0020](0020-graduation-requirements-hybrid-modeling-and-handbook-pipeline.md), `backend/src/agent/constraint_tools.py`, `db/loader/src/loaders/postgres/schema_requirements.py`

---

## 1. 背景と課題 (Context & Problem Statement)

1. **LLM 単体推論による単位計算・履修制約判定の限界（Exp C）**:
   - 卒業要件充足や卒業研究着手条件、時間割の曜限衝突は厳密な数値・論理演算を要するため、LLM の自由推論だけでは計算ミスや要件見落としが発生する。
   - このため、PostgreSQL の `graduation_requirements` / `course_requirements` を参照して **決定論的に計算する専用ツール群（`constraint_tools.py`：`compute_plan_status` 等）** が必要となった（Commit `1c8d8c7`）。
2. **大学間の制度・表記ギャップ（関西大学 vs 駒澤大学 GMS）**:
   - 関西大学向けに設計した初期要件スキーマを駒澤大学 GMS へ拡張した際、以下の仕様差が顕在化した（Commit `1211ab9`）：
     - **制度パラメータの差異**: 駒澤 GMS には年間履修上限（`annual_credit_cap: 49`）、オンライン単位上限（`online_credit_cap: 68`）、自由選択枠（`wide_elective_credits: 20`）、選択必修の群別単位配分（`elective_required_groups_json`）が存在する。
     - **0 単位と `None` の区別**: 駒澤 GMS では `general_designated_credits = 0.0` や `foreign_language_credits = 0.0` が正規値であり、`val or default` のような真偽値フォールバックを行うと関西大の既定値へ誤って上書きされる。
     - **表記・用語の揺れ**: 全角/半角英数（例: `基礎セミナーａ` と `基礎セミナーa`）や、学期表現（`前期`/`後期` vs `春`/`秋`）の正規化が必要となった。

---

## 2. 決定の判断基準 (Decision Drivers)

- **決定論的計算の保証**: 単位合算・残単位・卒業研究着手判定・曜限衝突判定を LLM にさせず、純粋関数で厳密計算すること。
- **マルチ大学拡張性**: 特定大学の固有ルールやハードコード既定値に依存せず、DB スキーマとデータ駆動で大学別制約を表現できること。
- **後方互換性**: 関西大学データの既存挙動を壊さずに新大学の制度項目を追加できること。

---

## 3. 検討した選択肢 (Considered Options)

1. **選択肢 A: 大学ごとに専用の `constraint_tools` モジュールを分岐実装**
   - コード重複が増え、第 3 の大学追加時にツール定義・プロンプト・テストが肥大化するため見送り。
2. **選択肢 B: `graduation_requirements` スキーマ拡張＋共通 `constraint_tools` のデータ駆動抽象化【提案案】**
   - `graduation_requirements` テーブルへ汎用拡張列（`annual_credit_cap`, `online_credit_cap`, `wide_elective_credits`, `elective_required_groups_json`）を追加。
   - `constraint_tools.py` では、0.0 の明示保持（`is not None` 判定）、NFKC 正規化による科目名照合、学期・配当年次候補展開など、大学横断で通用する正規化ルールへ統一する。

---

## 4. 決定事項と選定理由 (Decision & Rationale)

**提案**: **選択肢 B（卒業要件スキーマ拡張および `constraint_tools` のデータ駆動・決定論的抽象化）**

### 選定理由
- `annual_credit_cap` 等を DB 列として持つことで、コード側の大学名分岐を最小限に抑えつつ、制度制約を宣言的に投入できる。
- `compute_plan_status` 内の純粋関数設計により、DB/LLM を起動しない高速なユニットテスト（`test_exp_constraints.py` 等）で 0.0 単位保持や NFKC 一致を厳密に回帰検証できる。

---

## 5. 各選択肢の評価 (Pros & Cons)

### 選択肢 B（採用・提案案）
- **メリット (+)**:
  - 関西大学・駒澤大学 GMS の双方を単一の `constraint_tools.py` で処理可能。
  - LLM エージェントが計算を担わないため、ハルシネーションによる誤った履修可能判定を防止できる。
- **デメリット・受容するリスク (-)**:
  - 新しい大学で未定義の特殊制約（例: GPA 要件や語学スコア要件等）が登場した際は、`graduation_requirements` スキーマへの列または JSONB 拡張が必要となる。

---

## 6. 影響と結果 (Consequences)

- **良い影響 (Positive)**:
  - 実験 C（`exp_constraints`）のマルチ大学ベンチマークが単一コードベースで成立した（Commit `1211ab9`）。
- **留意点・次のアクション (Next Actions)**:
  - 12/23 MTG での承認をもって本 ADR を `Accepted` とする。
  - `constraint_tools.py` が現在 `[EXPERIMENTAL - Exp C]` 位置づけであるため、本番 Agent（`agent/nodes.py`）への正式統合時に `course_core/schemas/catalog.py`（`GraduationRequirements`）へも拡張列を反映するかを別途検討する。

---

## 7. 参考資料 (References)

- Commit `1c8d8c7` (`feat(agent,ingestion): add experimental Exp C constraint self-reasoning and 20-query eval`)
- Commit `1211ab9` (`feat(agent,eval): adapt constraint tools, hybrid retrievers, and benchmarks for Komazawa GMS`)
- `backend/src/agent/constraint_tools.py`
- `db/loader/src/loaders/postgres/schema_requirements.py`
