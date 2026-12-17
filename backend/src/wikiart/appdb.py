"""閲覧者が書き込むデータ (ブックマークのリストなど) を置く SQLite。

索引 (DuckDB) とは別ファイルなので JOIN はできない。作品は索引を作り直しても変わらない
content_id で保存し、表示するときに索引の今の id へ引き直す。
"""

import sqlite3
import threading

from wikiart.config import APP_DB_PATH

SCHEMA = """
CREATE TABLE IF NOT EXISTS lists (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
);
CREATE TABLE IF NOT EXISTS list_items (
    list_id INTEGER NOT NULL REFERENCES lists (id) ON DELETE CASCADE,
    content_id TEXT NOT NULL,
    added_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    PRIMARY KEY (list_id, content_id)
);
CREATE INDEX IF NOT EXISTS list_items_content_id ON list_items (content_id);
"""

_local = threading.local()
_init_lock = threading.Lock()
_initialized = False


def _init_schema() -> None:
    global _initialized
    with _init_lock:
        if _initialized:
            return
        APP_DB_PATH.parent.mkdir(parents=True, exist_ok=True)
        con = sqlite3.connect(APP_DB_PATH, timeout=10)
        try:
            con.execute("PRAGMA journal_mode=WAL")
            con.executescript(SCHEMA)
        finally:
            con.close()
        _initialized = True


def app_db() -> sqlite3.Connection:
    # sqlite3 の接続もスレッドをまたいで使えないので、スレッドごとに持つ
    if not hasattr(_local, "con"):
        _init_schema()
        con = sqlite3.connect(APP_DB_PATH, timeout=10)
        # 接続ごとに有効にしないと ON DELETE CASCADE が効かない
        con.execute("PRAGMA foreign_keys=ON")
        _local.con = con
    return _local.con
