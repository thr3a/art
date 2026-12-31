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
    artist_name TEXT
);

