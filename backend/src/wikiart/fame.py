"""判断 AI で有名度を付けて wikiart-metadata.sqlite の metadata テーブルに保存する。

*_withinfo は画像 + 題名 + 作者名
無印は画像だけで判定した結果。
score は 0〜2、p0 / p1 / p2 は QUESTION の criteria それぞれの確率。
"""

import argparse
import base64
import json
import sqlite3
import time
import urllib.request
from pathlib import Path

import duckdb

from wikiart.config import DECISION_API_URL, INDEX_PATH, METADATA_PATH, THUMBS_PATH

QUESTION = {
    "type": "score",
    "instructions": "How famous is this painting?",
    "criteria": [
        "Hardly known",
        "Known to art enthusiasts",
        "Known to everyone around the world",
    ],
}

COMMIT_EVERY = 100
# API が落ちているのに空回りし続けないよう、これだけ続けて失敗したら止める
MAX_CONSECUTIVE_ERRORS = 10


def open_metadata(path: Path) -> sqlite3.Connection:
    con = sqlite3.connect(path, timeout=60)
    # サムネイルと同じく、読み取り専用マウント越しに開けるよう WAL は使わない
    con.execute("PRAGMA journal_mode=DELETE")
    return con


def ask(state: str, image: bytes) -> tuple[float, float, float, float]:
    """判断 AI に 1 件聞く。戻り値は (score, p0, p1, p2)。"""
    body = {
        "state": state,
        "questions": {"fame": QUESTION},
        "images": ["data:image/webp;base64," + base64.b64encode(image).decode()],
    }
    req = urllib.request.Request(
        DECISION_API_URL, json.dumps(body).encode(), {"Content-Type": "application/json"}
    )
    with urllib.request.urlopen(req, timeout=60) as res:
        answer = json.load(res)["answers"]["fame"]
    p = answer["probabilities"]
    return answer["score"], p["0"], p["1"], p["2"]


def find_artworks(
    year: int | None = None, year_unknown: bool = False
) -> list[tuple[str, str, str]]:
    """判定対象の (content_id, 題名, 作者名)。

    year を渡すと year 〜 year + 99 年の作品だけ、year_unknown なら年代不明の作品だけ。
    """
    # 作者名が U+FFFF に化けている作品と、習作 (genre は複数入りのこともある) は対象外
    where = """
        raw_artist_name <> chr(65535)
        AND NOT contains(coalesce(genre, ''), 'sketch and study')
    """
    params = []
    if year is not None:
        where += " AND year BETWEEN ? AND ?"
        params = [year, year + 99]
    if year_unknown:
        where += " AND year IS NULL"
    with duckdb.connect(str(INDEX_PATH), read_only=True) as index:
        # 途中で止めても作者が偏らないよう、id 順ではなくばらばらの順にする
        return index.execute(
            f"""
            SELECT content_id, title, artist_name FROM artworks
            WHERE {where} ORDER BY hash(content_id), content_id
            """,
            params,
        ).fetchall()


def label(
    year: int | None = None, limit: int | None = None, year_unknown: bool = False
) -> None:
    """未判定の作品を順に判定する。"""
    artworks = find_artworks(year, year_unknown)
    con = open_metadata(METADATA_PATH)
    done = {r[0] for r in con.execute(
        "SELECT content_id FROM metadata WHERE score_withinfo IS NOT NULL"  # 作者名だけの行は未判定
    )}
    thumbs = sqlite3.connect(f"file:{THUMBS_PATH}?mode=ro", uri=True)
    has_thumb = {r[0] for r in thumbs.execute("SELECT content_id FROM thumbs")}
    todo = [a for a in artworks if a[0] in has_thumb and a[0] not in done]
    jobs = todo[:limit]
    print(f"{len(artworks)} artworks, {len(todo)} not labeled, {len(jobs)} to label", flush=True)

    started = time.time()
    rows: list[tuple] = []
    made = failed = errors_in_a_row = 0

    def save() -> None:
        nonlocal made
        with con:
            con.executemany(
                """
                INSERT INTO metadata (
                    content_id,
                    score_withinfo, p0_withinfo, p1_withinfo, p2_withinfo,
                    score, p0, p1, p2
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT (content_id) DO UPDATE SET
                    score_withinfo = excluded.score_withinfo, p0_withinfo = excluded.p0_withinfo,
                    p1_withinfo = excluded.p1_withinfo, p2_withinfo = excluded.p2_withinfo,
                    score = excluded.score, p0 = excluded.p0, p1 = excluded.p1, p2 = excluded.p2
                """,
                rows,
            )
        made += len(rows)
        rows.clear()

    try:
        for content_id, title, artist in jobs:
            image = thumbs.execute(
                "SELECT data FROM thumbs WHERE content_id = ?", [content_id]
            ).fetchone()[0]
            try:
                withinfo = ask(f"This painting is {title} by {artist}.", image)
                image_only = ask("This is a painting.", image)
                rows.append((content_id, *withinfo, *image_only))
                errors_in_a_row = 0
            except Exception as e:  # 1 件の失敗で全体を止めない。保存しないので次回また試す
                failed += 1
                errors_in_a_row += 1
                print(f"  failed content_id={content_id}: {e!r}", flush=True)
                if errors_in_a_row >= MAX_CONSECUTIVE_ERRORS:
                    raise SystemExit(f"{errors_in_a_row} 件続けて失敗したので中止") from e
            if len(rows) >= COMMIT_EVERY:
                save()
                rate = made / (time.time() - started)
                left = (len(jobs) - made - failed) / rate / 3600
                print(f"[{made + failed}/{len(jobs)}] {rate:.1f}/s, 残り {left:.1f}h", flush=True)
    finally:
        save()
        con.close()
        thumbs.close()
        print(f"made {made}, failed {failed} ({time.time() - started:.0f}s)", flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    period = parser.add_mutually_exclusive_group()
    period.add_argument(
        "--year", type=int, help="この年から 100 年分だけ判定する (1600 なら 1600〜1699 年)"
    )
    period.add_argument("--year-unknown", action="store_true", help="年代不明の作品だけ判定する")
    parser.add_argument("--limit", type=int, help="この件数だけ判定して終わる (試し用)")
    args = parser.parse_args()
    try:
        label(args.year, args.limit, args.year_unknown)
    except KeyboardInterrupt:
        raise SystemExit(130) from None


if __name__ == "__main__":
    main()
