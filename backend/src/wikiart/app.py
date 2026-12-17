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
from pydantic import BaseModel

from wikiart.config import (
    DATA_DIR,
    DEFAULT_LIMIT,
    INDEX_PATH,
    MAX_LIMIT,
    ROW_GROUP_CACHE,
    THUMBS_PATH,
)

app = FastAPI(title="WikiArt API")
# 個人用の閲覧フロントから別ポートで叩くため全オリジンを許可する
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["GET"])

_con = duckdb.connect(str(INDEX_PATH), read_only=True)
_local = threading.local()


def db() -> duckdb.DuckDBPyConnection:
    # DuckDB の接続はスレッド間で共有できないのでスレッドごとに cursor を持つ。
    # エンドポイントは同期関数 (def) にしてスレッドプールで実行させる
    if not hasattr(_local, "cur"):
        _local.cur = _con.cursor()
    return _local.cur


Sort = Literal["id", "year", "year_desc", "random"]

SORTS: dict[str, str] = {
    "id": "id",
    "year": "year NULLS LAST, id",
    "year_desc": "year DESC NULLS LAST, id",
    "random": "hash(id + ?), id",
}


class ArtworkSummary(BaseModel):
    id: int
    title: str | None
    artist_name: str | None
    year: str | None
    width: int | None
    height: int | None


class ArtworkList(BaseModel):
    total: int
    limit: int
    offset: int
    items: list[ArtworkSummary]


class ArtworkDetail(BaseModel):
    id: int
    title: str | None
    artist_name: str | None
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


DETAIL_FIELDS = list(ArtworkDetail.model_fields)


def build_where(
    q: str | None,
    filters: dict[str, str | None],
    year_from: int | None,
    year_to: int | None,
) -> tuple[str, list]:
    clauses, params = [], []
    if q and (q := q.strip()):
        clauses.append(
            "(title ILIKE ? OR artist_name ILIKE ? OR tags ILIKE ? OR description ILIKE ?)"
        )
        params += [f"%{q}%"] * 4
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
    sort: Sort = "id",
    seed: int = 0,
    limit: Annotated[int, Query(ge=1, le=MAX_LIMIT)] = DEFAULT_LIMIT,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> ArtworkList:
    where, params = build_where(
        q, {"artist_name": artist_name, "style": style, "genre": genre}, year_from, year_to
    )
    total = db().execute(f"SELECT count(*) FROM artworks {where}", params).fetchone()[0]
    order_params = [seed] if sort == "random" else []
    rows = db().execute(
        "SELECT id, title, artist_name, year_as_string, width, height "
        f"FROM artworks {where} ORDER BY {SORTS[sort]} LIMIT ? OFFSET ?",
        params + order_params + [limit, offset],
    ).fetchall()
    items = [ArtworkSummary(**dict(zip(ArtworkSummary.model_fields, r))) for r in rows]
    return ArtworkList(total=total, limit=limit, offset=offset, items=items)


class FacetValue(BaseModel):
    value: str
    count: int


class Facets(BaseModel):
    style: list[FacetValue]
    genre: list[FacetValue]
    artist_name: list[FacetValue]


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

    return Facets(style=values("style"), genre=values("genre"), artist_name=values("artist_name"))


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
    return ArtworkDetail(**dict(zip(DETAIL_FIELDS, row)))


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
