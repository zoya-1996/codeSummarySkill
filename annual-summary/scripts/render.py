#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
render.py — 把 data.json（collect.py 生成）+ story.json（Agent 写的文案）渲染成一个独立的 H5 文件。

输出是单个 HTML：样式、脚本、数据全部内联，不依赖任何网络资源，
可以直接双击打开、用手机浏览器打开，或作为文件发给别人。

用法：
  python3 render.py --dir ./annual-summary-output              # 读 dir/data.json + dir/story.json → dir/index.html + dir/share.html
  python3 render.py --data d.json --story s.json --out x.html
  python3 render.py --mode fortune --story s.json --name 小林      # 只生成新年签（可以没有 data.json）
  python3 render.py --demo office --open                        # 用内置示例预览：office、code 或 fortune
  （--dir 默认同时生成 index.html 完整版和 share.html 分享版；--share 只要分享版，--no-share 只要完整版）
"""
import argparse
import base64
import copy
import datetime as dt
import json
import os
import pathlib
import re
import sys
import webbrowser

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)
# 技能目录只有一层子目录（WorkBuddy 上传技能包只认「技能文件夹/子目录/文件」）：H5 模板、背景音乐和内置示例都平放在 assets/ 里
H5 = os.path.join(SKILL, "assets")
DEMO = os.path.join(H5, "demo-%s-%s.json")      # 内置示例：demo-<office|code|fortune>-<data|story>.json

PAGES = ["cover", "first", "numbers", "city", "timeline", "rhythm", "night", "holiday", "bug", "versions", "busiest",
         "recall", "together", "projects", "oldtimes", "wealth", "keywords", "badge", "letter", "finale", "fortune"]
PAGE_FIELDS = {"kicker", "headline", "body", "items", "words", "persona", "title", "subtitle", "desc", "tags",
               "greeting", "paragraphs", "signature", "lots"}
TOP_FIELDS = {"name", "title", "skip", "pages", "poster", "notes", "mode", "share"}
LEVELS = {"上上签", "上吉", "大吉", "中吉", "小吉", "吉"}


def setup_stdio():
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass


def load(path, required=True):
    if not path or not os.path.isfile(path):
        if required:
            sys.exit("✗ 找不到文件：%s" % path)
        return None
    with open(path, encoding="utf-8") as f:
        try:
            return json.load(f)
        except json.JSONDecodeError as e:
            sys.exit("✗ %s 不是合法的 JSON：%s" % (path, e))


def text_len(s):
    """按显示宽度估算字数：汉字算 1，英文、数字、空格算 0.55。"""
    return round(sum(0.55 if ord(ch) < 128 else 1 for ch in re.sub(r"\*\*", "", s or "")))


DEMO_PEOPLE = ("林夕", "阿舟", "小满")   # 内置示例里的虚构人物


def demo_leftovers(story, data):
    """story.json 里有没有从内置示例原样搬来的文字。示例的人和事都是虚构的，混进真实的总结就成了编造。
    只比对示例独有的句子（去掉空白后 ≥8 字）；模板默认文案里本来就有的通用句子不算"""
    def norm(s):
        return re.sub(r"\*\*|\s", "", s)

    def strings(x):
        if isinstance(x, dict):
            for v in x.values():
                yield from strings(v)
        elif isinstance(x, list):
            for v in x:
                yield from strings(v)
        elif isinstance(x, str):
            yield x

    try:
        with open(os.path.join(H5, "app.js"), encoding="utf-8") as f:
            tpl = norm(f.read())
        demo = set()
        for k in ("office", "code", "fortune"):
            with open(DEMO % (k, "story"), encoding="utf-8") as f:
                demo |= {norm(s) for s in strings(json.load(f)) if len(norm(s)) >= 8}
    except (OSError, ValueError):
        return []
    demo = {s for s in demo if s not in tpl}
    hits = [s for s in strings(story) if norm(s) in demo]
    warns = []
    if hits:
        eg = re.sub(r"\s+", " ", max(hits, key=len).replace("**", "")).strip()
        eg = eg[:24] + "…" if len(eg) > 24 else eg
        warns.append("story.json 里有 %d 处文字和内置示例一模一样（如「%s」）。示例里的人名、时间、文件名都是虚构的，"
                     "要换成这个用户自己的事" % (len(hits), eg))
    pages = story.get("pages") if isinstance(story.get("pages"), dict) else {}
    letter = pages.get("letter") if isinstance(pages.get("letter"), dict) else {}
    greet = letter.get("greeting") if isinstance(letter.get("greeting"), str) else ""
    name = story.get("name") if isinstance(story.get("name"), str) else ""
    me = (data.get("me") or {}).get("name") or ""
    for p in DEMO_PEOPLE:
        if p != me and (p == name.strip() or p in greet):
            warns.append("称呼里用了内置示例的虚构人物「%s」（数据里的称呼是「%s」）；用户真叫这个名字的话可以忽略" % (p, me or "你"))
            break
    return warns


# ───────────────────────────── 套话检查 ─────────────────────────────
# 年度总结最怕「谁都能用」：称号从现成的清单里挑，签总是早睡、松弛、深耕，换个数字套用示例的句子。
# 下面是模板兜底用的、旧版指南列过的和最常见的说法；命中了就提示 Agent 换成只属于这个用户的。

COMMON_TITLES = set("""
靠谱担当 代码耕耘者 人机合一 改稿大师 汇报达人 表格魔法师 笔耕不辍 深夜守灯人 捉虫大师 灯火不熄 多线程玩家 造物者 周末骑士
月亮合伙人 风雨无阻 终稿收割机 细水长流 夜猫子 时间管理大师 卷王 打工人 劳模 拼命三郎 斜杠青年 六边形战士 全能选手
""".split())
TITLE_CORES = ("守灯", "灯火", "多线", "造物", "耕耘", "捉虫", "改稿", "人机", "笔耕", "夜猫", "卷王", "打工", "劳模", "时间管理")
GENERIC_SUFFIX_RE = re.compile(r"(达人|大师|玩家|担当|高手|专家|能手|之王|王者|战士|骑士|勇士|收割机|永动机|守护者|探索者|开拓者|"
                               r"耕耘者|造物者|建造者|实干家|行动派|狂魔|狂人|收藏家|魔法师)$")
COMMON_TAGS = set("""
改稿达人 ppt高手 表格达人 夜猫子 捉虫高手 连续打卡 周末战士 开荒者 人机协作 多线程 越挫越勇 ai搭子 618老兵 靠谱担当 数据控 多项目
持续创造 ai协作 新项目收割机 新项目开荒 自律 高产 熬夜冠军 效率达人
""".split())
COMMON_LOT_WORDS = set("""
松弛 早睡 晴天 深耕 专注 长期主义 开花 丰收 被看见 出发 远方 勇敢 共创 并肩 定稿 一稿过 平安 好运 发光 团圆 留白 轻装 沉淀 生长
聚焦 稳步 清晰 突破 成长 坚持 顺利 开局 通关 开荒 破题 同行 安睡 自在 起步 开工 从容 笃定 健康 自由 热爱 精进 蓄力 绽放 向上
重启 破局 前行 安稳 顺遂 如意 早起 平衡 收获 好眠 无虫 圆满
""".split())
# 被写过太多次的句子：常见的鸡汤，加上旧版指南和示例里被反复照搬过的说法
CLICHES = ("未来可期", "星辰大海", "一路生花", "不负韶华", "乘风破浪", "披荆斩棘", "砥砺前行", "闪闪发光", "熠熠生辉", "都算数",
           "故事还在继续", "继续写下去", "不会被辜负", "时间会给你答案", "最好的自己", "热爱可抵", "向阳而生", "全力以赴", "所有的努力",
           "少一些深夜", "多一些晴天", "留一盏给自己", "继续一起把事做成", "那时的你还不知道", "希望那段时间你过得很好",
           "希望那是一次好好的旅行", "只有你记得", "你的队友里多了一位")
FRESH_N = 9    # 去掉数字、引号里的原文和标点后，连续 9 个字和示例 / 指南 / 模板一样，就算套用了同一个句式


def _k(s):
    return re.sub(r"\s+", "", s or "").lower()


def _strings(x, skip=()):
    if isinstance(x, dict):
        for k, v in x.items():
            if k not in skip:
                yield from _strings(v, skip)
    elif isinstance(x, list):
        for v in x:
            yield from _strings(v, skip)
    elif isinstance(x, str):
        yield x


def _skel(s):
    """句子的骨架：引号里的原文、数字、空白和标点都去掉，只留说法本身"""
    s = re.sub(r"「[^「」]*」", "「」", s)
    s = re.sub(r"\*\*|\s", "", s)
    s = re.sub(r"(?:\d+年)?\d+月\d+日|\d+年|\d+月", "0", s)   # 日期折成一个占位，免得「N 月 N 日」凑字数
    s = re.sub(r"\d+(?:[.,:：]\d+)*", "0", s)
    return re.sub(r"[，。！？；：、—…,.!?;:（）()“”\"'·~～]", "", s)


def _fresh_refs():
    """示例 story.json、文案指南里的例句、模板的默认文案：Agent 最容易照着写的三处"""
    demo, refs = [], []
    for k in ("office", "code", "fortune"):
        try:
            with open(DEMO % (k, "story"), encoding="utf-8") as f:
                demo.append(json.load(f))
        except (OSError, ValueError):
            pass
    for d in demo:
        refs += list(_strings(d))
    exact = {re.sub(r"\*\*|\s", "", s) for s in refs if len(s) >= 8}
    try:
        with open(os.path.join(SKILL, "references", "copywriting.md"), encoding="utf-8") as f:
            refs += re.findall(r"「([^「」]{6,})」", f.read())
    except OSError:
        pass
    try:
        with open(os.path.join(H5, "app.js"), encoding="utf-8") as f:
            js = f.read()
    except OSError:
        js = ""
    refs += re.findall(r"[\u4e00-\u9fff，。！？、；：「」—…]{6,}", js)
    grams = set()
    for t in refs:
        k = _skel(t)
        for i in range(len(k) - FRESH_N + 1):
            g = k[i:i + FRESH_N]
            if len(re.findall(r"[\u4e00-\u9fff]", g)) >= FRESH_N - 2:
                grams.add(g)
    pool = re.findall(r"\{\s*w:\s*'([^']+)',\s*v:\s*'([^']+)'", js)   # 内置签库
    lots = [l for d in demo for l in ((d.get("pages") or {}).get("fortune") or {}).get("lots") or [] if isinstance(l, dict)]
    titles = {_k(((d.get("pages") or {}).get("badge") or {}).get("title")) for d in demo} - {""}
    words = {w for w, _v in pool} | {l.get("word", "") for l in lots}
    verses = {_k(v) for _w, v in pool} | {_k(l.get("verse")) for l in lots}
    return grams, titles, words, verses, exact


def freshness(story, data=None):
    """套话检查：常见的称号和签词、被写过太多次的句子、换个数字照搬示例的句式"""
    pages = story.get("pages") if isinstance(story.get("pages"), dict) else {}
    share = story.get("share") if isinstance(story.get("share"), dict) else {}
    spages = share.get("pages") if isinstance(share.get("pages"), dict) else {}
    grams, demo_titles, demo_words, ref_verses, exact = _fresh_refs()
    warns = []

    if story.get("mode") != "fortune":
        b = pages.get("badge") if isinstance(pages.get("badge"), dict) else {}
        t = b.get("title") if isinstance(b.get("title"), str) else ""
        tt = _k(t)
        if not tt:
            warns.append("没写年度称号（pages.badge.title），页面会用模板里的通用称号。从 brief「称号和签的素材」里他自己的词想一个")
        elif tt in COMMON_TITLES or tt in demo_titles or any(c in tt for c in TITLE_CORES) or GENERIC_SUFFIX_RE.search(tt):
            warns.append("称号「%s」太常见了（现成的称号、示例里的称号，或「X 达人 / X 大师 / X 玩家」这类格式）。"
                         "换一个只属于他的：从 brief「称号和签的素材」里的原话、文件、时刻想起" % t.strip())
        if re.search(r"[0-9A-Za-z]", t):
            warns.append("称号「%s」里有数字或字母，印章里一格一个字会很怪，写成汉字" % t.strip())
        tags = [x for x in b.get("tags") or [] if isinstance(x, str)] if isinstance(b.get("tags"), list) else []
        plain = [x for x in tags if _k(x) in COMMON_TAGS or GENERIC_SUFFIX_RE.search(_k(x)) or any(c in _k(x) for c in TITLE_CORES)]
        if len(plain) >= 2:
            warns.append("称号的标签「%s」是谁都能用的标签，换成他自己的东西：一句原话、一个数字、一个文件" % "」「".join(plain))

    fortune = pages.get("fortune") if isinstance(pages.get("fortune"), dict) else {}
    lots = [l for l in fortune.get("lots") or [] if isinstance(l, dict)] if isinstance(fortune.get("lots"), list) else []
    common = [l.get("word") for l in lots if isinstance(l.get("word"), str) and
              (_k(l["word"]) in COMMON_LOT_WORDS or l["word"].strip() in demo_words)]
    if len(common) > 2:
        warns.append("新年签里有 %d 支用的是谁都能抽到的词（%s），最多留两支；其余换成从他自己的数据里引申出来的词"
                     % (len(common), "、".join(common)))
    copied = [l.get("word") or "?" for l in lots if _k(l.get("verse") if isinstance(l.get("verse"), str) else "") in ref_verses]
    if copied:
        warns.append("签「%s」的签文是内置签库或示例里的原句，换一句自己写的" % "」「".join(copied))

    # 「N 月最忙」要和数据对得上：页面会自动展开最忙的那个月，说错了一眼就看得出来
    months = [m for m in (data or {}).get("months") or [] if isinstance(m, dict) and m.get("events")]
    tl = pages.get("timeline") if isinstance(pages.get("timeline"), dict) else {}
    said = re.search(r"(\d{1,2})\s*月\s*最忙", tl.get("headline") if isinstance(tl.get("headline"), str) else "")
    if said and months:
        peak = max(months, key=lambda m: m["events"])
        if int(said.group(1)) != int(peak["month"][5:7]):
            warns.append("pages.timeline.headline 说 %s 月最忙，但数据里最忙的是 %d 月（%d 个足迹）。按数据改"
                         % (said.group(1), int(peak["month"][5:7]), peak["events"]))

    moments = (data or {}).get("moments") or {}
    for pid, key in (("first", "first"), ("night", "latestNight")):
        m, pg = moments.get(key), pages.get(pid)
        if not isinstance(m, dict) or not isinstance(pg, dict):
            continue
        raw = m.get("message") or m.get("name") or ""
        flat = _k("".join(x for x in _strings({k: pg.get(k) for k in ("headline", "body")})))
        keys = {_k(raw), _k(CONV_RE.sub("", raw)), _k(re.sub(r"\.[A-Za-z0-9]{1,8}$", "", raw))}
        if any(len(k) >= 6 and k[:10] in flat for k in keys):
            warns.append("pages.%s 的正文把卡片上的原话又写了一遍（「%s」）。这一页的卡片已经显示了日期、时刻、项目和这句原话；"
                         "正文写卡片上没有的：前因后果、和这一年别的事的呼应（见 brief「前后文」）"
                         % (pid, raw[:18] + "…" if len(raw) > 18 else raw))

    found, reused = [], []
    for where, pg in (("", pages), ("share.", spages)):
        for pid, pv in pg.items():
            for s in _strings(pv, skip=("signature", "kicker")):
                flat = re.sub(r"\*\*|\s", "", s)
                found += [c for c in CLICHES if c in flat and c not in found]
                if flat in exact:   # 一字不差的已经由 demo_leftovers 提示过
                    continue
                k = _skel(s)
                hit = next((k[i:i + FRESH_N] for i in range(len(k) - FRESH_N + 1) if k[i:i + FRESH_N] in grams), "")
                if hit:
                    one = re.sub(r"\s+", " ", s.replace("**", "")).strip()
                    reused.append("%s%s「%s」（撞了「%s」）" % (where, pid, one[:18] + "…" if len(one) > 18 else one,
                                                          hit.replace("0", "N").replace("「」", "「…」")))
    if found:
        warns.append("用了被写过太多次的说法：「%s」。换成只属于他的细节" % "」「".join(found[:6]))
    if reused:
        warns.append("有 %d 句和示例、指南或模板默认文案是同一个说法（换了数字也算），例如 %s。按这个人自己的事换个说法"
                     % (len(reused), "、".join(reused[:3])))
    return warns


# ───────────────────────────── 分享版 ─────────────────────────────
# 公开链接用：文件名、提交信息、项目名、同事名字在数据和文案里都打码或换成代号，网页源代码里也看不到原文。

SHARE_SKIP = ("recall", "projects", "oldtimes", "keywords")   # 这几页本身就是原话和名字的清单
SKIP_CN = {"recall": "还记得吗", "projects": "作品", "oldtimes": "旧时光", "keywords": "关键词"}
# 这些页的文案很少写到具体的人和事，分享版保留你写的文案；其余页面的正文换回模板文案（模板用的是已打码的数据），
# 除非 story.json 的 share.pages 里给了专门写的分享版
SHARE_PROSE_PAGES = {"cover", "numbers", "rhythm", "wealth", "badge", "fortune"}
SHARE_DROP_FIELDS = ("body", "items", "paragraphs")
BLOCK = "█"
GENERIC_WORDS = set("""
周报 月报 日报 年报 周会 例会 会议 会议纪要 纪要 会议记录 工作 工作计划 工作总结 年度计划 年度总结 年终总结 年终汇报 汇报 述职
复盘 方案 计划 总结 报告 预算 决算 报表 数据 统计 表格 清单 模板 草稿 初稿 图表 截图 图片 照片 海报 封面 设计 设计稿 原型
需求 文档 说明 手册 培训 笔记 想法 待办 资料 素材 归档 个人 学习 读书笔记 日记 简报 通知 公告 演讲 讲稿 课件 作业 论文 简介
介绍 目录 大纲 提纲 规划 排期 进度 季度总结 季度汇报 半年总结 年中总结 年中汇报 想做的事 新年计划 工作日志 值班表 排班表
私密文件 周计划 月计划 年计划 备忘 备忘录 灵感 收集 下载 桌面 文稿 项目 代码 测试 示例
readme index main app src lib docs doc test tests spec utils util config package license changelog notes note todo
draft final copy backup demo example sample report plan summary slides deck sheet data image images img assets
style styles script scripts home about blog code project projects work personal misc tmp temp
h5 app web api sdk ui pc ios android 小程序 官网 后台 管理后台 系统 平台 助手 工具 网站 前端 后端 服务 服务端 客户端 插件 脚本
机器人 bot admin server client frontend backend service website site tool tools plugin cli core common shared mobile
""".split())
VER_TOKEN_RE = re.compile(r"^(v\d+(\.\d+)*|\d{1,8}|第?[一二三四五六七八九十\d]+[版稿]|真的?最终版?\d*|最终版?\d*|终稿|终版|定稿|初稿|"
                          r"草稿|修改版?|修订版?|确认版?|改|新|旧|备份|副本|打死不改版?|不改了|copy|final|draft|bak|old|new|"
                          r"\(\d+\)|（\d+）)$", re.I)
CONV_RE = re.compile(r"^\s*([A-Za-z]+)(\([^)]*\))?!?:\s*")


def _blocks(s):
    return BLOCK * min(max(len(s.strip()), 2), 6)


def _generic(tok):
    t = re.sub(r"[\d\s]+", "", tok or "").lower()
    return not t or t in GENERIC_WORDS or bool(VER_TOKEN_RE.match((tok or "").strip()))


def _mask_title(s):
    """标题按分隔符切开：通用词、版本号、日期保留，其余打码。「年终汇报_最终版」不变，「云栖焕新方案_v3」→「██████_v3」"""
    parts = re.split(r"([_\-\s·.,，、（）()\[\]【】]+)", s or "")
    return "".join(x if (i % 2 or _generic(x)) else _blocks(x) for i, x in enumerate(parts))


class _Share:
    def __init__(self):
        self.labels = {"项目": {}, "同事": {}}
        self.pairs = {}        # 原文 → 打码后，用来替换文案
        self.secrets = set()   # 不应该出现在分享版里的原文，用来最后检查
        self.msgs = set()      # 其中的提交信息（引号里出现一部分时整段打码）

    def label(self, kind, name):
        m = self.labels[kind]
        if name not in m:
            i = len(m)
            m[name] = "%s %s" % (kind, chr(65 + i) if i < 26 else i + 1)
        return m[name]

    def proj(self, n):
        if not isinstance(n, str) or not n or _generic(n):
            return n
        lab = self.label("项目", n)
        self.pairs[n] = lab
        self.secrets.add(n)
        return lab

    def person(self, n):
        if not isinstance(n, str) or not n or n == "你":
            return n
        lab = self.label("同事", n)
        self.pairs[n] = lab
        self.secrets.add(n)
        return lab

    def file(self, path):
        if not isinstance(path, str) or not path:
            return path
        parts = re.split(r"([/\\])", path)
        out = []
        for i, x in enumerate(parts):
            if i % 2:
                out.append(x)
            elif i == len(parts) - 1:
                m = re.match(r"^(.*?)((?:\.[A-Za-z0-9]{1,8})?)$", x)
                stem, ext = m.group(1), m.group(2)
                ms = _mask_title(stem)
                if ms != stem:
                    self.pairs[stem] = ms
                    self.secrets.add(stem)
                out.append(ms + ext)
            else:
                out.append(x if _generic(x) else _blocks(x))
        masked = "".join(out)
        if masked != path:
            self.pairs[path] = masked
        return masked

    def msg(self, m0):
        if not isinstance(m0, str) or not m0:
            return m0
        m = CONV_RE.match(m0)
        head = (m.group(1).lower() + ": ") if m else ""
        body = (m0[m.end():] if m else m0).strip()
        if not body:
            return m0
        masked = head + _blocks(body)
        self.pairs[m0] = masked
        if len(body) >= 4:
            self.pairs[body] = _blocks(body)
            self.secrets.add(body)
            self.msgs.add(body)
        return masked

    def alias(self, label, text):
        """项目的别名（README 标题、项目名的各段）也换成代号；中文的段再加上前缀，「云朵记账助手」→「云朵记账」「云朵」"""
        for part in re.split(r"[\s_\-·.,，、:：|/（）()\[\]【】]+", text or ""):
            if len(part) < 2 or _generic(part):
                continue
            self.pairs.setdefault(part, label)
            if re.fullmatch(r"[\u4e00-\u9fff]{3,}", part):
                for k in range(2, len(part)):
                    if not _generic(part[:k]):
                        self.pairs.setdefault(part[:k], label)

    def moment(self, m):
        if not isinstance(m, dict):
            return
        if "project" in m:
            m["project"] = self.proj(m["project"])
        if m.get("message"):
            m["message"] = self.msg(m["message"])
        if m.get("file"):
            m["file"] = self.file(m["file"])
        if isinstance(m.get("name"), str) and ("file" in m or m.get("kind") in ("save", "create")):
            m["name"] = self.file(m["name"])
        if "hash" in m:
            m["hash"] = ""
        if isinstance(m.get("text"), str):
            m["text"] = self.file(m["text"]) if re.search(r"\.[A-Za-z0-9]{1,8}$", m["text"]) else self.msg(m["text"])
        if isinstance(m.get("files"), list):
            m["files"] = [self.file(x) for x in m["files"]]
        if isinstance(m.get("projects"), list):
            m["projects"] = [self.proj(x) for x in m["projects"]]
        if "who" in m:
            m["who"] = self.person(m["who"])
        for x in m.get("people") or []:
            if isinstance(x, dict):
                x["name"] = self.person(x.get("name"))
        for k in ("items", "commits", "messages"):
            if isinstance(m.get(k), list):
                for x in m[k]:
                    self.moment(x)

    def data(self, data):
        d = copy.deepcopy(data)
        for p in d.get("projects") or []:        # 先给作品里的项目编号，A、B、C 和作品顺序一致
            self.proj(p.get("name"))
        for k, m in (d.get("moments") or {}).items():
            self.moment(m)
        for m in d.get("nightTop") or []:
            self.moment(m)
        for h in d.get("holidays") or []:
            for it in h.get("items") or []:
                self.moment(it)
        for m in d.get("emotional") or []:
            self.moment(m)
        d["topFiles"], d["keywords"] = [], []
        for t in d.get("teammates") or []:
            if t.get("kind", "human") == "human":
                t["name"] = self.person(t.get("name"))
            t["projects"] = [self.proj(x) for x in t.get("projects") or []]
        for t in d.get("aiPartners") or []:
            t["projects"] = [self.proj(x) for x in t.get("projects") or []]
        for mo in d.get("months") or []:
            for p in mo.get("projects") or []:
                p["name"] = self.proj(p.get("name"))
            for x in mo.get("samples") or []:       # 当月的原话：先登记成要隐去的内容，再整段去掉
                self.moment(x)
            mo["samples"] = []
        for wk in (d.get("weeks") or {}).values():   # 每周：项目换成代号，那条原话不带进分享版
            if isinstance(wk, dict):
                self.moment(wk)
                wk.pop("text", None)
                wk.pop("kind", None)
        docs = d.get("docs") or {}
        for f in docs.get("families") or []:
            f["project"] = self.proj(f.get("project"))
            nm = f.get("name") or ""
            f["name"] = _mask_title(nm)
            if f["name"] != nm:
                self.pairs[nm] = f["name"]
                self.secrets.add(nm)
            f["files"] = [self.file(x) for x in f.get("files") or []]
        for k in ("mostRevised", "longestEdit"):
            x = docs.get(k)
            if isinstance(x, dict):
                x["name"] = self.file(x.get("name"))
                x["project"] = self.proj(x.get("project"))
        for lst in ("projects", "oldProjects", "newProjects"):
            for p in d.get(lst) or []:
                orig = p.get("name")
                p["name"] = self.proj(orig)
                if "id" in p:
                    p["id"] = self.proj(p["id"])
                if p["name"] != orig and isinstance(orig, str):
                    self.alias(p["name"], orig)
                    self.alias(p["name"], p.get("readmeTitle"))
                for k in ("description", "readmeTitle", "remote"):
                    v = p.get(k)
                    if isinstance(v, str) and v.strip():
                        if len(v.strip()) >= 2 and not _generic(v):
                            self.pairs[v] = p["name"] if k == "readmeTitle" else _blocks(v)
                            self.secrets.add(v.strip())
                        p[k] = ""
                if "recentFiles" in p:
                    p["recentFiles"] = []
                self.moment(p.get("first"))
        self.moment((d.get("career") or {}).get("first"))
        # 「偷懒式提交」（update、wip、修改……）本来就没有内容，分享版照留，不算泄露
        for x in d.get("lazy") or []:
            t = x[0] if isinstance(x, list) and x else x
            if isinstance(t, str):
                self.secrets.discard(t.strip())
                self.pairs.pop(t, None)
        d.setdefault("meta", {})["share"] = True
        return d

    def text(self, s):
        if not isinstance(s, str) or not s:
            return s
        for orig, lab in sorted(self.pairs.items(), key=lambda kv: -len(kv[0])):
            if len(orig) >= 2 and orig in s:
                s = s.replace(orig, lab)
        # 引号里的一段如果是文件名或提交信息的一部分（「…打死不改版」「订单重复扣款」），同样打码，版本号照留
        def quoted(m):
            frag = m.group(2)
            core = re.sub(r"^(…|\.\.\.)+|(…|\.\.\.)+$", "", frag).strip()   # 「Add tests for…」这种截断的引用
            if len(core) < 4:
                return m.group(0)
            if any(core in x for x in self.msgs if len(x) >= len(core)):
                return m.group(1) + _blocks(core) + m.group(3)
            if any(core in x for x in self.secrets if len(x) >= len(core)):
                return m.group(1) + _mask_title(core) + m.group(3)
            return m.group(0)
        s = re.sub(r"([「《“])([^」》”]{2,80})([」》”])", quoted, s)
        return re.sub(r"((?:项目|同事) [A-Z0-9]+)(?=[\u4e00-\u9fff])", r"\1 ", s)   # 「同事 A还在」→「同事 A 还在」

    def story(self, story):
        s = copy.deepcopy(story or {})
        over = s.pop("share", None)
        s.pop("notes", None)
        # 分享版专用文案里不该出现名字和文件内容；出现了照样替换成代号，并提醒改写
        blob = json.dumps(over, ensure_ascii=False) if isinstance(over, dict) else ""
        self.override_hits = sorted({o for o in self.pairs if len(o) >= 2 and o in blob}, key=len, reverse=True)
        if not isinstance(s.get("pages"), dict):
            s["pages"] = {}
        for pid, page in s["pages"].items():
            if pid not in SHARE_PROSE_PAGES and isinstance(page, dict):
                for f in SHARE_DROP_FIELDS:
                    page.pop(f, None)
        if isinstance(over, dict):
            for k in ("name", "title", "poster"):
                if k in over:
                    s[k] = over[k]
            for pid, fields in (over.get("pages") or {}).items():
                if isinstance(fields, dict):
                    s["pages"].setdefault(pid, {}).update(fields)
        skip = set(s.get("skip") or []) | set((over or {}).get("skip") or []) | set(SHARE_SKIP)
        s["skip"] = sorted(skip)
        pages = s.get("pages") if isinstance(s.get("pages"), dict) else {}
        for pid in SHARE_SKIP:
            pages.pop(pid, None)

        def walk(x, key=None):
            if isinstance(x, dict):
                return {k: (v if k == "name" and key is None else walk(v, k)) for k, v in x.items()}
            if isinstance(x, list):
                return [walk(v, key) for v in x]
            return self.text(x) if isinstance(x, str) else x
        return walk(s)

    def leaks(self, data, story):
        blob = json.dumps([data, story], ensure_ascii=False)
        return sorted({x for x in self.secrets if len(x) >= 2 and x in blob}, key=len, reverse=True)


def make_share(data, story):
    """返回分享版的 data、story，以及给 Agent 的提示：还没隐去的原文、share 里提到的名字、有没有分享版的信"""
    sh = _Share()
    d = sh.data(data)
    s = sh.story(story)
    letter = (((story or {}).get("share") or {}).get("pages") or {}).get("letter") or {}
    return d, s, {"leaks": sh.leaks(d, s), "hits": sh.override_hits, "letter": bool(letter.get("paragraphs"))}


def check_story(story):
    """温和检查：列出写错、用不上或在手机上会排版难看的地方。不阻止渲染（缺的文案有默认值兜底）。"""
    warns = []
    if not isinstance(story, dict):
        return ["story.json 顶层应该是一个对象"]
    for k in story:
        if k not in TOP_FIELDS:
            warns.append("顶层字段「%s」不认识（可用：%s）" % (k, "、".join(sorted(TOP_FIELDS))))
    for pid, page in (story.get("pages") or {}).items():
        if pid not in PAGES:
            warns.append("页面「%s」不存在（可用：%s）" % (pid, "、".join(PAGES)))
            continue
        if not isinstance(page, dict):
            warns.append("pages.%s 应该是对象" % pid)
            continue
        for f in page:
            if f not in PAGE_FIELDS:
                warns.append("pages.%s.%s 不会被使用" % (pid, f))
        head = page.get("headline")
        if isinstance(head, str):
            for line in head.split("\n"):
                if text_len(line) > 13:
                    warns.append("pages.%s.headline 有一行 %d 字（>13），手机上会折成三行；改短，或在逗号后加 \\n 断开：%s"
                                 % (pid, text_len(line), line[:20]))
        body = page.get("body")
        if body is not None and not isinstance(body, (list, str)):
            warns.append("pages.%s.body 应该是字符串数组" % pid)
        for s in ([head] if isinstance(head, str) else []) + (body if isinstance(body, list) else []):
            if isinstance(s, str) and s.count("**") % 2:
                warns.append("pages.%s 里的 ** 高亮没有成对：%s" % (pid, s[:30]))
        for s in body if isinstance(body, list) else []:
            if isinstance(s, str) and text_len(s) > 90:
                warns.append("pages.%s.body 有一段 %d 字（>90），读起来会累，拆短一点" % (pid, text_len(s)))
        limits = {"timeline": 18, "projects": 60, "oldtimes": 30}
        if pid in limits and isinstance(page.get("items"), dict):
            for k, v in page["items"].items():
                if isinstance(v, str) and text_len(v) > limits[pid]:
                    warns.append("pages.%s.items[%s] %d 字（建议 ≤%d）" % (pid, k, text_len(v), limits[pid]))
        if pid == "recall" and page.get("items") is not None:
            its = page["items"]
            if not isinstance(its, list) or not all(isinstance(x, dict) for x in its):
                warns.append("pages.recall.items 应该是数组，每项形如 {\"text\": 原话或文件名, \"date\": \"2026-04-09\", \"time\": \"23:48\", \"project\": …, \"note\": 翻开后的一句}")
            else:
                if not 3 <= len(its) <= 6:
                    warns.append("pages.recall.items 建议 4–6 张（现在 %d 张；少于 3 张这一页不会出现）" % len(its))
                for i, x in enumerate(its):
                    if not x.get("text") or not re.match(r"^\d{4}-\d{2}-\d{2}$", str(x.get("date") or "")):
                        warns.append("pages.recall.items[%d] 需要 text 和 date（YYYY-MM-DD），否则这张不会出现" % i)
                    if isinstance(x.get("note"), str) and text_len(x["note"]) > 22:
                        warns.append("pages.recall.items[%d].note %d 字（卡片背面只有一行，建议 ≤22）" % (i, text_len(x["note"])))
        if pid == "badge" and isinstance(page.get("title"), str) and not 2 <= len(page["title"].replace(" ", "")) <= 6:
            warns.append("pages.badge.title 建议 2–6 个字（印章里放得下，4 个字最好看）")
        if pid == "fortune" and page.get("lots") is not None:
            lots = page["lots"]
            if not isinstance(lots, list) or not lots:
                warns.append("pages.fortune.lots 应该是非空数组")
            else:
                if not 4 <= len(lots) <= 10:
                    warns.append("pages.fortune.lots 建议 6–8 支（现在 %d 支）" % len(lots))
                for i, lot in enumerate(lots):
                    if not isinstance(lot, dict) or not lot.get("word"):
                        warns.append("pages.fortune.lots[%d] 缺少 word" % i)
                        continue
                    if not 1 <= len(lot["word"]) <= 4:
                        warns.append("签「%s」的关键词建议 1–4 个字" % lot["word"])
                    if text_len(lot.get("verse", "")) > 20:
                        warns.append("签「%s」的签文 %d 字（建议 ≤16）" % (lot["word"], text_len(lot.get("verse", ""))))
                    if text_len(lot.get("reading", "")) > 60:
                        warns.append("签「%s」的解签 %d 字（建议 ≤50）" % (lot["word"], text_len(lot.get("reading", ""))))
                    if lot.get("level") and lot["level"] not in LEVELS:
                        warns.append("签「%s」的 level「%s」建议用：%s" % (lot["word"], lot["level"], "、".join(sorted(LEVELS))))
    for s in story.get("skip") or []:
        if s not in PAGES:
            warns.append("skip 里的「%s」不是页面名" % s)
    sh = story.get("share")
    if sh is not None:
        if not isinstance(sh, dict):
            warns.append("share 应该是对象，例如 {\"pages\": {\"letter\": {\"paragraphs\": [...]}}}")
        else:
            for k in sh:
                if k not in ("name", "title", "poster", "pages", "skip"):
                    warns.append("share.%s 不会被使用（可用：name、title、poster、pages、skip）" % k)
            if isinstance(sh.get("pages"), dict):
                for w in check_story({"pages": sh["pages"]}):
                    warns.append(("share." + w) if w.startswith("pages.") else ("分享版" + w))
    if story.get("mode") not in (None, "full", "fortune"):
        warns.append("mode 只能是 full 或 fortune")
    return warns


def computer_user_name():
    """新年签模式既没有 data.json 也没给名字时，和 collect.py 一样用电脑用户名"""
    try:
        sys.dont_write_bytecode = True
        if HERE not in sys.path:
            sys.path.insert(0, HERE)
        import collect
        return next((n for n in (collect.usable_name(x, strict=True) for x in collect.os_user_names()) if n), "")
    except Exception:
        return ""


def stub_data(year, name):
    """新年签模式可以没有 data.json：造一份最小的数据骨架。"""
    today = dt.date.today()
    y = year or (today.year + 1 if today.month >= 10 else today.year)
    return {"version": "1.0.0",
            "meta": {"label": str(y - 1), "labelBig": str(y - 1), "labelSmall": "", "nextLabel": str(y),
                     "since": "%d-01-01" % (y - 1), "until": "%d-12-31" % (y - 1), "today": today.isoformat(),
                     "end": today.isoformat(), "daysTotal": 365, "daysElapsed": 0, "partial": False,
                     "persona": "mixed", "verb": "保存", "mode": "fortune"},
            "me": {"name": name or "你"}, "totals": {}, "daily": {}, "hourly": [0] * 24, "weekday": [0] * 7,
            "months": [], "moments": {}, "docs": {}, "traits": [], "teammates": [], "aiPartners": [],
            "projects": [], "oldProjects": [], "keywords": [], "wealth": {}}


def js_literal(obj):
    s = json.dumps(obj, ensure_ascii=False, separators=(",", ":"))
    # 防止数据里的 </script> 或 <!-- 提前结束脚本；U+2028/2029 在老引擎里不能出现在字符串里
    return s.replace("<", "\\u003c").replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")


def possessive(name):
    """「林夕的」「Mia 的」：中文名后面不空格，英文名后面空一格"""
    name = name or "你"
    return name + ("的" if "\u4e00" <= name[-1] <= "\u9fff" else " 的")


def build(data, story, mode, variant="full"):
    with open(os.path.join(H5, "index.html"), encoding="utf-8") as f:
        html = f.read()

    def inline_css(m):
        with open(os.path.join(H5, m.group(1)), encoding="utf-8") as f:
            return "<style>\n" + f.read() + "\n</style>"

    def inline_js(m):
        with open(os.path.join(H5, m.group(1)), encoding="utf-8") as f:
            return "<script>\n" + f.read() + "\n</script>"

    html = re.sub(r'<link rel="stylesheet" href="([^"]+)">', inline_css, html)
    html = re.sub(r'<script src="([^"]+)"></script>', inline_js, html)
    meta = data.get("meta", {})
    name = (story or {}).get("name") or data.get("me", {}).get("name") or "你"
    if mode == "fortune":
        title = "%s %s 新年签" % (possessive(name), meta.get("nextLabel", ""))
        desc = "抽一支属于你的年度关键词"
    else:
        title = "%s %s 年度总结" % (possessive(name), meta.get("label", ""))
        desc = (story or {}).get("title") or "那些亮着灯的夜晚"
    esc = lambda s: (s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;"))
    html = html.replace("__TITLE__", esc(title)).replace("__DESCRIPTION__", esc(desc))
    # 版本标记：publish.py 靠它区分分享版和完整版
    html = html.replace('<meta charset="utf-8">', '<meta charset="utf-8">\n<meta name="annual-summary" content="%s">' % variant, 1)
    payload = "<script>window.__DATA__=%s;window.__STORY__=%s;</script>" % (js_literal(data), js_literal(story or {}))
    # 背景音乐文件（可选）：模板目录里有 bgm.mp3 / bgm.m4a 就嵌进页面，没有就由 music.js 弹内置的小曲
    for ext in ("mp3", "m4a"):
        bgm = os.path.join(H5, "bgm." + ext)
        if os.path.isfile(bgm):
            with open(bgm, "rb") as f:
                payload += '\n<script>window.__BGM__="%s";</script>' % base64.b64encode(f.read()).decode("ascii")
            break
    return html.replace("<!--__PAYLOAD__-->", payload)


def main(argv=None):
    setup_stdio()
    ap = argparse.ArgumentParser(description="把 data.json + story.json 渲染成单文件 H5")
    ap.add_argument("--dir", help="同时包含 data.json / story.json 的目录（输出也放这里）")
    ap.add_argument("--data")
    ap.add_argument("--story")
    ap.add_argument("--out")
    ap.add_argument("--mode", choices=["full", "fortune"], help="full：完整年度总结（默认）；fortune：只出新年签")
    ap.add_argument("--year", type=int, help="新年签模式且没有 data.json 时，签上的年份（默认明年）")
    ap.add_argument("--name", help="新年签模式且没有 data.json 时，怎么称呼用户（不给就用电脑用户名）")
    ap.add_argument("--demo", nargs="?", const="office", choices=["office", "code", "fortune"], help="用内置示例预览")
    ap.add_argument("--share", action="store_true",
                    help="只生成分享版（公开链接用）：文件名、提交信息、项目名、同事名字打码或换成代号，默认输出 share.html")
    ap.add_argument("--no-share", action="store_true", help="只生成完整版，不顺带生成 share.html")
    ap.add_argument("--open", action="store_true", help="渲染后用浏览器打开")
    a = ap.parse_args(argv)

    if a.demo:
        data_p, story_p = DEMO % (a.demo, "data"), DEMO % (a.demo, "story")
        out_default = os.path.abspath("annual-summary-demo-%s.html" % a.demo)
    elif a.dir:
        data_p = a.data or os.path.join(a.dir, "data.json")
        story_p = a.story or os.path.join(a.dir, "story.json")
        out_default = None
    else:
        data_p, story_p, out_default = a.data, a.story, None

    story = load(story_p, required=False) or {}
    mode = a.mode or story.get("mode") or "full"
    if mode == "fortune" and (not data_p or not os.path.isfile(data_p)):
        data = stub_data(a.year, a.name or story.get("name") or computer_user_name())
    else:
        if not data_p:
            ap.error("需要 --dir、--data 或 --demo（新年签模式可以只给 --story）")
        data = load(data_p)
    if mode == "fortune":
        data.setdefault("meta", {})["mode"] = "fortune"
        story["mode"] = "fortune"
    if not story:
        print("ℹ 没有 story.json，将全部使用默认文案（建议先写好文案再渲染）")
    for w in check_story(story):
        print("⚠ " + w)
    if not a.demo and isinstance(story, dict) and story:
        for w in demo_leftovers(story, data) + freshness(story, data):
            print("⚠ " + w)
    base_dir = a.dir or (os.path.dirname(os.path.abspath(data_p)) if data_p and os.path.isfile(data_p) else
                         (os.path.dirname(os.path.abspath(story_p)) if story_p else os.getcwd()))
    # 完整版和分享版：默认两份都生成（index.html + share.html）；--share 只生成分享版，--no-share 只生成完整版
    if a.share:
        full_out = None
        share_out = a.out or (out_default.replace(".html", "-share.html") if out_default else None) \
            or os.path.join(base_dir, "share.html" if mode != "fortune" else "fortune-share.html")
    else:
        full_out = a.out or out_default or os.path.join(base_dir, "fortune.html" if mode == "fortune" else "index.html")
        share_out = None
        if mode == "full" and not a.demo and not a.no_share:
            share_out = (os.path.join(os.path.dirname(full_out), "share.html") if os.path.basename(full_out) == "index.html"
                         else re.sub(r"(\.html?)?$", "-share.html", full_out, count=1))

    def write(path, html, what):
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(html)
        print("✅ 已生成%s %s（%.0f KB）" % (what, os.path.abspath(path), len(html.encode("utf-8")) / 1024))

    if full_out:
        write(full_out, build(data, story, mode, "fortune" if mode == "fortune" else "full"), "完整版" if share_out else "")
        skipped = set(story.get("skip") or [])
        if skipped:
            print("   跳过的页面：%s" % "、".join(sorted(skipped)))
    if share_out:
        sdata, sstory, rep = make_share(data, story)
        write(share_out, build(sdata, sstory, mode, "share"), "分享版")
        print("   分享版：文件名、提交信息、项目名、同事名字已打码或换成代号；不出现「%s」这几页"
              % "」「".join(SKIP_CN[x] for x in SHARE_SKIP))
        if mode == "full" and not rep["letter"]:
            print("⚠ 分享版的信现在是模板文案。在 story.json 的 share.pages.letter 里写一封不提名字和文件内容的信"
                  "（写法见 references/copywriting.md「分享版的信」），分享版会更有温度")
        if rep["hits"]:
            print("⚠ share 里提到了「%s」等 %d 处名字或文件内容，分享版已自动换成代号；最好改写成不提具体名字的说法"
                  % ("」「".join(h[:12] for h in rep["hits"][:3]), len(rep["hits"])))
        if rep["leaks"]:
            print("⚠ 分享版里还有 %d 处原文没能自动隐去（如「%s」）。在 story.json 的 share.pages 里给这些段落写一个不带细节的版本后重新渲染"
                  % (len(rep["leaks"]), rep["leaks"][0][:20]))
        # 称号、新年签这些页会把你写的文案原样带进分享版，里面引用的原文会被打成方块，读起来不顺
        spages = sstory.get("pages") if isinstance(sstory.get("pages"), dict) else {}
        blocked = [(pid, x) for pid in sorted(SHARE_PROSE_PAGES) for x in _strings(spages.get(pid) or {}) if BLOCK in x]
        if blocked and not a.demo:
            cn = {"badge": "称号", "fortune": "新年签", "cover": "封面", "numbers": "数字", "city": "亮灯的城",
                  "rhythm": "作息", "wealth": "财富"}
            pids = sorted({p for p, _x in blocked})
            eg = re.sub(r"\s+", " ", blocked[0][1]).strip()
            print("⚠ 分享版的「%s」页有 %d 处引用被打成了方块（如「%s」）。这几页会原样带进分享版：把引用的文件名、提交信息改成转述，"
                  "或者在 share.pages 里给分享版另写这一句（例如 share.pages.%s）"
                  % ("」「".join(cn.get(p, p) for p in pids), len(blocked), eg[:24] + "…" if len(eg) > 24 else eg, pids[0]))
    print("   预览某一页：地址后加 #页码（如 #5）；无动画静态预览：?static#5")
    if a.open:
        webbrowser.open(pathlib.Path(full_out or share_out).resolve().as_uri())
    return 0


if __name__ == "__main__":
    sys.exit(main())
