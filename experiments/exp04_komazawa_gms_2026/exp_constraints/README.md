# Stage 6: `exp_constraints`（制度制約自己推論 20 問テスト）

駒澤大学 GMS 学部の履修制度制約（総 132 単位・専門 98［必修 22 / 選択必修①〜④ 計 12 / 選択 64］・広域選択 20・年間上限 49・オンライン授業 68 単位上限・`:Seminar` 固定曜限拘束・卒業研究＋応用演習セット登録・履修方法 B/C・抽選 `◎抽`）に対し、**制約ツール無し（`C0_baseline_restricted`）対 決定論的制約ツール＋リスクアノテーション（`C1_proposed_constraint_reasoning`）** の効果を 20 問テストで比較・検証するステージです。

## Run ごとの成果物・結果の格納場所

各実行は `runs/<run_id>/` 配下に隔離保存されます（公式確定ランは `promoted.json` に記録）。

```text
exp_constraints/
├── README.md                     # 本ファイル（各 run の結果パス案内）
├── methodology.md                # 方法書（C0 vs C1 対照設計・評価指標・決定論 GT）
├── runbook_template.md           # run 作成時に runs/<run_id>/runbook.md へコピー
├── specs_builder.py              # 20 問＋疎通用サンプル問題 & 決定論 GT 構築
├── auditor.py                    # 判定一致率・数値一致率・ツール使用率・リスク注記監査・集計
├── runner.py                     # 実行 CLI（--run-id, --smoke-sample, --resume, --re-score, --promote）
├── tests/test_exp_constraints.py # 単体テスト
├── promoted.json                 # --promote 実行後の公式採用 run ポインタ（存在時）
└── runs/
    └── <run_id>/                 # 例: smoke_01（疎通確認）, run_01（本番20問×2条件=40ラン）
        ├── runbook.md            # その run の実施条件・メモ・結果サマリ記録
        ├── run_manifest.json     # 全成果物の SHA-256 ハッシュ・ステータス管理
        ├── outputs/
        │   ├── constraint_specs.json       # 当該 run で使用した設問と決定論 GT スナップショット
        │   ├── eval_results.jsonl          # 1 問 × 1 条件ごとの生回答・ツール履歴・監査結果
        │   └── constraints_summary.json    # 条件別集計 + 統計比較 JSON
        └── reports/
            ├── constraints_summary.md      # 条件別比較サマリ表（DecisionAcc / NumericAcc / ToolUsed / RiskOK 等）
            └── per_question_audit.md       # 全設問 × C0/C1 の質問別合否・実回答抜粋・リスク注記詳細
```

## 実行コマンド例（`cn-eval-runner` コンテナ内）

```bash
# 1. 実機 E2E 疎通確認（代表 4 問 × 2 条件 = 8 ラン、LLM による自然文再表現オプション付き）
uv run --no-sync python -m experiments.exp04_komazawa_gms_2026.exp_constraints.runner \
  --run-id smoke_01 --data-dir /tmp/komazawa_data --smoke-sample --generate-smoke-queries --budget 120

# 2. 本番 20 問テスト（20 問 × 2 条件 = 40 ラン）＋ Promote
uv run --no-sync python -m experiments.exp04_komazawa_gms_2026.exp_constraints.runner \
  --run-id run_01 --data-dir /tmp/komazawa_data --limit 20 --budget 600 --resume --promote

# 3. 既存 eval_results.jsonl からの再採点・レポート再生成のみ
uv run --no-sync python -m experiments.exp04_komazawa_gms_2026.exp_constraints.runner \
  --run-id run_01 --data-dir /tmp/komazawa_data --re-score
```
