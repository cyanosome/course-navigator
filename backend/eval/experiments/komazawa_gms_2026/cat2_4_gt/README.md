# Stage 2: `cat2_4_gt`（Cat 2・Cat 3・Cat 4 Ground Truth 構築）

Deep Research 方法論（§2, §5, §6 Phase 1）に基づき、構造制約が支配的な **Cat 2（属性・時間割 / 25問）**・**Cat 3（前提科目・履修順序 / 25問）**・**Cat 4（代替科目・既修得除外・不可回避 / 25問）** および **サニティチェック（5問）** の GT を構築・検証する実験ディレクトリです。

## ファイル構成

- `methodology.md`: Cat 2/3/4 の実験方法書（2系統突合、2つの構造的罠への対策、評価粒度規定）
- `runbook_template.md`: `--run-id` ごとに `runs/<run_id>/runbook.md` へコピーされる実施記録テンプレート
- `cat2_builder.py`: Cat 2（`:Course` 単位・248一般開講）の非空解サンプリングと SQL/Cypher 2系統突合
- `cat3_builder.py`: Cat 3（`:Subject` 単位・153非ゼミ）の前提/シリーズ GT と 1次シラバス暗黙前提監査 HTML 生成
- `cat4_builder.py`: Cat 4（`:Subject` 単位・153非ゼミ）の 4-A（規定型15問）・4-B（意味的代替残余集合 Blind Pooling 10問）およびサニティ 5問生成
- `pipeline.py`: `--run-id`, `--verify-live-db`, `--finalize`, `--promote` を統括する CLI
- `tests/test_cat2_4_gt_pipeline.py`: 単体テスト一式
