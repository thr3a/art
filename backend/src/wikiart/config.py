import os
from pathlib import Path

DATA_DIR = Path(os.environ.get("WIKIART_DATA_DIR", "data"))
INDEX_PATH = Path(os.environ.get("WIKIART_INDEX", "wikiart-index.duckdb"))
# 一覧用サムネイル (build_thumbs.py が作る)。索引とは別ファイルで、キーは content_id
THUMBS_PATH = Path(os.environ.get("WIKIART_THUMBS", "wikiart-thumbs.sqlite"))
THUMB_SIZE = 400
# 1 行グループは画像約 100 枚 (~50MB)。メモリに保持する行グループ数
ROW_GROUP_CACHE = int(os.environ.get("WIKIART_ROW_GROUP_CACHE", "16"))
DEFAULT_LIMIT = 60
MAX_LIMIT = 100
# ブックマークなど閲覧者が書き込むデータ。読み取り専用の data/ や索引とは別ディレクトリに置く
APP_DB_PATH = Path(os.environ.get("WIKIART_APP_DB", "../userdata/app.sqlite"))
# 判断 AI が付けたラベル (fame.py が作る)。キーは content_id
METADATA_PATH = Path(os.environ.get("WIKIART_METADATA", "wikiart-metadata.sqlite"))
# WikiArt の作者一覧 (AlphabetJson) のダンプ。fill_artist_names.py が読む
ARTISTS_PATH = Path(os.environ.get("WIKIART_ARTISTS", "wikiart-artists.json"))
DECISION_API_URL = os.environ.get(
    "WIKIART_DECISION_API_URL", "http://deep02.local:8000/v1/systemone"
)
