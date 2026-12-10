#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
snapshot.py — 用无头 Chrome 给渲染好的 H5 逐页截图（手机尺寸 390×844 @2x），用来检查排版、溢出和文案。

  python3 snapshot.py ./annual-summary-output/index.html                 # 截所有页 → ./annual-summary-output/shots/
  python3 snapshot.py index.html --pages 1,3,7 --out ./shots         # 只截指定页（从 1 开始）

需要本机装有 Chrome / Chromium / Edge（也可以用环境变量 CHROME 指定路径）。
截图使用页面自带的 ?static 预览模式：关闭动画，直接呈现每页的最终状态。
"""
import argparse
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor

CANDIDATES = [
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
    "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
    "google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "microsoft-edge", "msedge",
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
]


def find_chrome():
    if os.environ.get("CHROME"):
        return os.environ["CHROME"]
    for c in CANDIDATES:
        if os.path.isabs(c) and os.path.exists(c):
            return c
        w = shutil.which(c)
        if w:
            return w
    return None


def page_ids(chrome, html):
    """跑一遍页面，从渲染后的 DOM 里读出实际生成了哪些页。"""
    with tempfile.TemporaryDirectory() as prof:
        p = subprocess.run([chrome, "--headless=new", "--disable-gpu", "--user-data-dir=" + prof,
                            "--virtual-time-budget=1500", "--dump-dom", pathlib.Path(html).resolve().as_uri() + "?static"],
                           stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=90)
    return re.findall(r'class="page p-([a-z]+)', p.stdout.decode("utf-8", "replace"))


def shoot(chrome, html, page, out):
    d = os.path.dirname(html)
    wrapper = os.path.join(d, "_snap_%d.html" % page)
    with open(wrapper, "w", encoding="utf-8") as f:
        f.write('<!doctype html><meta charset="utf-8"><style>html,body{margin:0;background:#000}'
                'iframe{border:0;width:390px;height:844px;display:block;margin:0 auto}</style>'
                '<iframe src="%s?static#%d"></iframe>' % (os.path.basename(html), page))
    try:
        with tempfile.TemporaryDirectory() as prof:
            subprocess.run([chrome, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--user-data-dir=" + prof,
                            "--force-device-scale-factor=2", "--window-size=520,844", "--virtual-time-budget=3500",
                            "--screenshot=" + out, pathlib.Path(wrapper).resolve().as_uri()],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=120)
    finally:
        os.remove(wrapper)
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description="给 H5 逐页截图（手机尺寸）")
    ap.add_argument("html", help="render.py 生成的 index.html")
    ap.add_argument("--pages", help="要截的页码，逗号分隔（从 1 开始），默认全部")
    ap.add_argument("--out", help="截图目录，默认与 index.html 同级的 shots/")
    a = ap.parse_args(argv)
    chrome = find_chrome()
    if not chrome:
        print("✗ 没找到 Chrome / Chromium / Edge，无法截图。可以直接用浏览器打开 index.html 检查。")
        return 1
    html = os.path.abspath(a.html)
    out = os.path.abspath(a.out or os.path.join(os.path.dirname(html), "shots"))
    os.makedirs(out, exist_ok=True)
    ids = page_ids(chrome, html)
    pages = [int(x) for x in a.pages.split(",")] if a.pages else list(range(1, len(ids) + 1))
    if not pages:
        print("✗ 页面没有渲染出来，先用浏览器打开看看控制台有没有报错。")
        return 1
    jobs = []
    with ThreadPoolExecutor(max_workers=6) as ex:
        for p in pages:
            name = "%02d-%s.png" % (p, ids[p - 1] if 0 < p <= len(ids) else "page")
            jobs.append(ex.submit(shoot, chrome, html, p, os.path.join(out, name)))
    done = [j.result() for j in jobs]
    print("✅ %d 张截图 → %s" % (len(done), out))
    for f in done:
        print("   " + os.path.basename(f))
    return 0


if __name__ == "__main__":
    sys.exit(main())
