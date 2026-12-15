# -*- coding: utf-8 -*-
"""Package the newest snapshot as a timestamped GitHub Release.

Usage:
    python scripts/package_release.py --mode weekly|monthly

Reads the newest folder under snapshots/, then writes into dist/:
    tangjyy-<mode>-<timestamp>.zip   the whole snapshot folder
    baiziwen-jieci-<timestamp>.html  the single-file text mirror
    sha256sums.txt                   checksums of both assets
    release-notes.md                 release body
    release.env                      TAG / TITLE for the workflow

The timestamp is the snapshot folder name (Asia/Taipei, set by the
workflow's TZ), so the tag, the zip and the HTML all carry the same
moment: weekly-20261222-031700, monthly-20270115-041700, ...
"""

import argparse
import hashlib
import json
import os
import shlex
import shutil
import sys
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main(argv):
    ap = argparse.ArgumentParser(description="Package a snapshot release")
    ap.add_argument("--mode", choices=("weekly", "monthly"), required=True)
    ap.add_argument("--snapshots", default=os.path.join(ROOT, "snapshots"))
    ap.add_argument("--dist", default=os.path.join(ROOT, "dist"))
    args = ap.parse_args(argv)

    snaps = sorted(
        d for d in os.listdir(args.snapshots)
        if os.path.isdir(os.path.join(args.snapshots, d))
    )
    if not snaps:
        print("no snapshot found under %s" % args.snapshots, file=sys.stderr)
        return 1
    ts = snaps[-1]
    snap = os.path.join(args.snapshots, ts)

    html_name = "baiziwen-jieci-%s.html" % ts
    html_path = os.path.join(snap, html_name)
    manifest_path = os.path.join(snap, "manifest.json")
    for required in (html_path, manifest_path):
        if not os.path.isfile(required):
            print("snapshot is incomplete, missing %s" % required,
                  file=sys.stderr)
            return 1
    with open(manifest_path, encoding="utf-8") as fh:
        counts = json.load(fh).get("counts", {})

    image_counts = None
    if args.mode == "monthly":
        images_manifest = os.path.join(snap, "images-manifest.json")
        if not os.path.isfile(images_manifest):
            print("monthly snapshot has no images-manifest.json",
                  file=sys.stderr)
            return 1
        with open(images_manifest, encoding="utf-8") as fh:
            image_counts = json.load(fh).get("counts", {})
        if not image_counts.get("ok"):
            print("monthly snapshot captured no images", file=sys.stderr)
            return 1

    os.makedirs(args.dist, exist_ok=True)
    zip_name = "tangjyy-%s-%s.zip" % (args.mode, ts)
    zip_path = os.path.join(args.dist, zip_name)
    arc_root = "tangjyy-%s-%s" % (args.mode, ts)
    file_count = 0
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED,
                         compresslevel=9) as zf:
        for root, _dirs, names in os.walk(snap):
            for name in sorted(names):
                full = os.path.join(root, name)
                rel = os.path.relpath(full, snap)
                zf.write(full, os.path.join(arc_root, rel))
                file_count += 1

    html_asset = os.path.join(args.dist, html_name)
    shutil.copyfile(html_path, html_asset)

    sums_path = os.path.join(args.dist, "sha256sums.txt")
    with open(sums_path, "w", encoding="utf-8") as fh:
        for asset in (zip_path, html_asset):
            fh.write("%s  %s\n" % (sha256(asset), os.path.basename(asset)))

    tag = "%s-%s" % (args.mode, ts)
    title = "%s mirror %s (Asia/Taipei)" % (
        "Monthly (with images)" if args.mode == "monthly" else "Weekly",
        "%s-%s-%s %s:%s:%s" % (ts[0:4], ts[4:6], ts[6:8],
                                ts[9:11], ts[11:13], ts[13:15]),
    )

    lines = [
        "Timestamped mirror of [tangjyy.com](https://tangjyy.com) "
        "「百字文:解詞」, archived for researching the site's history "
        "with the site owner's verbal permission.",
        "",
        "- Mode: **%s**%s" % (
            args.mode,
            " — full text snapshot plus every image referenced by the "
            "mirrored pages" if args.mode == "monthly"
            else " — text only, no images or audio"),
        "- Snapshot time: %s (Asia/Taipei)" % title.split("mirror ", 1)[1]
        .replace(" (Asia/Taipei)", ""),
        "- Content files: level 1 = %s, level 2 = %s, level 3 = %s, "
        "lecture notes = %s, empty (dead buttons) = %s" % (
            counts.get("level1", "-"), counts.get("level2", "-"),
            counts.get("level3", "-"), counts.get("ppt", "-"),
            counts.get("empty_files", "-")),
    ]
    if image_counts:
        lines.append(
            "- Images: %s captured (%.2f MB), %s missing, %s failed — "
            "see `images/` and `images-manifest.json` in the zip" % (
                image_counts.get("ok", "-"),
                image_counts.get("bytes", 0) / 1048576.0,
                image_counts.get("missing", "-"),
                image_counts.get("failed", "-")))
    lines += [
        "",
        "Assets:",
        "- `%s` — the complete snapshot (%d files): single-file HTML, "
        "raw `book/` text data, `manifest.json` with SHA-256 per file%s"
        % (zip_name, file_count,
           ", `images/`" if args.mode == "monthly" else ""),
        "- `%s` — the single self-contained HTML, opens offline" % html_name,
        "- `sha256sums.txt` — checksums for both assets",
        "",
        "Compare two releases' `manifest.json` to see exactly what "
        "changed on the site between snapshots.",
    ]
    with open(os.path.join(args.dist, "release-notes.md"), "w",
              encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")

    with open(os.path.join(args.dist, "release.env"), "w",
              encoding="utf-8") as fh:
        fh.write("TAG=%s\nTITLE=%s\n"
                 % (shlex.quote(tag), shlex.quote(title)))

    print("tag=%s files=%d zip=%.2f MB" % (
        tag, file_count, os.path.getsize(zip_path) / 1048576.0))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
