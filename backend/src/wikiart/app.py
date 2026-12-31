import bisect
import sqlite3
import threading
from functools import cache, lru_cache
from pathlib import Path
from typing import Annotated, Literal

import duckdb
import pyarrow.parquet as pq
from fastapi import FastAPI, HTTPException, Path as PathParam, Query, Response
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, StringConstraints

from wikiart.appdb import app_db
from wikiart.artist_fill_check import router as artist_fill_check_router
from wikiart.config import (
    DATA_DIR,
    DEFAULT_LIMIT,
    INDEX_PATH,
    MAX_LIMIT,
    METADATA_PATH,
    ROW_GROUP_CACHE,
    THUMBS_PATH,
)

app = FastAPI(title="WikiArt API")
# 個人用の閲覧フロントから別ポートで叩くため全オリジンを許可する。
# ブックマークの書き込みも認証なしで受け付ける (個人用のため)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE"],
    allow_headers=["Content-Type"],
)
app.include_router(artist_fill_check_router)

_con = duckdb.connect(str(INDEX_PATH), read_only=True)
_local = threading.local()


def db() -> duckdb.DuckDBPyConnection:
    # DuckDB の接続はスレッド間で共有できないのでスレッドごとに cursor を持つ。
    # エンドポイントは同期関数 (def) にしてスレッドプールで実行させる
    if not hasattr(_local, "cur"):
        _local.cur = _con.cursor()
    return _local.cur


Sort = Literal["id", "year", "year_desc", "famous", "random"]

SORTS: dict[str, str] = {
    "id": "id",
    "year": "year NULLS LAST, id",
    "year_desc": "year DESC NULLS LAST, id",
    # 引数は有名な順の content_id。未判定の作品は最後に回す
    "famous": """(
        SELECT pos FROM (
            SELECT unnest(ids) AS content_id, generate_subscripts(ids, 1) AS pos
            FROM (SELECT ?::VARCHAR[] AS ids)
        ) AS known WHERE known.content_id = artworks.content_id
    ) NULLS LAST, id""",
    "random": "hash(id + ?), id",
}

# genre はカンマ区切りで複数入る (例: "landscape, sketch and study")
SKETCH_GENRE = "sketch and study"


class ArtworkSummary(BaseModel):
    id: int
    title: str | None
    artist_name: str | None
    # 日本語表記。分からない作者は None
    artist_name_ja: str | None
    year: str | None
    width: int | None
    height: int | None
    # どれかのリストに入っているか
    bookmarked: bool = False


SUMMARY_FIELDS = ["id", "title", "artist_name", "artist_name_ja", "year", "width", "height"]
SUMMARY_COLUMNS = "id, title, artist_name, artist_name_ja, year_as_string, width, height"


class ArtworkList(BaseModel):
    total: int
    limit: int
    offset: int
    items: list[ArtworkSummary]


class FameScore(BaseModel):
    # 0〜2。p0 / p1 / p2 は fame.py の QUESTION の criteria それぞれの確率
    score: float
    p0: float
    p1: float
    p2: float


class Fame(BaseModel):
    # 画像 + 題名 + 作者名で判定した結果
    withinfo: FameScore
    # 画像だけで判定した結果
    image_only: FameScore


class ArtworkDetail(BaseModel):
    id: int
    title: str | None
    artist_name: str | None
    # 日本語表記。分からない作者は None
    artist_name_ja: str | None
    completion_year: str | None
    year_as_string: str | None
    style: str | None
    genre: str | None
    period: str | None
    material: str | None
    technique: str | None
    location: str | None
    series: str | None
    size_x: str | None
    size_y: str | None
    diameter: str | None
    width: int | None
    height: int | None
    tags: str | None
    description: str | None
    content_id: str | None
    artist_slug: str | None
    artwork_slug: str | None
    artwork_url: str | None
    source_image_url: str | None
    file: str
    row: int
    bookmarked: bool = False
    # 未判定なら None
    fame: Fame | None = None


DETAIL_FIELDS = [f for f in ArtworkDetail.model_fields if f not in ("bookmarked", "fame")]


def bookmarked_content_ids(content_ids: list[str]) -> set[str]:
    if not content_ids:
        return set()
    marks = ", ".join("?" * len(content_ids))
    rows = app_db().execute(
        f"SELECT DISTINCT content_id FROM list_items WHERE content_id IN ({marks})", content_ids
    ).fetchall()
    return {r[0] for r in rows}


