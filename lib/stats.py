# -*- coding: utf-8 -*-
"""階段 4：統計（可選）—— 分析單詞拼寫的高亮背景色分佈。"""

import os
import re

import common

# <span class=ulXXX>…</span>，XXX 是背景色 class；<b>…</b> 標記詞根
SPAN_RE = re.compile(
    r"<span[^>]*\bclass\s*=\s*[\"']?ul([a-z0-9]+)[\"']?[^>]*>(.*?)</span>",
    re.I | re.S,
)
TAG_RE = re.compile(r"<[^>]+>")


def run(snap, log=print):
    one = os.path.join(snap, "book", "1")
    if not os.path.isdir(one):
        log("跳過：找不到 book/1/ 原始資料")
        return {"spans": 0, "unique": 0, "classes": 0}

    total = 0
    words = set()
    class_count = {}

    for bkid in os.listdir(one):
        bdir = os.path.join(one, bkid)
        if not os.path.isdir(bdir):
            continue
        for name in os.listdir(bdir):
            fp = os.path.join(bdir, name)
            if not os.path.isfile(fp):
                continue
            text = common.read_text(fp)
            for cls, inner in SPAN_RE.findall(text):
                total += 1
                word = TAG_RE.sub("", inner)
                word = word.replace("&nbsp;", "").replace("&amp;", "&")
                word = re.sub(r"\s+", "", word)
                if word:
                    words.add(word)
                key = "ul" + cls
                class_count[key] = class_count.get(key, 0) + 1

    log("單詞拼寫 span 總數：%d；去重後唯一單詞：%d；顏色 class：%d 類"
        % (total, len(words), len(class_count)))
    return {"spans": total, "unique": len(words), "classes": len(class_count)}
