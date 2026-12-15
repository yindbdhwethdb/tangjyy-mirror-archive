# -*- coding: utf-8 -*-
"""階段 2：內聯 —— 把 book/ 全部內容打成 data.js（BOOKDATA 變數）。"""

import json
import os
import re

import common


def _detect_bkid(snap):
    """從 book/1/ 下找唯一的 bkid（正常是 173）。"""
    one = os.path.join(snap, "book", "1")
    if os.path.isdir(one):
        for name in sorted(os.listdir(one)):
            if os.path.isdir(os.path.join(one, name)) and name.isdigit():
                return name
    return "173"


def _clean(text):
    """路徑重寫 + 純文字（去掉圖片/音頻標籤）。"""
    return common.strip_media(common.rewrite_paths(text))


def _dir_to_map(base):
    """把一個資料夾下的 {檔名: 內容} 讀成 dict，內容順便做路徑重寫 + 去多媒體。"""
    result = {}
    if not os.path.isdir(base):
        return result
    for name in os.listdir(base):
        fp = os.path.join(base, name)
        if os.path.isfile(fp):
            result[name] = _clean(common.read_text(fp))
    return result


def run(snap, log=print):
    bkid = _detect_bkid(snap)
    book_dir = os.path.join(snap, "book")

    # 主內容：book/1/<bkid>/<id> → BOOKDATA["<bkid>"]
    main = _dir_to_map(os.path.join(book_dir, "1", bkid))

    # 講稿：book/ppt<id>.htm → BOOKDATA["ppt"]
    ppt = {}
    if os.path.isdir(book_dir):
        for name in os.listdir(book_dir):
            if name.startswith("ppt") and name.endswith(".htm"):
                m = re.match(r"ppt(\d+)\.htm", name)
                if m:
                    ppt[m.group(1)] = _clean(
                        common.read_text(os.path.join(book_dir, name)))

    payload = {
        bkid: main,
        "ppt": ppt,
    }

    # §7.4 序列化鐵律：ensure_ascii=False 保留中文、
    # separators 去空格省體積、把 </ 轉 <\/ 防 </script> 提前閉合
    body = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    body = body.replace("</", "<\\/")

    js = "var BOOKDATA = " + body + ";\n"
    with open(os.path.join(snap, "data.js"), "w", encoding="utf-8") as fh:
        fh.write(js)

    empty_files = sum(1 for v in main.values() if v == "")
    log("data.js 完成：主內容 %d 個、講稿 %d 份、空檔案 %d 個"
        % (len(main), len(ppt), empty_files))

    return {"book_173": len(main), "empty_files": empty_files}
