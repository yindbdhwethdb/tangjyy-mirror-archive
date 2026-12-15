# -*- coding: utf-8 -*-
"""階段 1：抓取 —— 三級發現 + 下載全站 + 記錄 manifest。"""

import concurrent.futures
import json
import os
import re
import time

import common

BASE = common.BASE_URL

# 三層導航的正則（差別在 loadDocFB 後面幾個 0）
RE_BIGA = re.compile(r"loadDocFB0\s*\(\s*(\d+)\s*,\s*(\d+)\s*\)")      # 第 1 層（大類）
RE_BIGB = re.compile(r"loadDocFB00\s*\(\s*(\d+)\s*,\s*(\d+)\s*\)")     # 第 2 層（分組）
RE_BIGC = re.compile(r"loadDocFB\s*\(\s*(\d+)\s*,\s*(\d+)\s*\)")       # 第 3 層（單詞表）

# 入口檔案 → 落盤檔名
ENTRY_FILES = {
    "bigpier.html": "index.html",
    "bigpier.js": "bigpier.js",
    "tangjyy.min.css": "tangjyy.min.css",
}

# 第 1 層的 7 個大類 id（兜底，正常會從入口頁正則挖出）
FALLBACK_LEVEL1 = [159, 160, 155, 167, 163, 162, 164]


def _url(path):
    return BASE + "/" + path.lstrip("/")


def _fmt_duration(seconds):
    """把秒數格式化成易讀的時間（進度以「時間」為單位）。"""
    seconds = max(0.0, float(seconds))
    if seconds < 60:
        return "%.1f 秒" % seconds
    m = int(seconds) // 60
    s = seconds - m * 60
    if m < 60:
        return "%d 分 %02d 秒" % (m, s)
    h = m // 60
    m = m % 60
    return "%d 時 %02d 分 %02d 秒" % (h, m, s)


# 進度更新間隔（秒）：以「時間」為單位刷新，而非「每 N 個」
PROGRESS_INTERVAL = 1.0

# 進度條長度（字元數，純 ASCII，避免全形寬度歧義）
BAR_LEN = 16


def _progress(label, idx, total, start, last, bar):
    """即時進度：單行圖形化進度條，以「時間」為單位刷新（每 PROGRESS_INTERVAL 秒）。"""
    if total <= 0:
        return last
    elapsed = time.monotonic() - start
    # 首筆、末筆必印；其餘只在距上次更新滿一個間隔時才印（時間單位，非數量單位）
    if idx != 1 and idx != total and elapsed - last < PROGRESS_INTERVAL:
        return last
    remain = total - idx
    filled = int(round(idx * BAR_LEN / total))
    if filled < 0:
        filled = 0
    elif filled > BAR_LEN:
        filled = BAR_LEN
    bar_str = "=" * filled + "-" * (BAR_LEN - filled)
    text = "  %s [%s] %d/%d 個  已用 %s  尚餘 %d" % (
        label, bar_str, idx, total, _fmt_duration(elapsed), remain)
    if idx >= 2 and elapsed > 0:
        text += "  還需 %s" % _fmt_duration(elapsed / idx * remain)
    bar.write(text)
    return elapsed


class _Recorder:
    """記錄 manifest，同時落盤。"""

    def __init__(self, snap):
        self.snap = snap
        self.files = []

    def record(self, url, rel, data):
        common.write_bytes(os.path.join(self.snap, rel), data)
        self.files.append({
            "url": url,
            "path": rel,
            "size": len(data or b""),
            "sha256": common.fingerprint(data or b""),
        })