def metadata_db() -> sqlite3.Connection | None:
    # サムネイルと同じく任意。ファイルがまだ無ければ None を返し、できた後のリクエストで開く
    if not hasattr(_local, "metadata"):
        if not METADATA_PATH.exists():
            return None
        _local.metadata = sqlite3.connect(
            METADATA_PATH.resolve().as_uri() + "?mode=ro", uri=True, timeout=10
        )
    return _local.metadata


def load_fame(content_id: str) -> Fame | None:
    con = metadata_db()
    if con is None:
        return None
    # 作者名を補完しただけの行はスコアが NULL なので未判定として扱う
    row = con.execute(
        "SELECT score_withinfo, p0_withinfo, p1_withinfo, p2_withinfo, score, p0, p1, p2 "
        "FROM metadata WHERE content_id = ? AND score_withinfo IS NOT NULL AND score IS NOT NULL",
        [content_id],
    ).fetchone()
    if row is None:
        return None
    names = list(FameScore.model_fields)
    return Fame(
        withinfo=FameScore(**dict(zip(names, row[:4]))),
        image_only=FameScore(**dict(zip(names, row[4:]))),
    )

# 1. 有名度: 画像・題名・作者名を見せて判定した「ほとんど知られていない」の確率（題名ありの p0）が3%以下
# 2. 年代: 1400〜1950年。年代不明の絵は、様式が分かっていて、それが Pop Art などこの範囲から外れる様式でなければ入れる
# 3. 西洋の絵だけ: 浮世絵・新版画・水墨画など東洋の様式は外す
# 4. 絵だけ: 彫刻・写真・デザイン・建築・広告などは外す。挿絵とポスターは残す
# 5. 部分図は外す: 題名に detail が入っているもの
# 6. 連作は3件まで: 同じ作者・同じ題名が6件以上あるとき（モネ「睡蓮」など）は、p0 が低い順に3件だけ残す
FAMOUS_MAX_P0 = 0.03
# 睡蓮のような連作は題名だけで別バージョンまで有名と判定されるので、
# 同じ作者・題名が FAMOUS_SERIES_SIZE 件以上あるときは有名な順に FAMOUS_SERIES_KEEP 件だけ残す
FAMOUS_SERIES_SIZE = 6
FAMOUS_SERIES_KEEP = 3
# 西洋絵画だけにするため外す様式とジャンル。挿絵とポスターは残す
EASTERN_STYLES = [
    "Ukiyo-e", "Shin-hanga", "Sōsaku hanga", "Ink and wash painting", "Nihonga", "Yamato-e",
    "Kanō school style", "Nanga (Bunjinga)", "Sumi-e (Suiboku-ga)", "Gongbi", "New Ink Painting",
    "Zen", "Joseon Dynasty", "Safavid Period", "Ottoman Period", "Timurid Period", "Mughal",
    "Ilkhanid", "Nas-Taliq", "Ero guro",
]
NON_PAINTING_GENRES = [
    "sculpture", "photo", "design", "installation", "architecture", "furniture", "utensil",
    "jewelry", "advertisement", "mobile", "stabile", "ornament", "object", "performance",
    "graffiti", "digital", "animation", "calligraphy", "artist's book",
    "video", "augmented reality", "tapestry", "mosaic",
]
# 1 つ目の引数は有名な順の content_id。
# 年代不明の作品は、年代が分かる作品の 2/3 以上が範囲外の様式 (Pop Art など) なら外す
FAMOUS_SQL = """
    WITH styles AS (
        SELECT unnest(string_split(style, ', ')) AS style, year FROM artworks WHERE year IS NOT NULL
    ), out_of_range AS (
        SELECT style FROM styles GROUP BY style
        HAVING avg((year NOT BETWEEN 1400 AND 1950)::INT) >= 2 / 3
    ), series AS (
        SELECT artist_name, lower(title) AS title, count(*) AS n FROM artworks GROUP BY ALL
    ), known AS (
        SELECT unnest(ids) AS content_id, generate_subscripts(ids, 1) AS pos
        FROM (SELECT ?::VARCHAR[] AS ids)
    )
    SELECT content_id
    FROM artworks a JOIN known USING (content_id)
        LEFT JOIN series s ON s.artist_name = a.artist_name AND s.title = lower(a.title)
    WHERE NOT list_has_any(string_split(coalesce(style, ''), ', '), ?::VARCHAR[])
        AND NOT list_has_any(string_split(coalesce(genre, ''), ', '), ?::VARCHAR[])
        AND NOT regexp_matches(coalesce(a.title, ''), '\\bdetail\\b', 'i')
        AND CASE WHEN year IS NOT NULL THEN year BETWEEN 1400 AND 1950
            ELSE style IS NOT NULL AND NOT list_has_any(
                string_split(style, ', '), (SELECT coalesce(list(style), []) FROM out_of_range)
            ) END
    QUALIFY coalesce(s.n, 1) < ? OR row_number() OVER (
        PARTITION BY a.artist_name, lower(a.title) ORDER BY pos
    ) <= ?
"""


