import bisect
import threading
from functools import cache, lru_cache
from pathlib import Path

import duckdb
import pyarrow.parquet as pq
from flask import Flask, Response, abort, render_template, request

from wikiart.config import DATA_DIR, INDEX_PATH, PER_PAGE, ROW_GROUP_CACHE

app = Flask(__name__)


@app.template_filter("combine")
def combine(d: dict, **overrides) -> dict:
    return {**d, **overrides}


_con = duckdb.connect(str(INDEX_PATH), read_only=True)
_local = threading.local()


def db() -> duckdb.DuckDBPyConnection:
    # DuckDB の接続はスレッド間で共有できないのでスレッドごとに cursor を持つ
    if not hasattr(_local, "cur"):
        _local.cur = _con.cursor()
    return _local.cur


SORTS = {
    "id": "id",
    "year": "year NULLS LAST, id",
    "year_desc": "year DESC NULLS LAST, id",
    "random": "hash(id + ?), id",
}

DETAIL_FIELDS = [
    "title", "artist_name", "completion_year", "year_as_string", "style", "genre",
    "period", "material", "technique", "location", "series", "size_x", "size_y",
    "diameter", "width", "height", "tags", "description", "content_id",
    "artist_slug", "artwork_slug", "file", "row",
]


@cache
def facet(column: str) -> list[tuple[str, int]]:
    assert column in ("style", "genre", "artist_name")
    return db().execute(
        f"SELECT {column}, count(*) c FROM artworks WHERE {column} IS NOT NULL "
        "GROUP BY 1 ORDER BY c DESC, 1"
    ).fetchall()


def build_where(args) -> tuple[str, list]:
    clauses, params = [], []
    if q := args.get("q", "").strip():
        clauses.append(
            "(title ILIKE ? OR artist_name ILIKE ? OR tags ILIKE ? OR description ILIKE ?)"
        )
        params += [f"%{q}%"] * 4
    for column in ("artist_name", "style", "genre"):
        if value := args.get(column, "").strip():
            clauses.append(f"{column} = ?")
            params.append(value)
    if year_from := args.get("year_from", type=int):
        clauses.append("year >= ?")
        params.append(year_from)
    if year_to := args.get("year_to", type=int):
        clauses.append("year <= ?")
        params.append(year_to)
    return ("WHERE " + " AND ".join(clauses)) if clauses else "", params


@app.get("/")
def index():
    where, params = build_where(request.args)
    sort = request.args.get("sort", "id")
    if sort not in SORTS:
        sort = "id"
    seed = request.args.get("seed", type=int) or 0
    page = max(request.args.get("page", 1, type=int), 1)

    total = db().execute(f"SELECT count(*) FROM artworks {where}", params).fetchone()[0]
    order_params = [seed] if sort == "random" else []
    rows = db().execute(
        f"SELECT id, title, artist_name, year_as_string, width, height FROM artworks {where} "
        f"ORDER BY {SORTS[sort]} LIMIT ? OFFSET ?",
        params + order_params + [PER_PAGE, (page - 1) * PER_PAGE],
    ).fetchall()
    items = [
        dict(zip(("id", "title", "artist_name", "year", "width", "height"), r)) for r in rows
    ]
    last_page = max((total + PER_PAGE - 1) // PER_PAGE, 1)
    return render_template(
        "index.html",
        items=items,
        total=total,
        page=page,
        last_page=last_page,
        sort=sort,
        seed=seed,
        args=request.args,
        styles=facet("style"),
        genres=facet("genre"),
        artists=facet("artist_name"),
    )


@app.get("/art/<int:art_id>")
def detail(art_id: int):
    cur = db().execute(f"SELECT {', '.join(DETAIL_FIELDS)}, artwork_url, source_image_url "
                       "FROM artworks WHERE id = ?", [art_id])
    row = cur.fetchone()
    if row is None:
        abort(404)
    art = dict(zip([d[0] for d in cur.description], row))
    return render_template(
        "detail.html",
        art_id=art_id,
        art=art,
        fields=DETAIL_FIELDS,
        back=request.args.get("back", "/"),
    )


@cache
def row_group_starts(file: str) -> tuple[pq.ParquetFile, list[int]]:
    pf = pq.ParquetFile(Path(DATA_DIR) / file)
    starts, n = [], 0
    for i in range(pf.metadata.num_row_groups):
        starts.append(n)
        n += pf.metadata.row_group(i).num_rows
    return pf, starts


@lru_cache(maxsize=ROW_GROUP_CACHE)
def load_row_group(file: str, group: int) -> list[bytes]:
    pf, _ = row_group_starts(file)
    table = pf.read_row_group(group, columns=["image"])
    return [v["bytes"] for v in table.column("image").to_pylist()]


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


@app.get("/image/<int:art_id>")
def image(art_id: int):
    found = db().execute("SELECT file, row FROM artworks WHERE id = ?", [art_id]).fetchone()
    if found is None:
        abort(404)
    file, row = found
    _, starts = row_group_starts(file)
    group = bisect.bisect_right(starts, row) - 1
    # 同じ行グループを複数スレッドが同時に読み込まないよう直列化する
    with group_lock(file, group):
        images = load_row_group(file, group)
    data = images[row - starts[group]]
    if data is None:
        abort(404)
    return Response(
        data,
        mimetype=sniff_mimetype(data),
        headers={"Cache-Control": "public, max-age=31536000, immutable"},
    )
