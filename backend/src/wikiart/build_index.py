"""parquet から画像以外の列を抜き出して DuckDB の索引ファイルを作る。"""

import argparse
import time
from pathlib import Path

import duckdb

from wikiart.config import DATA_DIR, INDEX_PATH


def build(data_dir: Path, index_path: Path) -> None:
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
                * EXCLUDE (image, filename, file_row_number)
            FROM read_parquet('{data_dir}/*.parquet', filename = true, file_row_number = true)
            """
        )
        con.execute("CREATE UNIQUE INDEX artworks_id ON artworks (id)")
        count = con.execute("SELECT count(*) FROM artworks").fetchone()[0]
    tmp_path.replace(index_path)
    print(f"{count} rows -> {index_path} ({time.time() - started:.1f}s)")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=DATA_DIR)
    parser.add_argument("--index", type=Path, default=INDEX_PATH)
    args = parser.parse_args()
    build(args.data_dir.resolve(), args.index)


if __name__ == "__main__":
    main()
