# -*- coding: utf-8 -*-
"""共用工具：HTTP 抓取、路徑重寫、多媒體剝離、指紋。

全部只用 Python 標準庫，不依賴任何第三方套件。
"""

import hashlib
import os
import re
import ssl
import sys
import time
import unicodedata
import urllib.error
import urllib.request

BASE_URL = "https://tangjyy.com"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36")

# 目標站證書可能過不了驗證（已知問題），一律用未驗證 context
SSL_CONTEXT = ssl._create_unverified_context()

# The site intermittently truncates responses (IncompleteRead);
# one file failed 4 straight tries, then succeeded whole.
RETRIES = 8
RETRY_DELAY = 1.5
TIMEOUT = 30


class CrawlError(Exception):
    """抓取階段可辨識的錯誤。"""


def _open(url):
    req = urllib.request.Request(url, headers={
        "User-Agent": UA,
        "Accept-Encoding": "identity",
        "Connection": "close",
    })
    return urllib.request.urlopen(req, timeout=TIMEOUT, context=SSL_CONTEXT)


def fetch(url, retries=RETRIES, delay=RETRY_DELAY, missing_ok=False):
    """下載一個 URL，回傳 bytes。

    missing_ok=True 時，404/410 回傳 None（而非丟錯）。
    失敗自動重試，最終仍失敗則拋 CrawlError。
    """
    last = None
    for attempt in range(retries):
        try:
            with _open(url) as resp:
                return resp.read()
        except urllib.error.HTTPError as e:
            if missing_ok and e.code in (404, 410):
                return None
            last = e
        except Exception as e:  # noqa: BLE001
            last = e
        if attempt + 1 < retries:
            time.sleep(min(delay * (attempt + 1), 15))
    raise CrawlError("下載失敗 %s: %s" % (url, last))


def write_bytes(dest, data):
    d = os.path.dirname(dest)
    if d and not os.path.isdir(d):
        os.makedirs(d, exist_ok=True)
    with open(dest, "wb") as fh:
        fh.write(data or b"")


def decode_bytes(data):
    """bytes → str，自動處理 UTF-8 BOM 與編碼差異。"""
    if data is None:
        return ""
    if isinstance(data, str):
        return data
    for enc in ("utf-8-sig", "utf-8", "gb18030"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="replace")


def read_text(path):
    """讀文字檔（含 0 字節空檔 → 回傳空字串）。"""
    if not os.path.exists(path):
        return ""
    with open(path, "rb") as fh:
        raw = fh.read()
    return decode_bytes(raw)


def fingerprint(data):
    if isinstance(data, str):
        data = data.encode("utf-8")
    return hashlib.sha256(data).hexdigest()


# 資源路徑重寫：把絕對路徑 / 帶域名路徑改成相對路徑，讓 file:// 離線可用
_RELATIVE_DIRS = ("/res/", "/mp3fb/", "/book/", "/js/", "/css/", "/img/", "/images/", "/media/")


def rewrite_paths(text):
    if not text:
        return text
    text = text.replace("https://tangjyy.com/", "")
    text = text.replace("http://tangjyy.com/", "")
    text = text.replace("//tangjyy.com/", "")
    for d in _RELATIVE_DIRS:
        text = text.replace(d, d[1:])
    return text


# 純文字模式：移除圖片 / 音頻標籤
_IMG_RE = re.compile(r"<img[^>]*>", re.I)
_AUDIO_RE = re.compile(r"<audio[^>]*>.*?</audio>", re.I | re.S)
_SOURCE_RE = re.compile(r"<source[^>]*>", re.I)
_VIDEO_RE = re.compile(r"<video[^>]*>.*?</video>", re.I | re.S)


def strip_media(text):
    """移除 <img>、<audio>…</audio>、<video>…</video>、<source>，只留文字。"""
    if not text:
        return text
    text = _AUDIO_RE.sub("", text)
    text = _VIDEO_RE.sub("", text)
    text = _SOURCE_RE.sub("", text)
    text = _IMG_RE.sub("", text)
    return text


_MEDIA_SRC_RE = re.compile(
    r"\.src\s*=\s*[\"'][^\"']*\.(?:png|gif|jpe?g|mp3|mp4|wav|webp|svg|ico)[\"']\s*;?",
    re.I,
)


def strip_media_src(text):
    """移除 JS 裡對圖片 / 音頻檔案的 .src = "…" 賦值（純文字模式）。"""
    if not text:
        return text
    return _MEDIA_SRC_RE.sub("", text)


# ── 終端進度條（單行原地刷新）──

def _disp_width(s):
    """計算字串在終端的顯示寬度（中文/全形字算 2 欄），用於正確清除殘留字元。"""
    w = 0
    for c in s:
        w += 2 if unicodedata.east_asian_width(c) in ("W", "F") else 1
    return w


class ProgressBar:
    """單行 CLI 進度條：TTY 下用 `\\r` 原地刷新（不換行堆疊），非 TTY 下逐行輸出。

    每層只佔「一行」，不再每秒疊一行，避免畫面卡頓。
    """

    def __init__(self, stream=None):
        self.stream = stream or sys.stdout
        self._tty = bool(getattr(self.stream, "isatty", None)
                         and self.stream.isatty())
        self._last_w = 0

    def write(self, text):
        """原地繪製一行進度。"""
        w = _disp_width(text)
        if self._tty:
            pad = " " * max(0, self._last_w - w)
            self.stream.write("\r" + text + pad)
            self.stream.flush()
            self._last_w = w
        else:
            self.stream.write(text + "\n")
            self.stream.flush()

    def finish(self):
        """進度結束：補一個換行，讓後續輸出從新行開始。"""
        if self._tty:
            self.stream.write("\n")
            self.stream.flush()
        self._last_w = 0