def content_ids_by_fame(max_p0: float = 1) -> list[str]:
    """判定済みの作品を有名な順（題名ありの p0 が低い順）に返す。"""
    con = metadata_db()
    if con is None:
        return []
    rows = con.execute(
        "SELECT content_id FROM metadata WHERE p0_withinfo <= ? ORDER BY p0_withinfo, content_id",
        [max_p0],
    )
    return [r[0] for r in rows]


def famous_content_ids() -> list[str]:
    known = content_ids_by_fame(FAMOUS_MAX_P0)
    rows = db().execute(
        FAMOUS_SQL,
        [
            known, EASTERN_STYLES, NON_PAINTING_GENRES,
            FAMOUS_SERIES_SIZE, FAMOUS_SERIES_KEEP,
        ],
    ).fetchall()
    return [r[0] for r in rows]


def build_where(
    q: str | None,
    filters: dict[str, str | None],
    year_from: int | None,
    year_to: int | None,
    year_unknown: bool = False,
    painting_only: bool = False,
    famous: bool = False,
) -> tuple[str, list]:
    clauses, params = [], []
    if q and (q := q.strip()):
        clauses.append(
            "(title ILIKE ? OR artist_name ILIKE ? OR artist_name_ja ILIKE ? "
            "OR tags ILIKE ? OR description ILIKE ?)"
        )
        params += [f"%{q}%"] * 5
    for column, value in filters.items():
        if value and (value := value.strip()):
            clauses.append(f"{column} = ?")
            params.append(value)
    if year_from is not None:
        clauses.append("year >= ?")
        params.append(year_from)
    if year_to is not None:
        clauses.append("year <= ?")
        params.append(year_to)
    if year_unknown:
        clauses.append("year IS NULL")
    if painting_only:
        # ジャンル未設定の作品は残す
        clauses.append("NOT list_has_any(string_split(coalesce(genre, ''), ', '), ?::VARCHAR[])")
        params.append([*NON_PAINTING_GENRES, SKETCH_GENRE])
    if famous:
        clauses.append("content_id IN (SELECT unnest(?::VARCHAR[]))")
        params.append(famous_content_ids())
    return ("WHERE " + " AND ".join(clauses)) if clauses else "", params


ArtId = Annotated[int, PathParam(ge=0)]


