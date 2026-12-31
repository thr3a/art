-- スコアは fame.py が付ける。作者名を補完しただけで未判定の作品は NULL
CREATE TABLE metadata (
    content_id TEXT PRIMARY KEY,
    score_withinfo REAL,
    p0_withinfo REAL,
    p1_withinfo REAL,
    p2_withinfo REAL,
    score REAL,
    p0 REAL,
    p1 REAL,
    p2 REAL,
    -- 元データの artist_name が U+FFFF に化けている作品の、補完した作者名
    artist_name TEXT,
    -- Wikidata から取った作者名の日本語表記 (fetch_artist_names_ja.py)。見つからない作者は NULL
    artist_name_ja TEXT,
    -- 元データに制作年が無い作品の、補完した制作年 (西暦)
    completion_year INTEGER
);

