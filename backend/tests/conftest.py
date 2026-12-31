"""小さな parquet と索引・サムネイルを一時ディレクトリに作り、それを使う TestClient を用意する。"""

import io
import os
import sqlite3
import tempfile
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import pytest
from PIL import Image



def _encode(fmt: str, size: tuple[int, int], mode: str) -> bytes:
    out = io.BytesIO()
    Image.new(mode, size, "red").save(out, fmt)
    return out.getvalue()


# サムネイル生成で縮小・透過の扱いを確かめられるよう、本物の画像にする
JPEG = _encode("JPEG", (800, 600), "RGB")
PNG = _encode("PNG", (300, 500), "RGBA")
BROKEN = b"\xff\xd8\xff\xe0" + b"not-a-jpeg"

STR_COLUMNS = [
    "content_id", "title", "artist_name", "completion_year", "year_as_string",
    "style", "genre", "period", "material", "technique", "location", "series",
    "size_x", "size_y", "diameter", "tags", "description", "artist_slug",
    "artwork_slug", "artwork_url", "source_image_url",
]

ARTWORKS = [
    # (title, artist, year, style, genre, tags, image)
    ("Starry Night", "Vincent van Gogh", "1889", "Post-Impressionism", "landscape", "night,stars", JPEG),
    ("Sunflowers", "Vincent van Gogh", "1888", "Post-Impressionism", "still life", "flowers", PNG),
    ("Water Lilies", "Claude Monet", "1906", "Impressionism", "landscape", "water", JPEG),
    ("Untitled", "Unknown", None, None, "portrait, sketch and study", None, None),
]


def _write_parquet(path: Path) -> None:
    rows = []
    for i, (title, artist, year, style, genre, tags, image) in enumerate(ARTWORKS):
        row = {c: None for c in STR_COLUMNS}
        row.update(
            content_id=str(1000 + i), title=title, artist_name=artist,
            completion_year=year, year_as_string=year, style=style, genre=genre,
            tags=tags, artwork_url=f"https://example.com/{i}",
        )
        row["width"], row["height"] = 100 + i, 200 + i
        row["image"] = {"bytes": image, "path": None} if image else None
        rows.append(row)
    schema = pa.schema(
        [(c, pa.string()) for c in STR_COLUMNS]
        + [("width", pa.int32()), ("height", pa.int32()),
           ("image", pa.struct([("bytes", pa.binary()), ("path", pa.string())]))]
    )
    # 行グループ境界をまたぐ参照も試すため 2 行ずつに分ける
    pq.write_table(pa.Table.from_pylist(rows, schema=schema), path, row_group_size=2)


_tmp = tempfile.TemporaryDirectory()
_data_dir = Path(_tmp.name) / "data"
_data_dir.mkdir()
_write_parquet(_data_dir / "train-00000-of-00001.parquet")
os.environ["WIKIART_DATA_DIR"] = str(_data_dir)
os.environ["WIKIART_INDEX"] = str(Path(_tmp.name) / "index.duckdb")
os.environ["WIKIART_THUMBS"] = str(Path(_tmp.name) / "thumbs.sqlite")
os.environ["WIKIART_APP_DB"] = str(Path(_tmp.name) / "app.sqlite")
os.environ["WIKIART_METADATA"] = str(Path(_tmp.name) / "metadata.sqlite")

# 本番は mise run migrate で作るテーブルを、同じ定義から作る
for _name in ("app", "thumbs", "metadata"):
    _con = sqlite3.connect(Path(_tmp.name) / f"{_name}.sqlite")
    _con.executescript((Path(__file__).parents[1] / "schema" / f"{_name}.sql").read_text())
    _con.close()

# 先頭の作品は判定済みで日本語の作者名あり、2 件目は作者名を補完しただけ、残りは行なし
with sqlite3.connect(Path(_tmp.name) / "metadata.sqlite") as _con:
    _con.execute(
        "INSERT INTO metadata (content_id, score_withinfo, p0_withinfo, p1_withinfo, p2_withinfo, "
        "score, p0, p1, p2, artist_name_ja) VALUES ('1000', 1.6116, 0.0667, 0.255, 0.6783, "
        "0.1308, 0.8885, 0.0922, 0.0193, 'フィンセント・ファン・ゴッホ')"
    )
    _con.execute("INSERT INTO metadata (content_id, artist_name) VALUES ('1001', 'Someone')")
_con.close()


@pytest.fixture(scope="session")
def client():
    from fastapi.testclient import TestClient

    from wikiart.build_index import build
    from wikiart.build_thumbs import build as build_thumbs
    from wikiart.config import DATA_DIR, INDEX_PATH, METADATA_PATH, THUMB_SIZE, THUMBS_PATH

    build(DATA_DIR, INDEX_PATH, METADATA_PATH)
    build_thumbs(DATA_DIR, THUMBS_PATH, THUMB_SIZE, workers=1)
    from wikiart.app import app

    with TestClient(app) as c:
        yield c
