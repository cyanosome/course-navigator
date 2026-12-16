# Cat 2・3・4 Ground Truth 構築 実験方法書（Methodology）

本実験は、Deep Research（§2 STaRK/CypherBench、§5 2つの構造的罠、§6 Phase 1）に基づき、Cat 2・3・4（計 75 問＋サニティ 5 問）の非循環・高信頼性 GT を構築する。

## 1. 共通原則（`:Seminar` 除外と評価粒度）
- 7 つの `:Seminar` ステージ（134 `:Course`）は選抜・配属制のため一般推薦対象から除外し、**非ゼミ 153 `:Subject` / 248 `:Course`** を母集合とする。
- **Cat 2**: 学期・曜限・学年・実施形態が開講クラス固有属性であるため **`:Course` 単位** で評価する。
- **Cat 3 / Cat 4**: 履修順序や代替関係は論理科目概念に紐づくため **`:Subject` 単位（重複排除）** で評価する。

## 2. カテゴリ別 GT 構築方式
1. **Cat 2（属性・時間割フィルタ / 25問）**:
   - 248 一般 `:Course` 上で非空解（2〜15 件）を返す構造条件からクエリを構成し、Postgres SQL と Neo4j Cypher の 2 系統を突合して出力 `syllabus_id` 集合が **100% 一致** することを実機検証する。
2. **Cat 3（前提科目・履修順序 / 25問）**:
   - 非ゼミ `:Subject` 間エッジ（68 本の前提/シリーズエッジ）＋ グループ連鎖から `REQUIRES_PREREQUISITE=2`, `RECOMMENDS_PREREQUISITE / COREQUISITE_OR_SERIES=1` の段階 GT を構築する。
   - **第 1 の罠（暗黙前提漏れ）対策**: 対象科目および同グループ周辺科目の 1 次シラバス原文（`description`, `objectives`, `notes`）を並べた `cat3_implicit_prereq_audit.html` を出力し、専門家の事前監査と `cat3_overrides.json` による補正を行う。
3. **Cat 4（代替科目・既修得除外・不可回避 / 25問）**:
   - 全問で既修得科目・`INCOMPATIBLE_WITH`・`:Seminar` を機械的に除外した「適格残余集合（`eligible_subject_keys`）」と禁止集合（`forbidden_subject_keys`）を決定論的に確定する。
   - **第 2 の罠（二面性）対策**:
     - **Cat 4-A（規定ベース代替 / 15問）**: 同一 `:CourseGroup` 内の適格残余科目を決定論的 GT とする。
     - **Cat 4-B（内容類似ベース代替 / 10問）**: 適格残余集合の中**のみ**を対象に、Cat 1 と同じ Blind Pooling（`cat4b_blind_annotation.html`）＋ 盲検 3 段階人手判定で確定する。
4. **サニティチェック（別枠 5 問）**:
   - `:Seminar` 誤推薦や `INCOMPATIBLE_WITH` 違反を誘発しやすい負例クエリを別枠で用意し、安全性を検証する。