def _download_level(rec, bkid, ids, label, jobs, bar, log):
    """Download one navigation level, ``jobs`` files at a time.

    The site is ~1,555 small static files and each sequential request pays
    a full TLS handshake, so a browser-like 6-way parallelism cuts a run
    from about an hour to minutes without hammering the server.  Files are
    recorded in id order, so manifest.json stays deterministic.
    Returns {id: bytes}.
    """
    ids = list(ids)
    total = len(ids)
    start = time.monotonic()
    last = 0.0
    done = 0
    results = {}

    def fetch_one(i):
        rel = "book/1/%d/%d" % (bkid, i)
        return i, rel, common.fetch(_url(rel))

    workers = max(1, min(jobs, total or 1))
    failed = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(fetch_one, i): i for i in ids}
        for fut in concurrent.futures.as_completed(futures):
            try:
                i, rel, data = fut.result()
                results[i] = (rel, data)
            except Exception:  # noqa: BLE001 - retried below, one by one
                failed.append(futures[fut])
            done += 1
            last = _progress(label, done, total, start, last, bar)
    bar.finish()
    # A single truncated response must not abort the whole mirror:
    # retry whatever failed, sequentially, before giving up.
    for i in sorted(failed):
        log("  %s重試檔案 %d…" % (label, i))
        _i, rel, data = fetch_one(i)
        results[i] = (rel, data)
    for i in ids:
        rel, data = results[i]
        rec.record(_url(rel), rel, data)
    log("  %s完成：%d 個，耗時 %s"
        % (label, total, _fmt_duration(time.monotonic() - start)))
    return {i: results[i][1] for i in ids}


def run(snap, jobs=6, log=print):
    rec = _Recorder(snap)
    t0 = time.monotonic()
    bar = common.ProgressBar()

    log("下載入口檔案（bigpier.html / bigpier.js / tangjyy.min.css）…")
    for src, dst in ENTRY_FILES.items():
        data = common.fetch(_url(src))
        rec.record(_url(src), dst, data)

    html = common.read_text(os.path.join(snap, "index.html"))

    # ── 第 1 層 ──
    pairs = [(int(i), int(k)) for i, k in RE_BIGA.findall(html)]
    if not pairs:
        pairs = [(i, 173) for i in FALLBACK_LEVEL1]
    bkid = pairs[0][1]
    level1 = [i for i, _ in pairs]
    log("第 1 層（大類）：%d 個 → %s（bkid=%d）" % (len(level1), level1, bkid))

    # ── 下載第 1 層，挖第 2 層 ──
    data1 = _download_level(rec, bkid, level1, "第 1 層", jobs, bar, log)
    level2 = set()
    for data in data1.values():
        level2 |= {int(x) for x, _ in RE_BIGB.findall(common.decode_bytes(data))}

    # ── 下載第 2 層，挖第 3 層 ──
    lvl2 = sorted(level2)
    data2 = _download_level(rec, bkid, lvl2, "第 2 層", jobs, bar, log)
    level3 = set()
    for data in data2.values():
        level3 |= {int(x) for x, _ in RE_BIGC.findall(common.decode_bytes(data))}
    log("  發現第 3 層（單詞表）：%d 個" % len(level3))

    # ── 下載第 3 層 ──
    lvl3 = sorted(level3)
    _download_level(rec, bkid, lvl3, "第 3 層", jobs, bar, log)

    # ── 講稿 ppt（每個第 1 層 id 一份）──
    ppt_count = 0
    for i in level1:
        rel = "book/ppt%d.htm" % i
        data = common.fetch(_url(rel), missing_ok=True)
        if data is None:
            continue
        rec.record(_url(rel), rel, data)
        ppt_count += 1
    log("講稿（book/ppt*.htm）：%d 份" % ppt_count)

    # ── 空檔案（死按鈕）──
    empty_files = _count_empty(snap, bkid, level1, level2, level3)

    manifest = {
        "base_url": BASE,
        "bkid": bkid,
        "counts": {
            "level1": len(level1),
            "level2": len(level2),
            "level3": len(level3),
            "ppt": ppt_count,
            "empty_files": empty_files,
        },
        "files": rec.files,
    }
    with open(os.path.join(snap, "manifest.json"), "w", encoding="utf-8") as fh:
        json.dump(manifest, fh, ensure_ascii=False, indent=1)

    log("全站抓取完成，總耗時 %s" % _fmt_duration(time.monotonic() - t0))
    return manifest["counts"]


def _count_empty(snap, bkid, level1, level2, level3):
    n = 0
    base = os.path.join(snap, "book", "1", str(bkid))
    for i in set(level1) | set(level2) | set(level3):
        p = os.path.join(base, str(i))
        if os.path.exists(p) and os.path.getsize(p) == 0:
            n += 1
    return n
