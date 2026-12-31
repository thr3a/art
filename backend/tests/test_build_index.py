import json
import sqlite3
from pathlib import Path

import duckdb
import pytest

SCHEMA = Path(__file__).parents[1] / "schema" / "metadata.sql"


@pytest.fixture
def paths(tmp_path):
    """作者名が正常な作品 1 件と、化けている作品 2 件の parquet。"""
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    duckdb.sql(
        f"""
        COPY (
            SELECT *, NULL::BLOB AS image, completion_year AS year_as_string FROM (VALUES
                ('1', 'Claude Monet', 'claude-monet', '1900'),
                ('2', chr(65535), 'listed-artist', NULL),
                ('3', chr(65535), 'jan-van-goyen-2', NULL)
            ) AS t (content_id, artist_name, artist_slug, completion_year)
        ) TO '{data_dir}/a.parquet' (FORMAT parquet)
        """
    )
    return data_dir, tmp_path / "index.duckdb", tmp_path / "metadata.sqlite"


def create_metadata(path, names):
    con = sqlite3.connect(path)
    con.executescript(SCHEMA.read_text())
    con.executemany("INSERT INTO metadata (content_id, artist_name) VALUES (?, ?)", names)
    con.commit()
    con.close()


def read_names(index_path):
    with duckdb.connect(str(index_path), read_only=True) as con:
        return con.execute(
            "SELECT content_id, artist_name, raw_artist_name FROM artworks ORDER BY id"
        ).fetchall()


def test_overwrites_only_garbled_names(paths):
    from wikiart.build_index import build

    # 正常な作品の名前は、補完名があっても元のまま。補完名の無い作品は化けたまま残す
    create_metadata(paths[2], [("1", "Wrong"), ("2", "Filled")])
    build(*paths)
    assert read_names(paths[1]) == [
        ("1", "Claude Monet", "Claude Monet"),
        ("2", "Filled", "\uffff"),
        ("3", "\uffff", "\uffff"),
    ]


def test_without_metadata(paths):
    from wikiart.build_index import build

    build(*paths)
    assert [n for _, n, _ in read_names(paths[1])] == ["Claude Monet", "\uffff", "\uffff"]
    assert not paths[2].exists()


def test_fill_again_after_overwrite(paths, tmp_path):
    from wikiart.build_index import build
    from wikiart.fill_artist_names import fill

    _, index_path, metadata_path = paths
    artists = tmp_path / "artists.json"
    create_metadata(metadata_path, [])
    # 上書き済みの索引からでも、作者一覧の変更を取り込み直せる
    for name in ("Old Name", "New Name"):
        artists.write_text(json.dumps([{"url": "listed-artist", "artistName": name}]))
        build(*paths)
        fill(index_path, metadata_path, artists)
        build(*paths)
        assert [n for _, n, _ in read_names(index_path)] == ["Claude Monet", name, "Jan van Goyen"]


def test_japanese_names(paths):
    from wikiart.build_index import build

    create_metadata(paths[2], [])
    with sqlite3.connect(paths[2]) as con:
        con.execute("INSERT INTO metadata (content_id, artist_name_ja) VALUES ('1', 'クロード・モネ')")
    con.close()
    build(*paths)
    with duckdb.connect(str(paths[1]), read_only=True) as index:
        names = index.execute("SELECT artist_name_ja FROM artworks ORDER BY id").fetchall()
    assert names == [("クロード・モネ",), (None,), (None,)]


def test_fills_only_missing_years(paths):
    from wikiart.build_index import build

    # 元データに年がある作品は、補完した年があっても元のまま
    create_metadata(paths[2], [])
    with sqlite3.connect(paths[2]) as con:
        con.executemany(
            "INSERT INTO metadata (content_id, completion_year) VALUES (?, ?)",
            [("1", 1800), ("2", 1844)],
        )
    con.close()
    build(*paths)
    with duckdb.connect(str(paths[1]), read_only=True) as index:
        years = index.execute(
            "SELECT year, completion_year, year_as_string FROM artworks ORDER BY id"
        ).fetchall()
    assert years == [(1900, "1900", "1900"), (1844, "1844.0", "1844"), (None, None, None)]
