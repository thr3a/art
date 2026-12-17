WikiArt データセット（`backend/data/` の parquet、画像バイナリ込み）の個人用閲覧ツール。`backend/` が FastAPI、`frontend/` が React。

parquet を直接読むと画像列が重いので、`image` 以外を DuckDB 索引 (`wikiart-index.duckdb`) に、サムネイルを SQLite (`wikiart-thumbs.sqlite`) に事前に作り、API はそれらを読み取り専用で参照する。

ブックマーク（リスト）など API が書き込むデータは `userdata/app.sqlite`（`appdb.py`）に置く。他の書き込み機能もこのファイルにテーブルを足す。作品は索引の連番 `id` ではなく `content_id` で保存し、表示時に今の `id` へ引き直す（索引から消えた作品は表示しないが行は消さない）。

## ルール

- `backend/data/` の parquet はダウンロードしたデータで、今後更新されることがある。書き換え・追加・削除など一切手を入れない。
- `build_thumbs.py` は索引にも書き込まない。
- uv コマンドは `backend/` で実行する（データ・索引のパスはカレントディレクトリ相対）。
- エンドポイントは `async def` ではなく同期 `def` で書く（DuckDB の cursor がスレッドローカルのため）。
- `app.py` の pydantic レスポンスモデルを変えたら `frontend/src/api.ts` の型も合わせる。
- テストでは `conftest.py` が環境変数を設定する前に `wikiart.app` / `wikiart.config` をインポートしない（インポート時に索引へ接続するため）。

## 運用

- バックエンドはリポジトリルートで `kamal deploy`。データはホストの `/mnt/data/wikiart/backend` を読み取り専用でマウントしている。
- 索引を作り直したらコンテナの再起動 (`kamal app boot`) が必要。サムネイルはホストで `wikiart-thumbs` を実行すれば再起動なしで反映される。
- 索引は一時ファイルから置き換わるので、マウントはファイル単位にせずディレクトリごとにする。
- `app.sqlite` はホストの `/mnt/data/wikiart/userdata` を読み書き可能で `/userdata` にマウントしている。
