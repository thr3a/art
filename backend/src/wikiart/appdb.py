"""閲覧者が書き込むデータ (ブックマークのリストなど) を置く SQLite。

索引 (DuckDB) とは別ファイルなので JOIN はできない。作品は索引を作り直しても変わらない
content_id で保存し、表示するときに索引の今の id へ引き直す。
テーブルは schema/app.sql で定義し、mise run migrate で作る。
"""

import sqlite3
import threading

from wikiart.config import APP_DB_PATH

_local = threading.local()


def app_db() -> sqlite3.Connection:
    # sqlite3 の接続もスレッドをまたいで使えないので、スレッドごとに持つ
    if not hasattr(_local, "con"):
        con = sqlite3.connect(APP_DB_PATH, timeout=10)
        con.execute("PRAGMA journal_mode=WAL")
        # 接続ごとに有効にしないと ON DELETE CASCADE が効かない
        con.execute("PRAGMA foreign_keys=ON")
        _local.con = con
    return _local.con
