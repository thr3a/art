## コマンド

```bash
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
