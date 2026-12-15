# -*- coding: utf-8 -*-
"""百字文:解詞 一站到底鏡像 —— 唯一入口。

用法（在程式資料夾下）：
    python mirror.py                完整快照
    python mirror.py --lite         精簡快照（只留單一 HTML + 說明）
    python mirror.py --no-stats     跳過統計
    python mirror.py --out 路徑     指定快照輸出資料夾

退出碼：0 成功、10 預檢失敗、11 抓取失敗、12 內聯失敗、13 打包失敗、14 統計失敗。
"""

import argparse
import datetime
import os
import platform
import shutil
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(ROOT, "lib"))

import common  # noqa: E402
import crawl  # noqa: E402
import build_data  # noqa: E402
import build_standalone  # noqa: E402
import stats  # noqa: E402
import images  # noqa: E402

EXIT_OK = 0
EXIT_PRECHECK = 10
EXIT_CRAWL = 11
EXIT_INLINE = 12
EXIT_PACKAGE = 13
EXIT_STATS = 14
EXIT_IMAGES = 15


def banner(msg):
    print("\n" + "=" * 62)
    print(" " + msg)
    print("=" * 62)


def precheck():
    banner("階段 0/5 預檢")
    if sys.version_info < (3, 8):
        print("  [失敗] Python 版本過舊：需 ≥ 3.8，目前 %s" % platform.python_version())
        return False
    print("  Python 版本 OK：%s" % platform.python_version())
    try:
        common.fetch(common.BASE_URL + "/bigpier.html")
        print("  連線目標站 OK：%s" % common.BASE_URL)
    except Exception as e:  # noqa: BLE001
        print("  [失敗] 連不上目標站 %s：%s" % (common.BASE_URL, e))
        print("  請確認能開 https://tangjyy.com ，換個網路再試。")
        return False
    return True


def make_snapshot_dir(out_root):
    os.makedirs(out_root, exist_ok=True)
    base = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    name = base
    n = 2
    while os.path.exists(os.path.join(out_root, name)):
        name = "%s_%d" % (base, n)
        n += 1
    d = os.path.join(out_root, name)
    os.makedirs(d)
    return d


