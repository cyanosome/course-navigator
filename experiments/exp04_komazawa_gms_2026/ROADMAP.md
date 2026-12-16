# Komazawa GMS 2026 長期実験計画ロードマップ

本ロードマップは、Deep Research 方法論（[GraphRAG Ground Truth Construction Methodology.md](file:///c:/Users/abuku/Downloads/GraphRAG%20Ground%20Truth%20Construction%20Methodology.md)）に基づき、**バイアスのない GT 構築（Cat 1〜4）→ 定量評価（実験 A）→ 定性評価（実験 B）** を段階的かつ再現可能に完了させるための長期計画です。

各 Stage は独立して指示・実行できるよう設計されており、Stage 間の成果物は `run_lineage.py` の **SHA-256 ハッシュ付き `run_manifest.json` / `promoted.json`** で厳密に連結されます。

---

## 全体フローと依存関係

```text
[Stage 0: 共通コーパス & Lineages 基盤]  <-- 完了（153非ゼミ:Subject / 248一般:Course / 24:Seminar / run_lineage.py）
        │
        ├──▶ [Stage 1: cat1_gt]   Cat 1 (25問) 非循環 Blind Pooling + 盲検人手判定 + IRR (Gwet's AC1/AC2)
        │         │ (cat1_gt/promoted.json: gt_final.json + queries.json)
        │         ▼
        ├──▶ [Stage 2: cat2_4_gt] Cat 2 (属性25問) / Cat 3 (前提25問) / Cat 4 (代替25問) 決定論＋1次資料監査
        │         │ (cat2_4_gt/promoted.json: gt_cat2_4.json)
        │         ▼
        └──▶ [Stage 3: exp_a_quant] 定量実験 A (A1〜A4 × 100問 = 400 E2E)
                  │ - Subject重複排除 + condensed nDCG'@10 + Judged@10 + Residual@10
                  │ - Post-hoc Blind Hole-Filling (Judged@10 = 1.0) + LOU 監査
                  │ (exp_a_quant/promoted.json: eval_results.jsonl)
                  ▼
             [Stage 4: exp_b_qual]  定性実験 B (ブラインド比較アンケート HTML/ZIP 配布 & 集計)
                  │
                  ├──▶ [Stage 5: exp_c_notebooklm] 実験 C: NotebookLM 比較（各Cat 3問 × 4 = 12問）
                  │         ├── c_a_quant (C-a: 定量比較)
                  │         └── c_b_qual  (C-b: 定性比較)
                  │
                  ▼
             [Stage 6: exp_constraints & 論文統合]（制度制約 20問テスト + 全体考察・論文執筆）
```

---

## Stage 別マイルストーン・完了条件・次の指示ガイド

### Stage 0: スイート基盤・153 `:Subject` カタログ確定（完了）
- **成果物**: `exp04_komazawa_gms_2026/` ディレクトリ、`run_lineage.py`、`cat1_gt/` パイプライン＆単体テスト（18 passed）。
- **データベース状態**: `cn-eval-neo4j`（382 `:Course`, 160 `:Subject`, 24 `:Seminar`, 161 `course_edges`）、`cn-eval-pgvector`（382 件）稼働中。

---

### Stage 1: `cat1_gt` — Cat 1（抽象テーマ探索 / 25問）GT 確定
- **目的**: 最も負荷と循環バイアスリスクが高い Cat 1 について、非循環の 3 段階（`0/1/2`）GT を確立する。
- **主な作業**:
  1. `cat1_gt/prompts/query_gen_cross_family.md` を外部異系列 LLM（Claude / GPT）へ投入し、監査して `queries.json` を確定。
  2. `cat1_pre_seeding.html` で検索前に事前シード（各問 2〜5 件）を登録（`pre_seeds.json`）。
  3. 5 系統候補収集（`A1〜A4` Top-15 + BM25 Top-15 + 言い換え Top-10 + 異系列 LLM `22×7×2パス` + 事前シード）→ 盲検 HTML 生成。
  4. 1〜2 名による盲検 `0/1/2` アノテーション → IRR 算出（$P_o$, $\kappa$, Gwet's $AC_1/AC_2$）→ 合意形成 → `--promote`。
- **完了条件**: `cat1_gt/promoted.json` が確定し、ダミー誤陽性率・IRR レポートが記録されていること。
- **次の指示例**: *「`cat1_gt` を `--run-id` 対応にして、実行用 `queries.json`（または `A1〜A4` 候補収集スクリプト）を動かせるようにして」*

---

### Stage 2: `cat2_4_gt` — Cat 2・3・4（構造・属性・代替 / 75問）GT 確定
- **目的**: 決定論的 DB/Graph 構造と 1 次シラバス監査により、Cat 2/3/4 各 25 問の GT を確定する。
- **設計方針（Deep Research §5, §6 Phase 1）**:
  - **Cat 2（25問・`:Course` 単位）**: 248 一般 `:Course` に対する SQL と Cypher の 2 系統突合で完全一致を検証。
  - **Cat 3（25問・`:Subject` 単位）**: 161 `:Subject` 間エッジ + 17 `:CourseGroup` 走査による決定論的パス抽出 ＋ 対象部分グラフ周辺の 1 次シラバス暗黙前提の人間監査（ゼミ連鎖の扱いを分離）。
  - **Cat 4（25問・`:Subject` 単位）**: 既修得・`INCOMPATIBLE_WITH`・`:Seminar` を除外した適格残余集合を確定し、規定型は決定論的 GT、意味的代替を含む問題は適格残余集合のみを盲検プール判定。
- **完了条件**: `cat2_4_gt/promoted.json`（75 問 GT）確定、Cat 1 と合わせて 100 問ベンチマーク完成。
- **次の指示例**: *「ロードマップの Stage 2（`cat2_4_gt`）の実装計画を作って」*

---

### Stage 3: `exp_a_quant` — 定量実験 A（4 手法直交 E2E 比較 × 100 問）
- **目的**: `cat1_gt`（25問）＋ `cat2_4_gt`（75問）のハッシュ検証済み GT に対し、`A1_pure_graph_mcp`・`A2_pure_vector_tool`・`A3_vector_metadata_tool`・`A4_hybrid_graphrag_mcp` の 4 条件（計 400 E2E 実行）を計測する。
- **評価・監査要件（Deep Research §2, §3, §5, §6 Phase 5）**:
  - Cat 1/3/4 は `:Subject` 重複排除、Cat 2 は `:Course` 単位で評価。
  - 標準 `nDCG@10` / `Recall@10` に加え、**`condensed nDCG'@10`**, **`Judged@10`**, **`Residual@10`**, **`seminar_violation_rate`** を算出。
  - **Post-hoc Blind Hole-Filling**: Cat 1 の Top-10 に未判定 `:Subject` が出現した場合のみ盲検追判定し、`Judged@10 = 1.0`, `Residual@10 = 0.0` を達成。
  - **Leave-One-Out (LOU) 監査**: `A1〜A4` 単独供給分除外時の Kendall's $\tau$・変動率を算出し、循環バイアス不在を証明。
  - **統計検定**: 全 100 問（$N=100$, $d_z \approx 0.283$）およびカテゴリ別（$N=25$, $d_z \approx 0.581$）の対応あり検定＋効果量＋ブートストラップ 95% CI を出力。
- **完了条件**: `exp_a_quant/promoted.json`（400 ラン結果 JSONL + 定量サマリ + LOU/統計レポート）確定。
- **次の指示例**: *「Stage 3（`exp_a_quant`）を `run_lineage.py` 連携で実装して」*

---

### Stage 4: `exp_b_qual` — 定性実験 B（人間評価アンケート配布・集計）
- **目的**: `exp_a_quant/promoted.json` のハッシュ検証済み 4 手法 E2E 回答を用い、ブラインド化された Answer A/B/C/D を複数名の評価者が比較評価する。
- **主な作業**:
  1. `exp_a_quant` の出力から代表/全問のブラインド比較 HTML キット（ZIP）を生成。
  2. 評価者から回収した JSON 群を集計し、定量的順位と人間の選好の一致・乖離を分析。
- **完了条件**: 定性評価集計レポート確定、定量結果との統合考察完了。
- **次の指示例**: *「Stage 4（`exp_b_qual`）を `exp_a_quant` の promoted Run から生成して」*

---

### Stage 5: `exp_c_notebooklm` — 実験 C（NotebookLM 比較：`c-a` 定量 / `c-b` 定性、12問）
- **目的**: 汎用 RAG ツール（NotebookLM）と本システム（Course Navigator）の差異を定量・定性の両面から検証する。
- **12 問設計の根拠**:
  - NotebookLM への入力・応答回収は**人手での操作ボトルネック**が大きく、かつ検索・チャンク・モデル挙動を固定できない**本質的に非再現性のある実験**であるため、100 問全件ではなく、確定済み GT（`cat1_gt/promoted.json` + `cat2_4_gt/promoted.json`）から**カテゴリごとに 3 問ずつ抽出した計 12 問**に絞って実施する。
- **サブトラック構成**:
  1. **`c_a_quant`（C-a 定量実験）**: 12 問に対する NotebookLM の回答から推薦科目を抽出し、`:Subject` 正規化指標（`Recall@10`, `nDCG@10`, 制約違反率, `:Seminar` 誤推薦率）で `exp_a_quant`（同一 12 問スライス）と比較。
  2. **`c_b_qual`（C-b 定性実験）**: 同一 12 問に対する NotebookLM と本システムの回答をブラインド比較し、根拠の明示性・履修順序の正確さ・ハルシネーションの有無を評価。
- **完了条件**: 12 問スナップショット（SHA-256 検証済み）・NotebookLM 回収ログ・`c-a` 定量比較表および `c-b` 定性比較レポートが確定していること。
- **次の指示例**: *「Stage 5（`exp_c_notebooklm`）の 12 問抽出・`c-a`/`c-b` 評価基盤を実装して」*

---

### Stage 6: `exp_constraints`（制度制約 20 問テスト）＆ 論文統合
- **目的**:
  - **制度制約自己推論（`exp_constraints`）**: GMS 制度制約（132 単位・選必①〜④・49/68 上限・`:Seminar` 固定曜限拘束）20 問テストの実行・集計。
  - **論文・発表資料統合**: Methodology・Results・Threats to Validity への数値反映と `5W1H` ログ記録。
