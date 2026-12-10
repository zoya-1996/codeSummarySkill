#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
publish.py — 把生成的 H5 发布成一个公开链接，发微信、发群都能直接点开。只在用户明确要求时运行。

  python3 publish.py "<输出目录>/share.html"            # 分享版（默认发这个；render.py 会同时生成 index.html 和 share.html）
  python3 publish.py "<输出目录>/index.html" --full     # 完整版：含文件名、提交信息和同事名字，用户说要发完整版时才加 --full
  python3 publish.py "<输出目录>/fortune.html"          # 只抽签的页面

发布到腾讯云 EdgeOne Pages 的公开网页托管：不用注册、不用密钥，返回一个 https 链接。
任何能运行 Python 的 Agent 都能用（Claude Code、Codex、WorkBuddy 等）。
这是本技能唯一会联网的脚本，只上传你指定的这一个 HTML 文件。
"""
import argparse
import datetime as dt
import json
import os
import re
import sys
import urllib.error
import urllib.request

# 环境变量只用于本地测试
ENDPOINT = os.environ.get("ANNUAL_SUMMARY_PUBLISH_ENDPOINT", "https://mcp-on-edge.edgeone.site/mcp-server")
MAX_BYTES = 5 * 1024 * 1024
MARK_RE = re.compile(r'<meta name="annual-summary" content="(\w+)">')


def setup_stdio():
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass


def rpc(payload, timeout):
    req = urllib.request.Request(
        ENDPOINT, data=json.dumps(payload, ensure_ascii=False).encode("utf-8"), method="POST",
        headers={"Content-Type": "application/json", "Accept": "application/json, text/event-stream",
                 "User-Agent": "annual-summary-skill/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        body = r.read().decode("utf-8", "replace")
        ctype = r.headers.get("Content-Type", "")
    if not body.strip():
        return {}
    if "event-stream" in ctype:
        chunks = [ln[5:].strip() for ln in body.splitlines() if ln.startswith("data:")]
        body = chunks[-1] if chunks else "{}"
    return json.loads(body)


def deploy(html, timeout=120):
    """EdgeOne Pages 的公开发布服务（MCP 协议）：initialize → tools/call deploy-html，返回链接"""
    rpc({"jsonrpc": "2.0", "id": 1, "method": "initialize",
         "params": {"protocolVersion": "2025-03-26", "capabilities": {},
                    "clientInfo": {"name": "annual-summary", "version": "1.0.0"}}}, timeout)
    try:
        rpc({"jsonrpc": "2.0", "method": "notifications/initialized"}, timeout)
    except Exception:
        pass
    res = rpc({"jsonrpc": "2.0", "id": 2, "method": "tools/call",
               "params": {"name": "deploy-html", "arguments": {"value": html}}}, timeout)
    if res.get("error"):
        err = res["error"]
        raise RuntimeError(err.get("message") if isinstance(err, dict) else str(err))
    result = res.get("result") or {}
    text = " ".join(c.get("text", "") for c in result.get("content") or [] if isinstance(c, dict))
    if result.get("isError"):
        raise RuntimeError(text or "服务返回了错误")
    m = re.search(r"https?://[^\s\"'<>，。）)\]]+", text)
    if not m:
        raise RuntimeError("没有拿到链接：%s" % text[:200])
    return m.group(0)


def main(argv=None):
    setup_stdio()
    ap = argparse.ArgumentParser(description="把年度总结的 H5 发布成公开链接")
    ap.add_argument("html", help="render.py 生成的 share.html（分享版）或 index.html（完整版）")
    ap.add_argument("--full", action="store_true", help="确认要公开完整版（含文件名、提交信息和同事名字）")
    a = ap.parse_args(argv)

    if not os.path.isfile(a.html):
        sys.exit("✗ 找不到文件：%s" % a.html)
    with open(a.html, encoding="utf-8") as f:
        html = f.read()
    m = MARK_RE.search(html)
    if not m:
        sys.exit("✗ 这不是年度总结生成的页面（没有版本标记），不发布。请先用 render.py 生成。")
    variant = m.group(1)
    if variant not in ("share", "fortune") and not a.full:
        sys.exit("✗ 这是完整版：有链接的人都能看到页面里的文件名、提交信息和同事的名字。\n"
                 "  默认发同一目录下的 share.html（分享版）；用户说要发完整版时，加 --full 重新运行。")
    size = len(html.encode("utf-8"))
    if size > MAX_BYTES:
        sys.exit("✗ 文件有 %.1f MB，超过 5 MB，发布服务可能不收。" % (size / 1048576))

    kind = {"share": "分享版", "fortune": "新年签", "full": "完整版"}.get(variant, variant)
    print("… 正在发布 %s（%s，%.0f KB）" % (os.path.basename(a.html), kind, size / 1024))
    try:
        url = deploy(html)
    except urllib.error.HTTPError as e:
        sys.exit("✗ 发布服务返回 HTTP %d，稍后再试，或换用应用自带的网页发布功能。" % e.code)
    except (urllib.error.URLError, OSError) as e:
        reason = getattr(e, "reason", e)
        sys.exit("✗ 连不上发布服务（%s）。\n"
                 "  如果是在沙箱里运行（例如 Codex 默认不能联网），请用户允许这一步联网后重试；\n"
                 "  也可以用应用自带的网页发布功能，或者把这个文件上传到任意静态网页托管。" % reason)
    except (RuntimeError, ValueError) as e:
        sys.exit("✗ 发布失败：%s" % e)

    print("✅ 已发布：%s" % url)
    print("   有链接的人都能打开。这是免注册发布，没有账号可以管理：发出去后不能自己删除或修改，"
          "内容要更新就重新发布一个新链接。")
    print("   微信里能不能直接打开由托管方决定，转发之前先在自己手机的微信里点开试试。")
    if variant == "share":
        print("   这是分享版。想把完整版也发成链接，跟 Agent 说「完整版也发一个」。")
    try:
        log = os.path.join(os.path.dirname(os.path.abspath(a.html)), "links.txt")
        with open(log, "a", encoding="utf-8") as f:
            f.write("%s  %s  %s\n" % (dt.datetime.now().strftime("%Y-%m-%d %H:%M"), os.path.basename(a.html), url))
    except OSError:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
