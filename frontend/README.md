# frontend

コースナビの画面（React 19・TypeScript・Vite）。データは backend の API を、同じオリジンの `/api` で受け取る（`src/navi/api.ts`）。

## 前提

- Node.js 24 と npm（CI の `.github/workflows/ci.yml` と `Dockerfile` の `node:24-alpine` に合わせる）

## 準備とスクリプト

以下はこのフォルダ（`frontend/`）で打つ。

```sh
npm ci
```

| コマンド | 中身 |
| --- | --- |
| `npm run dev` | Vite の開発サーバー（http://localhost:5173 ） |
| `npm run build` | 型の検査（`tsc -b`）と本番のビルド。出力は `dist/` |
| `npm run lint` | ESLint（`eslint.config.js`） |
| `npm test` | 単体テスト（`tests/**/*.test.ts`）を Node の test runner で回す。`src` の `.ts` は `tests/resolve-ts.mjs` を通して読む。型は検査しないので、型は `npm run build` で確かめる |
| `npm run preview` | `npm run build` の出力を手元で配る |

CI の frontend のジョブは `npm ci`・`npm run lint`・`npm run build`・`npm test` を回す。

## 環境変数

| 変数 | 読むところ | 意味 |
| --- | --- | --- |
| `NAVI_API_PROXY` | `vite.config.ts` | 開発サーバーで `/api` を送る先（例 `http://localhost:8000`）。送る先では `/api` を剥がす。未設定なら送らない |
| `VITE_NAVI_DATA` | `src/navi/dataSource.ts`・`src/navi/diagnose.ts` | 開発ビルドで `fixture` にすると、API の代わりに架空の見本のデータ（`src/navi/fixtureDataSource.ts`・`src/navi/fixtureDiagnose.ts`）を使う。本番のビルドでは効かない |
| `VITE_APP_COMMIT` | `src/navi/research.ts` | frontend の版。`X-Navi-Frontend` ヘッダで backend へ送る。無ければ `dev` |

`VITE_` で始まる変数は、Vite が `import.meta.env` に入れる。compose で動かすときは、ルートの `.env` を `env_file` で受け取る（ルートの `compose.yaml`）。

## backend とのつなぎ方

- compose で動かす: ルートの `README.md` の「クイックスタート」の手順で、frontend は `npm run dev -- --host`（5173 番）で動く（`Dockerfile`）。Traefik が `${DOMAIN}` の `/api` を、`/api` を剥がして backend へ送る。画面は frontend が返す（ルートの `compose.yaml` の `labels`）。
- compose を使わずに手元で: backend を http://localhost:8000 で動かしておき、`NAVI_API_PROXY=http://localhost:8000 npm run dev` で開発サーバーを立てる。

## backend なしで画面を試す

```sh
VITE_NAVI_DATA=fixture npm run dev
```

Windows の PowerShell では `$env:VITE_NAVI_DATA='fixture'; npm run dev` と打つ（`NAVI_API_PROXY` も同じ書き方）。

http://localhost:5173/navi を開く。学科・系統図・卒業要件・科目・検索・診断は、見本のデータから引く。

「自分の言葉で探す」の質問は見本のデータの対象外で、本物の API（`POST /api/assist/ask`）へ送る。開発ビルドでは、URL に `?wait=short` を付けると、待ち時間を真似た偽の回答で動く（`src/navi/ask.ts`。ほかの値は `long`・`timeout`・`error`・`empty`・`504`）。

## 画面と置き場所

| パス | 画面 | 置き場所 |
| --- | --- | --- |
| `/navi/*` | コースナビの本体（さがす・科目・まとまり・時間割・診断・学科を変える など） | 入口は `src/components/navi/NaviApp.tsx`。画面の部品は `src/components/navi/`、データ・状態・API の呼び出しは `src/navi/` |
| `/s/:token` | 調査のリンク。`/navi/s/:token` へ送る | `src/App.tsx` |
| `/`、`/test2-1`・`/test2-2`・`/test2-3`・`/test3-1`・`/test3-2`・`/test4-1` | 入口と、DB・エージェント・検索の疎通テストの画面（旧パスの `/test1`・`/test2`・`/test3`・`/test4` は、順に `/test2-1`・`/test2-2`・`/test2-3`・`/test3-1` と同じ画面） | `src/App.tsx`、`src/components/*Test.tsx` |

単体テストは `tests/navi/` に置く。画面の決まり（デザインと UX）は `docs/frontend/`（`DESIGN.md`・`ux-spec.md`・`requirements.md`）にある。

## tools/design-check

デザインの禁止リスト（書体・色・パターン）を拾う道具と、色のコントラスト・フォントを確かめる道具（Python）。使い方は `tools/design-check/README.md`。
