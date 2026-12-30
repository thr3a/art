-- backend/wikiart-metadata.sqlite: 判断 AI が付けたラベル
-- score は 0〜2。p0 / p1 / p2 は fame.py の QUESTION の criteria それぞれの確率

-- 画像 + 題名 + 作者名で判定した有名度 (label_fame.py)
CREATE TABLE fame (
    content_id TEXT PRIMARY KEY,
    score REAL NOT NULL,
    p0 REAL NOT NULL,
    p1 REAL NOT NULL,
    p2 REAL NOT NULL,
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
);
CREATE INDEX fame_score ON fame (score);

-- 画像だけで判定した有名度 (label_fame_image.py)
CREATE TABLE fame_image (
    content_id TEXT PRIMARY KEY,
    score REAL NOT NULL,
    p0 REAL NOT NULL,
    p1 REAL NOT NULL,
    p2 REAL NOT NULL,
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
);
CREATE INDEX fame_image_score ON fame_image (score);
