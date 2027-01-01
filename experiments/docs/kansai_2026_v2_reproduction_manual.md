# `kansai_2026` v2 人間用・実験再現マニュアル ＆ テスト手順書

対象タグ: **`exp/kansai-2026-v2`**（コミット `491a1ca`）  
※論文原本（2026-11-10、実行時 SHA `5d6c870`、`corpus_vectors_sha256: 186e6624...`）は別タグ **`exp/kansai-2026-v1`**（`fbfed83`）に凍結されています。

> [!WARNING]
> 最初に知っておくべき **4 つのハマりポイント（疎通しない主な原因）**
> 1. **`KANSAI_HOST_DATA_DIR` のデフォルトパスが実在しない**: [compose.eval.yaml](../compose.eval.yaml) のデフォルトは `../db/loader/data/parsed/university/kansai/2026` ですが、環境によっては実データが **`../ingestion/data/parsed/university/kansai/2026`** にあります。未指定のまま起動すると `/kansai_data` が空になり失敗します。
> 2. **ローカル Docker イメージ前提**: `compose.eval.yaml` は `build:` 指定を持たず、`db-postgres:latest`・`db-neo4j:latest`・`course-navigator-backend:latest` がローカルに存在することを前提としています。
> 3. **外部ネットワーク `gateway` と `.env` の前提**: `docker network create gateway` 未実行や、リポジトリ直下 `.env` 未作成の状態で起動すると、ネットワークエラーまたは `.env` がディレクトリとして誤マウントされます。
> 4. **新 Docker 凍結スクリプトとの境界**: [build_run_image.py](../scripts/build_run_image.py) は `runs/<run_id>/run_manifest.json` を持つ実験向けです。`kansai_2026` v2 は `results/` 直下保存形式のため、本マニュアルでは `compose.eval.yaml` を使って再現・再実験を行います。

---

## Step 0: 事前チェック（人間が確認する項目）

実行前に以下を確認してチェックを入れてください。

- [ ] Docker Desktop / Docker Engine が起動している
- [ ] 外部ネットワーク `gateway` が存在する（無ければ `docker network create gateway`）
- [ ] 以下の 3 イメージがローカルに存在する（`docker images` で確認）
  - `db-postgres:latest`
  - `db-neo4j:latest`
  - `course-navigator-backend:latest`
- [ ] 関西大 2026 の解析済みデータディレクトリが実在する（`courses_detail.json` 等が入っている）
  - 候補 A: `ingestion/data/parsed/university/kansai/2026`
  - 候補 B: `db/loader/data/parsed/university/kansai/2026`
- [ ] リポジトリ直下に `.env` ファイルが存在し、**`embed-queries` を再実行する場合のみ** 有効な `GEMINI_API_KEY` が設定されている

### 環境確認コマンド（Windows PowerShell）

```powershell
docker network ls --filter name=gateway
docker images --format "{{.Repository}}:{{.Tag}}" | Select-String "db-postgres|db-neo4j|course-navigator-backend"
Test-Path "ingestion/data/parsed/university/kansai/2026"
Test-Path "db/loader/data/parsed/university/kansai/2026"
Test-Path ".env"
```

---

## Step 1: タグ `exp/kansai-2026-v2` を安全な作業ディレクトリへ展開する

現在の `refactor/archive-completed-experiments` や `main` には `experiments/kansai_2026/` が無いため、`git worktree` で別ディレクトリへタグを展開します（既存ブランチの作業ツリーを汚しません）。

```powershell
# リポジトリ直下で実行
git worktree add ../course-navigator-kansai-v2 exp/kansai-2026-v2
Set-Location ../course-navigator-kansai-v2
```

> [!TIP]
> 確認だけなら `git archive` でも取り出せますが、隔離コンテナから `/repo/experiments` としてそのままマウントして再実験するには **`git worktree`** の方が簡単です。

---

## Step 2: 隔離評価 Docker 環境を起動する

**`KANSAI_HOST_DATA_DIR` を実在するパスへ明示指定**して起動します。

