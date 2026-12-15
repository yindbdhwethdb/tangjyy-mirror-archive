# -*- coding: utf-8 -*-
"""Monthly image stage: download every image referenced by the mirrored site.

The weekly mirror is text-only.  This stage runs only with ``--images``:
it scans the raw files already downloaded into the snapshot (entry page,
JS, CSS and every ``book/`` content file) for image URLs on tangjyy.com,
downloads each unique image once, and stores it under ``images/`` at its
original site path (for example ``images/res/home.png``).  A manifest with
URL, size and SHA-256 for every image is written to
``images-manifest.json`` in the snapshot root.
"""

import concurrent.futures
import hashlib
import json
import os
import re
import urllib.parse

import common

BASE = common.BASE_URL
IMAGE_EXTS = ("png", "jpg", "jpeg", "gif", "webp", "svg", "ico", "bmp", "avif")

# Quoted or unquoted image paths, absolute or site-relative, with an
# optional query string.  The character class deliberately excludes quotes,
# parentheses and angle brackets so HTML/CSS/JS references stop cleanly.
_IMAGE_RE = re.compile(
    r"(?:https?://tangjyy\.com)?/?[A-Za-z0-9_.\-/\%~]+\."
    r"(?:png|jpe?g|gif|webp|svg|ico|bmp|avif)"
    r"(?:\?[A-Za-z0-9_=&\%.\-]*)?",
    re.I,
)

# Files derived from the raw download; scanning them would double-count.
_SKIP_FILES = {"data.js", "manifest.json", "images-manifest.json", "README.md"}


def _iter_scan_files(snap):
    for root, dirs, names in os.walk(snap):
        dirs[:] = [d for d in dirs if d != "images"]
        for name in sorted(names):
            if name in _SKIP_FILES or name.startswith("baiziwen-jieci-"):
                continue
            yield os.path.join(root, name)


def discover(snap):
    """Return {absolute_url: reference_count} for images the site references."""
    found = {}
    for path in _iter_scan_files(snap):
        text = common.read_text(path)
        for match in _IMAGE_RE.findall(text):
            url = urllib.parse.urljoin(BASE + "/", match)
            parts = urllib.parse.urlsplit(url)
            if parts.netloc != "tangjyy.com":
                continue
            clean_path = urllib.parse.unquote(parts.path)
            if ".." in clean_path.split("/"):
                continue
            found[url] = found.get(url, 0) + 1
    # The favicon is referenced by convention, not always by markup.
    found.setdefault(BASE + "/favicon.ico", 0)
    return found


def _dest_rel(url):
    parts = urllib.parse.urlsplit(url)
    rel = urllib.parse.unquote(parts.path).lstrip("/")
    if parts.query:
        digest = hashlib.sha256(parts.query.encode("utf-8")).hexdigest()[:8]
        root, ext = os.path.splitext(rel)
        rel = "%s__q_%s%s" % (root, digest, ext)
    return os.path.join("images", rel)


def _download_one(url):
    try:
        return url, common.fetch(url, missing_ok=True), None
    except Exception as exc:  # noqa: BLE001 - recorded in the manifest
        return url, None, str(exc)


def run(snap, jobs=6, log=print):
    refs = discover(snap)
    urls = sorted(refs)
    log("圖片：發現 %d 個唯一圖片 URL，下載中…" % len(urls))

    results = {}
    workers = max(1, min(jobs, len(urls) or 1))
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
        for url, data, error in pool.map(_download_one, urls):
            results[url] = (data, error)

    entries = []
    ok = missing = failed = total_bytes = 0
    for url in urls:
        data, error = results[url]
        entry = {"url": url, "references": refs[url]}
        if error is not None:
            entry.update(status="failed", error=error)
            failed += 1
        elif data is None:
            entry.update(status="missing")
            missing += 1
        else:
            rel = _dest_rel(url)
            common.write_bytes(os.path.join(snap, rel), data)
            entry.update(
                status="ok",
                path=rel.replace(os.sep, "/"),
                size=len(data),
                sha256=common.fingerprint(data),
            )
            ok += 1
            total_bytes += len(data)
        entries.append(entry)

    manifest = {
        "base_url": BASE,
        "counts": {
            "discovered": len(urls),
            "ok": ok,
            "missing": missing,
            "failed": failed,
            "bytes": total_bytes,
        },
        "images": entries,
    }
    with open(os.path.join(snap, "images-manifest.json"), "w",
              encoding="utf-8") as fh:
        json.dump(manifest, fh, ensure_ascii=False, indent=1)

    log("圖片完成：成功 %d、不存在 %d、失敗 %d，共 %.2f MB"
        % (ok, missing, failed, total_bytes / 1048576.0))
    return {
        "images_discovered": len(urls),
        "images_ok": ok,
        "images_missing": missing,
        "images_failed": failed,
        "images_bytes": total_bytes,
    }
