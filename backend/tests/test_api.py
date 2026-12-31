from tests.conftest import JPEG, PNG


def titles(res) -> list[str]:
    return [item["title"] for item in res.json()["items"]]


def test_list_default(client):
    res = client.get("/artworks")
    assert res.status_code == 200
    body = res.json()
    assert body["total"] == 4
    assert body["limit"] == 60
    assert body["offset"] == 0
    assert body["items"][0] == {
        "id": 0, "title": "Starry Night", "artist_name": "Vincent van Gogh",
        "artist_name_ja": "フィンセント・ファン・ゴッホ",
        "year": "1889", "width": 100, "height": 200, "bookmarked": False,
    }


def test_list_limit_offset(client):
    body = client.get("/artworks", params={"limit": 2, "offset": 1}).json()
    assert body["total"] == 4
    assert [i["id"] for i in body["items"]] == [1, 2]


def test_list_limit_bounds(client):
    assert client.get("/artworks", params={"limit": 100}).status_code == 200
    assert client.get("/artworks", params={"limit": 101}).status_code == 422
    assert client.get("/artworks", params={"limit": 0}).status_code == 422
    assert client.get("/artworks", params={"offset": -1}).status_code == 422


def test_list_filters(client):
    assert titles(client.get("/artworks", params={"q": "night"})) == ["Starry Night"]
    assert titles(client.get("/artworks", params={"q": "FLOWERS"})) == ["Sunflowers"]
    assert titles(client.get("/artworks", params={"q": "ゴッホ"})) == ["Starry Night"]
    res = client.get("/artworks", params={"artist_name": "Vincent van Gogh"})
    assert res.json()["total"] == 2
    assert titles(client.get("/artworks", params={"style": "Impressionism"})) == ["Water Lilies"]
    assert client.get("/artworks", params={"genre": "landscape"}).json()["total"] == 2
    res = client.get("/artworks", params={"year_from": 1889, "year_to": 1906})
    assert titles(res) == ["Starry Night", "Water Lilies"]
    assert titles(client.get("/artworks", params={"year_unknown": True})) == ["Untitled"]


def test_list_painting_only(client, monkeypatch):
    from wikiart import app

    assert client.get("/artworks").json()["total"] == 4
    res = client.get("/artworks", params={"painting_only": True})
    # genre に "sketch and study" を含む作品 (複数ジャンルの一つでも) を外す
    assert titles(res) == ["Starry Night", "Sunflowers", "Water Lilies"]
    res = client.get("/artworks", params={"painting_only": True, "genre": "landscape"})
    assert res.json()["total"] == 2
    # NON_PAINTING_GENRES の作品も外し、そのジャンルを指定しても 0 件のまま
    monkeypatch.setattr(app, "NON_PAINTING_GENRES", ["landscape"])
    assert titles(client.get("/artworks", params={"painting_only": True})) == ["Sunflowers"]
    res = client.get("/artworks", params={"painting_only": True, "genre": "landscape"})
    assert res.json()["total"] == 0


def test_list_famous(client, monkeypatch):
    from wikiart import app

    # 判定済みなのは Starry Night (p0_withinfo = 0.0667) だけ
    assert client.get("/artworks", params={"famous": True}).json()["total"] == 0
    monkeypatch.setattr(app, "FAMOUS_MAX_P0", 0.07)
    assert titles(client.get("/artworks", params={"famous": True})) == ["Starry Night"]
    res = client.get("/artworks", params={"famous": True, "genre": "still life"})
    assert res.json()["total"] == 0
    # 連作扱いになっても KEEP 件までは残る
    monkeypatch.setattr(app, "FAMOUS_SERIES_SIZE", 1)
    assert client.get("/artworks", params={"famous": True}).json()["total"] == 1
    monkeypatch.setattr(app, "FAMOUS_SERIES_KEEP", 0)
    assert client.get("/artworks", params={"famous": True}).json()["total"] == 0
    monkeypatch.undo()
    monkeypatch.setattr(app, "FAMOUS_MAX_P0", 0.07)
    monkeypatch.setattr(app, "NON_PAINTING_GENRES", ["landscape"])
    assert client.get("/artworks", params={"famous": True}).json()["total"] == 0


def test_list_sort(client):
    assert titles(client.get("/artworks", params={"sort": "year"})) == [
        "Sunflowers", "Starry Night", "Water Lilies", "Untitled",
    ]
    assert titles(client.get("/artworks", params={"sort": "year_desc"})) == [
        "Water Lilies", "Starry Night", "Sunflowers", "Untitled",
    ]
    a = client.get("/artworks", params={"sort": "random", "seed": 42}).json()["items"]
    b = client.get("/artworks", params={"sort": "random", "seed": 42}).json()["items"]
    assert a == b and len(a) == 4
    assert client.get("/artworks", params={"sort": "bogus"}).status_code == 422