```powershell
# 例: データが ingestion/data/parsed/... にある場合
$env:KANSAI_HOST_DATA_DIR = "../ingestion/data/parsed/university/kansai/2026"
# もし元リポジトリ側にしかデータが無い場合は絶対パスで指定:
# $env:KANSAI_HOST_DATA_DIR = "C:/dev/course-navigator/ingestion/data/parsed/university/kansai/2026"

docker compose -p cn-eval -f experiments/compose.eval.yaml up -d
docker ps --filter name=cn-eval
```

**期待状態**: `cn-eval-pgvector`, `cn-eval-neo4j`, `cn-eval-runner` の 3 コンテナが `Up` であること。

### マウント疎通チェック（ここで空なら Step 2 をやり直す）

```powershell
docker exec cn-eval-runner ls -la /kansai_data
docker exec cn-eval-runner ls -la /repo/.env.host
```

- [ ] `/kansai_data` に `courses_detail.json` 等のファイルが表示される
- [ ] `/repo/.env.host` が **ディレクトリではなくファイル** として表示される

---

## Step 3: 隔離 DB へのロード ＆ パリティ監査

本番 DB には一切触れず、`cn-eval-pgvector` と `cn-eval-neo4j` にデータを投入し、ID・グラフ構造の一致を検証します。

```powershell
docker exec -w /repo/experiments cn-eval-runner `
  /backend_app/.venv/bin/python -m kansai_2026.scripts.load_kansai_eval_db `
  --load --check-parity
```

### 人間が確認する合否チェックリスト

標準出力（および `experiments/kansai_2026/results/kansai_corpus_id_parity.json`）で以下を確認します。

- [ ] PG / Neo4j 科目数がともに **`1,029`**、Jaccard 一致率が **`1.0`**
- [ ] ID SHA-256 指紋（先頭）が **`b2429101918bdc...`** と一致
- [ ] `CourseGroup=18`, `BELONGS_TO_GROUP=65`, `PREREQUISITE_FOR=22`, `CLASSIFIED_AS=136`, `SIMILAR_TO=5,145`
- [ ] PG ⇔ Neo4j ベクトル不一致件数が **`0`**

---

## Step 4: HNSW 検証 ＆ 5 手法 × 24 問 × 5 反復ベンチマーク実行

```powershell
# 一括実行（embed-queries -> check-hnsw -> retrieve）
docker exec -w /repo/experiments cn-eval-runner `
  /backend_app/.venv/bin/python -m kansai_2026.scripts.kansai_compare all --repeats 5
```

段階ごとに切り分け実行したい場合：

```powershell
# 1) 24問クエリの埋め込み生成（GEMINI_API_KEY が必要・DB にキャッシュされる）
docker exec -w /repo/experiments cn-eval-runner `
  /backend_app/.venv/bin/python -m kansai_2026.scripts.kansai_compare embed-queries

# 2) HNSW インデックス近似精度検証（オフライン・決定論的）
docker exec -w /repo/experiments cn-eval-runner `
  /backend_app/.venv/bin/python -m kansai_2026.scripts.kansai_compare check-hnsw

# 3) 5手法 × 24問 × 5反復 検索比較（オフライン・決定論的）
docker exec -w /repo/experiments cn-eval-runner `
  /backend_app/.venv/bin/python -m kansai_2026.scripts.kansai_compare retrieve --repeats 5
```

---

### Step 5: 既存結果との突合チェックリスト

出力ファイル（`experiments/kansai_2026/results/` 配下）と、リポジトリ記録済みの値を比較します。

```powershell
# タイムスタンプとレイテンシ以外の差分が 0 件であることを確認する
@'
import json, subprocess
old = json.loads(subprocess.check_output(["git", "show", "HEAD:experiments/kansai_2026/results/kansai_eval_summary.json"], text=True, encoding="utf-8"))
new = json.load(open("experiments/kansai_2026/results/kansai_eval_summary.json", encoding="utf-8"))
def diff_dict(a, b, p=""):
    out = []
    if isinstance(a, dict) and isinstance(b, dict):
        for k in sorted(set(a) | set(b)):
            out.extend(diff_dict(a.get(k), b.get(k), f"{p}.{k}" if p else k))
    elif isinstance(a, list) and isinstance(b, list):
        for i, (x, y) in enumerate(zip(a, b)):
            out.extend(diff_dict(x, y, f"{p}[{i}]"))
    elif a != b:
        out.append((p, a, b))
    return out
diffs = diff_dict(old, new)
non_lat = [d for d in diffs if "latency" not in d[0].lower() and "ms" not in d[0].lower() and d[0] != "executed_at_utc"]
print(f"Total diffs: {len(diffs)} | Non-latency diffs: {len(non_lat)}")
'@ | python -
```

