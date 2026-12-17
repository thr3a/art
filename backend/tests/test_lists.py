import pytest


@pytest.fixture
def lists(client):
    """テストごとにリストを空にする (client はセッション共有なので)。"""
    from wikiart.appdb import app_db

    yield
    con = app_db()
    with con:
        con.execute("DELETE FROM list_items")
        con.execute("DELETE FROM lists")


def create(client, name: str, description: str = "") -> dict:
    res = client.post("/lists", json={"name": name, "description": description})
    assert res.status_code == 201
    return res.json()


def item_ids(client, list_id: int, **params) -> list[int]:
    return [i["id"] for i in client.get(f"/lists/{list_id}/items", params=params).json()["items"]]


def test_create_and_get(client, lists):
    body = create(client, "  風景画  ", "お気に入り")
    assert body["name"] == "風景画"
    assert body["description"] == "お気に入り"
    assert body["count"] == 0
    assert body["cover_id"] is None
    assert client.get(f"/lists/{body['id']}").json() == body
    assert client.get("/lists").json() == [body]


def test_create_validation(client, lists):
    assert client.post("/lists", json={"name": "   "}).status_code == 422
    assert client.post("/lists", json={"name": "x" * 101}).status_code == 422
    assert client.post("/lists", json={}).status_code == 422


def test_update(client, lists):
    lst = create(client, "a", "desc")
    res = client.patch(f"/lists/{lst['id']}", json={"name": "b"})
    assert res.status_code == 200
    assert res.json()["name"] == "b"
    assert res.json()["description"] == "desc"
    res = client.patch(f"/lists/{lst['id']}", json={"description": ""})
    assert res.json()["description"] == ""
    assert client.patch("/lists/999", json={"name": "c"}).status_code == 404


def test_add_remove_items(client, lists):
    lst = create(client, "a")
    lid = lst["id"]
    for art_id in (0, 2, 1):
        assert client.put(f"/lists/{lid}/items/{art_id}").status_code == 204
    # 追加済みを再追加しても順番は変わらない
    assert client.put(f"/lists/{lid}/items/0").status_code == 204
    assert item_ids(client, lid) == [1, 2, 0]
    assert item_ids(client, lid, limit=1, offset=1) == [2]
    body = client.get(f"/lists/{lid}").json()
    assert body["count"] == 3
    assert body["cover_id"] == 1

    assert client.delete(f"/lists/{lid}/items/2").status_code == 204
    assert item_ids(client, lid) == [1, 0]
    # 入っていない作品を外しても成功する
    assert client.delete(f"/lists/{lid}/items/2").status_code == 204


def test_item_not_found(client, lists):
    lid = create(client, "a")["id"]
    assert client.put(f"/lists/{lid}/items/999").status_code == 404
    assert client.put("/lists/999/items/0").status_code == 404
    assert client.get("/lists/999/items").status_code == 404


def test_artwork_in_multiple_lists(client, lists):
    a = create(client, "a")["id"]
    b = create(client, "b")["id"]
    client.put(f"/lists/{a}/items/0")
    client.put(f"/lists/{b}/items/0")
    memberships = {m["id"]: m for m in client.get("/artworks/0/lists").json()}
    assert memberships[a]["contains"] and memberships[b]["contains"]
    client.delete(f"/lists/{a}/items/0")
    memberships = {m["id"]: m for m in client.get("/artworks/0/lists").json()}
    assert not memberships[a]["contains"] and memberships[b]["contains"]
    assert client.get("/artworks/999/lists").status_code == 404


def test_bookmarked_flag(client, lists):
    lid = create(client, "a")["id"]
    client.put(f"/lists/{lid}/items/1")
    flags = {i["id"]: i["bookmarked"] for i in client.get("/artworks").json()["items"]}
    assert flags == {0: False, 1: True, 2: False, 3: False}
    assert client.get("/artworks/1").json()["bookmarked"] is True
    assert client.get("/artworks/0").json()["bookmarked"] is False
    assert all(i["bookmarked"] for i in client.get(f"/lists/{lid}/items").json()["items"])


def test_missing_artwork_is_hidden(client, lists):
    from wikiart.appdb import app_db

    lid = create(client, "a")["id"]
    client.put(f"/lists/{lid}/items/0")
    # parquet の更新で索引から消えた作品を模す
    con = app_db()
    with con:
        con.execute(
            "INSERT INTO list_items (list_id, content_id, added_at) VALUES (?, 'gone', '9999')",
            [lid],
        )
    body = client.get(f"/lists/{lid}/items").json()
    assert body["total"] == 1
    assert [i["id"] for i in body["items"]] == [0]
    lst = client.get(f"/lists/{lid}").json()
    assert lst["count"] == 1
    assert lst["cover_id"] == 0
    # データ自体は残す
    assert con.execute("SELECT count(*) FROM list_items WHERE content_id = 'gone'").fetchone()[0] == 1


def test_delete_list_cascades(client, lists):
    from wikiart.appdb import app_db

    lid = create(client, "a")["id"]
    client.put(f"/lists/{lid}/items/0")
    assert client.delete(f"/lists/{lid}").status_code == 204
    assert client.get(f"/lists/{lid}").status_code == 404
    assert client.delete(f"/lists/{lid}").status_code == 404
    assert app_db().execute("SELECT count(*) FROM list_items").fetchone()[0] == 0
    assert client.get("/artworks/0").json()["bookmarked"] is False
