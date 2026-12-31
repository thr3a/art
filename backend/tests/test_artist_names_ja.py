import json
import sqlite3
from pathlib import Path

import duckdb

SCHEMA = Path(__file__).parents[1] / "schema" / "metadata.sql"


def test_clean_name():
    from wikiart.fetch_artist_names_ja import clean_name

    assert clean_name("田中敦子 (画家)") == "田中敦子"
    assert clean_name("クロード・モネ") == "クロード・モネ"
    assert clean_name("Teddy Cobeña") is None
    assert clean_name("") is None


def test_wikipedia_iri():
    from wikiart.fetch_artist_names_ja import wikipedia_iri

    want = "https://en.wikipedia.org/wiki/Vito_D%27Ancona"
    assert wikipedia_iri("http://en.m.wikipedia.org/wiki/vito_D'Ancona") == want
    assert wikipedia_iri("https://en.wikipedia.org/wiki/Vito_D%27Ancona") == want
    assert wikipedia_iri("https://www.youtube.com/wiki/x") is None
    assert wikipedia_iri(None) is None


def test_fetch(tmp_path, monkeypatch):
    from wikiart import fetch_artist_names_ja as target

    index_path, metadata_path = tmp_path / "index.duckdb", tmp_path / "metadata.sqlite"
    with duckdb.connect(str(index_path)) as index:
        index.execute(
            "CREATE TABLE artworks AS FROM (VALUES ('1', 'by-id'), ('2', 'by-url'), ('3', 'none')) "
            "AS t (content_id, artist_slug)"
        )
    con = sqlite3.connect(metadata_path)
    con.executescript(SCHEMA.read_text())
    con.execute("INSERT INTO metadata (content_id, score) VALUES ('1', 1.5)")
    con.commit()
    artists = tmp_path / "artists.json"
    url = "https://en.wikipedia.org/wiki/B"
    artists.write_text(json.dumps([
        {"url": "by-id", "wikipediaUrl": "https://en.wikipedia.org/wiki/A"},
        {"url": "by-url", "wikipediaUrl": url},
        {"url": "none", "wikipediaUrl": None},
    ]))
    asked = []

    def fake(keys, pattern):
        asked.append(keys)
        return {"by-id": "甲"} if "P6002" in pattern else {url: "乙"}

    monkeypatch.setattr(target, "fetch_names", fake)
    target.fetch(index_path, metadata_path, artists)
    # WikiArt ID で見つかった作者は URL で引き直さない
    assert asked[1] == [f"<{url}>"]
    # 判定済みのスコアは残し、見つからない作者の行は作らない
    rows = con.execute("SELECT content_id, score, artist_name_ja FROM metadata ORDER BY 1").fetchall()
    con.close()
    assert rows == [("1", 1.5, "甲"), ("2", None, "乙")]