@app.get("/artworks", response_model=ArtworkList)
def list_artworks(
    q: str | None = None,
    artist_name: str | None = None,
    style: str | None = None,
    genre: str | None = None,
    year_from: int | None = None,
    year_to: int | None = None,
    year_unknown: bool = False,
    painting_only: bool = False,
    famous: bool = False,
    sort: Sort = "id",
    seed: int = 0,
    limit: Annotated[int, Query(ge=1, le=MAX_LIMIT)] = DEFAULT_LIMIT,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> ArtworkList:
    where, params = build_where(
        q,
        {"artist_name": artist_name, "style": style, "genre": genre},
        year_from,
        year_to,
        year_unknown,
        painting_only,
        famous,
    )
    total = db().execute(f"SELECT count(*) FROM artworks {where}", params).fetchone()[0]
    order_params = []
    if sort == "random":
        order_params = [seed]
    elif sort == "famous":
        order_params = [content_ids_by_fame()]
    rows = db().execute(
        f"SELECT content_id, {SUMMARY_COLUMNS} "
        f"FROM artworks {where} ORDER BY {SORTS[sort]} LIMIT ? OFFSET ?",
        params + order_params + [limit, offset],
    ).fetchall()
    marked = bookmarked_content_ids([r[0] for r in rows])
    items = [
        ArtworkSummary(**dict(zip(SUMMARY_FIELDS, r[1:])), bookmarked=r[0] in marked)
        for r in rows
    ]
    return ArtworkList(total=total, limit=limit, offset=offset, items=items)


class FacetValue(BaseModel):
    value: str
    count: int


class ArtistFacetValue(FacetValue):
    name_ja: str | None


class Facets(BaseModel):
    style: list[FacetValue]
    genre: list[FacetValue]
    artist_name: list[ArtistFacetValue]


# 作者不明の作品は artist_name がこの文字になっている
UNKNOWN_ARTIST = "\uffff"


@cache
def load_facets() -> Facets:
    # 索引は読み取り専用なので一度集計すれば使い回せる
    def values(column: str) -> list[FacetValue]:
        rows = db().execute(
            f"SELECT {column}, count(*) AS n FROM artworks "
            f"WHERE {column} IS NOT NULL AND {column} <> ? "
            f"GROUP BY 1 ORDER BY n DESC, 1",
            [UNKNOWN_ARTIST],
        ).fetchall()
        return [FacetValue(value=v, count=n) for v, n in rows]

    names_ja = dict(
        db().execute(
            "SELECT artist_name, min(artist_name_ja) FROM artworks "
            "WHERE artist_name_ja IS NOT NULL GROUP BY 1"
        ).fetchall()
    )
    artists = [
        ArtistFacetValue(value=a.value, count=a.count, name_ja=names_ja.get(a.value))
        for a in values("artist_name")
    ]
    return Facets(style=values("style"), genre=values("genre"), artist_name=artists)


@app.get("/up")
def up() -> dict[str, str]:
    # kamal-proxy のヘルスチェック用。DB には触らない
    return {"status": "ok"}


@app.get("/facets", response_model=Facets)
def get_facets() -> Facets:
    return load_facets()


@app.get("/artworks/{art_id}", response_model=ArtworkDetail)
def get_artwork(art_id: ArtId) -> ArtworkDetail:
    row = db().execute(
        f"SELECT {', '.join(DETAIL_FIELDS)} FROM artworks WHERE id = ?", [art_id]
    ).fetchone()
    if row is None:
        raise HTTPException(404, "artwork not found")
    detail = ArtworkDetail(**dict(zip(DETAIL_FIELDS, row)))
    if detail.content_id is not None:
        detail.bookmarked = bool(bookmarked_content_ids([detail.content_id]))
        detail.fame = load_fame(detail.content_id)
    return detail


@cache
def row_group_starts(file: str) -> tuple[pq.ParquetFile, list[int]]:
    pf = pq.ParquetFile(Path(DATA_DIR) / file)
    starts, n = [], 0
    for i in range(pf.metadata.num_row_groups):
        starts.append(n)
        n += pf.metadata.row_group(i).num_rows
    return pf, starts


@lru_cache(maxsize=ROW_GROUP_CACHE)
def load_row_group(file: str, group: int) -> list[bytes | None]:
    pf, _ = row_group_starts(file)
    table = pf.read_row_group(group, columns=["image"])
    return [v["bytes"] if v else None for v in table.column("image").to_pylist()]


def sniff_mimetype(data: bytes) -> str:
    if data[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    if data[:6] in (b"GIF87a", b"GIF89a"):
        return "image/gif"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return "application/octet-stream"


_group_locks: dict[tuple[str, int], threading.Lock] = {}
_group_locks_guard = threading.Lock()


def group_lock(file: str, group: int) -> threading.Lock:
    with _group_locks_guard:
        return _group_locks.setdefault((file, group), threading.Lock())


@app.get(
    "/artworks/{art_id}/image",
    response_class=Response,
    responses={200: {"content": {"image/*": {}}}, 404: {}},
)
def get_artwork_image(art_id: ArtId) -> Response:
    found = db().execute("SELECT file, row FROM artworks WHERE id = ?", [art_id]).fetchone()
    if found is None:
        raise HTTPException(404, "artwork not found")
    file, row = found
    _, starts = row_group_starts(file)
    group = bisect.bisect_right(starts, row) - 1
    # 同じ行グループを複数スレッドが同時に読み込まないよう直列化する
    with group_lock(file, group):
        images = load_row_group(file, group)
    data = images[row - starts[group]]
    if data is None:
        raise HTTPException(404, "image not found")
    return Response(
        data,
        media_type=sniff_mimetype(data),
        headers={"Cache-Control": "public, max-age=31536000, immutable"},
    )


def thumbs_db() -> sqlite3.Connection | None:
    # サムネイルは任意。ファイルがまだ無ければ None を返し、できた後のリクエストで開く
    if not hasattr(_local, "thumbs"):
        if not THUMBS_PATH.exists():
            return None
        _local.thumbs = sqlite3.connect(
            THUMBS_PATH.resolve().as_uri() + "?mode=ro", uri=True, timeout=10
        )
    return _local.thumbs


@app.get(
    "/artworks/{art_id}/thumb",
    response_class=Response,
    responses={200: {"content": {"image/webp": {}}}, 404: {}},
)
def get_artwork_thumb(art_id: ArtId) -> Response:
    found = db().execute("SELECT content_id FROM artworks WHERE id = ?", [art_id]).fetchone()
    con = thumbs_db()
    row = None
    if found is not None and con is not None:
        try:
            row = con.execute(
                "SELECT data FROM thumbs WHERE content_id = ?", [found[0]]
            ).fetchone()
        except sqlite3.OperationalError:
            # 生成直後でテーブルがまだ無い場合など
            row = None
    if row is None:
        # 後から生成されたときに表示されるよう 404 はキャッシュさせない
        return Response(status_code=404, headers={"Cache-Control": "no-store"})
    # id は索引の作り直しで別の作品を指しうるので immutable にはしない
    return Response(row[0], media_type="image/webp", headers={"Cache-Control": "public, max-age=86400"})


# ---- ブックマーク (YouTube のプレイリストのようなリスト) ----

ListName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
ListDescription = Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)]
ListId = Annotated[int, PathParam(ge=1)]


