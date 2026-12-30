-- backend/wikiart-thumbs.sqlite: 一覧用サムネイル (WebP)。build_thumbs.py が書く
CREATE TABLE thumbs (content_id TEXT PRIMARY KEY, data BLOB NOT NULL);
-- 画像が無い・デコードできないもの。毎回そのファイルを読み直さないよう記録しておく
CREATE TABLE skipped (content_id TEXT PRIMARY KEY, reason TEXT NOT NULL);