| 確認対象 | 既存記録値（v2 検証レポート基準） | 2027-01-01 実測値 | 判定 |
| :--- | :--- | :--- | :---: |
| `kansai_corpus_id_parity.json` | `git diff` 差分なし（`1,029` / `b2429101918bdc...` / `SIMILAR_TO=5,145`） | 差分なし（完全一致） | PASS |
| `kansai_hnsw_validation.json` | `git diff` 差分なし（`forced_hnsw_recall=0.995833...`） | 差分なし（完全一致） | PASS |
| `retrieve` 決定論的一致 (`all_deterministic`) | **`true`**（全 120 組） | **`true`**（全 120 組） | PASS |
| `kansai_eval_summary.json` 非レイテンシ差分 | **`0` 件** | **`0` 件**（全 29 差分が時刻・レイテンシのみ） | PASS |
| レイテンシ絶対値 | Docker/WSL2 環境依存のため **一致不要** | 傾向一致 | — |

---

## Step 6: よくある疎通エラーと対処表（実測反映済み）

| 症状 / エラー | 原因 | 対処 / 修正済み事項 |
| :--- | :--- | :--- |
| `Conflict. The container name "/cn-eval-neo4j" is already in use` | 過去プロジェクト（例: `course-navigator-eval`）の停止コンテナが残存 | `docker rm` で停止残骸を削除。`compose.eval.yaml` を `${EVAL_CONTAINER_PREFIX:-cn-eval}` 化済み |
| `cn-eval-neo4j` が `health: starting` のまま認証失敗 (`unauthorized`) | 固定ボリューム名 `cn_eval_neo4j_data` により過去作成ボリューム（別パスワード）を再利用 | `compose.eval.yaml` から固定 `name:` を削除しプロジェクト別ボリュームに分離済み |
| `extension "vector" is not available` (`exited (3)`) | `db-postgres:latest`（Alpine PG18）に `pgvector` 拡張が未収録 | `compose.eval.yaml` のデフォルトを `pgvector/pgvector:pg18` に修正済み（`EVAL_PG_IMAGE` で上書き可） |
| `/kansai_data` が空 / `courses_detail.json` が見つからない | `db/loader/...` や `course-navigator/ingestion/...` が空で、実データは Private リポジトリ **`course-navigator-ingestion/data/parsed/university/kansai/2026`** にある | `Get-ChildItem -Recurse -Filter courses_detail.json C:\dev` で所在を確認し、`KANSAI_HOST_DATA_DIR` に明示指定 |
| `git clone --branch exp/kansai-2026-v2` の `warning: ... is not a commit!` | 注釈付きタグ（annotated tag）の仕様 | 正常動作。`detached HEAD` のままそのまま進めてよい |
| `kansai_eval_summary.json` に `git diff` が出る | `executed_at_utc` と `l_med_ms` のみが実行ごとに変化する | Step 5 の非レイテンシ差分チェック（`0` 件）で再現合否を判定 |

---

## Step 7: 片付け

```powershell
# 隔離コンテナとボリュームを削除
docker compose -p cn-eval -f experiments/compose.eval.yaml down -v

# worktree を解除（元のリポジトリへ戻ってから実行）
Set-Location c:/dev/course-navigator
git worktree remove --force ../course-navigator-kansai-v2
```

---

## 人間用・分かりにくかった点／改善メモ（追記欄）

実際に試した際に疎通に失敗した箇所や迷った箇所があれば、以下に追記して次回の実験テンプレート改善に反映してください。

- 日時 / 実行環境（OS, Docker version）:
- 疎通で詰まった点:
- 期待値と違った数値・挙動:
- 次回自動化したい手順:
