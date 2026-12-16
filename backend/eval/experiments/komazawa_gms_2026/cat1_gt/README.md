# Cat 1 Ground Truth Generation & Verification Experiment (`cat1_gt`)

駒澤大学 GMS 学部（153 非ゼミ `:Subject` / 248 一般 `:Course`、7 `:Seminar` ステージ除外）における **Cat 1（抽象テーマ・キャリア探索 / 25問）** の非循環 Ground Truth 構築・検証パイプラインです。

## ファイル構成

- `methodology.md`: 実験方法書（Deep Research 方法論準拠・API/GUI 実行手段の許容規定）
- `runbook_template.md`: 実施手順書テンプレート（実際の使用モデル・日時・実測値を追記する作業記録）
- `subject_catalog.py`: 153 非ゼミ `:Subject` 統一シラバスカード & 248 一般 `:Course` スナップショット生成
- `query_pack.py`: シラバス非開示の異系列 LLM クエリ生成プロンプト出力・`queries.json` 検証・Pre-Seeding HTML 生成
- `pooling.py`: 5 系統 Multi-System Blind Pooling・22科目×7バッチ×2パス分割 LLM スクリーニング・盲検 HTML 生成・Hole-Filling・LOU 監査
- `irr_metrics.py`: 観測一致率 $P_o$・重み付き Cohen's $\kappa$・Gwet's $AC_1 / AC_2$ 算出
- `prompts/`: 外部異系列 LLM（API / GUI 両用）向けプロンプトテンプレート
- `outputs/`: 生成されたカタログ・クエリ・HTML アノテーションツール・確定 GT JSON
- `reports/`: LOU 監査・IRR 計測・Hole-Filling 実行ログ
- `tests/`: 本実験専用単体テスト（`test_cat1_gt_pipeline.py`）
