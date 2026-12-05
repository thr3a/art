## 構成

WikiArt データセット（`backend/data/` 以下の parquet 422 ファイル、画像バイナリ込み）を閲覧するための個人用ツール。

- `backend/`: Python (uv, Python 3.14) の FastAPI による JSON API (`backend/src/wikiart/`)。uv コマンドは `backend/` で実行する。`data/` と索引 `wikiart-index.duckdb` も `backend/` 直下に置く（`config.py` のデフォルトはカレントディレクトリ相対）
- `frontend/`: React 19 + Mantine 9 + Vite の閲覧 UI。**独自の `frontend/CLAUDE.md` にコーディング規約があるので、フロントを触るときは必ずそちらに従う**

## アーキテクチャ

parquet を直接クエリすると画像列のせいで重いため、2 段構成になっている。

1. **索引 (`build_index.py`)**: parquet から `image` 列以外を抜き出し、`wikiart-index.duckdb` の `artworks` テーブルを作る。`id` は (ファイル名, ファイル内行番号) 順の連番で、元の位置を `file` / `row` 列に保持する。`year` は `completion_year` を整数化したもの。一時ファイルに作ってから置き換える。
2. **API (`app.py`)**: メタデータ検索は索引 DuckDB を読み取り専用で参照。画像 (`/artworks/{id}/image`) は索引から `file` / `row` を引き、pyarrow で該当 parquet の**行グループ単位**で `image` 列だけ読み込む（`row_group_starts` で行→行グループを bisect、`load_row_group` を LRU キャッシュ、同一行グループの同時読み込みはロックで直列化）。MIME はバイト列先頭から判定。

実装上の注意:

- DuckDB 接続はスレッド間で共有できないため、`db()` でスレッドローカルな cursor を使う。エンドポイントは `async def` ではなく同期 `def` にする（スレッドプール実行前提）。
- `/facets` は索引が読み取り専用なので `@cache` で一度だけ集計する。
- 作者不明の作品は `artist_name` が `"￿"` になっている（API の facets で除外、フロントの `artistLabel` で「不明」表示）。
- 設定値は `config.py` に集約（`WIKIART_DATA_DIR`, `WIKIART_INDEX`, `WIKIART_ROW_GROUP_CACHE` 環境変数、`DEFAULT_LIMIT=60` / `MAX_LIMIT=100`）。
- CORS は全オリジン許可（フロントは別ポートから叩く）。フロントの `src/api.ts` は「ページと同じホストの 41000 番」を API とみなし、`VITE_API_BASE` で上書きできる。
- API のレスポンスモデル（`app.py` の pydantic モデル）を変えたら `frontend/src/api.ts` の型も合わせて更新する。

## テスト

`backend/tests/conftest.py` はモジュール読み込み時に一時ディレクトリへ小さな parquet（行グループ 2 行ずつ）を書き、`WIKIART_DATA_DIR` / `WIKIART_INDEX` を設定してから索引をビルドし `TestClient` を返す。`wikiart.app` はインポート時に索引へ接続するため、この環境変数設定より前に `wikiart.app` / `wikiart.config` をインポートしないこと。
