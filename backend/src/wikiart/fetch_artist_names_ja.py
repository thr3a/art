"""作者名の日本語表記を Wikidata から取り、wikiart-metadata.sqlite に保存する。

Wikidata の項目は WikiArt ID (P6002 = artist_slug) で引き、登録の無い作者は作者一覧
(AlphabetJson のダンプ) にある Wikipedia の URL で引く。日本語名が無い作者は何も保存しない。
保存した名前は、次に索引を作り直したとき (build_index.py) に反映される。
"""

import argparse
import csv
import io
import json
import re
import sqlite3
import urllib.request
from pathlib import Path
from urllib.parse import quote, unquote, urlencode, urlsplit

import duckdb

from wikiart.config import ARTISTS_PATH, INDEX_PATH, METADATA_PATH

SPARQL_URL = "https://query.wikidata.org/sparql"
# %s は順に、探す値の並びと、値 (?key) から項目 (?item) を引く条件
QUERY = """
SELECT ?key ?label ?jawiki WHERE {
  VALUES ?key { %s }
  %s
  OPTIONAL { ?item rdfs:label ?label . FILTER(LANG(?label) = "ja") }
  OPTIONAL {
    ?page schema:about ?item ; schema:isPartOf <https://ja.wikipedia.org/> ; schema:name ?jawiki
  }
}
"""
JAPANESE = re.compile(r"[\u3040-\u30ff\u3400-\u9fff]")


def clean_name(name: str) -> str | None:
    """「田中敦子 (画家)」のような末尾の区別を外す。日本語を含まなければ None。"""
    name = re.sub(r"\s*[(（][^)）]*[)）]$", "", name.strip())
    return name if JAPANESE.search(name) else None


def wikipedia_iri(url: str | None) -> str | None:
    """作者一覧にある Wikipedia の URL を、Wikidata が使う表記に揃える。"""
    parts = urlsplit((url or "").strip())
    if not parts.netloc.endswith(".wikipedia.org") or not parts.path.startswith("/wiki/"):
        return None
    title = unquote(parts.path.removeprefix("/wiki/")).replace(" ", "_")
    host = parts.netloc.replace(".m.", ".")
    return f"https://{host}/wiki/{quote(title[:1].upper() + title[1:], safe='~()*!.-_,;:@/')}"


def fetch_names(keys: list[str], pattern: str) -> dict[str, str]:
    """keys (SPARQL の値の表記) をまとめて引き、{値: 日本語名} を返す。"""
    request = urllib.request.Request(
        SPARQL_URL,
        data=urlencode({"query": QUERY % (" ".join(keys), pattern)}).encode(),
        headers={"User-Agent": "wikiart-artist-names-ja/0.1", "Accept": "text/csv"},
    )
    with urllib.request.urlopen(request, timeout=90) as res:
        rows = sorted(csv.reader(io.StringIO(res.read().decode("utf-8"))))
    names: dict[str, str] = {}
    for key, label, jawiki in rows:
        if name := clean_name(label) or clean_name(jawiki):
            names.setdefault(key, name)
    return names


def fetch(index_path: Path, metadata_path: Path, artists_path: Path) -> None:
    with duckdb.connect(str(index_path), read_only=True) as index:
        artworks = index.execute(
            "SELECT content_id, artist_slug FROM artworks WHERE artist_slug IS NOT NULL"
        ).fetchall()
    slugs = {slug for _, slug in artworks}

    names = fetch_names([json.dumps(s) for s in sorted(slugs)], "?item wdt:P6002 ?key .")
    artists = json.loads(artists_path.read_text(encoding="utf-8"))
    iris = {
        a["url"]: iri
        for a in artists
        if a["url"] in slugs - names.keys() and (iri := wikipedia_iri(a["wikipediaUrl"]))
    }
    by_iri = fetch_names([f"<{i}>" for i in sorted(set(iris.values()))], "?key schema:about ?item .")
    names |= {slug: by_iri[iri] for slug, iri in iris.items() if iri in by_iri}

    found = [(cid, names[slug]) for cid, slug in artworks if slug in names]
    con = sqlite3.connect(metadata_path, timeout=60)
    try:
        with con:
            con.executemany(
                """
                INSERT INTO metadata (content_id, artist_name_ja) VALUES (?, ?)
                ON CONFLICT (content_id) DO UPDATE SET artist_name_ja = excluded.artist_name_ja
                """,
                found,
            )
    finally:
        con.close()
    print(f"作者 {len(names)} / {len(slugs)} 人、作品 {len(found)} / {len(artworks)} 件 -> {metadata_path}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    fetch(INDEX_PATH, METADATA_PATH, ARTISTS_PATH)


if __name__ == "__main__":
    main()
