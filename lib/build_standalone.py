# -*- coding: utf-8 -*-
"""階段 3：打包 —— 把多檔站點壓成單一自包含 HTML（純文字模式，不做 zip）。"""

import os
import re

import common

# 輸出檔名基名（純 ASCII），實際檔名會附加時間戳：
#   baiziwen-jieci-20260829-213129.html
HTML_BASE = "baiziwen-jieci"


def html_name_for(snap):
    """依快照資料夾名（時間戳）產生 ASCII 輸出檔名。"""
    ts = os.path.basename(os.path.normpath(snap))
    return "%s-%s.html" % (HTML_BASE, ts)

# 離線補丁：覆寫原 bigpier.js 的 XHR 函數，改從 BOOKDATA 讀。
# 純文字模式：只保留文字渲染，多媒體 / 音頻函數一律空轉。
# （後宣告的 function 會覆蓋先宣告的，故直接 append 即可。）
OFFLINE_PATCH = r'''
/* ================= 離線補丁（自動生成，純文字模式） ================= */
(function () {
  function _get(section, id) {
    var d = (window.BOOKDATA && window.BOOKDATA[section]) || {};
    var v = d[id];
    return (v === undefined) ? '' : v;
  }
  /* jQuery 極簡 shim：原站把 jquery 註解掉了，$ 未定義會讓高亮失效 */
  if (typeof window.$ !== 'function') {
    window.$ = function (sel) {
      var list;
      if (typeof sel === 'string') {
        if (sel.charAt(0) === '#') { list = [document.getElementById(sel.slice(1))]; }
        else if (sel.slice(0, 2) === 'a#') { list = [document.getElementById(sel.slice(2))]; }
        else { list = document.querySelectorAll(sel); }
      } else { list = [sel]; }
      return {
        css: function (k, v) {
          for (var i = 0; i < list.length; i++) {
            var e = list[i];
            if (!e) { continue; }
            if (k === 'background') { e.style.backgroundColor = v; }
            else { e.style[k] = v; }
          }
          return this;
        }
      };
    };
  }
  /* 純文字模式：多媒體 / 音頻相關函數一律空轉（音頻本就是壞的） */
  window.loadDocBk = function () {};
  window.loadDocFBav = function () {};
  window.sxm = function () {};
  window.sxmtimer = function () {};
  window.letsgo = function () {};
  window.fplay2pause = function () {};
  window.fplay2repeat = function () {};
  window.playAudiosxm = function () {};
  window.fhidecn = function () {};
  window.fgohome = function () {};
  window.loadDocFB0 = function (chapt, bkid) {
    var d = document.getElementById('divMeanAHD0');
    if (d) { d.innerHTML = _get('173', chapt) + '<br/> '; }
    var d00 = document.getElementById('divMeanAHD00');
    if (d00) { d00.innerHTML = '<hr/>继续再选 百字分组↑'; }
    var dm = document.getElementById('divMeanAHD');
    if (dm) { dm.innerHTML = '<hr/>'; }
    var dp = document.getElementById('divMeanAHDppt');
    if (dp) { dp.innerHTML = _get('ppt', chapt) + '<br/>'; }
    if (typeof isCheckeda === 'function') { isCheckeda(chapt); }
  };
  window.loadDocFB00 = function (chapt, bkid) {
    var d00 = document.getElementById('divMeanAHD00');
    if (d00) { d00.innerHTML = _get('173', chapt) + '<br/> '; }
    var dm = document.getElementById('divMeanAHD');
    if (dm) { dm.innerHTML = '<hr/>继续再选 印欧词根↑'; }
    if (typeof isCheckedb === 'function') { isCheckedb(chapt); }
  };
  window.loadDocFB = function (chapt, bkid) {
    var dm = document.getElementById('divMeanAHD');
    if (dm) { dm.innerHTML = _get('173', chapt) + '<br/>'; }
    if (typeof isCheckedc === 'function') { isCheckedc(chapt); }
    bookid = bkid; pagn = chapt; tpage = 'a' + chapt;
    translgo = 0;
  };
})();
'''

_ESCAPE_RE = re.compile(r"</\s*script", re.I)


def _escape_script(s):
    return _ESCAPE_RE.sub(lambda m: "<\\/script", s)


def _patch_js(raw_js):
    return raw_js.rstrip() + "\n" + OFFLINE_PATCH + "\n"


def run(snap, log=print):
    html = common.read_text(os.path.join(snap, "index.html"))
    css = common.read_text(os.path.join(snap, "tangjyy.min.css"))
    raw_js = common.read_text(os.path.join(snap, "bigpier.js"))
    data = common.read_text(os.path.join(snap, "data.js"))

    if not html or not raw_js or not data:
        raise RuntimeError("打包缺少必要檔案（index.html / bigpier.js / data.js）")

    # 純文字模式：入口頁先移除 <img>/<audio> 等多媒體標籤
    html = common.strip_media(html)

    js = _patch_js(raw_js)

    # 腳本 / 樣式內部的資源路徑重寫
    js = common.rewrite_paths(js)
    css = common.rewrite_paths(css)

    # 純文字模式：清除 JS 裡殘留的圖片 / 音頻 .src 賦值
    js = common.strip_media_src(js)

    # 防護：內嵌內容裡不能有裸 </script>
    css_s = _escape_script(css)
    js_s = _escape_script(js)
    data_s = _escape_script(data)

    # ① 樣式外鏈 → 內嵌
    out = re.sub(r"<link[^>]*tangjyy\.min\.css[^>]*>",
                 "<style>" + css_s + "</style>", html, flags=re.I)
    # ② 腳本外鏈 → 內嵌
    out = re.sub(r"<script[^>]*bigpier\.js[^>]*>\s*</script>",
                 "<script>" + js_s + "</script>", out, flags=re.I)
    # ③ 詞庫插入（原 HTML 沒有 data.js 標籤，這裡補上）
    data_tag = "<script>" + data_s + "</script>"
    if "</body>" in out:
        out = out.replace("</body>", data_tag + "</body>")
    else:
        out += data_tag

    # 剩餘資源路徑重寫（純文字下幾乎無資源，保險起見仍做一次）
    out = common.rewrite_paths(out)

    # 自檢：不得殘留外鏈字樣
    for bad in ("src=\"data.js\"", "src='data.js'",
                "src=\"bigpier.js\"", "src='bigpier.js'",
                "href=\"tangjyy.min.css\"", "href='tangjyy.min.css'"):
        if bad in out:
            raise RuntimeError("自檢失敗：殘留 %s" % bad)

    html_name = html_name_for(snap)
    out_html = os.path.join(snap, html_name)
    with open(out_html, "w", encoding="utf-8") as fh:
        fh.write(out)

    size_html = os.path.getsize(out_html)
    log("單一 HTML：%s（%.2f MB）" % (html_name, size_html / 1048576.0))
    return {"html_bytes": size_html, "html_name": html_name}