class BookmarkList(BaseModel):
    id: int
    name: str
    description: str
    # 索引に今ある作品だけを数える
    count: int
    # 一番新しく追加した作品の id (一覧の表紙用)。空なら None
    cover_id: int | None
    created_at: str
    updated_at: str


class BookmarkListCreate(BaseModel):
    name: ListName
    description: ListDescription = ""


class BookmarkListUpdate(BaseModel):
    name: ListName | None = None
    description: ListDescription | None = None


class ArtworkListMembership(BaseModel):
    id: int
    name: str
    contains: bool


def resolve_ids(content_ids: list[str]) -> dict[str, int]:
    """content_id から索引の今の id を引く。索引から消えた作品は含まれない。"""
    if not content_ids:
        return {}
    rows = db().execute(
        "SELECT content_id, id FROM artworks WHERE content_id IN (SELECT unnest(?::VARCHAR[]))",
        [content_ids],
    ).fetchall()
    return dict(rows)


def content_id_of(art_id: int) -> str:
    found = db().execute("SELECT content_id FROM artworks WHERE id = ?", [art_id]).fetchone()
    if found is None or found[0] is None:
        raise HTTPException(404, "artwork not found")
    return found[0]


def list_items(list_id: int | None = None) -> list[tuple[int, str]]:
    """(list_id, content_id) を追加の新しい順に返す。"""
    where, params = ("WHERE list_id = ?", [list_id]) if list_id is not None else ("", [])
    return app_db().execute(
        f"SELECT list_id, content_id FROM list_items {where} ORDER BY added_at DESC, rowid DESC",
        params,
    ).fetchall()


def load_lists(list_id: int | None = None) -> list[BookmarkList]:
    where, params = ("WHERE id = ?", [list_id]) if list_id is not None else ("", [])
    rows = app_db().execute(
        f"SELECT id, name, description, created_at, updated_at FROM lists {where} "
        "ORDER BY updated_at DESC, id DESC",
        params,
    ).fetchall()
    items = list_items(list_id)
    ids = resolve_ids(sorted({c for _, c in items}))
    counts: dict[int, int] = {}
    covers: dict[int, int] = {}
    for lid, content_id in items:
        if content_id not in ids:
            continue
        counts[lid] = counts.get(lid, 0) + 1
        covers.setdefault(lid, ids[content_id])
    return [
        BookmarkList(
            id=lid, name=name, description=desc, count=counts.get(lid, 0),
            cover_id=covers.get(lid), created_at=created, updated_at=updated,
        )
        for lid, name, desc, created, updated in rows
    ]


def get_list_or_404(list_id: int) -> BookmarkList:
    found = load_lists(list_id)
    if not found:
        raise HTTPException(404, "list not found")
    return found[0]


def touch_list(list_id: int) -> None:
    app_db().execute(
        "UPDATE lists SET updated_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now') WHERE id = ?",
        [list_id],
    )