def write_readme(snap, args, summary):
    ts = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    lines = [
        "# 快照說明",
        "",
        "- 建立時間：%s" % ts,
        "- 快照資料夾：%s" % os.path.basename(snap),
        "- 模式：%s" % ("每月完整（含圖片）" if args.images else ("精簡 (--lite)" if args.lite else "每週純文字")),
        "- 目標網站：%s" % common.BASE_URL,
        "- 第 1 層（大類）：%s 個" % summary.get("level1", "-"),
        "- 第 2 層（分組）：%s 個" % summary.get("level2", "-"),
        "- 第 3 層（單詞表）：%s 個" % summary.get("level3", "-"),
        "- 文字檔案總數（book/1/）：%s" % summary.get("book_173", "-"),
        "- 空檔案（死按鈕）：%s 個" % summary.get("empty_files", "-"),
        "- 講稿（book/ppt*.htm）：%s 份" % summary.get("ppt", "-"),
        "- 多媒體：%s" % (
            "圖片 %s 個（%.2f MB，見 images/ 與 images-manifest.json）；音頻不抓（原站已壞）"
            % (summary.get("images_ok", "-"), summary.get("images_bytes", 0) / 1048576.0)
            if args.images else "無（純文字模式，不抓圖片 / 音頻）"),
    ]
    if "html_bytes" in summary:
        lines.append("- 單一 HTML：%s（%.2f MB）" % (
            summary.get("html_name", "output.html"),
            summary["html_bytes"] / 1048576.0))
    if "spans" in summary:
        lines += [
            "",
            "## 統計摘要",
            "- 單詞拼寫 span 總數：%s" % summary.get("spans", "-"),
            "- 去重後唯一單詞：%s" % summary.get("unique", "-"),
            "- 背景色 class 數：%s" % summary.get("classes", "-"),
        ]
    lines += [
        "",
        "## 使用",
        "- 雙擊「%s」即可離線使用（不需網路）。" % summary.get("html_name", "output.html"),
        "- 原始資料在 book/，可供歷史比對。",
        "- 校驗清單見 manifest.json。",
    ]
    with open(os.path.join(snap, "README.md"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")


def _drop_raw(snap):
    for name in ("book", "res", "mp3fb"):
        p = os.path.join(snap, name)
        if os.path.isdir(p):
            shutil.rmtree(p, ignore_errors=True)
    print("  （--lite 模式：已移除 book/ 原始資料）")


def _selfcheck(snap, html_name):
    html = os.path.join(snap, html_name)
    with open(html, encoding="utf-8") as fh:
        text = fh.read()
    for bad in ("src=\"data.js\"", "src='data.js'",
                "src=\"bigpier.js\"", "src='bigpier.js'",
                "href=\"tangjyy.min.css\"", "href='tangjyy.min.css'"):
        if bad in text:
            print("  [警告] 自檢發現殘留：%s" % bad)
            return
    print("  自檢通過：單一 HTML 無殘留外鏈字樣")


def main(argv):
    ap = argparse.ArgumentParser(description="百字文:解詞 一站到底鏡像")
    ap.add_argument("--lite", action="store_true", help="精簡快照：只留單一 HTML + 說明")
    ap.add_argument("--no-stats", action="store_true", help="跳過統計階段")
    ap.add_argument("--images", action="store_true",
                    help="每月完整模式：另外下載鏡像頁面引用的全部圖片到 images/")
    ap.add_argument("--jobs", type=int, default=6,
                    help="平行下載數（預設 6，1 = 逐個下載）")
    ap.add_argument("--out", default=None, help="快照輸出資料夾（預設：程式下的 snapshots/，全 ASCII）")
    args = ap.parse_args(argv)

    out_root = args.out or os.path.join(ROOT, "snapshots")

    if not precheck():
        return EXIT_PRECHECK

    snap = make_snapshot_dir(out_root)
    print("\n  本次快照資料夾：%s" % snap)
    summary = {}

    # 階段 1 抓取
    banner("階段 1/5 抓取（三級發現 + 下載全站）")
    try:
        summary.update(crawl.run(snap, jobs=args.jobs))
    except common.CrawlError as e:
        print("  [失敗] 抓取失敗：%s" % e)
        print("  檢查網路後重跑即可（不會影響舊快照）。")
        return EXIT_CRAWL
    except Exception as e:  # noqa: BLE001
        print("  [失敗] 抓取階段異常：%s" % e)
        return EXIT_CRAWL

    # 階段 1.5 圖片（僅 --images 每月模式）
    if args.images:
        banner("階段 1.5/5 圖片（每月完整模式）")
        try:
            summary.update(images.run(snap, jobs=args.jobs))
        except Exception as e:  # noqa: BLE001
            print("  [失敗] 圖片階段異常：%s" % e)
            return EXIT_IMAGES

    # 階段 2 內聯
    banner("階段 2/5 內聯（book/ → data.js）")
    try:
        summary.update(build_data.run(snap))
    except Exception as e:  # noqa: BLE001
        print("  [失敗] 內聯失敗：%s" % e)
        return EXIT_INLINE

    # 階段 3 打包
    banner("階段 3/5 打包（單一 HTML）")
    try:
        summary.update(build_standalone.run(snap))
    except Exception as e:  # noqa: BLE001
        print("  [失敗] 打包失敗：%s" % e)
        return EXIT_PACKAGE

    # 階段 4 統計
    if not args.no_stats:
        banner("階段 4/5 統計（顏色分佈）")
        try:
            summary.update(stats.run(snap))
        except Exception as e:  # noqa: BLE001
            print("  [失敗] 統計失敗（可用 --no-stats 繞過）：%s" % e)
            return EXIT_STATS
    else:
        print("\n  （已跳過統計階段）")

    # 階段 5 落盤
    banner("階段 5/5 落盤（寫快照說明 + 自檢）")
    if args.lite:
        _drop_raw(snap)
    write_readme(snap, args, summary)
    _selfcheck(snap, summary.get("html_name"))
    print("\n  ✔ 完成。快照位置：%s" % snap)
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
