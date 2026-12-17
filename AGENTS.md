## 構成

WikiArt データセット（`backend/data/` 以下の parquet 422 ファイル、画像バイナリ込み）を閲覧するための個人用ツール。

- `backend/`: Python (uv, Python 3.14) の FastAPI による JSON API (`backend/src/wikiart/`)。uv コマンドは `backend/` で実行する。`data/` と索引 `wikiart-index.duckdb` も `backend/` 直下に置く（`config.py` のデフォルトはカレントディレクトリ相対）
- `frontend/`: React 19 + Mantine 9 + Vite の閲覧 UI。**独自の `frontend/CLAUDE.md` にコーディング規約があるので、フロントを触るときは必ずそちらに従う**

## アーキテクチャ

parquet を直接クエリすると画像列のせいで重いため、索引・サムネイルを事前に作り API から参照する構成になっている。

1. **索引 (`build_index.py`)**: parquet から `image` 列以外を抜き出し、`wikiart-index.duckdb` の `artworks` テーブルを作る。`id` は (ファイル名, ファイル内行番号) 順の連番で、元の位置を `file` / `row` 列に保持する。`year` は `completion_year` を整数化したもの。一時ファイルに作ってから置き換える。
2. **API (`app.py`)**: メタデータ検索は索引 DuckDB を読み取り専用で参照。画像 (`/artworks/{id}/image`) は索引から `file` / `row` を引き、pyarrow で該当 parquet の**行グループ単位**で `image` 列だけ読み込む（`row_group_starts` で行→行グループを bisect、`load_row_group` を LRU キャッシュ、同一行グループの同時読み込みはロックで直列化）。MIME はバイト列先頭から判定。
3. **サムネイル (`build_thumbs.py`, `uv run wikiart-thumbs`)**: parquet から `content_id` / `image` を読み、長辺 400px の WebP を `wikiart-thumbs.sqlite` の `thumbs` テーブルに保存する。**既存の parquet と索引には書き込まない**ルール。キーは `id` ではなく `content_id`（索引を作り直して `id` がずれても作り直し不要）。保存済みと `skipped`（画像なし・デコード失敗）は飛ばす差分生成で、ファイル単位のマルチプロセス・ファイルごとにコミット。API (`/artworks/{id}/thumb`) は索引で `content_id` を引いてこの SQLite を読み取り専用で参照し、無ければ `no-store` の 404（フロントの一覧はプレースホルダ表示）。読み取り専用マウント越しに開くため journal_mode は WAL にしない。

実装上の注意:

- DuckDB 接続はスレッド間で共有できないため、`db()` でスレッドローカルな cursor を使う。エンドポイントは `async def` ではなく同期 `def` にする（スレッドプール実行前提）。
- `/facets` は索引が読み取り専用なので `@cache` で一度だけ集計する。
- 作者不明の作品は `artist_name` が `"￿"` になっている（API の facets で除外、フロントの `artistLabel` で「不明」表示）。
- 設定値は `config.py` に集約（`WIKIART_DATA_DIR`, `WIKIART_INDEX`, `WIKIART_THUMBS`, `WIKIART_ROW_GROUP_CACHE` 環境変数、`DEFAULT_LIMIT=60` / `MAX_LIMIT=100`）。
- CORS は全オリジン許可（フロントは別ポートから叩く）。フロントの `src/api.ts` は「ページと同じホストの 41000 番」を API とみなし、`VITE_API_BASE` で上書きできる。
- API のレスポンスモデル（`app.py` の pydantic モデル）を変えたら `frontend/src/api.ts` の型も合わせて更新する。

## テスト

`backend/tests/conftest.py` はモジュール読み込み時に一時ディレクトリへ小さな parquet（行グループ 2 行ずつ）を書き、`WIKIART_DATA_DIR` / `WIKIART_INDEX` / `WIKIART_THUMBS` を設定してから索引とサムネイルをビルドし `TestClient` を返す。`wikiart.app` はインポート時に索引へ接続するため、この環境変数設定より前に `wikiart.app` / `wikiart.config` をインポートしないこと。

## デプロイ

- **フロント**: GitHub Pages (`art.turai.work`)。`frontend/**` か `.github/workflows/build.yml` への push で GitHub Actions がビルド・公開する。ビルド時に `VITE_API_BASE=https://art-api.turai.work` を渡す。
- **バックエンド**: Kamal (`config/deploy.yml`) で `ubuntu02.local` にデプロイ（リポジトリルートで `kamal deploy`）。`art-api.turai.work` → コンテナの 41000 番、ヘルスチェックは `/up`。SSL は前段の Cloudflare で終端するので kamal-proxy 側は `ssl: false`。
  - イメージは `backend/Dockerfile` でビルドし、プライベートレジストリ `dockerhub.local.turai.work:9490` に push。パスワードは環境変数 `KAMAL_REGISTRY_PASSWORD` を `.kamal/secrets` 経由で渡す（値は git 管理外の `.env` に置いている）。
  - parquet と索引はイメージに含めず、ホストの `/mnt/data/wikiart/backend` をコンテナの `/wikiart` に読み取り専用でマウントする（`WIKIART_DATA_DIR=/wikiart/data`, `WIKIART_INDEX=/wikiart/wikiart-index.duckdb`, `WIKIART_THUMBS=/wikiart/wikiart-thumbs.sqlite`）。サムネイルはホストで `wikiart-thumbs` を実行して追加すれば再起動なしで反映される。索引は再ビルド時に一時ファイルから置き換わるため、ファイル単体ではなくディレクトリごとマウントしている。索引を作り直したらコンテナの再起動 (`kamal app boot` など) が必要。
