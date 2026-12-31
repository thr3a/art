"""書き捨て: 作者名の補完結果を目で確かめるページ (/artist-fill-check)。

不要になったら、このファイルと app.py の artist_fill_check の 2 行を消す。
"""

import json
import sqlite3
import unicodedata
from difflib import SequenceMatcher
from html import escape

import duckdb
from fastapi import APIRouter
from fastapi.responses import HTMLResponse

from wikiart.config import ARTISTS_PATH, INDEX_PATH, METADATA_PATH
from wikiart.fill_artist_names import name_from_slug

router = APIRouter()

THUMBS_PER_ARTIST = 6
# 上にあるものほど先に確認したい
KINDS = {
    "missing": "未補完",
    "differ": "slug と違う",
    "slug": "slug から復元",
    "notation": "表記だけ違う",
    "same": "slug と一致",
}
# NFKD で分解されない文字
LETTERS = str.maketrans({"ł": "l", "ø": "o", "đ": "d", "ı": "i", "æ": "ae", "œ": "oe"})


def fold(name: str) -> str:
    """大文字小文字・アクセント・記号・空白の違いを無視して比べるための形。"""
    decomposed = unicodedata.normalize("NFKD", name.casefold().translate(LETTERS))
    return "".join(c for c in decomposed if c.isalnum())


def load_rows() -> list[dict]:
    listed = {a["url"] for a in json.loads(ARTISTS_PATH.read_text(encoding="utf-8"))}
    con = sqlite3.connect(METADATA_PATH.resolve().as_uri() + "?mode=ro", uri=True, timeout=10)
    try:
        names = dict(
            con.execute("SELECT content_id, artist_name FROM metadata WHERE artist_name IS NOT NULL")
        )
    finally:
        con.close()
    with duckdb.connect(str(INDEX_PATH), read_only=True) as index:
        artists = index.execute(
            """
            SELECT artist_slug, list(id ORDER BY id), list(content_id ORDER BY id)
            FROM artworks WHERE raw_artist_name = chr(65535) GROUP BY 1
            """
        ).fetchall()

    rows = []
    for slug, ids, content_ids in artists:
        found = {names.get(c) for c in content_ids}
        guess = name_from_slug(slug)
        name = " / ".join(sorted(n for n in found if n))
        if None in found:
            kind = "missing"
        elif slug not in listed:
            kind = "slug"
        elif name == guess:
            kind = "same"
        elif fold(name) == fold(guess):
            kind = "notation"
        else:
            kind = "differ"
        similarity = SequenceMatcher(None, fold(name), fold(guess)).ratio()
        rows.append(
            {"slug": slug, "name": name, "guess": guess, "kind": kind, "ids": ids, "sim": similarity}
        )
    order = list(KINDS)
    rows.sort(key=lambda r: (order.index(r["kind"]), r["sim"], -len(r["ids"]), r["slug"]))
    return rows


def render_row(r: dict) -> str:
    slug = escape(r["slug"])
    thumbs = "".join(
        f'<a href="/artworks/{i}/image" target="_blank"><img loading="lazy" alt="" '
        f'src="/artworks/{i}/thumb" onerror="this.parentNode.remove()"></a>'
        for i in r["ids"][:THUMBS_PER_ARTIST]
    )
    search = escape(f"{r['name']} {r['slug']}".lower())
    return (
        f'<section data-kind="{r["kind"]}" data-search="{search}">'
        f'<div class="info"><span class="tag {r["kind"]}">{KINDS[r["kind"]]}</span>'
        f'<h2>{escape(r["name"]) or "(なし)"}</h2>'
        f'<p>slug: {slug}</p><p>slug からの推定: {escape(r["guess"])}</p>'
        f'<p>{len(r["ids"])} 作品 · <a href="https://www.wikiart.org/en/{slug}" '
        f'target="_blank" rel="noreferrer">WikiArt で確認</a></p></div>'
        f'<div class="thumbs">{thumbs}</div></section>'
    )


PAGE = """<!doctype html>
<html lang="ja"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>作者名の補完チェック</title>
<style>
body { font: 14px/1.5 system-ui, sans-serif; margin: 0; color: #212529; background: #fff; }
header { position: sticky; top: 0; z-index: 1; padding: 12px 16px; background: #fff; border-bottom: 1px solid #ced4da; }
h1 { font-size: 18px; margin: 0 0 8px; }
header div { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }
button, input { font: inherit; padding: 4px 10px; border: 1px solid #adb5bd; border-radius: 4px; background: #fff; }
button[aria-pressed=true] { background: #212529; color: #fff; }
section { display: flex; flex-wrap: wrap; gap: 16px; padding: 12px 16px; border-bottom: 1px solid #e9ecef; content-visibility: auto; contain-intrinsic-size: auto 150px; }
section[hidden] { display: none; }
.info { flex: 0 0 300px; overflow-wrap: anywhere; }
h2 { font-size: 17px; margin: 4px 0; }
p { margin: 0; color: #495057; }
.tag { font-size: 12px; padding: 1px 8px; border-radius: 4px; background: #e9ecef; }
.tag.missing { background: #ffc9c9; } .tag.differ { background: #ffec99; } .tag.slug { background: #a5d8ff; }
.thumbs { display: flex; flex-wrap: wrap; gap: 8px; }
.thumbs img { display: block; height: 120px; min-width: 60px; max-width: 220px; object-fit: contain; background: #f1f3f5; }
</style></head><body>
<header><h1>作者名の補完チェック</h1><div>__BUTTONS__
<input id="q" type="search" placeholder="名前・slug で検索" aria-label="名前・slug で検索"><span id="n"></span></div></header>
<main>__ROWS__</main>
<script>
const rows = [...document.querySelectorAll('section')];
const buttons = [...document.querySelectorAll('button')];
const q = document.getElementById('q');
let kind = '';
const update = () => {
  const word = q.value.trim().toLowerCase();
  let n = 0;
  for (const r of rows) {
    r.hidden = !((!kind || r.dataset.kind === kind) && r.dataset.search.includes(word));
    if (!r.hidden) n++;
  }
  for (const b of buttons) b.setAttribute('aria-pressed', b.value === kind);
  document.getElementById('n').textContent = n + ' 人を表示';
};
for (const b of buttons) b.onclick = () => { kind = b.value; update(); scrollTo(0, 0); };
q.oninput = update;
update();
</script></body></html>"""


@router.get("/artist-fill-check", response_class=HTMLResponse, include_in_schema=False)
def artist_fill_check() -> str:
    rows = load_rows()
    buttons = f'<button value="">すべて {len(rows)}</button>' + "".join(
        f'<button value="{k}">{label} {sum(r["kind"] == k for r in rows)}</button>'
        for k, label in KINDS.items()
    )
    return PAGE.replace("__BUTTONS__", buttons).replace("__ROWS__", "".join(map(render_row, rows)))
