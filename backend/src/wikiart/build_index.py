"""parquet から画像以外の列を抜き出して DuckDB の索引ファイルを作る。

artist_name が U+FFFF に化けている作品は、fill_artist_names.py が wikiart-metadata.sqlite に
保存した作者名で上書きする。元の値は raw_artist_name に残す。
"""

import argparse
import sqlite3
import time
from pathlib import Path

import duckdb

from wikiart.config import DATA_DIR, INDEX_PATH, METADATA_PATH


def load_filled_names(metadata_path: Path) -> list[tuple[str, str]]:
    """補完した (content_id, 作者名)。ファイルがまだ無ければ空。"""
    if not metadata_path.exists():
        return []
    con = sqlite3.connect(metadata_path.resolve().as_uri() + "?mode=ro", uri=True, timeout=60)
    try:
        return con.execute(
            "SELECT content_id, artist_name FROM metadata WHERE artist_name IS NOT NULL"
        ).fetchall()
    finally:
        con.close()


def build(data_dir: Path, index_path: Path, metadata_path: Path) -> None:
    filled = load_filled_names(metadata_path)
    tmp_path = index_path.with_suffix(".tmp")
    tmp_path.unlink(missing_ok=True)
    started = time.time()
    with duckdb.connect(str(tmp_path)) as con:
        con.execute(
            f"""
            CREATE TABLE artworks AS
            SELECT
                (row_number() OVER (ORDER BY filename, file_row_number) - 1)::INTEGER AS id,
                regexp_extract(filename, '[^/]+$') AS file,
                file_row_number::INTEGER AS row,
                TRY_CAST(TRY_CAST(completion_year AS DOUBLE) AS INTEGER) AS year,
                artist_name AS raw_artist_name,
                * EXCLUDE (image, filename, file_row_number)
            FROM read_parquet('{data_dir}/*.parquet', filename = true, file_row_number = true)
            """
        )
        con.execute(
            """
            UPDATE artworks SET artist_name = filled.name
            FROM (SELECT unnest(?::VARCHAR[]) AS content_id, unnest(?::VARCHAR[]) AS name) AS filled
            WHERE artworks.content_id = filled.content_id AND raw_artist_name = chr(65535)
            """,
            [[cid for cid, _ in filled], [name for _, name in filled]],
        )
        con.execute("CREATE UNIQUE INDEX artworks_id ON artworks (id)")
        count, garbled, left = con.execute(
            """
            SELECT count(*), count(*) FILTER (raw_artist_name = chr(65535)),
                count(*) FILTER (artist_name = chr(65535))
            FROM artworks
            """
        ).fetchone()
    tmp_path.replace(index_path)
    print(f"{count} rows -> {index_path} ({time.time() - started:.1f}s)")
    print(f"作者名が化けている {garbled} 件のうち {garbled - left} 件を補完、残り {left} 件")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=DATA_DIR)
    parser.add_argument("--index", type=Path, default=INDEX_PATH)
    args = parser.parse_args()
    build(args.data_dir.resolve(), args.index, METADATA_PATH)


if __name__ == "__main__":
    main()
