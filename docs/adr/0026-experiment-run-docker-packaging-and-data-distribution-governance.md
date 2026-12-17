# [ADR-0026] 実験 Run 単位の Docker イメージ化およびシラバス解析データの配布・著作権ガバナンス

- **ステータス**: 提案中 (Proposed)
- **起票日**: 2026-12-17
- **決定者 / 議論の場**: cyanosome, Antigravity
- **関連リンク**: [ADR-0025](0025-separate-ingestion-repo-and-embedding-key-contract.md), [experiments/ARCHITECTURE.md](../../experiments/ARCHITECTURE.md), [experiments/compose.eval.yaml](../../experiments/compose.eval.yaml), [experiments/shared/run_lineage.py](../../experiments/shared/run_lineage.py)

---

## 1. 背景と課題 (Context & Problem Statement)

1. **実験基盤の切り出し完了と次の課題（Run 単位の再現・固定化）**:
   - `experiments/` への実験資産集約（`eb51ca5`）および Ingestion の Private リポジトリ分離・`db/loader/` 再編（[ADR-0025](0025-separate-ingestion-repo-and-embedding-key-contract.md)）に続き、各実験 Run（`experiments/exp04_komazawa_gms_2026/*/runs/<run_id>/` 等）を **Run ごとに Docker イメージとして切り出し・固定化できるか** を検証する必要が生じた。
2. **Private GitHub Releases のアクセス範囲と著作権リスクの明確化**:
   - `cyanosome/course-navigator-ingestion`（Private）の GitHub Releases を用いたデータ配布、および Run イメージへのデータ同梱を検討するにあたり、以下 2 点のガバナンス要件を明確に定義する必要がある。
     - Private リポジトリの GitHub Releases は認証なしで読み取れるのか、あるいはアクセス権限者の認証が必要か。
     - シラバスを解析・構造化したデータ（`courses_detail.json` 等）を外部・公衆へ再配布することは著作権法上の問題になり得るか。

---

## 2. 決定の判断基準 (Decision Drivers)

- **再現性と不変性（Immutability）**: コード・依存上流 Run 成果物・スコアリング結果を不変な単位で固定し、集計や論文図表の再生成（`--re-score` 等）を 100% 再現できること。
- **ストレージ・ビルド効率**: Run ごとにイメージを作成しても容量やビルド時間が爆発しないこと。
- **著作権・知財保護（Copyright & IP Compliance）**: 大学のシラバス原文表現を含むデータを公衆へ再配布せず、研究チーム内の閉じたアクセス制御下に留めること。
- **運用シンプルさ**: 既存の `experiments/compose.eval.yaml` および `run_lineage.py` の仕組みと自然に統合できること。

---

## 3. 検討した選択肢 (Considered Options)

### 3.1 実験 Run の Docker イメージ化方式
1. **選択肢 A: 2 層 Runner イメージ方式（共通ベースイメージ＋Run スナップショット）【提案案】**
   - `cn-eval-base:<git_sha>`（`backend/` + `experiments/` の Python 依存）の上に、`cn-eval-run:<exp>-<run_id>` として対象実験コード・対象 `runs/<run_id>/`・依存上流 Run の `outputs/` を焼き込む。
   - DB（`cn-eval-pgvector`, `cn-eval-neo4j`）は `compose.eval.yaml` で別コンテナ起動し、データ（`data/parsed/`）は Private Release からの取得／マウント、または Private レジストリ限定イメージでのみ同梱する。
2. **選択肢 B: All-in-One Fat Container 方式**
   - PostgreSQL + Neo4j + `data/parsed/`（約 68 MB）+ Run コードを単一コンテナに詰め込む。起動管理・ポート/ボリューム設計が煩雑化し、DB 状態との分離が困難なため見送り。

