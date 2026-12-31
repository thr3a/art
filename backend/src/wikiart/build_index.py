"""parquet から画像以外の列を抜き出して DuckDB の索引ファイルを作る。

artist_name が U+FFFF に化けている作品は、fill_artist_names.py が wikiart-metadata.sqlite に
保存した作者名で上書きする。元の値は raw_artist_name に残す。
作者名の日本語表記 (fetch_artist_names_ja.py が保存) は artist_name_ja に入れる。
制作年が無い作品は、wikiart-metadata.sqlite の completion_year があればそれで埋める。
"""

import argparse
import sqlite3
import time
from pathlib import Path

import duckdb

from wikiart.config import DATA_DIR, INDEX_PATH, METADATA_PATH


def load_metadata(metadata_path: Path, column: str) -> list[tuple]:
    if not metadata_path.exists():
        return []
    con = sqlite3.connect(metadata_path.resolve().as_uri() + "?mode=ro", uri=True, timeout=60)
    try:
        return con.execute(
            f"SELECT content_id, {column} FROM metadata WHERE {column} IS NOT NULL"
        ).fetchall()
    finally:
        con.close()


def build(data_dir: Path, index_path: Path, metadata_path: Path) -> None:
    filled = load_metadata(metadata_path, "artist_name")
    japanese = load_metadata(metadata_path, "artist_name_ja")
    years = load_metadata(metadata_path, "completion_year")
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
                NULL::VARCHAR AS artist_name_ja,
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
        con.execute(
            """
            UPDATE artworks SET artist_name_ja = ja.name
            FROM (SELECT unnest(?::VARCHAR[]) AS content_id, unnest(?::VARCHAR[]) AS name) AS ja
            WHERE artworks.content_id = ja.content_id
            """,
            [[cid for cid, _ in japanese], [name for _, name in japanese]],
        )
        # completion_year は元データの表記 ('1910.0') に揃える
        con.execute(
            """
            UPDATE artworks SET year = filled.year, year_as_string = filled.year::VARCHAR,
                completion_year = filled.year::DOUBLE::VARCHAR
            FROM (SELECT unnest(?::VARCHAR[]) AS content_id, unnest(?::INTEGER[]) AS year) AS filled
            WHERE artworks.content_id = filled.content_id AND artworks.year IS NULL
            """,
            [[cid for cid, _ in years], [year for _, year in years]],
        )
        con.execute("CREATE UNIQUE INDEX artworks_id ON artworks (id)")
        count, garbled, left, named_ja = con.execute(
            """
            SELECT count(*), count(*) FILTER (raw_artist_name = chr(65535)),
                count(*) FILTER (artist_name = chr(65535)), count(artist_name_ja)
            FROM artworks
            """
        ).fetchone()
    tmp_path.replace(index_path)
    print(f"{count} rows -> {index_path} ({time.time() - started:.1f}s)")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=DATA_DIR)
    parser.add_argument("--index", type=Path, default=INDEX_PATH)
    args = parser.parse_args()
    build(args.data_dir.resolve(), args.index, METADATA_PATH)


if __name__ == "__main__":
    main()
