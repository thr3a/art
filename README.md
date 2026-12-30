## コマンド

```bash
# --- DB のスキーマ (リポジトリ直下で実行) ---
# backend/schema/*.sql に書いた形へ sqlite3def で合わせる。DB を新しく作るときもこれ
mise install                    # 初回だけ (sqlite3def を入れる)
mise run migrate-check          # 差分を見るだけ
mise run migrate                # 適用。app.sqlite は直前に userdata/app.sqlite.bak へ控えを取る

# --- バックエンド (backend/ で実行) ---
# API サーバー (デフォルト 0.0.0.0:41000。WIKIART_HOST / WIKIART_PORT でも変更可)
uv run wikiart
uv run wikiart --port 9000 --reload

# parquet から DuckDB 索引を (再) 生成。backend/data/ の parquet が変わったら必要
uv run wikiart-index            # --data-dir / --index で上書き可

# テスト
uv run pytest
uv run pytest tests/test_api.py::test_image

# --- フロントエンド (frontend/ で実行) ---
npm run dev
npm run lint    # biome check --write + tsc --noEmit
npm run build
```


```
uv run wikiart # 0.0.0.0:41000 で待ち受け
uv run wikiart --port 9000 --reload
```

host と port は環境変数 WIKIART_HOST / WIKIART_PORT でも変えられます。

### スキーマ変更で気をつけること

- 既存の列の型や `NOT NULL` などを変えても sqlite3def は検出せず「Nothing is modified」になる。テーブルを手で作り直す。
- `.sql` からテーブルや列を消しても DB には残る (`Skipped` と出る)。消すときは `sqlite3` で直接 `DROP` する。
- DuckDB の索引は対象外 (`wikiart-index` が毎回作り直す)。