@app.get("/lists", response_model=list[BookmarkList])
def get_lists() -> list[BookmarkList]:
    return load_lists()


@app.post("/lists", response_model=BookmarkList, status_code=201)
def create_list(body: BookmarkListCreate) -> BookmarkList:
    con = app_db()
    with con:
        cur = con.execute(
            "INSERT INTO lists (name, description) VALUES (?, ?)", [body.name, body.description]
        )
    return get_list_or_404(cur.lastrowid)


@app.get("/lists/{list_id}", response_model=BookmarkList)
def get_list(list_id: ListId) -> BookmarkList:
    return get_list_or_404(list_id)


@app.patch("/lists/{list_id}", response_model=BookmarkList)
def update_list(list_id: ListId, body: BookmarkListUpdate) -> BookmarkList:
    get_list_or_404(list_id)
    con = app_db()
    with con:
        if body.name is not None:
            con.execute("UPDATE lists SET name = ? WHERE id = ?", [body.name, list_id])
        if body.description is not None:
            con.execute("UPDATE lists SET description = ? WHERE id = ?", [body.description, list_id])
        touch_list(list_id)
    return get_list_or_404(list_id)


@app.delete("/lists/{list_id}", status_code=204)
def delete_list(list_id: ListId) -> Response:
    con = app_db()
    with con:
        cur = con.execute("DELETE FROM lists WHERE id = ?", [list_id])
    if cur.rowcount == 0:
        raise HTTPException(404, "list not found")
    return Response(status_code=204)


@app.get("/lists/{list_id}/items", response_model=ArtworkList)
def get_list_items(
    list_id: ListId,
    limit: Annotated[int, Query(ge=1, le=MAX_LIMIT)] = DEFAULT_LIMIT,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> ArtworkList:
    get_list_or_404(list_id)
    content_ids = [c for _, c in list_items(list_id)]
    if not content_ids:
        return ArtworkList(total=0, limit=limit, offset=offset, items=[])
    rows = db().execute(
        f"SELECT content_id, {SUMMARY_COLUMNS} FROM artworks "
        "WHERE content_id IN (SELECT unnest(?::VARCHAR[]))",
        [content_ids],
    ).fetchall()
    by_content_id = {r[0]: r[1:] for r in rows}
    # 索引から消えた作品は件数にも数えない
    present = [by_content_id[c] for c in content_ids if c in by_content_id]
    items = [
        ArtworkSummary(**dict(zip(SUMMARY_FIELDS, r)), bookmarked=True)
        for r in present[offset : offset + limit]
    ]
    return ArtworkList(total=len(present), limit=limit, offset=offset, items=items)


@app.put("/lists/{list_id}/items/{art_id}", status_code=204)
def add_list_item(list_id: ListId, art_id: ArtId) -> Response:
    get_list_or_404(list_id)
    content_id = content_id_of(art_id)
    con = app_db()
    with con:
        # 追加済みなら何もしない (追加日時も変えない)
        cur = con.execute(
            "INSERT OR IGNORE INTO list_items (list_id, content_id) VALUES (?, ?)",
            [list_id, content_id],
        )
        if cur.rowcount:
            touch_list(list_id)
    return Response(status_code=204)


@app.delete("/lists/{list_id}/items/{art_id}", status_code=204)
def remove_list_item(list_id: ListId, art_id: ArtId) -> Response:
    get_list_or_404(list_id)
    content_id = content_id_of(art_id)
    con = app_db()
    with con:
        cur = con.execute(
            "DELETE FROM list_items WHERE list_id = ? AND content_id = ?", [list_id, content_id]
        )
        if cur.rowcount:
            touch_list(list_id)
    return Response(status_code=204)


@app.get("/artworks/{art_id}/lists", response_model=list[ArtworkListMembership])
def get_artwork_lists(art_id: ArtId) -> list[ArtworkListMembership]:
    """保存先を選ぶ画面用に、全リストとその作品が入っているかを返す。"""
    content_id = content_id_of(art_id)
    rows = app_db().execute(
        "SELECT l.id, l.name, i.content_id IS NOT NULL FROM lists l "
        "LEFT JOIN list_items i ON i.list_id = l.id AND i.content_id = ? "
        "ORDER BY l.updated_at DESC, l.id DESC",
        [content_id],
    ).fetchall()
    return [ArtworkListMembership(id=i, name=n, contains=bool(c)) for i, n, c in rows]
