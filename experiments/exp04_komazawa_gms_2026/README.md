# 04. Komazawa GMS 2026 総合評価実験スイート (`exp04_komazawa_gms_2026`)

- **実験作成日**: `2026-12-16`
- **作成時コミット**: `1211ab9`（ベンチマーク基盤・制約ツール対応）、`07e91a9`（Stages 1–6 パイプライン実装）
- **ステータス**: Active（メイン実験スイート）

## 背景
`exp03_kansai_2026`（関西大学 1,029 科目）での実験では、開発者側に該当学部・学科の専門知見が無く、生成されたベンチマークや正解データ（Ground Truth）の妥当性を人間のドメイン知識で厳密に保証することが困難だった。さらに、履修系統図に明示的な矢印が無い大学カリキュラムへの対応、同一科目名の複数開講クラス（`:Course`）と論理科目（`:Subject`）および選抜制ゼミ（`:Seminar`）の分離、また DBS184 研究会発表に向けた E2E Agent 評価・定性評価・NotebookLM 比較・制度制約推論の網羅的検証が求められていた（[ROADMAP.md](ROADMAP.md) 参照）。

## 目的
1. **ドメイン知見に基づく非循環 GT 構築（Cat 1〜4）**: 駒澤大学 GMS 学部専門科目（非ゼミ `153 :Subject` / `248 :Course`、`:Seminar` `24` ゼミ `134` 開講、`17 :CourseGroup`、`161` 科目間エッジ）を対象に、異系列 LLM・Blind Pooling・人間監査を組み合わせた偏りのない 100 問ベンチマークを構築すること。
2. **実運用 Agent の多面的評価（Exp A / B / C / Constraints）**: Neo4j 統一構成上での 4 手法直交 E2E 定量比較（Exp A）、ブラインド HTML アンケートによる人間定性評価（Exp B）、NotebookLM との比較（Exp C）、および卒業要件・履修制限（年間 49 / オンライン 68 単位上限・週 2 回ペア曜限・◎予/◎抽等）の決定論的補助＋LLM 自己推論（Exp Constraints）を統合検証すること。

## 対象データ概要
駒澤大学グローバル・メディア・スタディーズ（GMS）学部 2026 年度データ（非ゼミ `153 :Subject` / `248 :Course`、`:Seminar` `24` ゼミ `134` 開講、`17 :CourseGroup`、`161` 科目間エッジ）を対象としています。

## ディレクトリ構成

```text
exp04_komazawa_gms_2026/
├── README.md                 # 本ファイル（スイート概要）
├── ROADMAP.md                # 長期実験計画ロードマップ（段階的実施・指示ガイド）
├── run_lineage.py            # 実験間データ整合基盤（--run-id, run_manifest.json, SHA-256検証, promoted.json）
├── shared/                   # スイート共通コーパス・スナップショット
├── cat1_gt/                  # Stage 1: Cat 1（抽象テーマ探索 25問）非循環 GT 構築（Blind Pooling + IRR）
├── cat2_4_gt/                # Stage 2: Cat 2（属性）/ Cat 3（前提）/ Cat 4（代替）決定論＋半構造 GT 構築
├── exp_a_quant/              # Stage 3: 定量実験 A（A1〜A4 × 100問 E2E 比較・Hole-Filling・LOU）
├── exp_b_qual/               # Stage 4: 定性実験 B（ブラインド HTML 調査キット配布・集計）
├── exp_c_notebooklm/         # Stage 5: 実験 C（NotebookLM 比較 12問＝各Cat 3問）
│   ├── c_a_quant/            #   C-a: 定量比較（Recall/nDCG/制約違反率）
│   └── c_b_qual/             #   C-b: 定性比較（根拠透明性・納得感）
└── exp_constraints/          # Stage 6: 制度制約自己推論（20問テスト）
```

## 実験間のデータ整合ルール

1. **コード・計画・テンプレートは各実験ルートに固定**し、実行ごとの成果物・レポート・実施記録は `runs/<run_id>/`（`outputs/`, `reports/`, `runbook.md`, `run_manifest.json`）へ隔離する。
2. 下流実験（例：`exp_a_quant` が `cat1_gt` と `cat2_4_gt` を参照、`exp_b_qual` が `exp_a_quant` を参照）は、`run_lineage.py` を通じて上流の `promoted.json`（または明示的 `--source-run`）から **SHA-256 ハッシュを検証した上で** 入力を取り込み、自身の `run_manifest.json` へ来歴を記録する。
