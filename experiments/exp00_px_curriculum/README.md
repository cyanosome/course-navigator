# `exp00_px_curriculum`: PX-1・PX-2 履修系統図 予備実験（アーカイブ）

- **実験者**: Aki_Ha（個人の予備実験）
- **実施日**: 2026-11-05
- **状態**: Archived（レポートのみ `main` に配置、コード・生データ一式はアーカイブタグで保全）
- **元ブランチ**: `dev/akiha_px-curriculum-order`（整理に伴い削除済み）
- **アーカイブタグ**: `archive/px-curriculum-order`
- **対象コミットハッシュ**: `6e973b9965f9fe6d14d7f521e8f5df4f945f242f`

## ドキュメント
- [2026-11-05_px-curriculum-order.md](docs/2026-11-05_px-curriculum-order.md)

> ※ レポート本文内の `../../backend/eval/px_curriculum/...` への相対リンクは、当時の実験ブランチ上のパスを指しています。

## コード・生データの再現・参照方法
実験当時のスクリプト・事前登録資料（`prereg_PX1.md`）・集計結果（`backend/eval/px_curriculum/`）は、アーカイブタグまたはコミットハッシュから取得できます：

```bash
# タグを参照してファイル一覧を確認
git ls-tree -r --name-only archive/px-curriculum-order -- backend/eval/px_curriculum

# 一時ディレクトリへコード・データ一式を書き出して確認
git archive archive/px-curriculum-order backend/eval/px_curriculum | tar -x -C /tmp/px_curriculum_check
```
