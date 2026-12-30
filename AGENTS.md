WikiArt データセットの個人用ツール。
https://huggingface.co/datasets/BenjaminAzoulay/wikiart-parquet

## 目的

ダウンロードしたデータセットの活用、好みの絵の発掘、美術の勉強。

## 判断基準

利用者は自分だけ。迷ったら、多少不便でも実装と運用が単純な方を選ぶ。

## やらないこと

- ログイン・複数ユーザー対応
- 他人向けの作り込み（SEO、多言語化、共有機能など）
- 作者名や年代など、元データの修正・補完
- WikiArt 以外のデータセットの取り込み

## 壊さないための決まり

- `backend/data/` の parquet はダウンロードしたデータで、今後更新されることがある。書き換え・追加・削除など一切手を入れない。
- API が書き込むデータは `userdata/app.sqlite` に置く。他の書き込み機能もこのファイルにテーブルを足す。
- SQLite のテーブルは `backend/schema/*.sql` だけで定義し、Python に `CREATE TABLE` を書かない。変えたらデプロイやスクリプト実行の前に `mise run migrate` を実行する。
- 作品は索引の連番 `id` ではなく `content_id` で保存し、表示時に今の `id` へ引き直す（索引から消えた作品は表示しないが行は消さない）。
- `build_thumbs.py` は索引 (`wikiart-index.duckdb`) に書き込まない。
- エンドポイントは `async def` ではなく同期 `def` で書く（DuckDB の cursor がスレッドローカルのため）。
- `app.py` の pydantic レスポンスモデルを変えたら `frontend/src/api.ts` の型も合わせる。
- テストでは `conftest.py` が環境変数を設定する前に `wikiart.app` / `wikiart.config` をインポートしない（インポート時に索引へ接続するため）。
- 索引を作り直したらコンテナの再起動 (`kamal app boot`) が必要。サムネイルはホストで `wikiart-thumbs` を実行すれば再起動なしで反映される。
- 索引は一時ファイルから置き換わるので、コンテナへのマウントはファイル単位にせずディレクトリごとにする。
