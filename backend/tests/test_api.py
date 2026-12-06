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
        "year": "1889", "width": 100, "height": 200,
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
    res = client.get("/artworks", params={"artist_name": "Vincent van Gogh"})
    assert res.json()["total"] == 2
    assert titles(client.get("/artworks", params={"style": "Impressionism"})) == ["Water Lilies"]
    assert client.get("/artworks", params={"genre": "landscape"}).json()["total"] == 2
    res = client.get("/artworks", params={"year_from": 1889, "year_to": 1906})
    assert titles(res) == ["Starry Night", "Water Lilies"]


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


def test_detail(client):
    res = client.get("/artworks/2")
    assert res.status_code == 200
    body = res.json()
    assert body["id"] == 2
    assert body["title"] == "Water Lilies"
    assert body["completion_year"] == "1906"
    assert body["artwork_url"] == "https://example.com/2"
    assert body["row"] == 2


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
        {"value": "still life", "count": 1},
    ]
    assert body["artist_name"][0] == {"value": "Vincent van Gogh", "count": 2}


def test_cors(client):
    res = client.get("/facets", headers={"Origin": "http://localhost:5173"})
    assert res.headers["access-control-allow-origin"] == "*"


def test_up(client):
    res = client.get("/up")
    assert res.status_code == 200
    assert res.json() == {"status": "ok"}
