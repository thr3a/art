import os
from pathlib import Path

DATA_DIR = Path(os.environ.get("WIKIART_DATA_DIR", "data"))
INDEX_PATH = Path(os.environ.get("WIKIART_INDEX", "wikiart-index.duckdb"))
# 1 行グループは画像約 100 枚 (~50MB)。メモリに保持する行グループ数
ROW_GROUP_CACHE = int(os.environ.get("WIKIART_ROW_GROUP_CACHE", "16"))
PER_PAGE = 60
