#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
make_demo.py — 生成虚构的示例工作区，用来预览和测试「年度总结」。不随 skill 发布。

  python3 make_demo.py /tmp/demo-code --kind code      # 程序员：带完整 git 历史的仓库 + 没有 git 的项目
  python3 make_demo.py /tmp/demo-office --kind office  # 办公：Word/PPT/Excel/PDF/设计稿，文件里带真实的文档属性

  python3 ../annual-summary-lights/scripts/collect.py /tmp/demo-code --me azhou@example.com --no-auto-identity --outdir /tmp/out-code
  python3 ../annual-summary-lights/scripts/collect.py /tmp/demo-office --me 林夕 --no-auto-identity --outdir /tmp/out-office
  （加 --no-auto-identity 是为了不读这台电脑的用户名和 git 设置，生成的数据和包里的示例一致）

程序员示例：阿舟 <azhou@example.com>；队友老王、小雨、Chen Jie、Mia；dependabot（机器人）和 Claude（AI 伙伴）。
办公示例：林夕（品牌市场经理）；同事王总、小李、阿杰，客户 Lisa。Office 文件只含文档属性，不保证能用 Office 打开。
目标目录会被清空重建，请只指向一个专用的临时目录。
"""
import argparse
import datetime as dt
import html
import os
import random
import shutil
import subprocess
import sys
import zipfile

TZ = dt.timezone(dt.timedelta(hours=8))
ME = ("阿舟", "azhou@example.com")
LW = ("老王", "laowang@example.com")
XY = ("小雨", "xiaoyu@example.com")
CJ = ("Chen Jie", "chenjie@example.com")
MIA = ("Mia", "mia@example.com")
BOT = ("dependabot[bot]", "49699333+dependabot[bot]@users.noreply.github.com")
CLAUDE = "Co-Authored-By: Claude <noreply@anthropic.com>"

R = random.Random(20261208)
WORDS = ["order", "cart", "coupon", "user", "price", "sku", "stock", "refund", "notify", "token", "cache", "retry",
         "item", "detail", "banner", "member", "point", "search", "filter", "page", "query", "state", "config",
         "logger", "client", "event", "queue", "lock", "version", "note", "vector", "prompt", "summary", "embed",
         "chunk", "theme", "color", "space", "radius", "shadow", "address", "logistics", "channel", "bill"]

TPL = {
    ".ts": ["export const {a} = ({b}: number) => {b} * {n}", "export async function {a}(id: string) {{",
            "  const res = await request.get(`/api/{w}/${{id}}`)", "  return res.data", "}}",
            "import {{ {a} }} from '@/utils/{w}'", "type {A} = {{ id: string; {w}: number }}",
            "  if (!{b}) return null", "const {a} = ref<{A} | null>(null)"],
    ".vue": ["<template>", "  <view class=\"{w}-card\">{{{{ {a} }}}}</view>", "</template>",
             "<script setup lang=\"ts\">", "const {a} = computed(() => {b}.value * {n})", "</script>",
             "  <button @tap=\"{a}\">{w}</button>", "watch({a}, () => {b}.value = {n})"],
    ".go": ["func (s *Service) {A}(ctx context.Context, id int64) error {{",
            "\tif err := s.repo.{A}(ctx, id); err != nil {{", "\t\treturn fmt.Errorf(\"{w}: %w\", err)", "\t}}",
            "\treturn nil", "}}", "\t{a} := s.cache.Get(ctx, \"{w}:\"+strconv.FormatInt(id, 10))",
            "type {A} struct {{ ID int64; {B} string }}"],
    ".py": ["def {a}(self, {b}):", "    return self.{w}.get({b}, {n})", "class {A}:", "    \"\"\"{w} helper\"\"\"",
            "    {a} = await client.{w}({b})", "import {w}", "    if not {b}:", "        raise ValueError(\"{w}\")"],
    ".tsx": ["export function {A}() {{", "  const [{a}, set{A}] = useState({n})",
             "  return <div className=\"{w}\">{{{a}}}</div>", "}}"],
    ".wxml": ["<view class=\"{w}\">", "  <text>{{{{{a}}}}}</text>", "</view>",
              "<image src=\"{{{{{a}}}}}\" mode=\"aspectFill\" />"],
    ".scss": [".{w} {{", "  padding: {n}px;", "  color: #{hex};", "}}", "  border-radius: {n}px;"],
    ".md": ["## {w}", "这一段记录了 {w} 的设计思路。", "- {w}：{n} 项", ""],
    ".java": ["public int {a}(int[] nums) {{", "    int {b} = {n};", "    return {b};", "}}",
              "    for (int i = 0; i < nums.length; i++) {{", "    }}"],
    ".js": ["export function {a}({b}) {{", "  return {b}.filter(x => x.{w})", "}}",
            "const {a} = localStorage.getItem('{w}')"],
    ".rb": ["def {a}", "  @{w} = {n}", "end"],
    ".html": ["<div class=\"{w}\">", "  <h2>{w}</h2>", "</div>"],
    ".frag": ["float {a} = sin(uTime * {n}.0);", "vec3 {a} = mix(colA, colB, {b});", "gl_FragColor = vec4({a}, 1.0);"],
}
TPL[".wxss"] = TPL[".scss"]
TPL[".glsl"] = TPL[".frag"]


def ident():
    return R.choice(WORDS) + R.choice(WORDS).capitalize() + str(R.randint(1, 99))


def gen_line(path):
    ext = os.path.splitext(path)[1]
    t = R.choice(TPL.get(ext, TPL[".md"]))
    a, b = ident(), R.choice(WORDS)
    return t.format(a=a, A=a[0].upper() + a[1:], b=b, B=b.capitalize(), w=R.choice(WORDS),
                    n=R.randint(1, 480), hex="%06x" % R.randint(0, 0xFFFFFF))


LINES = {"feat": (15, 90, 0, 15), "fix": (2, 20, 1, 12), "refactor": (20, 80, 20, 80), "perf": (5, 40, 3, 30),
         "style": (3, 25, 2, 15), "chore": (1, 8, 0, 5), "docs": (5, 30, 0, 8), "test": (10, 50, 0, 10),
         "init": (40, 120, 0, 0), "other": (2, 20, 0, 8)}

# ─────────────────────────── 仓库定义 ───────────────────────────
REPOS = {
    "shop-mall": {
        "files": ["src/pages/home/index.vue", "src/pages/order/detail.vue", "src/pages/cart/index.vue",
                  "src/components/CouponPopup.vue", "src/components/GoodsCard.vue", "src/api/order.ts",
                  "src/api/goods.ts", "src/store/cart.ts", "src/utils/price.ts", "src/utils/request.ts",
                  "miniprogram/pages/index/index.wxml", "miniprogram/pages/index/index.wxss",
                  "miniprogram/pages/index/index.ts", "src/styles/theme.scss", "src/utils/price.test.ts",
                  "docs/api.md"],
        "hot": {"src/pages/order/detail.vue": 6, "src/utils/price.ts": 4, "src/store/cart.ts": 3},
        "static": {"README.md": "# 云栖商城\n\n基于 Vue3 + 微信小程序的电商项目：首页推荐、购物车、优惠券、订单与物流追踪。\n",
                   "package.json": '{\n  "name": "shop-mall",\n  "description": "云栖商城 · 电商小程序与 H5",\n'
                                   '  "version": "3.2.0"\n}\n'},
        "msgs": {
            "feat": ["feat(cart): 购物车支持批量删除", "feat: 新增优惠券领取弹窗", "feat(order): 订单详情页展示物流轨迹",
                     "feat: 首页接入猜你喜欢推荐流", "feat(search): 搜索联想 + 历史记录", "feat: 商品详情页支持视频播放",
                     "feat: 会员积分签到", "feat: 地址簿支持智能识别粘贴", "feat(home): 新人专享楼层",
                     "feat: 订单列表支持按状态筛选", "feat: 分享海报生成", "feat: 商品收藏与降价提醒"],
            "fix": ["fix: 修复 iOS 下单页白屏", "fix(cart): 数量为 0 时仍可结算", "fix: 优惠券叠加计算错误",
                    "fix: 安卓低版本图片不显示", "fix: 支付成功后订单状态未刷新", "fix: 首页轮播在小屏上溢出",
                    "fix: 地址选择器回显异常", "fix: 价格精度丢失 0.01", "fix: 修复登录态过期后无限跳转"],
            "refactor": ["refactor: 抽离价格计算为纯函数", "refactor(order): 订单状态机重写", "refactor: 请求层统一错误处理"],
            "perf": ["perf: 商品列表虚拟滚动，首屏提速 40%", "perf: 图片懒加载 + webp", "perf: 首页接口合并"],
            "style": ["style: 结算页按钮间距调整", "style: 暗黑模式适配", "style: 商品卡片圆角统一为 12px"],
            "chore": ["chore: 升级依赖", "chore: 配置预发环境", "chore: eslint 规则调整"],
            "docs": ["docs: 补充接口文档", "docs: 更新 README"],
            "test": ["test: 价格计算单测", "test: 购物车用例补全"],
        },
    },
    "pay-service": {
        "files": ["internal/order/service.go", "internal/order/repo.go", "internal/pay/wechat.go",
                  "internal/pay/alipay.go", "internal/notify/retry.go", "internal/refund/refund.go",
                  "cmd/server/main.go", "internal/order/service_test.go", "docs/flow.md"],
        "hot": {"internal/order/service.go": 6, "internal/pay/wechat.go": 2},
        "static": {"README.md": "# pay-service\n\n统一支付服务：微信 / 支付宝渠道接入、回调通知、退款与对账。\n",
                   "go.mod": "module github.com/yunqi/pay-service\n\ngo 1.24\n"},
        "msgs": {
            "feat": ["feat: 接入微信支付分", "feat(refund): 支持部分退款", "feat: 对账单自动下载", "feat: 支付渠道动态路由",
                     "feat: 新增支付宝花呗分期", "feat(notify): 回调通知重试队列"],
            "fix": ["fix: 回调验签失败时重试", "fix: 退款金额四舍五入问题", "fix: 订单超时关闭任务漏单",
                    "fix: 修复对账差异 0.01 元", "fix: 并发下单库存超卖"],
            "refactor": ["refactor: 支付渠道抽象为接口", "refactor: 拆分 order 与 payment 模块"],
            "perf": ["perf: 订单查询加索引，P99 降到 40ms", "perf: 回调处理改为异步"],
            "style": ["style: gofmt"], "chore": ["chore: 升级 Go 1.24", "chore: Dockerfile 多阶段构建"],
            "docs": ["docs: 支付状态流转图"], "test": ["test: 退款流程集成测试", "test: mock 支付渠道"],
        },
    },
    "ai-notes": {
        "files": ["app/main.py", "app/retriever.py", "app/summarize.py", "app/prompts.py", "web/src/App.tsx",
                  "web/src/NoteCard.tsx", "web/src/theme.scss", "tests/test_retriever.py", "docs/design.md"],
        "hot": {"app/retriever.py": 3, "web/src/App.tsx": 2},
        "static": {"README.md": "# ai-notes\n\n给自己做的 AI 笔记助手：导入 Markdown 笔记，自动摘要、相似笔记推荐、知识库问答。\n",
                   "pyproject.toml": '[project]\nname = "ai-notes"\ndescription = "一个会帮你回顾笔记的 AI 小助手"\n'},
        "msgs": {
            "feat": ["feat: Markdown 笔记导入", "feat: 向量检索 + 相似笔记推荐", "feat: 接入大模型自动生成摘要",
                     "feat: Prompt 模板管理", "feat: 每日回顾卡片", "feat: 笔记双链", "feat(web): 暗色主题",
                     "feat: 语音速记转文字", "feat: 知识库问答"],
            "fix": ["fix: 中文分词导致检索不准", "fix: 长文本摘要截断", "fix: embedding 批量请求超时重试"],
            "refactor": ["refactor: 检索管线拆成 retriever / ranker"], "perf": ["perf: 向量索引改用 HNSW"],
            "style": ["style: 卡片阴影与留白"], "chore": ["chore: 配置 GitHub Actions"],
            "docs": ["docs: 写下设计思路"], "test": ["test: 检索召回率用例"],
        },
    },
    "design-tokens": {
        "files": ["src/colors.ts", "src/spacing.ts", "src/motion.ts", "docs/usage.md"],
        "hot": {"src/colors.ts": 3},
        "static": {"README.md": "# design-tokens\n\n团队共用的设计变量：色板、间距、圆角、动效曲线。\n",
                   "package.json": '{\n  "name": "@yunqi/design-tokens",\n  "description": "团队共享的设计 Token"\n}\n'},
        "msgs": {"feat": ["feat: 新增暗黑模式色板", "feat: 间距 token", "feat: 动效曲线 token"],
                 "fix": ["fix: 色值对比度不足"], "docs": ["docs: token 使用说明"], "chore": ["chore: 构建产物瘦身"],
                 "refactor": ["refactor: 色板按语义重新命名"], "perf": ["perf: 按需导出"], "style": ["style: 统一命名"],
                 "test": ["test: 色值快照"]},
    },
}
OLD_REPOS = {
    "todo-app": (dt.date(2019, 7, 14), dt.date(2019, 12, 20), 46,
                 ["src/App.vue", "src/components/TodoItem.vue", "src/store.js", "src/main.js"],
                 {"README.md": "# todo-app\n\n学 Vue 时写的第一个待办清单。\n",
                  "package.json": '{\n  "name": "todo-app",\n  "description": "我的第一个 Vue 项目：待办清单"\n}\n'},
                 ["init: todo-app 第一次提交", "feat: 添加任务", "feat: 完成 / 取消完成", "feat: 本地存储",
                  "style: 换个好看的配色", "fix: 刷新后数据丢失", "feat: 拖拽排序", "docs: README"]),
    "leetcode": (dt.date(2018, 9, 3), dt.date(2019, 4, 11), 112,
                 ["python/two_sum.py", "python/linked_list.py", "python/dp.py", "java/Solution.java"],
                 {"README.md": "# leetcode\n\n刷题记录，一天一道。\n"},
                 ["add: 0001 两数之和", "add: 0015 三数之和", "add: 0206 反转链表", "add: 0053 最大子序和",
                  "add: 0070 爬楼梯", "fix: 边界条件", "add: 0146 LRU 缓存", "add: 0200 岛屿数量"]),
    "blog": (dt.date(2020, 3, 8), dt.date(2021, 5, 30), 41,
             ["_posts/2020-03-08-hello.md", "_posts/2020-12-31-review.md", "_layouts/post.html",
              "assets/main.scss", "_plugins/toc.rb"],
             {"README.md": "# blog\n\n用 Jekyll 搭的个人博客，写过一些读书笔记和年终总结。\n"},
             ["init blog", "post: 我的第一篇博客", "post: 读《代码大全》笔记", "style: 主题换成暗色",
              "post: 2020 年终总结", "fix: 图片路径", "post: 关于坚持"]),
}


def at(y, m, d, h, mi, s=0):
    return dt.datetime(y, m, d, h, mi, s, tzinfo=TZ)


def commit(when, author, repo, msg, cat, files=None, body=""):
    return {"dt": when, "author": author, "repo": repo, "msg": msg, "cat": cat, "files": files, "body": body}


def pick_files(repo, cat):
    spec = REPOS[repo]
    fs = spec["files"]
    if cat == "docs":
        cand = [f for f in fs if f.endswith(".md")]
    elif cat == "style":
        cand = [f for f in fs if f.endswith((".scss", ".wxss", ".vue", ".tsx"))] or fs
    elif cat == "test":
        cand = [f for f in fs if "test" in f] or fs
    else:
        cand = [f for f in fs if not f.endswith(".md")]
    weights = [spec["hot"].get(f, 1) for f in cand]
    k = 1 if cat in ("chore", "docs", "style") else R.choice([1, 1, 2, 2, 3])
    out = []
    for _ in range(k):
        f = R.choices(cand, weights)[0]
        if f not in out:
            out.append(f)
    return out


def pick_cat():
    return R.choices(["feat", "fix", "refactor", "perf", "style", "chore", "docs", "test"],
                     [34, 28, 8, 6, 8, 8, 4, 4])[0]


LAZY = ["update", "wip", "fix", "改了一下", "update readme"]
EMO = ["求求你别再报错了", "fix: 这次一定修好了", "typo", "又是时区问题，服了", "fix: 应该好了吧？？"]


def pick_msg(repo, cat):
    r = R.random()
    if r < 0.025:
        return R.choice(LAZY), "other"
    if r < 0.035:
        m = R.choice(EMO)
        return m, "fix"
    return R.choice(REPOS[repo]["msgs"].get(cat) or REPOS[repo]["msgs"]["feat"]), cat


def gen(year, end):
    out = []
    blocked = set()

    def block(a, b):
        d = a
        while d <= b:
            blocked.add(d)
            d += dt.timedelta(days=1)

    block(dt.date(year, 1, 1), dt.date(year, 1, 1))
    block(dt.date(year, 2, 14), dt.date(year, 2, 23))     # 春节假期
    block(dt.date(year, 5, 1), dt.date(year, 5, 5))       # 五一
    block(dt.date(year, 8, 3), dt.date(year, 8, 18))      # 年假：16 天
    block(dt.date(year, 9, 25), dt.date(year, 9, 25))     # 中秋
    block(dt.date(year, 10, 1), dt.date(year, 10, 7))     # 国庆
    block(dt.date(year, 11, 3), dt.date(year, 11, 3))     # 上线日（单独编排）
    block(dt.date(year, 12, 7), dt.date(year, 12, 31))    # 年末（单独编排）
    streak = (dt.date(year, 3, 2), dt.date(year, 3, 24))

    d = dt.date(year, 1, 2)
    while d <= end:
        if d in blocked:
            d += dt.timedelta(days=1)
            continue
        weekend = d.weekday() >= 5
        if streak[0] <= d <= streak[1]:
            n = R.randint(3, 8)
        elif weekend:
            n = R.randint(1, 4) if R.random() < 0.26 else 0
        else:
            n = R.randint(2, 10) if R.random() < 0.82 else 0
        if d == dt.date(year, 4, 9):
            n = 2
        for _ in range(n):
            r = R.random()
            if weekend:
                h = R.choice([10, 11, 14, 15, 16, 20, 21, 22, 23])
            elif r < 0.03:
                h = R.randint(7, 9)
            elif r < 0.22:
                h = R.randint(10, 11)
            elif r < 0.58:
                h = R.randint(14, 18)
            elif r < 0.90:
                h = R.randint(19, 23)
            else:
                h = R.randint(0, 2)
            if d == dt.date(year, 1, 2) or d == dt.date(year, 4, 9):
                h = max(h, 10) if h >= 3 else 10
                if d == dt.date(year, 4, 9):
                    h = R.choice([10, 11])
            when = at(d.year, d.month, d.day, h, R.randint(0, 59), R.randint(0, 59))
            if h <= 2:
                if (d + dt.timedelta(days=1)) in blocked:
                    when = when.replace(hour=23)
                else:
                    when += dt.timedelta(days=1)
            m = d.month
            if weekend and d >= dt.date(year, 5, 2) and R.random() < 0.7:
                repo = "ai-notes"
            else:
                if m <= 4:
                    w = {"shop-mall": 50, "pay-service": 45, "design-tokens": 5}
                elif m <= 7:
                    w = {"shop-mall": 40, "pay-service": 25, "ai-notes": 30, "design-tokens": 5}
                elif m <= 10:
                    w = {"shop-mall": 35, "pay-service": 20, "ai-notes": 40, "design-tokens": 5}
                else:
                    w = {"shop-mall": 55, "pay-service": 20, "ai-notes": 25}
                if d < dt.date(year, 5, 2):
                    w.pop("ai-notes", None)
                repo = R.choices(list(w), list(w.values()))[0]
            cat = pick_cat()
            msg, cat = pick_msg(repo, cat)
            body = CLAUDE if (repo == "ai-notes" and d >= dt.date(year, 6, 1) and R.random() < 0.22) else ""
            out.append(commit(when, ME, repo, msg, cat, body=body))
        d += dt.timedelta(days=1)

    # ── 编排好的「名场面」
    Y = year
    out.append(commit(at(Y, 1, 2, 9, 47), ME, "shop-mall", "chore: 新年第一提，升级依赖", "chore"))
    out.append(commit(at(Y, 2, 16, 21, 13), ME, "pay-service", "hotfix: 红包活动倒计时时区不对", "fix"))
    out.append(commit(at(Y, 2, 19, 10, 2), ME, "shop-mall", "fix: 春节物流停运提示文案", "fix"))
    battle = [("14:13", "fix: 订单状态偶现不同步"), ("15:02", "fix: 加日志排查回调顺序"), ("15:47", "fix: 回调幂等校验"),
              ("16:30", "fix: 再试一次"), ("17:55", "fix: 加分布式锁"), ("19:20", "fix: 锁超时时间调整"),
              ("20:41", "fix: 还是不行，回滚锁方案"), ("22:16", "fix: 改用乐观锁 + 版本号"), ("23:48", "fix: 终于好了！！！")]
    for t, msg in battle:
        hh, mm = map(int, t.split(":"))
        out.append(commit(at(Y, 4, 9, hh, mm), ME, "pay-service", msg, "fix",
                          files=["internal/order/service.go"] + (["internal/notify/retry.go"] if hh < 17 else [])))
    out.append(commit(at(Y, 4, 17, 3, 42), ME, "pay-service", "fix: 修复并发下订单重复扣款", "fix",
                      files=["internal/order/service.go", "internal/order/repo.go"]))
    out.append(commit(at(Y, 5, 2, 15, 20), ME, "ai-notes", "init: 第一行代码，给自己做个笔记助手", "init",
                      files=["app/main.py", "web/src/App.tsx"]))
    for (h, mi, who, msg, cat) in [(22, 15, ME, "feat: 618 会场楼层配置", "feat"),
                                   (22, 40, LW, "fix: 倒计时组件在 iOS 上跳秒", "fix"),
                                   (23, 5, XY, "style: 会场头图适配刘海屏", "style"),
                                   (23, 50, ME, "fix: 优惠券叠加计算错误", "fix"),
                                   (24, 20, LW, "chore: 预发环境验证通过", "chore"),
                                   (24, 48, XY, "fix: 楼层图片懒加载闪烁", "fix"),
                                   (25, 30, ME, "chore: 618 发布，大家辛苦了", "chore")]:
        out.append(commit(at(Y, 6, 12, 0, 0) + dt.timedelta(hours=h, minutes=mi), who, "shop-mall", msg, cat))
    out.append(commit(at(Y, 9, 25, 22, 30), ME, "ai-notes", "feat: 中秋快乐，给笔记加了个月亮主题", "feat"))
    out.append(commit(at(Y, 10, 24, 10, 24), ME, "ai-notes", "feat: 1024 快乐，给自己埋个彩蛋", "feat"))
    launch = ["chore: 上线前最后一次依赖检查", "fix: 秒杀按钮防抖", "fix: 大促倒计时偏差 1 秒", "feat: 双十一主会场",
              "fix: 主会场楼层顺序", "style: 会场配色调整", "fix: 优惠券门槛文案", "perf: 会场首屏图片预加载",
              "fix: 购物车满减提示", "chore: 预发验证", "fix: 价格展示四舍五入", "feat: 跨店满减", "fix: iOS 返回白屏",
              "chore: 灰度 10%", "fix: 灰度用户埋点缺失", "chore: 灰度 50%", "fix: 订单列表分页重复",
              "fix: 物流信息为空时兜底", "chore: 全量发布 v3.2.0", "fix: 安卓分享海报模糊", "fix: 地址回显",
              "fix: 库存提示延迟", "perf: 降级推荐接口", "fix: 支付回跳丢参数", "chore: 监控告警阈值",
              "fix: 秒杀库存显示负数", "fix: 再修一次秒杀库存", "fix: 秒杀库存这次真的好了", "chore: 回归测试通过",
              "fix: 夜间模式按钮看不清", "fix: 优惠券弹窗重复弹出", "chore: 补充日志", "fix: 订单导出时区",
              "docs: 上线记录", "fix: 首页推荐兜底数据", "chore: 值班交接", "chore: 收工，晚安"]
    t0 = at(Y, 11, 3, 9, 12)
    t1 = at(Y, 11, 3, 23, 58)
    step = (t1 - t0) / (len(launch) - 1)
    for i, msg in enumerate(launch):
        when = t0 + step * i + dt.timedelta(minutes=R.randint(-6, 6) if 0 < i < len(launch) - 1 else 0)
        out.append(commit(when, ME, "shop-mall", msg, "fix" if msg.startswith("fix") else "chore"))
    out.append(commit(at(Y, 11, 11, 0, 12), ME, "shop-mall", "chore: 双十一零点值守，一切正常", "chore"))
    for (h, mi, msg) in [(10, 31, "feat: 年度回顾卡片"), (15, 8, "fix: 回顾卡片日期错位"), (18, 20, "docs: 更新 README，写下年终小结")]:
        if dt.date(Y, 12, 7) <= end:
            out.append(commit(at(Y, 12, 7, h, mi), ME, "ai-notes", msg, "docs" if msg.startswith("docs") else "feat"))
    out = [c for c in out if c["dt"].date() <= end]

    # ── 队友（含往年）
    def mates(person, repo, start, stop, p, lo, hi, hours=(10, 19)):
        d = start
        while d <= stop:
            if d.weekday() < 5 and d not in blocked and R.random() < p:
                for _ in range(R.randint(lo, hi)):
                    when = at(d.year, d.month, d.day, R.randint(*hours), R.randint(0, 59))
                    cat = pick_cat()
                    out.append(commit(when, person, repo, R.choice(REPOS[repo]["msgs"].get(cat) or ["update"]), cat))
            d += dt.timedelta(days=1)

    mates(LW, "shop-mall", dt.date(Y - 2, 3, 20), end, 0.62, 1, 4)
    mates(XY, "shop-mall", dt.date(Y - 1, 9, 1), end, 0.55, 1, 3)
    mates(CJ, "pay-service", dt.date(Y - 1, 1, 10), end, 0.6, 1, 4)
    mates(MIA, "design-tokens", dt.date(Y - 1, 6, 1), end, 0.12, 1, 2)
    d = dt.date(Y - 1, 1, 6)
    while d <= end:
        out.append(commit(at(d.year, d.month, d.day, 8, 0), BOT, "shop-mall",
                          "chore(deps): bump axios from 1.7.%d to 1.7.%d" % (d.day % 9, d.day % 9 + 1), "chore"))
        d += dt.timedelta(days=7)
    # 我在往年的提交
    for repo, start in (("shop-mall", dt.date(Y - 2, 3, 15)), ("pay-service", dt.date(Y - 1, 1, 10)),
                        ("design-tokens", dt.date(Y - 1, 6, 1))):
        d = start
        first = True
        while d < dt.date(Y, 1, 1):
            if first or (d.weekday() < 5 and R.random() < (0.35 if repo != "design-tokens" else 0.08)):
                for _ in range(1 if first else R.randint(1, 5)):
                    h = R.choice([10, 11, 14, 15, 16, 17, 19, 20, 21])
                    cat = "init" if first else pick_cat()
                    msg = ("init: %s 项目初始化" % repo) if first else pick_msg(repo, cat)[0]
                    out.append(commit(at(d.year, d.month, d.day, h, R.randint(0, 59)), ME, repo, msg, cat))
                    first = False
            d += dt.timedelta(days=1)
    return out


def write_repo(path, name, commits, static, files_all, tags=()):
    os.makedirs(path, exist_ok=True)
    subprocess.run(["git", "init", "-q", "-b", "main", path], check=True)
    commits.sort(key=lambda c: c["dt"])
    contents = {}
    stream = []
    marks = {}
    for i, c in enumerate(commits, 1):
        nm, em = c["author"]
        ts = int(c["dt"].timestamp())
        msg = c["msg"] + ("\n\n" + c["body"] if c["body"] else "")
        mb = msg.encode("utf-8")
        hdr = "commit refs/heads/main\nmark :%d\nauthor %s <%s> %d +0800\ncommitter %s <%s> %d +0800\ndata %d\n" % (
            i, nm, em, ts, nm, em, ts, len(mb))
        stream.append(hdr.encode("utf-8") + mb + b"\n")
        files = list(c["files"] or [])
        if not files:
            files = pick_files(name, c["cat"]) if name in REPOS else [R.choice(files_all)]
        if i == 1:
            for sp, txt in static.items():
                data = txt.encode("utf-8")
                stream.append(("M 100644 inline %s\ndata %d\n" % (sp, len(data))).encode() + data + b"\n")
        lo, hi, dlo, dhi = LINES.get(c["cat"], LINES["other"])
        for fp in files:
            lines = contents.setdefault(fp, [])
            add, dele = R.randint(lo, hi), R.randint(dlo, dhi)
            for _ in range(min(dele, len(lines))):
                lines.pop(R.randrange(len(lines)))
            pos = R.randint(0, len(lines))
            lines[pos:pos] = [gen_line(fp) for _ in range(add)]
            while len(lines) > 260:
                lines.pop(R.randrange(len(lines)))
            data = ("\n".join(lines) + "\n").encode("utf-8")
            stream.append(("M 100644 inline %s\ndata %d\n" % (fp, len(data))).encode() + data + b"\n")
        stream.append(b"\n")
        marks[c["dt"]] = i
        c["mark"] = i
    for tag, when in tags:
        cand = [c for c in commits if c["dt"] <= when]
        if cand:
            stream.append(("reset refs/tags/%s\nfrom :%d\n\n" % (tag, cand[-1]["mark"])).encode())
    p = subprocess.run(["git", "-C", path, "fast-import", "--quiet"], input=b"".join(stream))
    if p.returncode != 0:
        sys.exit("fast-import 失败：%s" % name)
    subprocess.run(["git", "-C", path, "reset", "-q", "--hard", "main"], check=True)


def write_plain(path, files, times):
    """没有 git 的项目：写文件并把修改时间设成给定的时刻。"""
    for (rel, text), when in zip(files, times):
        fp = os.path.join(path, rel)
        os.makedirs(os.path.dirname(fp), exist_ok=True)
        with open(fp, "w", encoding="utf-8") as f:
            f.write(text)
        ts = when.timestamp()
        os.utime(fp, (ts, ts))




# ─────────────────────────── 办公示例 ───────────────────────────
OFFICE_ME = "林夕"
CORE_XML = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
            '<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
            'xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:dcterms="http://purl.org/dc/terms/" '
            'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">'
            '<dc:title>{title}</dc:title><dc:creator>{creator}</dc:creator><cp:lastModifiedBy>{last}</cp:lastModifiedBy>'
            '<cp:revision>{rev}</cp:revision>'
            '<dcterms:created xsi:type="dcterms:W3CDTF">{created}</dcterms:created>'
            '<dcterms:modified xsi:type="dcterms:W3CDTF">{modified}</dcterms:modified></cp:coreProperties>')
APP_XML = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
           '<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties">'
           '<TotalTime>{mins}</TotalTime><Pages>{pages}</Pages><Words>{words}</Words><Slides>{slides}</Slides>'
           '<Application>{app}</Application></Properties>')
APPS = {".docx": "Microsoft Office Word", ".pptx": "Microsoft Office PowerPoint", ".xlsx": "Microsoft Excel"}


def utc(d):
    return d.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def touch(fp, when):
    ts = when.timestamp()
    os.utime(fp, (ts, ts))


def office_file(root, rel, created, modified, rev=3, mins=30, pages=0, words=0, slides=0,
                creator=OFFICE_ME, last=OFFICE_ME):
    fp = os.path.join(root, rel)
    os.makedirs(os.path.dirname(fp), exist_ok=True)
    ext = os.path.splitext(fp)[1].lower()
    with zipfile.ZipFile(fp, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", '<?xml version="1.0" encoding="UTF-8"?>'
                   '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"/>')
        z.writestr("docProps/core.xml", CORE_XML.format(
            title=html.escape(os.path.splitext(os.path.basename(rel))[0]), creator=html.escape(creator),
            last=html.escape(last), rev=rev, created=utc(created), modified=utc(modified)))
        z.writestr("docProps/app.xml", APP_XML.format(mins=mins, pages=pages, words=words, slides=slides,
                                                      app=APPS.get(ext, "Microsoft Office")))
    touch(fp, modified)


def plain_file(root, rel, when, data=b"demo"):
    fp = os.path.join(root, rel)
    os.makedirs(os.path.dirname(fp), exist_ok=True)
    with open(fp, "wb") as f:
        f.write(data)
    touch(fp, when)


def pdf_file(root, rel, when, pages=6):
    stamp = when.strftime("%Y%m%d%H%M%S").encode()
    body = b"%PDF-1.4\n" + b"".join(b"%d 0 obj << /Type /Page >> endobj\n" % (i + 3) for i in range(pages))
    body += b"1 0 obj << /CreationDate (D:" + stamp + b") /ModDate (D:" + stamp + b") >> endobj\n%%EOF\n"
    plain_file(root, rel, when, body)


def make_office(dest, Y, end):
    def t(m, d, h, mi, y=None):
        return at(y or Y, m, d, h, mi)

    files = 0

    def ok(when):
        return when.date() <= end

    def doc(rel, created, modified, **kw):
        nonlocal files
        if ok(modified):
            office_file(dest, rel, created, modified, **kw)
            files += 1

    # 根目录：散落的文件
    doc("2026工作计划.docx", t(1, 2, 9, 31), t(1, 2, 11, 5), rev=6, mins=95, pages=4, words=2300)
    doc("部门通讯录.xlsx", t(3, 2, 10, 0, Y - 1), t(3, 18, 14, 20), rev=21, mins=40)
    doc("春节值班表.xlsx", t(2, 9, 15, 0), t(2, 16, 20, 5), rev=5, mins=25)           # 除夕
    doc("中秋礼盒采购清单.xlsx", t(9, 18, 10, 0), t(9, 25, 21, 30), rev=8, mins=50)   # 中秋

    # 周报：每周五傍晚，忙的时候拖到晚上
    d = dt.date(Y, 1, 9)
    skip = {dt.date(Y, 2, 13), dt.date(Y, 2, 20), dt.date(Y, 8, 7), dt.date(Y, 8, 14), dt.date(Y, 10, 2)}
    while d <= end:
        if d not in skip:
            late = d.month in (6, 11) or R.random() < 0.15
            h0 = R.choice([17, 17, 18]) if not late else R.choice([20, 21, 22])
            c = at(d.year, d.month, d.day, h0, R.randint(0, 40))
            m = c + dt.timedelta(minutes=R.randint(25, 80))
            doc("周报/林夕-周报-%02d%02d.docx" % (d.month, d.day), c, m, rev=R.randint(3, 8), mins=R.randint(20, 45),
                pages=R.randint(2, 3), words=R.randint(800, 1500),
                last=OFFICE_ME if R.random() > 0.2 else "Microsoft Office 用户")
        d += dt.timedelta(days=7)

    # 会议纪要：工作日白天
    topics = ["周会", "品牌评审", "渠道沟通", "预算评审", "内容排期", "供应商沟通", "直播复盘", "年度规划", "跨部门对齐"]
    blocked = set()
    for a_, b_ in ((dt.date(Y, 2, 14), dt.date(Y, 2, 23)), (dt.date(Y, 5, 1), dt.date(Y, 5, 5)),
                   (dt.date(Y, 8, 1), dt.date(Y, 8, 16)), (dt.date(Y, 10, 1), dt.date(Y, 10, 8))):
        x = a_
        while x <= b_:
            blocked.add(x)
            x += dt.timedelta(days=1)
    for _ in range(46):
        d = dt.date(Y, 1, 5) + dt.timedelta(days=R.randint(0, 340))
        if d.weekday() >= 5 or d in blocked or d > end:
            continue
        c = at(d.year, d.month, d.day, R.choice([10, 11, 14, 15, 16]), R.randint(0, 59))
        doc("会议纪要/%02d%02d-%s.docx" % (d.month, d.day, R.choice(topics)), c,
            c + dt.timedelta(minutes=R.randint(30, 100)), rev=R.randint(2, 6), mins=R.randint(15, 50),
            pages=R.randint(1, 3), words=R.randint(500, 1800))

    # 客户项目：品牌焕新（3–5 月），方案改了五版
    P = "客户-云栖商城-品牌焕新/"
    for i, (m, d_, h, mi, name, rev, mins, sl) in enumerate([
            (3, 10, 18, 40, "品牌焕新方案_v1.pptx", 12, 300, 26), (3, 24, 21, 15, "品牌焕新方案_v2.pptx", 19, 420, 30),
            (4, 8, 19, 5, "品牌焕新方案_v3.pptx", 24, 510, 33), (4, 20, 23, 10, "品牌焕新方案_v4.pptx", 31, 640, 35),
            (5, 6, 17, 30, "品牌焕新方案_定稿.pptx", 35, 700, 36)]):
        doc(P + name, t(3, 9, 10, 0), t(m, d_, h, mi), rev=rev, mins=mins, slides=sl)
    doc(P + "报价单.xlsx", t(3, 11, 9, 50), t(3, 12, 16, 10), rev=9, mins=60)
    doc(P + "报价单_修订.xlsx", t(3, 14, 10, 0), t(3, 15, 11, 40), rev=4, mins=20)
    doc(P + "客户沟通纪要-0305.docx", t(3, 5, 15, 0), t(3, 5, 17, 20), rev=3, mins=30, pages=2, words=1300,
        creator="Lisa", last="Lisa")
    doc(P + "主视觉说明.docx", t(4, 1, 11, 0), t(4, 3, 18, 30), rev=6, mins=45, pages=3, words=1600, last="小李")
    if ok(t(4, 30, 16, 0)):
        pdf_file(dest, P + "服务合同.pdf", t(4, 30, 16, 0), pages=12)
        plain_file(dest, P + "主视觉.psd", t(4, 2, 20, 30), b"8BPS-demo")
        for name, when in (("海报_v1.png", t(4, 10, 15, 20)), ("海报_v2.png", t(4, 15, 22, 5)),
                           ("海报_终稿.png", t(4, 22, 14, 45))):
            plain_file(dest, P + name, when, b"\x89PNG-demo")
        files += 6

    # 618 活动（5 月下旬 – 6 月）
    P = "活动-618/"
    doc(P + "618活动方案.docx", t(5, 20, 10, 0), t(5, 22, 21, 40), rev=15, mins=380, pages=14, words=6800)
    doc(P + "618活动排期.xlsx", t(6, 1, 9, 30), t(6, 14, 23, 20), rev=40, mins=520, creator="阿杰")
    doc(P + "618直播脚本.docx", t(6, 10, 14, 0), t(6, 12, 22, 10), rev=11, mins=210, pages=9, words=5200)
    doc(P + "618实时战报.xlsx", t(6, 18, 19, 0), t(6, 19, 0, 32), rev=26, mins=180)                    # 618 零点
    doc(P + "618复盘.pptx", t(6, 22, 10, 0), t(6, 24, 17, 30), rev=14, mins=330, slides=22)

    # 预算：一张表保存了 87 次，国庆还在改
    P = "预算/"
    doc(P + "2026预算.xlsx", t(1, 6, 10, 0), t(10, 3, 15, 20), rev=87, mins=900, creator="王总")
    doc(P + "预算_调整版.xlsx", t(7, 6, 10, 0), t(7, 8, 18, 50), rev=12, mins=120)
    doc(P + "Q3预算复盘.xlsx", t(10, 9, 10, 0), t(10, 10, 17, 10), rev=9, mins=95)

    # 培训
    P = "培训/"
    doc(P + "新人培训手册.docx", t(2, 24, 10, 0), t(3, 6, 20, 15), rev=33, mins=640, pages=48, words=23500)
    doc(P + "培训课件.pptx", t(3, 2, 10, 0), t(3, 9, 18, 0), rev=25, mins=480, slides=60)

    # 年终汇报：11 月中开始，一路「最终版」
    P = "2026年终汇报/"
    for m, d_, h, mi, name, rev, mins, sl in [
            (11, 18, 17, 40, "年终汇报.pptx", 9, 260, 24), (11, 21, 20, 15, "年终汇报_v2.pptx", 17, 420, 31),
            (11, 25, 22, 48, "年终汇报_修改.pptx", 23, 560, 35), (11, 28, 23, 56, "年终汇报_最终版.pptx", 31, 700, 38),
            (12, 1, 21, 30, "年终汇报_最终版2.pptx", 36, 820, 39),
            (12, 3, 0, 47, "年终汇报_最终版_真的最终版.pptx", 42, 980, 40),
            (12, 5, 2, 16, "年终汇报_最终版_真的最终版_打死不改版.pptx", 47, 1090, 41)]:
        doc(P + name, t(11, 18, 10, 12), t(m, d_, h, mi), rev=rev, mins=mins, slides=sl)
    doc(P + "年终汇报_王总批注.pptx", t(11, 26, 9, 0), t(11, 26, 11, 30), rev=4, mins=40, slides=35, last="王总")
    doc(P + "年终数据.xlsx", t(11, 19, 10, 0), t(12, 2, 19, 40), rev=28, mins=310)
    if ok(t(11, 28, 23, 0)):
        for i, (h, mi) in enumerate([(9, 40), (10, 25), (11, 50), (14, 10), (15, 35), (16, 50), (19, 15), (21, 5)]):
            plain_file(dest, P + "汇报素材/图表%d.png" % (i + 1), t(11, 28, h, mi), b"\x89PNG-demo")
        files += 8

    # 个人笔记
    if ok(t(9, 20, 22, 40)):
        plain_file(dest, "个人/读书笔记.md", t(9, 20, 22, 40),
                   ("# 读书笔记\n\n" + "今年读了几本关于品牌和写作的书，" * 300).encode("utf-8"))
        files += 1
    if ok(t(12, 6, 23, 10)):
        plain_file(dest, "个人/2027想做的事.md", t(12, 6, 23, 10),
                   "# 2027 想做的事\n\n- 少熬夜\n- 学会拒绝\n- 去一次海边\n".encode("utf-8"))
        files += 1

    # 旧项目：2024 年的渠道拓展，已归档
    P = "2024-渠道拓展项目归档/"
    office_file(dest, P + "渠道拓展方案.pptx", t(4, 8, 10, 0, Y - 2), t(5, 20, 18, 0, Y - 2), rev=28, mins=600,
                slides=32)
    office_file(dest, P + "合作伙伴名单.xlsx", t(4, 10, 10, 0, Y - 2), t(9, 2, 17, 30, Y - 2), rev=40, mins=300)
    files += 2
    return files


def main():
    ap = argparse.ArgumentParser(description="生成示例工作区")
    ap.add_argument("dest")
    ap.add_argument("--year", type=int, default=dt.date.today().year)
    ap.add_argument("--kind", choices=["code", "office"], default="code")
    a = ap.parse_args()
    dest = os.path.abspath(a.dest)
    if os.path.exists(dest):
        if not os.path.isfile(os.path.join(dest, ".cyr-demo")) and os.listdir(dest):
            sys.exit("目标目录非空且不是之前生成的示例：%s（请换一个空目录）" % dest)
        shutil.rmtree(dest)
    os.makedirs(dest)
    open(os.path.join(dest, ".cyr-demo"), "w").close()
    Y = a.year
    end = min(dt.date.today(), dt.date(Y, 12, 31)) if Y == dt.date.today().year else dt.date(Y, 12, 31)
    if a.kind == "office":
        n = make_office(dest, Y, end)
        print("示例办公文件夹已生成：%s（%d 个文件）" % (dest, n))
        return
    allc = gen(Y, end)
    tags = {"shop-mall": [("v3.0.0", at(Y, 3, 20, 20, 0)), ("v3.1.0", at(Y, 6, 13, 2, 0)),
                          ("v3.2.0", at(Y, 11, 3, 20, 0))],
            "pay-service": [("v1.0.0", at(Y - 1, 6, 30, 20, 0))] +
                           [("v1.%d.0" % i, at(Y, m, 28, 20, 0)) for i, m in enumerate([1, 3, 5, 7, 9, 11], 1)],
            "design-tokens": [("v1.2.0", at(Y, 4, 2, 18, 0)), ("v1.3.0", at(Y, 9, 10, 18, 0))]}
    for name, spec in REPOS.items():
        cs = [c for c in allc if c["repo"] == name]
        write_repo(os.path.join(dest, name), name, cs, spec["static"], spec["files"], tags.get(name, ()))
        print("  ✓ %-14s %4d 次提交" % (name, len(cs)))
    for name, (start, stop, n, files, static, msgs) in OLD_REPOS.items():
        cs = []
        span = (stop - start).days
        for i in range(n):
            d = start + dt.timedelta(days=0 if i == 0 else R.randint(0, span))
            if i == n - 1:
                d = stop
            when = at(d.year, d.month, d.day, R.choice([9, 13, 20, 21, 22, 23]), R.randint(0, 59))
            msg = msgs[0] if i == 0 else R.choice(msgs[1:])
            cs.append(commit(when, ME, name, msg, "init" if i == 0 else "feat", files=[R.choice(files)]))
        write_repo(os.path.join(dest, name), name, cs, static, files)
        print("  ✓ %-14s %4d 次提交（旧项目）" % (name, len(cs)))
    # 没有 git 的项目
    sk = [("README.md", "# sketches\n\n周末的创意编程草稿本：流场、极光着色器、粒子。\n"),
          ("flowfield/sketch.js", "\n".join(gen_line("a.js") for _ in range(120))),
          ("aurora/shader.frag", "\n".join(gen_line("a.frag") for _ in range(80))),
          ("aurora/index.html", "\n".join(gen_line("a.html") for _ in range(40))),
          ("particles/main.js", "\n".join(gen_line("a.js") for _ in range(160))),
          ("particles/index.html", "\n".join(gen_line("a.html") for _ in range(30)))]
    times = [at(Y, 3, 14, 23, 40), at(Y, 3, 14, 23, 38), at(Y, 5, 23, 1, 12), at(Y, 5, 23, 1, 10),
             at(Y, 9, 19, 22, 18), at(Y, 11, 21, 15, 30)]
    times = [t if t.date() <= end else at(Y, 3, 14, 23, 40) for t in times]
    write_plain(os.path.join(dest, "sketches"), sk, times)
    print("  ✓ sketches       （无 git，文件时间）")
    wb = [("README.md", "# wechat-bot\n\n微信自动回复小机器人，每天早上给家里群发天气预报。\n"),
          ("main.py", "\n".join(gen_line("a.py") for _ in range(140))),
          ("reply.py", "\n".join(gen_line("a.py") for _ in range(90))),
          ("requirements.txt", "itchat-uos==1.5.0\nrequests\n")]
    write_plain(os.path.join(dest, "wechat-bot"), wb,
                [at(2023, 4, 2, 21, 5), at(2023, 5, 20, 23, 41), at(2023, 4, 9, 22, 10), at(2023, 4, 2, 21, 0)])
    print("  ✓ wechat-bot     （无 git，旧项目）")
    print("\n示例工作区已生成：%s" % dest)
    print("下一步：python3 %s %s --me azhou@example.com --no-auto-identity --year %d --outdir <输出目录>"
          % (os.path.join(os.path.dirname(os.path.abspath(__file__)), "collect.py"), dest, Y))


if __name__ == "__main__":
    main()