### 3.2 シラバス解析データの配布・公開境界
1. **Private GitHub Releases / Private レジストリ限定共有【提案案】**
   - GitHub Private リポジトリの Releases（タグ・リリース本文・添付アセット `parsed-data-*.tar.gz` すべて）は非公開であり、リポジトリ閲覧権限を持つアカウントの認証（`gh` CLI / PAT / `GITHUB_TOKEN`）が必須となる（未認証ユーザーや Public CI からは取得不可）。
   - 解析データ本体やデータを焼き込んだイメージは、この Private 範囲（研究・開発メンバーのみ）に厳格に限定する。
2. **Public 配布の禁止**
   - 科目名・単位数等の事実データとは異なり、`courses_detail.json` 等に含まれる講義概要（`description`）・到達目標（`objectives`）・講義計画（`schedule_sessions`）の文章には著作物性が認められる可能性が高い。
   - 情報解析のための複製（著作権法第 30 条の 4）と、解析結果に元の表現を含めたまま公衆へ再配布（公衆送信）する行為は区別されるため、Public リポジトリ・Public Releases・Public Docker イメージへ `data/parsed/` を含めない。

---

## 4. 提案事項と選定理由 (Proposed Decision & Rationale)

**提案**: **選択肢 A（2 層 Runner イメージ方式）および Private 範囲限定データ配布ガバナンス**

### 根拠・実測に基づく実現性評価
1. **軽量性（レイヤー差分の小ささ）**:
   - `experiments/` 全体（`.venv` 等除く）は **9.76 MB**、`backend/` 全体は **1.18 MB**、各 `runs/` ディレクトリ（`exp04_komazawa_gms_2026/*/runs/`）は **0.15 MB 〜 0.93 MB** と極めて軽量である。ベースイメージを共有すれば、Run ごとの差分は数 MB 未満に収まる。
2. **`run_lineage.py` との親和性**:
   - `run_manifest.json` に記録された `upstream_dependencies`（SHA-256）を辿ることで、Run 単体に必要な上流 `outputs/` をビルド時に過不足なく収集できる。
3. **LLM API 非決定性との切り分け**:
   - Gemini API 等を呼び出す生成フェーズは外部 API の非決定性・モデル変更の影響を受けるため、イメージ内には生成済み `outputs/` と `run_manifest.json` を焼き込み、**オフラインの監査・スコアリング・集計再生成（`--re-score`）を 100% 決定論的に再現可能** とする。
4. **法的リスクの最小化**:
   - 認証必須の Private リポジトリ Releases / Private レジストリに解析データを閉じ込め、Public 成果物（コード・スキーマ・質問仕様・集計指標）とは物理的・権限的に分離する。

---

## 5. 影響と結果 (Consequences)

- **良い影響 (Positive)**:
  - Run 単位でコードと成果物を不変（Immutable）に固定でき、追試・論文数値の再検証が容易になる。
  - Private Releases の認証境界と著作権上の公開境界が一致し、誤ってシラバス原文データを外部公開するリスクを構造的に防げる。
- **留意点・トレードオフ (Negative / Neutral)**:
  - 外部協力者・査読者へ Public 環境を提供する場合は、データ本体を含めず「データ取得・構築手順」または「集計済み指標・スキーマのみ」で完結する範囲に限定する必要がある。
  - ※本 ADR における著作権の記述は一般的な実務整理であり、正式な法的助言ではない。必要に応じて所属機関の法務・知財窓口への確認を行う。
- **次のアクション (Next Actions)**:
  - 承認後、`experiments/Dockerfile`（`cn-eval-base` / `cn-eval-run` マルチステージビルド）を設計・追加する。
  - `run_manifest.json` に `git_sha` および `data_release_tag`（例: `data-v20261216`）を自動記録する拡張を `experiments/shared/run_lineage.py` へ導入する。

---

## 6. 参考資料 (References)

- [ADR-0025: Ingestion の別リポジトリ化](0025-separate-ingestion-repo-and-embedding-key-contract.md)
- [experiments/ARCHITECTURE.md](../../experiments/ARCHITECTURE.md)
- [experiments/compose.eval.yaml](../../experiments/compose.eval.yaml)
