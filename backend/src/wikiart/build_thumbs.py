"""parquet の画像から一覧用のサムネイル (WebP) を作り、別の SQLite ファイルに保存する。

parquet と索引 (DuckDB) は読むだけで書き換えない。キーは content_id なので、
索引を作り直して id が変わってもサムネイルは作り直さなくてよい。
保存済みの content_id と、画像が無い・壊れていて skipped に記録したものは飛ばすので、
中断後やデータ追加後は再実行するだけでよい。
"""

import argparse
import io
import os
import sqlite3
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

import pyarrow.parquet as pq
from PIL import Image, ImageOps

from wikiart.config import DATA_DIR, THUMB_SIZE, THUMBS_PATH

# 巨大な絵画画像で DecompressionBombError にならないようにする (入力は信頼できるデータセット)
Image.MAX_IMAGE_PIXELS = None


def open_store(path: Path) -> sqlite3.Connection:
    con = sqlite3.connect(path, timeout=60)
    # API は読み取り専用マウント越しに開くため、書き込み可能な -wal/-shm を要する WAL は使わない
    con.execute("PRAGMA journal_mode=DELETE")
    con.execute("CREATE TABLE IF NOT EXISTS thumbs (content_id TEXT PRIMARY KEY, data BLOB NOT NULL)")
    # 画像が無い・デコードできないもの。毎回そのファイルを読み直さないよう記録しておく
    con.execute("CREATE TABLE IF NOT EXISTS skipped (content_id TEXT PRIMARY KEY, reason TEXT NOT NULL)")
    con.commit()
    return con


def make_thumb(data: bytes, size: int) -> bytes:
    with Image.open(io.BytesIO(data)) as src:
        # JPEG はデコード時点で縮小させると速い
        src.draft("RGB", (size * 2, size * 2))
        img = ImageOps.exif_transpose(src)
        has_alpha = img.mode in ("RGBA", "LA") or "transparency" in img.info
        img = img.convert("RGBA" if has_alpha else "RGB")
        img.thumbnail((size, size), Image.Resampling.LANCZOS)
        out = io.BytesIO()
        img.save(out, "WEBP", quality=80, method=4)
        return out.getvalue()


def process_file(
    path: Path, wanted: set[str], size: int
) -> tuple[list[tuple[str, bytes]], list[tuple[str, str]]]:
    """1 ファイル分のサムネイルを作る。戻り値は (結果, 飛ばしたものと理由)。"""
    pf = pq.ParquetFile(path)
    results, skipped = [], []
    for group in range(pf.metadata.num_row_groups):
        table = pf.read_row_group(group, columns=["content_id", "image"])
        for cid, image in zip(
            table.column("content_id").to_pylist(), table.column("image").to_pylist()
        ):
            if cid not in wanted:
                continue
            if not image or not image["bytes"]:
                skipped.append((cid, "no image"))
                continue
            try:
                results.append((cid, make_thumb(image["bytes"], size)))
            except Exception as e:  # 壊れた画像 1 枚で全体を止めない
                skipped.append((cid, repr(e)))
                print(f"  skip {path.name} content_id={cid}: {e!r}")
    return results, skipped


def build(
    data_dir: Path, thumbs_path: Path, size: int, workers: int, retry_skipped: bool = False
) -> None:
    started = time.time()
    con = open_store(thumbs_path)
    if retry_skipped:
        with con:
            con.execute("DELETE FROM skipped")
    done = {r[0] for r in con.execute("SELECT content_id FROM thumbs UNION ALL SELECT content_id FROM skipped")}

    # 未作成の content_id を含むファイルだけを処理対象にする (content_id 列だけなら軽い)
    jobs: dict[Path, set[str]] = {}
    for path in sorted(data_dir.glob("*.parquet")):
        ids = pq.read_table(path, columns=["content_id"]).column("content_id").to_pylist()
        wanted = {cid for cid in ids if cid is not None and cid not in done}
        if wanted:
            jobs[path] = wanted
    print(f"{len(done)} done or skipped, {sum(map(len, jobs.values()))} to make in {len(jobs)} files")

    made = n_skipped = 0
    with ProcessPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(process_file, p, w, size): p for p, w in jobs.items()}
        for i, future in enumerate(as_completed(futures), 1):
            results, skipped = future.result()
            # ファイル単位でコミットするので、中断してもそこまでの分は残る
            with con:
                con.executemany(
                    "INSERT OR REPLACE INTO thumbs (content_id, data) VALUES (?, ?)", results
                )
                con.executemany(
                    "INSERT OR REPLACE INTO skipped (content_id, reason) VALUES (?, ?)", skipped
                )
            made += len(results)
            n_skipped += len(skipped)
            print(f"[{i}/{len(jobs)}] {futures[future].name}: +{len(results)} ({time.time() - started:.0f}s)")
    con.close()
    print(f"made {made}, skipped {n_skipped} -> {thumbs_path} ({time.time() - started:.1f}s)")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=DATA_DIR)
    parser.add_argument("--thumbs", type=Path, default=THUMBS_PATH)
    parser.add_argument("--size", type=int, default=THUMB_SIZE, help="長辺のピクセル数")
    parser.add_argument("--workers", type=int, default=os.cpu_count())
    parser.add_argument(
        "--retry-skipped", action="store_true", help="画像なし・壊れていて飛ばしたものも再試行する"
    )
    args = parser.parse_args()
    build(args.data_dir, args.thumbs, args.size, args.workers, args.retry_skipped)


if __name__ == "__main__":
    main()
