# [ADR-0028] `experiments/` 単位完結型アーキテクチャ・一方向依存・Run 系譜管理

- **ステータス**: 提案中 (Proposed)
- **起票日**: 2026-12-17
- **決定者 / 議論の場**: cyanosome / MTG 20261223
- **関連リンク**: Commit `eb51ca5`, `937eefd`, `55f653d`, [experiments/ARCHITECTURE.md](../../experiments/ARCHITECTURE.md), [experiments/shared/run_lineage.py](../../experiments/shared/run_lineage.py)

---

## 1. 背景と課題 (Context & Problem Statement)

1. **実験資産の分散による保守性低下**:
   - 従来の実験コード・仕様・レポート・テスト・隔離 Compose は `backend/eval/`, `backend/tests/eval/`, `docs/reports/`, `docs/experiments/`, `db/compose.eval.yaml` の 5 箇所に分散していた。
   - 本番アプリケーション本体（`backend/`）のビルドコンテキストやコードツリーに研究用スクリプト・大量の結果ファイルが混在し、見通しと再現性が悪化していた。
2. **実験間の参照整合性と上流成果物の取り違えリスク**:
   - 駒澤 GMS 評価スイートのように複数ステージ（`cat1_gt` → `cat2_4_gt` → `exp_a_quant` / `exp_c_notebooklm` / `exp_constraints`）が連鎖する実験では、どの `run_id` の出力を参照したかの追跡と改ざん・取り違え防止が不可欠となった。

---

## 2. 決定の判断基準 (Decision Drivers)

- **本番コードとの明確な分離**: `backend/` を本番アプリ本体（`src/api`, `src/agent`, `src/course_core`, `seed/`, `tests/`）へ純化すること。
- **実験単位の自己完結性**: 各実験の計画・仕様・コード・結果・レポートを 1 つのディレクトリで完結させること。
- **再現性と系譜追跡（Provenance & Lineage）**: 実行ごとにディレクトリを隔離し、上流成果物の SHA-256 ハッシュを検証・記録すること。

---

## 3. 検討した選択肢 (Considered Options)

1. **選択肢 A: `backend/eval/` 配下での継続管理**
   - 本番 `backend` イメージやテスト探索と実験資産が混在し続け、依存境界が曖昧になるため見送り。
2. **選択肢 B: トップレベル `experiments/` 集約＋一方向依存＋`run_lineage.py` による系譜管理【提案案】**
   - 実験資産をすべて `experiments/` 配下へ実験プロジェクト単位（`exp01_seed_and_nodes/`, `exp02_study1_diag_ab/`, `exp03_kansai_2026/`, `exp04_komazawa_gms_2026/`）で集約し、共通ライブラリを `experiments/shared/`、隔離 Compose を `experiments/compose.eval.yaml` に配置する。
   - `experiments/pyproject.toml` で `course-backend`（`../backend`）を editable 参照し、**一方向依存（`experiments -> backend/src`）** を強制する。

---

## 4. 決定事項と選定理由 (Decision & Rationale)

**提案**: **選択肢 B（`experiments/` 単位完結型アーキテクチャおよび `run_lineage.py` 系譜管理）**

### 選定理由
- `backend/` から評価コード・レポートを切り離すことで、本番コンテナ（`backend/Dockerfile`）がクリーンになり、CI も `backend` と `experiments` で独立実行（Commit `55f653d`）できるようになった。
- `experiments/shared/run_lineage.py` により、各実行が `runs/<run_id>/{outputs,reports,runbook.md,run_manifest.json}` へ隔離され、`promoted.json` と `record_upstream_dependency()` が上流成果物の SHA-256 を検証するため、複数ステージを跨ぐ実験でも完全な系譜追跡が可能となる。

---

## 5. 各選択肢の評価 (Pros & Cons)

### 選択肢 B（採用・提案案）
- **メリット (+)**:
  - 実験ごとの独立性が高く、アーカイブ済み実験（`exp01`〜`exp03`）と進行中実験（`exp04`）を明確に整理できる。
  - GitHub Actions（`.github/workflows/ci.yml`）の `experiments` ジョブで、DB/LLM 非依存ユニットテストを継続的に検証できる。
- **デメリット・受容するリスク (-)**:
  - `experiments` 側のパス移動に伴い、ドキュメント・Compose・環境変数（`PYTHONPATH`）の追従が必要（Commit `937eefd` 等で対応済み）。

---

## 6. 影響と結果 (Consequences)

- **良い影響 (Positive)**:
  - `backend/` の純化と実験基盤の標準化が完了し、今後の Run 単位 Docker イメージ化（[ADR-0026](0026-experiment-run-docker-packaging-and-data-distribution-governance.md)）の前提基盤が整った。
- **留意点・次のアクション (Next Actions)**:
  - 12/23 MTG での承認をもって本 ADR を `Accepted` とする。
  - 新規実験を追加する際は、`experiments/ARCHITECTURE.md` の 4 原則（同一コミット原則・指紋/系譜記録・隔離 DB・事前登録）を遵守する。

---

## 7. 参考資料 (References)

- Commit `eb51ca5` (`refactor(eval): consolidate eval suites, shared libs, and compose into experiments/`)
- Commit `937eefd` (`docs(roadmap,adr): update architecture and experiment path references`)
- Commit `55f653d` (`ci: add experiments unit test job to workflow`)
- [experiments/ARCHITECTURE.md](../../experiments/ARCHITECTURE.md)
