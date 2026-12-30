# Course Navigator Experiments (`experiments/`)

Course Navigator の研究・評価・ベンチマーク資産を集約した単位完結型トップレベルディレクトリです（全体設計は [ARCHITECTURE.md](ARCHITECTURE.md) を参照）。

## 実験一覧（時系列順）

| 番号・ディレクトリ | 作成日 | 作成時コミット | 内容 | 状態 | ドキュメント |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `exp00_px_curriculum/` | `2026-11-05` | `6e973b9` (`archive/px-curriculum-order`) | 関西大学 履修系統図 DAG 構造（PX-2）・LLM 順序再現（PX-1）予備実験 | Archived | [exp00_px_curriculum/README.md](exp00_px_curriculum/README.md) |
| `exp01_seed_and_nodes/` | `2026-10-11` | `33ff759` | 初期シード 20 科目でのノード構成比較（`S0/S1/M1/M2`）および 4 検索方式比較 | Archived | [exp01_seed_and_nodes/README.md](exp01_seed_and_nodes/README.md) |
| `exp02_study1_diag_ab/` | `2026-11-07` | `d6ced37` | Study 1 診断プラン A/B 被験者実験の評価・統計・整合検証 | Archived | [exp02_study1_diag_ab/README.md](exp02_study1_diag_ab/README.md) |
| `exp03_kansai_2026/` | `2026-10-08`（計画） / `2026-11-10`（報告） | `8cbc97a` / `d32128d` | 関西大学 1,029 科目 DB 比較（Vector vs Graph）および Agent 100問 / 制約 20問 | Archived | [exp03_kansai_2026/README.md](exp03_kansai_2026/README.md) |
| `exp04_komazawa_gms_2026/` | `2026-12-16` | `1211ab9` / `07e91a9` | **メイン**: 駒澤大学 GMS 専門科目（GT Cat1〜4 / Exp A・B・C / 制度制約） | Active | [exp04_komazawa_gms_2026/README.md](exp04_komazawa_gms_2026/README.md) |
| `shared/` | `2026-12-16` | — | 共通環境・パス解決・コーパス・LLM メータ・Retriever・指標・行系譜ヘルパー | Shared | [shared/README.md](shared/README.md) |

## 隔離評価環境 (`compose.eval.yaml`) の起動

```bash
docker compose -p cn-eval -f experiments/compose.eval.yaml up -d
```

- Postgres (`cn-eval-pgvector`), Neo4j (`cn-eval-neo4j`), Python 実行コンテナ (`cn-eval-runner`) が起動します。
- `cn-eval-runner` 内の作業ディレクトリは `/repo/experiments`、`PYTHONPATH` は `/repo:/repo/backend/src:/repo/backend/tests`、データマウントは `/kansai_data`・`/komazawa_data` です。

## テストの実行

### 隔離コンテナ内（DB/LLM 非依存のユニットテスト全件）
```bash
docker exec -w /repo/experiments cn-eval-runner /backend_app/.venv/bin/pytest -q -m "not db and not llm"
```

### ホスト / CI 環境 (`uv`)
```bash
cd experiments
uv sync
uv run pytest -q -m "not db and not llm"
```
