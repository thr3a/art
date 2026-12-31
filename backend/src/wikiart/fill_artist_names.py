"""作者名が U+FFFF に化けている作品の作者名を補完し、wikiart-metadata.sqlite に保存する。

化けるのは、WikiArt の作品 API が lastNameFirst 未登録の作者に U+FFFF を返すため。
作者一覧 (AlphabetJson のダンプ) の表示名を使い、一覧に無い作者は artist_slug から復元する。
保存した名前は、次に索引を作り直したとき (build_index.py) に反映される。
"""

import argparse
import json
import re
import sqlite3
from pathlib import Path

import duckdb

from wikiart.config import ARTISTS_PATH, INDEX_PATH, METADATA_PATH

# 名前の途中にあるときは小文字のままにする語
PARTICLES = {
    "af", "and", "da", "das", "de", "del", "della", "den", "der", "di", "do", "dos",
    "du", "la", "le", "of", "ten", "ter", "the", "van", "von", "y", "zu",
}


def name_from_slug(slug: str) -> str:
    """slug から作者名を復元する。アクセント記号やハイフンは戻せない。"""
    words = re.sub(r"-\d+$", "", slug).split("-")  # 末尾の数字は同名の作者を区別する連番
    return " ".join(
        w if i > 0 and w in PARTICLES else w.capitalize() for i, w in enumerate(words)
    )


def fill(index_path: Path, metadata_path: Path, artists_path: Path) -> None:
    artists = json.loads(artists_path.read_text(encoding="utf-8"))
    names = {a["url"]: a["artistName"].strip() for a in artists}
    with duckdb.connect(str(index_path), read_only=True) as index:
        artworks = index.execute(
            "SELECT content_id, artist_slug FROM artworks WHERE raw_artist_name = chr(65535)"
        ).fetchall()

    slugs = {slug for _, slug in artworks}
    from_slug = {s: name_from_slug(s) for s in sorted(slugs) if not names.get(s)}
    con = sqlite3.connect(metadata_path, timeout=60)
    try:
        with con:
            con.executemany(
                """
                INSERT INTO metadata (content_id, artist_name) VALUES (?, ?)
                ON CONFLICT (content_id) DO UPDATE SET artist_name = excluded.artist_name
                """,
                [(cid, from_slug.get(slug) or names[slug]) for cid, slug in artworks],
            )
    finally:
        con.close()
    print(f"{len(artworks)} artworks, {len(slugs)} artists -> {metadata_path}")
    for slug, name in from_slug.items():
        print(f"  一覧に無いので slug から復元: {slug} -> {name}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    fill(INDEX_PATH, METADATA_PATH, ARTISTS_PATH)


if __name__ == "__main__":
    main()