def test_list_sort_famous(client, monkeypatch):
    from wikiart import app

    # 判定済みの Starry Night が先頭、未判定は id 順で後ろ
    assert titles(client.get("/artworks", params={"sort": "famous"})) == [
        "Starry Night", "Sunflowers", "Water Lilies", "Untitled",
    ]
    monkeypatch.setattr(app, "content_ids_by_fame", lambda *_: ["1002", "gone", "1000"])
    assert titles(client.get("/artworks", params={"sort": "famous"})) == [
        "Water Lilies", "Starry Night", "Sunflowers", "Untitled",
    ]
    # 絞り込みやページ送りと併用できる
    params = {"sort": "famous", "genre": "landscape", "limit": 1, "offset": 1}
    assert titles(client.get("/artworks", params=params)) == ["Starry Night"]


def test_detail(client):
    res = client.get("/artworks/2")
    assert res.status_code == 200
    body = res.json()
    assert body["id"] == 2
    assert body["title"] == "Water Lilies"
    assert body["artist_name_ja"] is None
    assert body["completion_year"] == "1906"
    assert body["artwork_url"] == "https://example.com/2"
    assert body["row"] == 2


def test_detail_fame(client):
    assert client.get("/artworks/0").json()["fame"] == {
        "withinfo": {"score": 1.6116, "p0": 0.0667, "p1": 0.255, "p2": 0.6783},
        "image_only": {"score": 0.1308, "p0": 0.8885, "p1": 0.0922, "p2": 0.0193},
    }
    # 作者名だけの行と、行が無い作品はどちらも未判定
    assert client.get("/artworks/1").json()["fame"] is None
    assert client.get("/artworks/2").json()["fame"] is None


def test_detail_not_found(client):
    assert client.get("/artworks/999").status_code == 404


def test_image(client):
    res = client.get("/artworks/0/image")
    assert res.status_code == 200
    assert res.headers["content-type"] == "image/jpeg"
    assert res.content == JPEG
    assert "immutable" in res.headers["cache-control"]
    res = client.get("/artworks/1/image")
    assert res.headers["content-type"] == "image/png"
    assert res.content == PNG
    # 2 つ目の行グループから読む
    assert client.get("/artworks/2/image").content == JPEG


def test_image_not_found(client):
    assert client.get("/artworks/3/image").status_code == 404
    assert client.get("/artworks/999/image").status_code == 404


def test_facets(client):
    res = client.get("/facets")
    assert res.status_code == 200
    body = res.json()
    assert body["style"] == [
        {"value": "Post-Impressionism", "count": 2},
        {"value": "Impressionism", "count": 1},
    ]
    assert body["genre"] == [
        {"value": "landscape", "count": 2},
        {"value": "portrait, sketch and study", "count": 1},
        {"value": "still life", "count": 1},
    ]
    assert body["artist_name"][0] == {
        "value": "Vincent van Gogh", "count": 2, "name_ja": "フィンセント・ファン・ゴッホ",
    }
    assert body["artist_name"][1]["name_ja"] is None


def test_cors(client):
    res = client.get("/facets", headers={"Origin": "http://localhost:5173"})
    assert res.headers["access-control-allow-origin"] == "*"


def test_cors_preflight_for_writes(client):
    for method in ("POST", "PATCH", "PUT", "DELETE"):
        res = client.options(
            "/lists/1",
            headers={
                "Origin": "http://localhost:5173",
                "Access-Control-Request-Method": method,
                "Access-Control-Request-Headers": "content-type",
            },
        )
        assert res.status_code == 200, method


def test_up(client):
    res = client.get("/up")
    assert res.status_code == 200
    assert res.json() == {"status": "ok"}


def test_thumb(client):
    import io

    from PIL import Image

    res = client.get("/artworks/0/thumb")
    assert res.status_code == 200
    assert res.headers["content-type"] == "image/webp"
    with Image.open(io.BytesIO(res.content)) as img:
        assert img.format == "WEBP"
        assert img.size == (400, 300)
    with Image.open(io.BytesIO(client.get("/artworks/1/thumb").content)) as img:
        assert img.size == (240, 400)


def test_thumb_not_found(client):
    # 画像の無い作品と存在しない作品
    for path in ("/artworks/3/thumb", "/artworks/999/thumb"):
        res = client.get(path)
        assert res.status_code == 404
        assert res.headers["cache-control"] == "no-store"


def test_build_thumbs_incremental(client, capsys):
    from wikiart.build_thumbs import build
    from wikiart.config import DATA_DIR, THUMB_SIZE, THUMBS_PATH

    build(DATA_DIR, THUMBS_PATH, THUMB_SIZE, workers=1)
    assert "4 done or skipped, 0 to make" in capsys.readouterr().out


def test_make_thumb_broken():
    import pytest

    from tests.conftest import BROKEN
    from wikiart.build_thumbs import make_thumb

    with pytest.raises(Exception):
        make_thumb(BROKEN, 400)
