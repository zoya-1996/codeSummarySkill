#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
collect.py — 扫描工作文件夹（可以给好几个，也可以直接给几个文件），汇总一段时间里「你」留下的足迹，供「年度总结」使用。

认得这些东西：
  · git 仓库         每一次提交：时间、提交信息、增删行数、同仓库的队友和 AI 伙伴
  · Word/PPT/Excel   文件里自带的创建时间、最后保存时间、保存次数、累计编辑时长、页数、字数、作者
  · PDF/设计稿/图片/音视频/笔记/代码文件   文件的修改时间与数量
  · 文件名           「v2」「最终版」「终稿」这类版本命名

只读、不联网、不执行任何文件里的代码。只需要 Python 3.8+；装了 git 会多读提交记录。

示例：
  python3 collect.py ~/Documents/工作                               # 整个工作文件夹，今年
  python3 collect.py "D:/工作/客户A" --year 2025                     # 单个项目，指定年份
  python3 collect.py ~/code --since 2026-01-01 --until 2026-06-30    # 年中总结（自动标注「上半年」）
  python3 collect.py ~/work --me work@corp.com --me "张三"            # 补充你的 git 邮箱 / 文档作者名
  python3 collect.py ~/Downloads/workspace.zip                       # 压缩包也可以
  python3 collect.py ~/code ~/Documents/工作 ~/Desktop/方案           # 好几个文件夹：合成一份总结
  python3 collect.py ~/Desktop/年终汇报.pptx ~/Desktop/预算.xlsx       # 直接给几个文件：只统计这几个

输出（--outdir，默认 ./annual-summary-output）：
  data.json   给 H5 用的数据（不含绝对路径和邮箱）
  brief.md    给 Agent 写 H5 文案、文字版总结、新年签用的摘要（同时打印）
"""
from __future__ import annotations

import argparse
import collections
import datetime as dt
import fnmatch
import getpass
import json
import os
import random
import re
import shutil
import stat
import subprocess
import sys
import tarfile
import xml.etree.ElementTree as ET
import zipfile

VERSION = "1.0.0"


def setup_stdio():
    """Agent 通过管道读输出；中文 Windows 默认是 GBK，打印 emoji 会直接报错，所以统一用 UTF-8。"""
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass


# ───────────────────────────── 常量 ─────────────────────────────

SKIP_DIRS = {
    "node_modules", "bower_components", "jspm_packages", "vendor", "vendors", "Pods", "Carthage",
    "DerivedData", "build", "dist", "out", "target", "coverage", "tmp", "temp", "logs",
    "venv", "env", "__pycache__", "site-packages", "unpackage", "miniprogram_npm",
    "Library", "Applications", "Movies", "Music", "Pictures", "AppData", "$RECYCLE.BIN",
    "System Volume Information", "Program Files", "Program Files (x86)", "Windows",
    "output", "outputs", "generated", "artifacts", "checkpoints", "runs", "wandb", "mlruns", "__MACOSX",
}  # 另外：以 . 开头的目录（.git .idea .venv .next …）一律跳过
SKIP_DIR_SUFFIX = (".app", ".photoslibrary", ".fcpbundle", ".imovielibrary", ".logicx", ".band",
                   ".musiclibrary", ".tvlibrary", ".xcassets", ".lproj", ".bundle")
PACKAGE_DIR_SUFFIX = (".pages", ".key", ".numbers")   # macOS 的 iWork 文档有时是一个文件夹

MAX_FILE_BYTES = 1_500_000
MAX_FILES_PER_PROJECT = 20_000
BIG_ADD_PER_FILE = 5_000   # 单次提交里单个文件新增超过这么多行，多半是生成/拷贝的代码，不计入行数
BULK_SAVE = 25             # 同一分钟改动超过这么多文件，视为批量操作（拷贝、解压、格式化），不当作「时刻」

EXT_LANG = {
    ".ts": "TypeScript", ".tsx": "TypeScript", ".mts": "TypeScript", ".cts": "TypeScript",
    ".js": "JavaScript", ".jsx": "JavaScript", ".mjs": "JavaScript", ".cjs": "JavaScript",
    ".vue": "Vue", ".svelte": "Svelte", ".astro": "Astro",
    ".py": "Python", ".pyw": "Python", ".ipynb": "Jupyter",
    ".java": "Java", ".kt": "Kotlin", ".kts": "Kotlin", ".scala": "Scala", ".groovy": "Groovy", ".gradle": "Gradle",
    ".go": "Go", ".rs": "Rust", ".c": "C", ".h": "C", ".cc": "C++", ".cpp": "C++", ".cxx": "C++",
    ".hpp": "C++", ".hh": "C++", ".m": "Objective-C", ".mm": "Objective-C", ".swift": "Swift",
    ".cs": "C#", ".fs": "F#", ".php": "PHP", ".rb": "Ruby", ".pl": "Perl", ".lua": "Lua",
    ".r": "R", ".jl": "Julia", ".dart": "Dart", ".ex": "Elixir", ".exs": "Elixir", ".erl": "Erlang",
    ".clj": "Clojure", ".hs": "Haskell", ".ml": "OCaml", ".zig": "Zig", ".nim": "Nim", ".sol": "Solidity",
    ".html": "HTML", ".htm": "HTML", ".css": "CSS", ".scss": "SCSS", ".sass": "SCSS", ".less": "Less",
    ".styl": "Stylus",
    ".wxml": "小程序", ".wxss": "小程序", ".wxs": "小程序", ".ttml": "小程序", ".ttss": "小程序",
    ".axml": "小程序", ".acss": "小程序",
    ".sh": "Shell", ".bash": "Shell", ".zsh": "Shell", ".fish": "Shell", ".ps1": "PowerShell", ".bat": "Batch",
    ".sql": "SQL", ".graphql": "GraphQL", ".gql": "GraphQL", ".proto": "Protobuf",
    ".glsl": "GLSL", ".frag": "GLSL", ".vert": "GLSL", ".wgsl": "WGSL", ".hlsl": "HLSL", ".shader": "ShaderLab",
    ".tf": "HCL", ".nix": "Nix", ".cmake": "CMake",
}
NAME_LANG = {"Dockerfile": "Dockerfile", "Makefile": "Makefile", "CMakeLists.txt": "CMake",
             "Jenkinsfile": "Groovy", "Rakefile": "Ruby", "Gemfile": "Ruby", "Podfile": "Ruby"}
TEXT_EXT = {".md", ".mdx", ".rst", ".yaml", ".yml", ".toml", ".ini", ".cfg", ".conf", ".properties"}
OFFICE_TYPES = {
    ".docx": "word", ".docm": "word", ".doc": "word", ".wps": "word", ".odt": "word", ".pages": "word", ".rtf": "word",
    ".pptx": "ppt", ".pptm": "ppt", ".ppt": "ppt", ".dps": "ppt", ".odp": "ppt", ".key": "ppt",
    ".xlsx": "excel", ".xlsm": "excel", ".xls": "excel", ".et": "excel", ".ods": "excel", ".numbers": "excel",
    ".pdf": "pdf",
}
DESIGN_EXT = {".psd", ".ai", ".sketch", ".fig", ".xd", ".afdesign", ".afphoto", ".cdr", ".indd", ".eps",
              ".c4d", ".blend", ".skp", ".dwg"}
MEDIA_EXT = {".mp4", ".mov", ".m4v", ".avi", ".mkv", ".wmv", ".flv", ".webm", ".mp3", ".wav", ".m4a", ".aac",
             ".flac", ".prproj", ".aep", ".drp", ".fcpxml"}
IMAGE_EXT = {".jpg", ".jpeg", ".png", ".heic", ".heif", ".webp", ".gif", ".tif", ".tiff", ".bmp", ".raw",
             ".cr2", ".cr3", ".nef", ".arw", ".dng"}
NOTE_EXT = {".md", ".markdown", ".txt"}
OFFICE_CATS = ("word", "ppt", "excel", "pdf")
DOC_CATS = ("word", "ppt", "excel", "pdf", "design", "note", "media")
FAMILY_CATS = DOC_CATS + ("image",)
CAT_LABEL = {"code": "代码", "word": "文档", "ppt": "PPT", "excel": "表格", "pdf": "PDF", "design": "设计稿",
             "image": "图片", "media": "音视频", "note": "笔记"}
CAT_COLOR = {"code": "#4FC3F7", "word": "#2B579A", "ppt": "#D24726", "excel": "#217346", "pdf": "#E2574C",
             "design": "#A259FF", "image": "#F5A623", "media": "#E91E63", "note": "#8E8E93"}
ROUTINE_RE = re.compile(r"周报|日报|月报|周会|例会|晨会|站会|值班|打卡|备份|副本|copy|backup|^readme|^license|^changelog", re.I)
CAT_PRIORITY = {"word": 0, "ppt": 0, "excel": 0, "pdf": 1, "design": 1, "code": 2, "note": 2, "media": 3, "image": 4}
LANG_COLOR = {
    "TypeScript": "#3178C6", "JavaScript": "#F1E05A", "Vue": "#41B883", "Svelte": "#FF3E00", "Astro": "#FF5A03",
    "Python": "#3572A5", "Jupyter": "#DA5B0B", "Java": "#B07219", "Kotlin": "#A97BFF", "Scala": "#C22D40",
    "Groovy": "#4298B8", "Gradle": "#02303A", "Go": "#00ADD8", "Rust": "#DEA584", "C": "#555555", "C++": "#F34B7D",
    "Objective-C": "#438EFF", "Swift": "#F05138", "C#": "#178600", "F#": "#B845FC", "PHP": "#4F5D95",
    "Ruby": "#701516", "Perl": "#0298C3", "Lua": "#000080", "R": "#198CE7", "Julia": "#A270BA", "Dart": "#00B4AB",
    "Elixir": "#6E4A7E", "Erlang": "#B83998", "Clojure": "#DB5855", "Haskell": "#5E5086", "OCaml": "#3BE133",
    "Zig": "#EC915C", "Nim": "#FFC200", "Solidity": "#AA6746", "HTML": "#E34C26", "CSS": "#663399",
    "SCSS": "#C6538C", "Less": "#1D365D", "Stylus": "#FF6347", "小程序": "#07C160", "Shell": "#89E051",
    "PowerShell": "#012456", "Batch": "#C1F12E", "SQL": "#E38C00", "GraphQL": "#E10098", "Protobuf": "#6A9FB5",
    "GLSL": "#5686A5", "WGSL": "#1A5E9A", "HLSL": "#AACE60", "ShaderLab": "#222C37", "HCL": "#844FBA",
    "Nix": "#7E7EFF", "CMake": "#DA3434", "Dockerfile": "#384D54", "Makefile": "#427819",
}
MARKER_FILES = {
    "package.json", "pyproject.toml", "requirements.txt", "setup.py", "setup.cfg", "Pipfile", "go.mod",
    "Cargo.toml", "pom.xml", "build.gradle", "build.gradle.kts", "composer.json", "Gemfile", "pubspec.yaml",
    "CMakeLists.txt", "Makefile", "Package.swift", "project.config.json", "app.json", "manifest.json",
    "deno.json", "index.html", "main.py", "app.py", "README.md", "readme.md", "README", "Dockerfile",
    "tsconfig.json", "vite.config.ts", "vite.config.js",
}
STRONG_MARKERS = MARKER_FILES - {"README.md", "readme.md", "README", "index.html", "main.py", "app.py",
                                 "Makefile", "Dockerfile", "manifest.json", "app.json"}
MARKER_SUFFIX = (".xcodeproj", ".xcworkspace", ".sln", ".csproj", ".ipynb")
CODE_DIRS = {"src", "lib", "app", "pages", "components", "scripts", "server", "client", "static", "public", "js"}

GENERATED_RE = re.compile(
    r"(^|/)(node_modules|bower_components|vendor|vendors|third_party|thirdparty|external|dist|build|out|target|"
    r"coverage|__snapshots__|Pods|DerivedData|\.venv|venv|site-packages|\.next|\.nuxt|unpackage|miniprogram_npm)(/|$)"
    r"|\.min\.(js|css)$|\.map$|\.lock$|\.pb\.go$|_pb2(_grpc)?\.py$|\.generated\.|\.g\.dart$|\.d\.ts$|\.snap$"
    r"|(^|/)(package-lock\.json|npm-shrinkwrap\.json|yarn\.lock|pnpm-lock\.yaml|go\.sum|composer\.lock|"
    r"Gemfile\.lock|poetry\.lock|Cargo\.lock|Podfile\.lock)$",
    re.I,
)
BOT_RE = re.compile(r"\[bot\]|\bbot\b|dependabot|renovate|github-actions|gitlab-ci|jenkins|travis|circleci|"
                    r"semantic-release|greenkeeper|snyk|codecov|actions-user|^noreply@github\.com$|^github$", re.I)
AI_RE = re.compile(r"claude|anthropic|cursor|copilot|codex|openai|chatgpt|\bgpt|devin|gemini|aider|windsurf|"
                   r"codeium|\btrae\b|kimi|通义|灵码|tongyi|qwen|deepseek|doubao|豆包|marscode|codegeex|tabnine|"
                   r"codewhisperer|amazon q|jules|cline|roo ?code|augment|codebuddy|workbuddy", re.I)
AI_RE2 = re.compile(r"(?:ai|智能)\s*(?:助手|助理|assistant|agent|bot)|助手$", re.I)
AI_BRANDS = [(r"claude|anthropic", "Claude"), (r"cursor", "Cursor"), (r"copilot", "GitHub Copilot"),
             (r"codex", "Codex"), (r"chatgpt|openai|\bgpt", "ChatGPT"), (r"gemini|jules", "Gemini"),
             (r"devin", "Devin"), (r"aider", "Aider"), (r"windsurf|codeium", "Windsurf"), (r"\btrae\b", "Trae"),
             (r"kimi", "Kimi"), (r"通义|灵码|tongyi|qwen", "通义灵码"), (r"deepseek", "DeepSeek"),
             (r"doubao|豆包|marscode", "豆包 MarsCode"), (r"cline", "Cline"), (r"roo ?code", "Roo Code"),
             (r"augment", "Augment"), (r"tabnine", "Tabnine"), (r"codegeex", "CodeGeeX"),
             (r"codewhisperer|amazon q", "Amazon Q"), (r"codebuddy", "CodeBuddy"), (r"workbuddy", "WorkBuddy")]
COAUTHOR_RE = re.compile(r"^\s*co-authored-by:\s*(.+?)\s*<([^>]*)>", re.I | re.M)
BOILERPLATE_DESC = re.compile(r"^(add your description here|a new flutter project\.?|项目配置文件|description|todo|"
                              r"my (awesome )?(project|app)|a vue\.?js project|this project was bootstrapped with.*|"
                              r"welcome to.*|getting started.*|generated by.*|.*空项目|.*模板项目)$", re.I)
GENERIC_AUTHOR_RE = re.compile(
    r"^(administrator|admin|user\d*|owner|author|unknown|未知|用户|作者|microsoft office ?(用户|user)?|microsoft|"
    r"windows ?(用户|user)?|wps( office)?|kingsoft|lenovo|dell|hp|asus|acer|huawei|xiaomi|pc|desktop.*|laptop.*|"
    r"python-docx|python-pptx|openpyxl|xlsxwriter|apache poi|aspose.*|libreoffice|openoffice|excel|word|powerpoint|"
    r"微软用户|系统管理员|匿名|ms)$", re.I)
# 电脑、沙箱、云端容器的默认账户名：不能拿来称呼人
GENERIC_USER_RE = re.compile(
    r"^(root|guest|default|defaultuser\d*|nobody|runner|sandbox|container|docker|vagrant|ubuntu|debian|centos|"
    r"ec2-user|azureuser|codespace|vscode|node|app|users?|test|tester|dev|developer|work|office|home|"
    r"claude|codex|workbuddy|codebuddy|agent|bot|honor|thinkpad|thinkbook|legion|matebook|mechrevo|hasee|redmi|"
    r"surface|macbook.*|imac.*)$", re.I)
OUTPUT_MARK = ".annual-summary-output"

CATEGORY_LABEL = {"feat": "新功能", "fix": "修复", "refactor": "重构", "perf": "优化", "style": "样式",
                  "docs": "文档", "test": "测试", "chore": "工程", "revert": "回滚", "init": "起步",
                  "wip": "进行中", "other": "其他"}
CONVENTIONAL_RE = re.compile(r"^\s*([A-Za-z]+)(\([^)]*\))?!?\s*[:：]\s*")
CONVENTIONAL_MAP = {"feat": "feat", "feature": "feat", "add": "feat", "fix": "fix", "bugfix": "fix",
                    "hotfix": "fix", "patch": "fix", "refactor": "refactor", "perf": "perf", "style": "style",
                    "ui": "style", "docs": "docs", "doc": "docs", "test": "test", "tests": "test", "chore": "chore",
                    "build": "chore", "ci": "chore", "release": "chore", "deps": "chore", "revert": "revert",
                    "wip": "wip", "init": "init"}
KEYWORD_RULES = [
    ("init", re.compile(r"^\s*(init|initial commit|first commit)\b|初始化|第一次提交|项目初始|第一行代码", re.I)),
    ("revert", re.compile(r"^\s*revert\b|回滚|撤销|还原", re.I)),
    ("fix", re.compile(r"修复|修正|修改\s*bug|\bbug|\bfix|报错|异常|崩溃|闪退|问题|hotfix|解决", re.I)),
    ("feat", re.compile(r"^\s*add\b|新增|添加|增加|实现|支持|新功能|接入|上线|\bfeat", re.I)),
    ("refactor", re.compile(r"重构|重写|整理|拆分|抽离|refactor|clean ?up", re.I)),
    ("perf", re.compile(r"性能|提速|加速|卡顿|优化|\bperf|optimi[sz]e", re.I)),
    ("test", re.compile(r"测试|单测|用例|\btests?\b|\bspec\b", re.I)),
    ("docs", re.compile(r"文档|readme|注释|\bdocs?\b|changelog", re.I)),
    ("style", re.compile(r"样式|界面|布局|动画|配色|\bui\b|\bcss\b|\bstyle", re.I)),
    ("chore", re.compile(r"依赖|配置|升级|部署|发布|构建|打包|版本|\bchore|\bbuild|\bci\b|\bbump|\brelease|\bdeps?\b",
                         re.I)),
    ("wip", re.compile(r"^\s*wip\b|进行中|未完成|临时", re.I)),
]
DEBUG_RE = re.compile(r"debug|调试|日志|\blog|打印|print|排查|定位|test|测试|\btry|尝试|再试|又|还是|again|wip|回滚|revert",
                      re.I)
EMO_RE = re.compile(r"!{2,}|！{2,}|\?{2,}|？{2,}|终于|总算|finally|again|又是|又双|再次|还是不行|玄学|奇怪|离谱|见鬼|"
                    r"\bwhy\b|wtf|damn|shit|fuck|哭|救命|求求|拜托|祈祷|应该好了|这次一定|最后一次|真的|oops|typo|手滑|"
                    r"忘了|忘记|不知道|随便|先这样|凌晨|加班|好累|困了|晚安|早安|新年|快乐|辛苦|服了|感谢|谢谢|"
                    r"打死不改|不改了|最终|终稿|定稿", re.I)
LAZY_SET = {"update", "updates", "fix", "fixed", "wip", "test", "tmp", "temp", "misc", "bug", "bugfix", "change",
            "changes", "modify", "save", "commit", "up", "upd", ".", "..", "...", "修改", "更新", "提交", "改",
            "改了", "fix bug", "update readme", "first commit", "initial commit", "init", "minor", "stuff", "ok"}
EN_STOP = set("""the a an and or of to in on for with from by at as is are be was were it its this that these those
into via vs not no yes add adds added adding update updates updated updating remove removes removed removing delete
deleted change changes changed use used using make makes made set get new old more less some all any fix fixed fixes
fixing bug bugs feat feature features chore refactor docs doc style test tests perf build release merge merged branch
pull request wip init initial commit commits code file files minor small typo version bump support supports when then
also only just can should will need needs now after before first last other one two three about out up down over under
than tmp temp misc etc but too very into onto per via cannot dont don't doesn't isn't wasn't use try issue issues
final copy draft docx pptx xlsx pdf png jpg jpeg mp4 mov psd""".split())
ZH_TERMS = """优化 接口 页面 样式 组件 登录 注册 权限 支付 订单 用户 商品 购物车 优惠券 活动 会员 积分 首页 列表 详情
弹窗 表单 校验 搜索 筛选 排序 分页 上传 下载 导出 导入 图片 视频 音频 直播 评论 消息 推送 通知 分享 埋点 日志 监控 报错 异常 崩溃
内存 性能 缓存 数据库 索引 并发 队列 定时任务 脚本 部署 上线 发布 回滚 兼容 适配 安卓 小程序 公众号 微信 支付宝 抖音 小红书 动画
图表 地图 主题 暗黑模式 国际化 多语言 路由 状态 请求 网络 超时 重试 鉴权 加密 安全 迁移 依赖 打包 构建
环境 联调 需求 交互 体验 细节 文案 提示 字段 参数 回调 模型 训练 推理 数据集 向量 检索 提示词 大模型 智能体 爬虫 解析 渲染 着色器
粒子 特效 物理 相机 场景 模板 生成 识别 转换 压缩 合成 剪辑 字幕 封面 机器人 自动化 工作流 插件 编辑器 后台 管理 统计 报表 看板
前端 后端 服务 网关 容器 集群 文件 预览 导航 布局 响应式 动效 音乐 游戏 卡片 头像 二维码 定位 日历 时间 价格 库存 物流 退款 账单
对话 聊天 知识库 摘要 翻译 语音 图像 视觉 三维 光影 着色 骨骼 碰撞 粒子系统
汇报 方案 复盘 周报 月报 季报 年报 季度 年终 总结 预算 合同 报价 招聘 培训 会议 纪要 计划 规划 调研 报告 分析 客户 项目 运营
推广 品牌 海报 宣传 销售 财务 采购 发票 报销 绩效 考核 述职 简历 面试 入职 制度 流程 规范 标书 投标 协议 竞品 市场 战略 目标
清单 台账 名单 排期 进度 交付 验收 提案 策划 脚本 课程 课件 教案 论文 毕业 答辩 申报 审批 公告 数据 预测 对账 供应商 门店
渠道 产品 原型 白皮书 年会 团建 复盘会 经营 增长 招商 物料 选题 稿件 采访 新媒体 短视频 用户调研 需求文档""".split()
CJK_STOP = set("的了和与及在是把对将为中上下一个不也就都还有等时后前里这那以并或被让给从到向由于其之所而则却很太更最些点次么吗呢吧啊")

VER_RE = re.compile(r"(v\s?\d+(\.\d+)*|ver\s?\d+|版本\s?\d+|第[一二三四五六七八九十百\d]+[版稿]|[一二三四五六七八九十\d]+稿|"
                    r"\d+版|终稿|定稿|终版|最终版|最最终|最终|final|latest|新版|修改稿|修改版|修改|修订版|修订|改版|再改|改稿|"
                    r"确认版|确认|打死不改版|打死不改|不改了|真的|真·|副本|copy|备份|bak|old|旧版|\(\d+\)|（\d+）)", re.I)
DATE_RE = re.compile(r"(19|20)\d{2}[.\-_年/]?\d{1,2}[.\-_月/]?\d{1,2}日?|(19|20)\d{6}|\d{1,2}[.\-_月]\d{1,2}日?")
FINAL_RE = re.compile(r"最终|终稿|终版|定稿|final|打死不改|不改了", re.I)
# 文件名本身就涉及隐私的（薪酬、证件、简历、健康、密码…）：照常计数，但名字一律显示为「私密文件」
PRIVATE_RE = re.compile(
    r"工资|薪资|薪酬|薪水|调薪|奖金|年终奖|提成|社保|公积金|个税|身份证|户口|护照|驾驶证|驾照|银行卡|银行流水|"
    r"体检|病历|诊断书|简历|离职|辞职|辞退|裁员|劝退|背调|面试评价|绩效|密码|口令|私钥|机密|绝密|"
    r"salary|payroll|bonus|resume|(?<![a-z])cv(?![a-z])|passport|password|passwd|credential|secret|id_rsa|"
    r"(^|[/\\])\.env(\.|$)|\.(pem|p12|pfx|keystore|kdbx)$", re.I)
PRIVATE_NAME = "私密文件"

WD_CN = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]

# 农历节日（公历日期），已核对 2018–2030
CNY = {2018: (2, 16), 2019: (2, 5), 2020: (1, 25), 2021: (2, 12), 2022: (2, 1), 2023: (1, 22), 2024: (2, 10),
       2025: (1, 29), 2026: (2, 17), 2027: (2, 6), 2028: (1, 26), 2029: (2, 13), 2030: (2, 3)}
DUANWU = {2018: (6, 18), 2019: (6, 7), 2020: (6, 25), 2021: (6, 14), 2022: (6, 3), 2023: (6, 22), 2024: (6, 10),
          2025: (5, 31), 2026: (6, 19), 2027: (6, 9), 2028: (5, 28), 2029: (6, 16), 2030: (6, 5)}
QIXI = {2018: (8, 17), 2019: (8, 7), 2020: (8, 25), 2021: (8, 14), 2022: (8, 4), 2023: (8, 22), 2024: (8, 10),
        2025: (8, 29), 2026: (8, 19), 2027: (8, 8), 2028: (8, 26), 2029: (8, 16), 2030: (8, 5)}
ZHONGQIU = {2018: (9, 24), 2019: (9, 13), 2020: (10, 1), 2021: (9, 21), 2022: (9, 10), 2023: (9, 29),
            2024: (9, 17), 2025: (10, 6), 2026: (9, 25), 2027: (9, 15), 2028: (10, 3), 2029: (9, 22),
            2030: (9, 12)}
HOLIDAY_RANK = {"除夕": 10, "大年初一": 9, "元宵节": 7, "中秋节": 8, "程序员节": 7, "元旦": 6, "跨年夜": 7,
                "端午节": 6, "七夕": 6, "国庆节": 6, "情人节": 5, "劳动节": 5, "双十一": 5, "平安夜": 4,
                "圣诞节": 4, "国庆假期": 4}


# ───────────────────────────── 小工具 ─────────────────────────────

def log(*a):
    print(*a, file=sys.stderr, flush=True)


def parse_iso(s):
    s = (s or "").strip()
    if not s:
        return None
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    s = re.sub(r"(\.\d{6})\d+", r"\1", s)                                   # 纳秒 → 微秒
    s = re.sub(r"\.(\d{1,5})(?=[+-]|$)", lambda m: "." + m.group(1).ljust(6, "0"), s)
    try:
        return dt.datetime.fromisoformat(s)
    except ValueError:
        return None


def to_local(d):
    if d is None:
        return None
    try:
        return d.astimezone()            # naive 视为本地时间；aware 转成本地时间
    except (OverflowError, OSError, ValueError):
        return None


def parse_day(s):
    return dt.datetime.strptime(s.strip(), "%Y-%m-%d").date()


def ext_of(path):
    base = path.replace("\\", "/").rsplit("/", 1)[-1]
    i = base.rfind(".")
    return base[i:].lower() if i > 0 else ""


def stem_of(name):
    base = name.replace("\\", "/").rsplit("/", 1)[-1]
    i = base.rfind(".")
    return base[:i] if i > 0 else base


def lang_of(path):
    base = path.replace("\\", "/").rsplit("/", 1)[-1]
    if base in NAME_LANG:
        return NAME_LANG[base]
    return EXT_LANG.get(ext_of(path))


def countable(path):
    return bool(lang_of(path)) or ext_of(path) in TEXT_EXT


def file_cat(name):
    e = ext_of(name)
    if e in OFFICE_TYPES:
        return OFFICE_TYPES[e]
    if e in DESIGN_EXT:
        return "design"
    if e in MEDIA_EXT:
        return "media"
    if e in IMAGE_EXT:
        return "image"
    if e in NOTE_EXT:
        return "note"
    if lang_of(name) or e in TEXT_EXT:
        return "code"
    return None


def is_generated(path):
    return bool(GENERATED_RE.search(path.replace("\\", "/")))


SKIP_REAL = set()   # 运行时加入输出目录，避免把自己生成的东西当成项目


def skip_dir(name, path=None):
    if name in SKIP_DIRS or name.startswith(".") or name.lower().endswith(SKIP_DIR_SUFFIX):
        return True
    if path and (os.path.realpath(path) in SKIP_REAL or os.path.exists(os.path.join(path, OUTPUT_MARK))):
        return True
    return False


def mask_email(e):
    if not e or "@" not in e:
        return e or ""
    local, dom = e.split("@", 1)
    return (local[:2] + "***@" + dom) if len(local) > 2 else ("***@" + dom)


def hm(d):
    return d.strftime("%H:%M")


def short(s, n=60):
    s = re.sub(r"\s+", " ", s or "").strip()
    return s if len(s) <= n else s[: n - 1] + "…"


def night_key(d):
    """把深夜时刻映射成可比较的数：23:30 → 1410，03:42 → 1662。越大越「晚」。"""
    h = d.hour + 24 if d.hour < 5 else d.hour
    return h * 60 + d.minute


def is_night(d):
    return d.hour >= 22 or d.hour < 5


def git_ok():
    return shutil.which("git") is not None


def is_generic_author(n):
    n = (n or "").strip()
    return not n or bool(GENERIC_AUTHOR_RE.match(n))


def usable_name(n, strict=False):
    """能不能拿来称呼人：去掉「域\\用户名」的前缀；默认账户名、邮箱不算。
    strict 用于电脑用户名：带 3 位以上数字的（工号、user001）也不算"""
    n = (n or "").strip()
    if "\\" in n:
        n = n.rsplit("\\", 1)[-1].strip()
    if (not n or len(n) > 32 or "@" in n or is_generic_author(n) or GENERIC_USER_RE.match(n)
            or (strict and re.search(r"\d{3}", n))):
        return ""
    return n


def os_user_names():
    """这台电脑的用户名：先取全名（macOS 的用户全名、Windows 账户的全名），再取登录名。
    只读本机账户信息，读不到就跳过"""
    out = []
    try:
        if os.name == "nt":
            import ctypes
            from ctypes import wintypes

            class UserInfo10(ctypes.Structure):
                _fields_ = [("name", wintypes.LPWSTR), ("comment", wintypes.LPWSTR),
                            ("usr_comment", wintypes.LPWSTR), ("full_name", wintypes.LPWSTR)]

            net = ctypes.WinDLL("netapi32")
            net.NetUserGetInfo.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD,
                                           ctypes.POINTER(ctypes.c_void_p)]
            net.NetUserGetInfo.restype = wintypes.DWORD
            net.NetApiBufferFree.argtypes = [ctypes.c_void_p]
            buf = ctypes.c_void_p()
            login = os.environ.get("USERNAME", "")
            if login and net.NetUserGetInfo(None, login, 10, ctypes.byref(buf)) == 0 and buf.value:
                try:
                    out.append(ctypes.cast(buf, ctypes.POINTER(UserInfo10)).contents.full_name or "")
                finally:
                    net.NetApiBufferFree(buf)
        else:
            import pwd
            out.append(pwd.getpwuid(os.getuid()).pw_gecos.split(",")[0])
    except Exception:
        pass
    try:
        out.append(getpass.getuser())
    except Exception:
        pass
    return out


# ───────────────────────────── git ─────────────────────────────

GIT_ENV = dict(os.environ, GIT_TERMINAL_PROMPT="0", GIT_PAGER="cat", PAGER="cat", GIT_OPTIONAL_LOCKS="0")
GIT_SAFE = ["-c", "core.fsmonitor=false", "-c", "core.quotepath=false", "-c", "log.showSignature=false",
            "-c", "i18n.logOutputEncoding=UTF-8"]
LIGHT_FMT = "--format=%x1e%H%x1f%aN%x1f%aE%x1f%ad%x1f%s"
FULL_FMT = "--format=%x1e%H%x1f%aN%x1f%aE%x1f%ad%x1f%s%x1f%b%x1d"
RENAME_BRACE = re.compile(r"^(.*)\{(.*) => (.*)\}(.*)$")


def run_git(repo, args, timeout=300):
    cmd = ["git"] + (["-C", repo] if repo else []) + GIT_SAFE + args
    try:
        p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=GIT_ENV, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired):
        return None
    if p.returncode != 0:
        return None
    return p.stdout.decode("utf-8", errors="replace")


def git_log(repo, extra):
    base = ["log", "--branches", "--remotes", "--tags", "--no-merges", "--date=iso-strict"]
    out = run_git(repo, base[:1] + ["HEAD"] + base[1:] + extra)
    if out is None:  # 空仓库 / HEAD 无效
        out = run_git(repo, base + extra)
    return out


def parse_light(out):
    rows = []
    for chunk in (out or "").split("\x1e"):
        f = chunk.strip("\n").split("\x1f")
        if len(f) < 5:
            continue
        d = parse_iso(f[3])
        if d:
            rows.append((f[0], f[1].strip(), f[2].strip(), d, f[4].strip()))
    return rows


def parse_numstat(line):
    parts = line.split("\t")
    if len(parts) < 3:
        return None
    a, d, p = parts[0].strip(), parts[1].strip(), "\t".join(parts[2:]).strip()
    binary = a == "-" or d == "-"
    try:
        a = 0 if a == "-" else int(a)
        d = 0 if d == "-" else int(d)
    except ValueError:
        return None
    if " => " in p:
        m = RENAME_BRACE.match(p)
        p = (m.group(1) + m.group(3) + m.group(4)).replace("//", "/") if m else p.split(" => ", 1)[1]
    return p, a, d, binary


def parse_full(out):
    commits = []
    for chunk in (out or "").split("\x1e"):
        if not chunk.strip():
            continue
        head, _, tail = chunk.partition("\x1d")
        f = head.strip("\n").split("\x1f")
        if len(f) < 6:
            continue
        d = parse_iso(f[3])
        if not d:
            continue
        files = []
        for line in tail.splitlines():
            if line.strip():
                ns = parse_numstat(line)
                if ns:
                    files.append(ns)
        commits.append({"h": f[0], "name": f[1].strip(), "email": f[2].strip(), "dt": d,
                        "subject": f[4].strip(), "body": f[5].strip(), "files": files})
    return commits


def git_config(key, repo=None, scope=None):
    args = ["config"] + ([scope] if scope else []) + ["--get", key]
    out = run_git(repo, args, timeout=20)
    return (out or "").strip()


def sanitize_remote(url):
    url = (url or "").strip()
    if not url:
        return ""
    m = re.match(r"^[\w.-]+@([^:/]+):(.+?)(\.git)?/?$", url)               # git@host:owner/repo.git
    if m:
        return "%s/%s" % (m.group(1), m.group(2))
    m = re.match(r"^[a-z][a-z0-9+.-]*://(?:[^@/]*@)?([^/]+)/(.+?)(\.git)?/?$", url, re.I)  # 去掉 user:token@
    if m:
        return "%s/%s" % (m.group(1), m.group(2))
    return ""


class Identity:
    def __init__(self, emails, names):
        self.emails = {e.strip().lower() for e in emails if e and e.strip()}
        self.names = {n.strip().lower() for n in names if n and n.strip()}

    def match(self, name, email):
        return (email or "").strip().lower() in self.emails or (name or "").strip().lower() in self.names

    def git_pattern(self):
        toks = sorted(self.emails | self.names)
        if not toks:
            return None
        return "(" + "|".join(re.sub(r"([\\.^$|?*+()\[\]{}])", r"\\\1", t) for t in toks) + ")"


def classify_author(name, email):
    s = "%s %s" % (name or "", email or "")
    if AI_RE.search(s) or AI_RE2.search(name or ""):
        return "ai"
    if BOT_RE.search(name or "") or BOT_RE.search(email or ""):
        return "bot"
    return "human"


def ai_brand(name, email=""):
    s = "%s %s" % (name or "", email or "")
    for rx, brand in AI_BRANDS:
        if re.search(rx, s, re.I):
            return brand
    return (name or email or "AI").strip()


# ───────────────────────────── 文档属性 ─────────────────────────────

OOXML_NS = {
    "cp": "http://schemas.openxmlformats.org/package/2006/metadata/core-properties",
    "dc": "http://purl.org/dc/elements/1.1/",
    "dcterms": "http://purl.org/dc/terms/",
    "ep": "http://schemas.openxmlformats.org/officeDocument/2006/extended-properties",
}


def safe_xml(b):
    if not b or b"<!DOCTYPE" in b or b"<!ENTITY" in b:      # 不解析带 DTD 的 XML，防止实体膨胀
        return None
    try:
        return ET.fromstring(b)
    except ET.ParseError:
        return None


def ooxml_meta(fp):
    """Word / PPT / Excel（docx/pptx/xlsx）里自带的属性：docProps/core.xml + app.xml。"""
    try:
        with zipfile.ZipFile(fp) as z:
            names = set(z.namelist())

            def part(n):
                if n not in names or z.getinfo(n).file_size > 512_000:
                    return None
                return safe_xml(z.read(n))

            core, app = part("docProps/core.xml"), part("docProps/app.xml")
    except (zipfile.BadZipFile, OSError, KeyError, RuntimeError, ValueError, EOFError):
        return None
    m = {}
    if core is not None:
        def t(tag):
            el = core.find(tag, OOXML_NS)
            return (el.text or "").strip() if el is not None and el.text else ""
        m["title"], m["creator"], m["lastBy"] = t("dc:title"), t("dc:creator"), t("cp:lastModifiedBy")
        rv = t("cp:revision")
        m["revision"] = int(rv) if rv.isdigit() else 0
        m["created"] = to_local(parse_iso(t("dcterms:created")))
        m["modified"] = to_local(parse_iso(t("dcterms:modified")))
    if app is not None:
        def a(tag):
            el = app.find("ep:" + tag, OOXML_NS)
            return (el.text or "").strip() if el is not None and el.text else ""
        for k, key in (("TotalTime", "editMin"), ("Pages", "pages"), ("Words", "words"), ("Slides", "slides")):
            v = a(k)
            m[key] = int(v) if v.isdigit() else 0
        m["app"] = a("Application")
    return m or None


ODF_FIELDS = {"created": r"<meta:creation-date>([^<]+)<", "modified": r"<dc:date>([^<]+)<",
              "revision": r"<meta:editing-cycles>(\d+)<", "duration": r"<meta:editing-duration>([^<]+)<",
              "creator": r"<meta:initial-creator>([^<]+)<", "lastBy": r"<dc:creator>([^<]+)<",
              "title": r"<dc:title>([^<]+)<"}


def odf_meta(fp):
    """OpenDocument（odt/odp/ods）的 meta.xml。"""
    try:
        with zipfile.ZipFile(fp) as z:
            if "meta.xml" not in z.namelist() or z.getinfo("meta.xml").file_size > 512_000:
                return None
            s = z.read("meta.xml").decode("utf-8", "replace")
    except (zipfile.BadZipFile, OSError, KeyError, RuntimeError, ValueError, EOFError):
        return None
    f = {}
    for k, rx in ODF_FIELDS.items():
        mm = re.search(rx, s)
        if mm:
            f[k] = mm.group(1).strip()
    m = {"title": f.get("title", ""), "creator": f.get("creator", ""), "lastBy": f.get("lastBy", ""),
         "revision": int(f["revision"]) if f.get("revision", "").isdigit() else 0,
         "created": to_local(parse_iso(f.get("created", ""))), "modified": to_local(parse_iso(f.get("modified", "")))}
    d = re.match(r"P(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?)?", f.get("duration", ""))
    if d and f.get("duration"):
        m["editMin"] = int(d.group(1) or 0) * 1440 + int(d.group(2) or 0) * 60 + int(d.group(3) or 0)
    st = re.search(r"<meta:document-statistic([^>]*)>", s)
    if st:
        for attr, key in (("meta:page-count", "pages"), ("meta:word-count", "words")):
            mm = re.search(attr + r'="(\d+)"', st.group(1))
            if mm:
                m[key] = int(mm.group(1))
    return m


PDF_PAGE_RE = re.compile(rb"/Type\s*/Page(?![sa-zA-Z])")
PDF_DATE_RE = re.compile(rb"/(CreationDate|ModDate)\s*\(D:(\d{4})(\d{2})?(\d{2})?(\d{2})?(\d{2})?(\d{2})?")


def pdf_meta(fp, size, budget):
    if size > 25_000_000 or budget[0] <= 0:
        return None
    try:
        with open(fp, "rb") as f:
            data = f.read()
    except OSError:
        return None
    budget[0] -= len(data)
    m = {"pages": len(PDF_PAGE_RE.findall(data))}
    for mm in PDF_DATE_RE.finditer(data):
        g = [int(x) if x else None for x in mm.groups()[1:]]
        try:
            when = dt.datetime(g[0], g[1] or 1, g[2] or 1, g[3] or 0, g[4] or 0, g[5] or 0).astimezone()
        except (ValueError, TypeError, OverflowError, OSError):
            continue
        m.setdefault("created" if mm.group(1) == b"CreationDate" else "modified", when)
    return m


def count_words(fp, size):
    if size <= 0 or size > 4_000_000:
        return 0
    try:
        with open(fp, "rb") as f:
            s = f.read().decode("utf-8", "replace")
    except OSError:
        return 0
    return len(re.findall(r"[\u4e00-\u9fff]", s)) + len(re.findall(r"[A-Za-z]+", s))


# ───────────────────────────── 项目发现 ─────────────────────────────

def entries(d):
    try:
        with os.scandir(d) as it:
            return list(it)
    except OSError:
        return []


def dir_ok(e):
    try:
        return e.is_dir(follow_symlinks=False) and not skip_dir(e.name, e.path) \
            and not e.name.lower().endswith(PACKAGE_DIR_SUFFIX)
    except OSError:
        return False


def is_code_project(ents):
    names = {e.name for e in ents}
    if ".git" in names:
        return True
    if names & MARKER_FILES or any(n.endswith(MARKER_SUFFIX) for n in names):
        return True
    for e in ents:
        try:
            if e.is_dir(follow_symlinks=False) and e.name in CODE_DIRS:
                return True
            if e.is_file(follow_symlinks=False) and lang_of(e.name) and not e.name.startswith("."):
                return True
        except OSError:
            pass
    return False


def has_direct_work(ents):
    for e in ents:
        try:
            if e.is_file(follow_symlinks=False) and not e.name.startswith((".", "~$")) and file_cat(e.name):
                return True
            if e.is_dir(follow_symlinks=False) and e.name.lower().endswith(PACKAGE_DIR_SUFFIX):
                return True
        except OSError:
            pass
    return False


def has_work_below(d, depth=6):
    stack = [(d, 0)]
    while stack:
        cur, lv = stack.pop()
        es = entries(cur)
        if has_direct_work(es):
            return True
        if lv < depth:
            stack.extend((e.path, lv + 1) for e in es if dir_ok(e))
    return False


def has_code_below(d, levels):
    """下面几层里有没有 git 仓库或明确的工程标记——有，才继续往下拆项目。"""
    stack = [(d, 0)]
    while stack:
        cur, lv = stack.pop()
        for e in entries(cur):
            if not dir_ok(e):
                continue
            names = {x.name for x in entries(e.path)}
            if ".git" in names or names & STRONG_MARKERS or any(n.endswith(MARKER_SUFFIX) for n in names):
                return True
            if lv + 1 < levels:
                stack.append((e.path, lv + 1))
    return False


def discover_projects(root, max_depth):
    """返回 [(路径, 是否递归扫描)]。代码仓库按工程拆；办公文件夹按顶层子文件夹拆；散落的文件单独算一个。"""
    root = os.path.abspath(root)
    ents = entries(root)
    child_projects = sum(1 for e in ents if dir_ok(e) and is_code_project(entries(e.path)))
    if is_code_project(ents) and child_projects < 2:
        return [(root, True)]
    found = []

    def walk(d, depth):
        es = entries(d)
        if depth > 0:
            if is_code_project(es):
                found.append((d, True))
                return
            if not has_code_below(d, max(1, max_depth - depth)):
                if has_work_below(d):
                    found.append((d, True))
                return
        before = len(found)
        if depth < max_depth:
            for e in sorted(es, key=lambda x: x.name.lower()):
                if dir_ok(e):
                    walk(e.path, depth + 1)
        if depth > 0:
            if len(found) == before:
                if has_work_below(d):
                    found.append((d, True))
            elif has_direct_work(es):
                found.append((d, False))

    walk(root, 0)
    if found and has_direct_work(ents):
        found.append((root, False))
    if not found and has_work_below(root):
        found = [(root, True)]
    return found


ARCHIVE_RE = re.compile(r"\.(zip|tgz|tar|tar\.gz|tar\.bz2|tar\.xz)$", re.I)


def prepare_root(path, outdir):
    """目录原样返回；压缩包解压到 outdir/_extracted/<name>，并恢复 zip 里的修改时间。"""
    path = os.path.abspath(os.path.expanduser(path))
    if os.path.isdir(path):
        return path
    low = path.lower()
    if not os.path.isfile(path) or not ARCHIVE_RE.search(low):
        log("⚠ 跳过（找不到，或者不是文件夹、压缩包）：%s" % path)
        return None
    name = re.sub(r"(\.tar)?\.(zip|gz|tgz|bz2|xz|tar)$", "", os.path.basename(path), flags=re.I) or "workspace"
    dest = os.path.join(os.path.abspath(outdir), "_extracted", name)
    os.makedirs(dest, exist_ok=True)
    real_dest = os.path.realpath(dest)

    def safe_target(member_name):
        target = os.path.realpath(os.path.join(dest, member_name))
        return target if target == real_dest or target.startswith(real_dest + os.sep) else None

    if low.endswith(".zip"):
        with zipfile.ZipFile(path) as z:
            for info in z.infolist():
                fname = info.filename
                if not (info.flag_bits & 0x800):
                    # 没标 UTF-8 的文件名：macOS / Linux 打的包其实是 UTF-8，Windows 中文系统打的包是 GBK
                    try:
                        raw = fname.encode("cp437")
                    except UnicodeEncodeError:
                        raw = None
                    for enc in ("utf-8", "gbk"):
                        try:
                            fname = raw.decode(enc) if raw is not None else fname
                            break
                        except UnicodeDecodeError:
                            continue
                target = safe_target(fname)
                if not target:
                    continue
                if fname.endswith("/"):
                    os.makedirs(target, exist_ok=True)
                    continue
                os.makedirs(os.path.dirname(target), exist_ok=True)
                with z.open(info) as src, open(target, "wb") as dst:
                    shutil.copyfileobj(src, dst)
                try:
                    ts = dt.datetime(*info.date_time).timestamp()
                    os.utime(target, (ts, ts))
                except (ValueError, OSError, OverflowError):
                    pass
    else:
        with tarfile.open(path) as t:
            members = [m for m in t.getmembers() if (m.isfile() or m.isdir()) and safe_target(m.name)]
            t.extractall(dest, members=members)
    log("📦 已解压到 %s" % dest)
    kids = [e for e in entries(dest) if not e.name.startswith(".") and e.name != "__MACOSX"]
    if len(kids) == 1 and kids[0].is_dir():
        return kids[0].path
    return dest


# ───────────────────────────── 项目信息 ─────────────────────────────

def read_text(fp, limit=200_000):
    try:
        with open(fp, "rb") as f:
            return f.read(limit).decode("utf-8", errors="replace")
    except OSError:
        return ""


MD_LINK = re.compile(r"!?\[([^\]]*)\]\([^)]*\)")


def clean_md(s):
    s = MD_LINK.sub(r"\1", s)
    s = re.sub(r"<[^>]+>", "", s)
    s = re.sub(r"[*_`~]+", "", s)
    return re.sub(r"\s+", " ", s).strip()


def readme_info(path):
    names = {e.name.lower(): e.path for e in entries(path) if e.is_file()}
    order = ["readme.md", "readme.zh.md", "readme_zh.md", "readme-zh.md", "readme.zh-cn.md", "readme_cn.md",
             "readme.rst", "readme.txt", "readme"]
    fp = next((names[n] for n in order if n in names), None)
    if not fp:
        return "", ""
    title, para = "", ""
    in_code = False
    for raw in read_text(fp, 60_000).splitlines():
        line = raw.strip()
        if line.startswith("```"):
            in_code = not in_code
            continue
        if in_code or not line:
            continue
        if line.startswith("#"):
            if not title:
                title = clean_md(line.lstrip("#").strip())
            continue
        if re.match(r"^(\[!\[|!\[|<|---|===|\||>|-\s|\*\s|\d+\.\s|\[TOC\])", line):
            continue
        txt = clean_md(line)
        if len(txt) >= 6:
            para = txt
            break
    return short(title, 60), short(para, 140)


def manifest_info(path):
    """从 package.json / pyproject / 小程序配置 … 里找项目名和描述。"""
    name, desc = "", ""

    def js(fn):
        try:
            return json.loads(read_text(os.path.join(path, fn)))
        except (ValueError, TypeError):
            return {}

    for fn in ("package.json", "composer.json", "manifest.json", "app.json"):
        if os.path.isfile(os.path.join(path, fn)):
            j = js(fn)
            if isinstance(j, dict):
                name = name or str(j.get("displayName") or j.get("name") or "")
                desc = desc or str(j.get("description") or "")
    if os.path.isfile(os.path.join(path, "project.config.json")):  # 微信小程序
        j = js("project.config.json")
        if isinstance(j, dict):
            name = name or str(j.get("projectname") or "")
            desc = desc or str(j.get("description") or "")
    for fn, rx_name, rx_desc in (
            ("pyproject.toml", r'^name\s*=\s*["\'](.+?)["\']', r'^description\s*=\s*["\'](.+?)["\']'),
            ("Cargo.toml", r'^name\s*=\s*["\'](.+?)["\']', r'^description\s*=\s*["\'](.+?)["\']'),
            ("setup.py", r'name\s*=\s*["\'](.+?)["\']', r'description\s*=\s*["\'](.+?)["\']'),
            ("pubspec.yaml", r"^name:\s*(.+)$", r"^description:\s*(.+)$"),
            ("pom.xml", r"<name>(.+?)</name>", r"<description>(.+?)</description>"),
            ("go.mod", r"^module\s+(\S+)", None)):
        fp = os.path.join(path, fn)
        if os.path.isfile(fp):
            t = read_text(fp, 40_000)
            m = re.search(rx_name, t, re.M)
            if m and not name:
                name = m.group(1).strip()
            if rx_desc:
                m = re.search(rx_desc, t, re.M | re.S)
                if m and not desc:
                    desc = m.group(1).strip()
    html_title = ""
    if os.path.isfile(os.path.join(path, "index.html")):
        m = re.search(r"<title>(.*?)</title>", read_text(os.path.join(path, "index.html"), 20_000), re.S | re.I)
        if m:
            html_title = clean_md(m.group(1))
    return short(name, 40), short(clean_md(desc), 140), short(html_title, 40)


def count_lines(fp, size):
    if size <= 0:
        return 0
    if size > MAX_FILE_BYTES:
        return None
    try:
        with open(fp, "rb") as f:
            data = f.read()
    except OSError:
        return None
    if b"\0" in data[:8192]:
        return None
    if fp.endswith(".ipynb"):
        try:
            nb = json.loads(data.decode("utf-8", errors="replace"))
            n = 0
            for c in nb.get("cells", []):
                if c.get("cell_type") == "code":
                    src = c.get("source", [])
                    n += len(src) if isinstance(src, list) else str(src).count("\n") + 1
            return n
        except (ValueError, AttributeError):
            return None
    n = data.count(b"\n") + (0 if data.endswith(b"\n") else 1)
    if n and len(data) / n > 400:  # 压缩/混淆过的单行文件
        return None
    return n


def git_stock(path):
    """git 项目：统计当前跟踪文件的代码量与语言构成。"""
    out = run_git(path, ["ls-files", "-z"], timeout=120)
    loc, langs, files = 0, collections.Counter(), 0
    if not out:
        return loc, langs, files
    for rel in out.split("\0")[:MAX_FILES_PER_PROJECT]:
        if not rel or not countable(rel) or is_generated(rel):
            continue
        fp = os.path.join(path, rel)
        try:
            st = os.lstat(fp)
        except OSError:
            continue
        if not stat.S_ISREG(st.st_mode):
            continue
        n = count_lines(fp, st.st_size)
        if n:
            files += 1
            loc += n
            lg = lang_of(rel)
            if lg:
                langs[lg] += n
    return loc, langs, files


def scan_files(path, recursive=True, budget=None, only=None):
    """没有 git 的项目：遍历工作文件，记录类型、时间、行数/字数和文档自带属性。
    only：用户直接点名了这个文件夹里的几个文件时，只看这几个（文件名的集合）。"""
    files = []
    budget = budget if budget is not None else [400_000_000]
    for dirpath, dirnames, filenames in os.walk(path):
        keep, extra = [], []
        for d in dirnames:
            if d.lower().endswith(PACKAGE_DIR_SUFFIX):
                extra.append(d)                       # iWork 文档包：当成一个文件
            elif not skip_dir(d, os.path.join(dirpath, d)):
                keep.append(d)
        dirnames[:] = keep if recursive else []
        rel_dir = os.path.relpath(dirpath, path)
        for fn in list(filenames) + extra:
            if only is not None and fn not in only:
                continue
            if fn.startswith((".", "~$")):            # ~$ 开头的是 Office 打开文件时的临时锁文件
                continue
            cat = file_cat(fn)
            if not cat:
                continue
            rel = fn if rel_dir == "." else (rel_dir.replace(os.sep, "/") + "/" + fn)
            if is_generated(rel):
                continue
            fp = os.path.join(dirpath, fn)
            try:
                st = os.lstat(fp)
            except OSError:
                continue
            is_pkg = stat.S_ISDIR(st.st_mode)
            if not (stat.S_ISREG(st.st_mode) or is_pkg):
                continue
            mt = dt.datetime.fromtimestamp(st.st_mtime).astimezone()
            bt = getattr(st, "st_birthtime", None)
            if bt is None and os.name == "nt":
                bt = st.st_ctime                     # Windows 上 ctime 就是创建时间
            born = dt.datetime.fromtimestamp(min(bt, st.st_mtime)).astimezone() if bt else mt
            rec = {"rel": rel, "name": fn, "cat": cat, "lang": None, "lines": 0, "words": 0,
                   "mtime": mt, "born": born, "size": st.st_size, "meta": None}
            if cat == "code" and not is_pkg:
                n = count_lines(fp, st.st_size)
                if n is None:
                    continue
                rec["lines"], rec["lang"] = n, lang_of(fn)
            elif cat == "note" and not is_pkg:
                rec["lines"] = count_lines(fp, st.st_size) or 0
                rec["words"] = count_words(fp, st.st_size)
            elif cat in ("word", "ppt", "excel") and not is_pkg:
                e = ext_of(fn)
                if e in (".docx", ".docm", ".pptx", ".pptm", ".xlsx", ".xlsm"):
                    rec["meta"] = ooxml_meta(fp)
                elif e in (".odt", ".odp", ".ods"):
                    rec["meta"] = odf_meta(fp)
            elif cat == "pdf" and not is_pkg:
                rec["meta"] = pdf_meta(fp, st.st_size, budget)
            files.append(rec)
            if len(files) >= MAX_FILES_PER_PROJECT:
                return files
    return files


def family_key(stem):
    s = DATE_RE.sub(" ", stem.lower())
    s = VER_RE.sub(" ", s)
    s = re.sub(r"[\s_\-—–.·,，、()（）\[\]【】{}《》\"'「」]+", "", s)
    s = re.sub(r"\d+$", "", s)
    return s if len(s) >= 2 else None


def clean_title(stem):
    s = DATE_RE.sub(" ", stem)
    s = VER_RE.sub(" ", s)
    s = re.sub(r"[_\-—–.·()（）\[\]【】]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


# ───────────────────────────── 提交分析 ─────────────────────────────

def categorize(subject):
    m = CONVENTIONAL_RE.match(subject or "")
    if m and m.group(1).lower() in CONVENTIONAL_MAP:
        return CONVENTIONAL_MAP[m.group(1).lower()]
    for cat, rx in KEYWORD_RULES:
        if rx.search(subject or ""):
            return cat
    return "other"


def commit_lines(files):
    add = dele = 0
    langs = collections.Counter()
    paths = []
    for p, a, d, binary in files:
        if binary or is_generated(p) or not countable(p):
            continue
        if a > BIG_ADD_PER_FILE:
            continue
        add += a
        dele += d
        lg = lang_of(p)
        if lg:
            langs[lg] += a
            paths.append(p)
    return add, dele, langs, paths


def keyword_counts(subjects):
    terms = sorted(set(ZH_TERMS), key=lambda t: (-len(t), t))
    kw = collections.Counter()
    display = {}
    bigrams = collections.Counter()
    for s in subjects:
        s = CONVENTIONAL_RE.sub("", s, count=1)
        rest = s
        seen = {}  # 有序：同样多的词按第一次出现的先后排，每次运行结果一样
        for t in terms:
            if t in rest:
                seen[t] = 1
                display.setdefault(t, t)
                rest = rest.replace(t, " ")
        for w in re.findall(r"[A-Za-z][A-Za-z0-9+#.\-]{2,}", s):
            w0 = w.strip(".-")
            k = w0.lower()
            if len(k) >= 3 and k not in EN_STOP and not k.isdigit() and not re.match(r"^v?\d", k):
                seen[k] = 1
                display.setdefault(k, w0)
        for t in seen:
            kw[t] += 1
        for run in re.findall(r"[\u4e00-\u9fff]{2,}", rest):
            for i in range(len(run) - 1):
                bg = run[i:i + 2]
                if bg[0] not in CJK_STOP and bg[1] not in CJK_STOP:
                    bigrams[bg] += 1
    return kw, display, bigrams


def sample_subjects(commits, k, prefer=("feat", "init", "fix", "refactor", "perf")):
    """挑 k 条有代表性、不重复的提交信息（按时间排序返回）。"""
    seen, out = set(), []
    ranked = sorted(commits, key=lambda x: (x["cat"] not in prefer, -min(len(x["subject"]), 40), x["dt"]))
    for x in ranked:
        key = CONVENTIONAL_RE.sub("", x["subject"].strip(), count=1).strip().lower()
        if len(key) < 3 or key in seen:
            continue
        seen.add(key)
        out.append(x)
        if len(out) >= k:
            break
    return sorted(out, key=lambda x: x["dt"])


TRAILER_RE = re.compile(r"(?im)^\s*(co-authored-by|signed-off-by|reviewed-by|change-id|generated with)\b.*$")


def holiday_map(years):
    m = {}
    for y in years:
        fixed = {(1, 1): "元旦", (2, 14): "情人节", (5, 1): "劳动节", (10, 1): "国庆节", (10, 24): "程序员节",
                 (11, 11): "双十一", (12, 24): "平安夜", (12, 25): "圣诞节", (12, 31): "跨年夜"}
        for (mo, da), name in fixed.items():
            m[dt.date(y, mo, da)] = name
        for da in range(2, 8):
            m.setdefault(dt.date(y, 10, da), "国庆假期")
        if y in CNY:
            cny = dt.date(y, *CNY[y])
            m[cny - dt.timedelta(days=1)] = "除夕"
            for i, n in enumerate(["大年初一", "大年初二", "大年初三", "大年初四", "大年初五", "大年初六", "大年初七"]):
                m[cny + dt.timedelta(days=i)] = n
            m[cny + dt.timedelta(days=14)] = "元宵节"
        for table, name in ((DUANWU, "端午节"), (QIXI, "七夕"), (ZHONGQIU, "中秋节")):
            if y in table:
                m[dt.date(y, *table[y])] = name
    return m


# ───────────────────────────── 主流程 ─────────────────────────────

def resolve_range(a, today):
    if a.since or a.until:
        until = parse_day(a.until) if a.until else today
        since = parse_day(a.since) if a.since else dt.date(until.year, 1, 1)
    else:
        year = a.year or (today.year - 1 if (today.month == 1 and today.day <= 15) else today.year)
        since, until = dt.date(year, 1, 1), dt.date(year, 12, 31)
    if since > until:
        since, until = until, since
    big, small = str(since.year), ""
    if since.year != until.year:
        big = "%d–%d" % (since.year, until.year)
    elif (since.month, since.day, until.month, until.day) == (1, 1, 12, 31):
        pass
    elif (since.month, since.day, until.month, until.day) == (1, 1, 6, 30):
        small = "上半年"
    elif (since.month, since.day, until.month, until.day) == (7, 1, 12, 31):
        small = "下半年"
    elif since.day == 1 and since.month in (1, 4, 7, 10) and (until + dt.timedelta(days=1)).day == 1 \
            and until.month == since.month + 2:
        small = "第%s季度" % "一二三四"[since.month // 3]
    else:
        small = "%s – %s" % (since.strftime("%m.%d"), until.strftime("%m.%d"))
    label = a.label or (big + (" " + small if small else ""))
    return since, until, label, big, small


def main(argv=None):
    setup_stdio()
    ap = argparse.ArgumentParser(description="扫描工作文件夹，生成年度总结的数据（data.json + brief.md）")
    ap.add_argument("paths", nargs="+", help="工作文件夹、单个项目目录、.zip / .tar.gz 压缩包，或几个单独的文件；可以给多个，合成一份")
    ap.add_argument("--year", type=int, help="统计哪一年（默认今年；1 月上半月默认去年）")
    ap.add_argument("--since", help="起始日期 YYYY-MM-DD（年中总结等自定义区间）")
    ap.add_argument("--until", help="结束日期 YYYY-MM-DD")
    ap.add_argument("--label", help="自定义标题里的时间标签，如「2026 上半年」")
    ap.add_argument("--me", action="append", default=[], help="你的 git 邮箱，或你在 git / 文档里的名字，可多次")
    ap.add_argument("--account-name", default="",
                    help="你在当前应用（WorkBuddy、Claude、Codex 等）里的用户名或昵称，用来在 H5 上称呼你")
    ap.add_argument("--no-auto-identity", action="store_true", help="不自动读取 git config、电脑用户名，也不推断文档作者")
    ap.add_argument("--exclude", action="append", default=[], help="排除项目（名字/相对路径，支持通配符），可多次")
    ap.add_argument("--max-depth", type=int, default=3, help="向下寻找项目的最大目录深度（默认 3）")
    ap.add_argument("--outdir", default="annual-summary-output", help="输出目录（默认 ./annual-summary-output）")
    ap.add_argument("--quiet", action="store_true", help="不在终端打印摘要")
    a = ap.parse_args(argv)

    today = dt.date.today()
    since, until, label, label_big, label_small = resolve_range(a, today)
    next_label = ("%d 下半年" % since.year) if label_small == "上半年" else str(until.year + 1)
    end_eff = min(until, today)
    os.makedirs(a.outdir, exist_ok=True)
    open(os.path.join(a.outdir, OUTPUT_MARK), "w").close()
    SKIP_REAL.add(os.path.realpath(a.outdir))
    has_git = git_ok()
    if not has_git:
        log("ℹ 没找到 git 命令：只统计文件和文档（有 git 仓库的话装上 git 会更准）。")

    def in_range(d):
        return d is not None and since <= d.date() <= until

    # ── 1. 发现项目
    # 可以给好几个文件夹或压缩包（合成一份），也可以直接给几个文件（只统计这几个，按所在文件夹分组）
    roots, picked = [], collections.defaultdict(set)
    for raw in a.paths:
        full = os.path.abspath(os.path.expanduser(raw))
        if os.path.isfile(full) and not ARCHIVE_RE.search(full):
            picked[os.path.dirname(full)].add(os.path.basename(full))
        else:
            r = prepare_root(raw, a.outdir)
            if r and r not in roots:
                roots.append(r)
    def inside(child, parent):
        try:
            return os.path.commonpath([os.path.realpath(child), os.path.realpath(parent)]) == os.path.realpath(parent)
        except ValueError:                      # Windows 上不在同一个盘
            return False

    for d in list(picked):                      # 已经在某个要扫描的文件夹里的文件，不用再单独算一遍
        if any(inside(d, r) for r in roots):
            del picked[d]
            continue
        unknown = sorted(fn for fn in picked[d] if not file_cat(fn))
        if unknown:
            log("⚠ 这些文件的类型不在统计范围内，已跳过：%s" % "、".join(unknown))
            picked[d] -= set(unknown)
            if not picked[d]:
                del picked[d]
    if not roots and not picked:
        log("✗ 没有可扫描的路径")
        return 2
    scanned = roots + ["%s 里选中的 %d 个文件" % (d, len(names)) for d, names in sorted(picked.items())]
    projects = []
    used_ids = set()
    for d, names in sorted(picked.items()):
        name = os.path.basename(d) or d
        pid = name + "（选中的文件）"
        if any(fnmatch.fnmatch(pid, pat) or fnmatch.fnmatch(name, pat) for pat in a.exclude):
            continue
        base, k = pid, 2
        while pid in used_ids:
            pid, k = "%s~%d" % (base, k), k + 1
        used_ids.add(pid)
        projects.append({"id": pid, "name": name, "path": d, "recursive": False, "is_git": False, "only": set(names)})
    for root in roots:
        for path, recursive in discover_projects(root, a.max_depth):
            rel = os.path.relpath(path, root).replace(os.sep, "/")
            pid = os.path.basename(os.path.abspath(path)) if rel == "." else rel
            name = os.path.basename(os.path.abspath(path)) or pid
            if not recursive:
                pid, name = pid + "（散落文件）", name
            if len(roots) > 1:
                pid = os.path.basename(root) + "/" + pid
            if any(fnmatch.fnmatch(pid, pat) or fnmatch.fnmatch(name, pat) for pat in a.exclude):
                continue
            base, k = pid, 2
            while pid in used_ids:
                pid, k = "%s~%d" % (base, k), k + 1
            used_ids.add(pid)
            projects.append({"id": pid, "name": name, "path": path, "recursive": recursive,
                             "is_git": recursive and os.path.exists(os.path.join(path, ".git"))})
    log("🔭 在 %s 中发现 %d 个项目" % ("、".join(scanned), len(projects)))

    # ── 2. 身份
    emails, names = set(), set()
    for v in a.me:
        (emails if "@" in v else names).add(v.strip())
    if has_git and not a.no_auto_identity:
        for key, bucket in (("user.email", emails), ("user.name", names)):
            v = git_config(key, scope="--global")
            if v:
                bucket.add(v)
        for p in projects:
            if p["is_git"]:
                for key, bucket in (("user.email", emails), ("user.name", names)):
                    v = git_config(key, repo=p["path"])
                    if v:
                        bucket.add(v)
    ident = Identity(emails, names)
    pattern = ident.git_pattern()

    # ── 3. 逐个项目读取
    seen_hash = set()
    my_commits = []
    team_rows = {}
    pdf_budget = [400_000_000]
    for i, p in enumerate(projects, 1):
        log("  [%d/%d] %s" % (i, len(projects), p["id"]))
        if p["recursive"]:
            rme_title, rme_para = readme_info(p["path"])
            m_name, m_desc, html_title = manifest_info(p["path"])
        else:
            rme_title = rme_para = m_name = m_desc = html_title = ""
        if BOILERPLATE_DESC.match(m_desc or ""):
            m_desc = ""
        if BOILERPLATE_DESC.match(rme_para or ""):
            rme_para = ""
        p.update({"readmeTitle": rme_title, "readmePara": rme_para, "manifestName": m_name,
                  "description": m_desc or rme_para or (("网页：" + html_title) if html_title else ""),
                  "htmlTitle": html_title})
        rows = []
        if p["is_git"] and has_git:
            rows = parse_light(git_log(p["path"], [LIGHT_FMT]))
        if rows:
            p["source"] = "git"
            mine = []
            if pattern:
                out = git_log(p["path"], ["--no-ext-diff", "--no-textconv", "--numstat", "-E", "-i",
                                          "--author=" + pattern, FULL_FMT])
                mine = [c for c in parse_full(out) if ident.match(c["name"], c["email"])]
            authors = collections.Counter()
            kinds = {}
            for (_h, n, e, _d, _s) in rows:
                key = (n or e).strip().lower()
                authors[key] += 1
                kinds.setdefault(key, (n, classify_author(n, e)))
            p["firstAll"] = min(r[3] for r in rows)
            p["lastAll"] = max(r[3] for r in rows)
            p["contributors"] = sum(1 for k, (n, kind) in kinds.items() if kind == "human")
            p["topAuthors"] = [(kinds[k][0], c) for k, c in authors.most_common(4)]
            p["commitsAll"] = len(rows)
            p["remote"] = sanitize_remote(run_git(p["path"], ["remote", "get-url", "origin"], timeout=20))
            tags_out = run_git(p["path"], ["for-each-ref", "--format=%(creatordate:iso-strict)%09%(refname:short)",
                                            "refs/tags"], timeout=60) or ""
            p["tagsInRange"] = []
            for line in tags_out.splitlines():
                d_s, _, tname = line.partition("\t")
                d = parse_iso(d_s)
                if d and in_range(d):
                    p["tagsInRange"].append(tname)
            loc, langs, nfiles = git_stock(p["path"])
            p.update({"loc": loc, "langStock": langs, "fileCount": nfiles})
            uniq = []
            for c in mine:
                if c["h"] in seen_hash:
                    continue
                seen_hash.add(c["h"])
                add, dele, clangs, paths = commit_lines(c["files"])
                c.update({"pid": p["id"], "pname": p["name"], "add": add, "del": dele, "langs": clangs,
                          "paths": paths, "cat": categorize(c["subject"])})
                uniq.append(c)
            uniq.sort(key=lambda c: c["dt"])
            my_commits.extend(uniq)
            p["mine"] = uniq
            team_rows[p["id"]] = [(n, e, d, s) for (_h, n, e, d, s) in rows if in_range(d)]
        else:
            p["source"] = "files"
            p["mine"] = []
            p["files"] = scan_files(p["path"], p["recursive"], pdf_budget, p.get("only"))
            if not p["files"]:
                p["empty"] = True
    projects = [p for p in projects if not p.get("empty")]

    # ── 4. 文档作者：谁是「你」
    author_ct = collections.Counter()
    for p in projects:
        for f in p.get("files", []):
            m = f["meta"] or {}
            for who in {m.get("creator", ""), m.get("lastBy", "")}:
                if who and not is_generic_author(who):
                    author_ct[who.strip()] += 1
    os_names = [] if a.no_auto_identity else [n for n in (usable_name(x, strict=True) for x in os_user_names()) if n]
    account_name = usable_name(a.account_name)
    doc_me = set(ident.names) | {n.lower() for n in os_names + [account_name] if n}
    doc_me_guess = ""
    if author_ct and not a.no_auto_identity:
        top, cnt = author_ct.most_common(1)[0]
        if cnt >= max(2, 0.3 * sum(author_ct.values())) and top.lower() not in doc_me:
            doc_me_guess = top
            doc_me.add(top.lower())

    def doc_is_me(n):
        return is_generic_author(n) or (n or "").strip().lower() in doc_me

    # ── 5. 文件 → 足迹事件
    events = []
    collab = collections.defaultdict(lambda: {"docs": set(), "projects": set()})
    fam_all = []
    finals_ct = 0
    for p in projects:
        if p["source"] != "files":
            continue
        files = p["files"]
        n_code_files = sum(1 for f in files if f["cat"] == "code")
        p["codeLike"] = p["recursive"] and (is_code_project(entries(p["path"])) or n_code_files >= 3)
        if p["codeLike"]:
            files = [f for f in files if f["cat"] not in ("image", "media")]
            p["files"] = files
            if not files:
                continue
        groups = collections.defaultdict(list)
        creates = []
        for f in files:
            m = f["meta"] or {}
            last_by = (m.get("lastBy") or "").strip()
            mod = m.get("modified")
            plausible = mod is not None and dt.datetime(2000, 1, 1).astimezone() < mod \
                < dt.datetime.now().astimezone() + dt.timedelta(days=1)
            f["tsave"] = mod if (plausible and not is_generic_author(last_by)) else f["mtime"]
            f["mine"] = doc_is_me(last_by)
            if not f["mine"]:
                if in_range(f["tsave"]):
                    c = collab[last_by]
                    c["docs"].add(f["rel"])
                    c["projects"].add(p["name"])
                continue
            creator = (m.get("creator") or "").strip()
            if creator and not doc_is_me(creator) and in_range(f["tsave"]):
                c = collab[creator]
                c["docs"].add(f["rel"])
                c["projects"].add(p["name"])
            if in_range(f["tsave"]):
                groups[f["tsave"].replace(second=0, microsecond=0)].append(f)
            cr = m.get("created")
            # 新建只在和最后一次保存不是同一天时单独记一次，否则同一段工作会被算成两个足迹
            if cr and in_range(cr) and doc_is_me(creator) and cr.date() != f["tsave"].date():
                creates.append((cr, f))
        p["saveEvents"] = []
        for _minute, fs in groups.items():
            fs.sort(key=lambda f: (CAT_PRIORITY.get(f["cat"], 5), -f["size"]))
            ev = {"kind": "save", "dt": max(f["tsave"] for f in fs), "pid": p["id"], "pname": p["name"],
                  "file": fs[0]["rel"], "cat": fs[0]["cat"], "n": len(fs), "bulk": len(fs) >= BULK_SAVE}
            p["saveEvents"].append(ev)
            events.append(ev)
        for cr, f in creates:
            ev = {"kind": "create", "dt": cr, "pid": p["id"], "pname": p["name"], "file": f["rel"], "cat": f["cat"],
                  "n": 1, "bulk": False}
            p["saveEvents"].append(ev)
            events.append(ev)
        mine_files = [f for f in files if f["mine"]]
        p["firstAll"] = min(min(f["born"] for f in files), min(f["tsave"] for f in files))
        p["lastAll"] = max(f["tsave"] for f in files)
        p["loc"] = sum(f["lines"] for f in files if f["cat"] == "code")
        p["fileCount"] = len(files)
        langs = collections.Counter()
        for f in files:
            if f["lang"]:
                langs[f["lang"]] += f["lines"]
        p["langStock"] = langs
        p["contributors"] = 1
        p["remote"] = ""
        p["tagsInRange"] = []
        # 版本家族：同一个文件夹里，去掉「v2」「最终版」「日期」之后同名的文件
        fams = collections.defaultdict(list)
        for f in mine_files:
            if f["cat"] in FAMILY_CATS:
                k = family_key(stem_of(f["name"]))
                if k:
                    d = f["rel"].rsplit("/", 1)[0] if "/" in f["rel"] else ""
                    fams[(d, f["cat"], k)].append(f)
            if in_range(f["tsave"]):
                finals_ct += len(FINAL_RE.findall(stem_of(f["name"])))
        for (_d, cat, _k), fs in fams.items():
            # 至少有一个文件名带版本标记（v2/最终版/修改/副本…），才算「同一份文件改了几版」；
            # 只靠日期区分的一串文件（周报-0109、周报-0116）是系列，不是版本
            marked = sum(1 for f in fs if VER_RE.search(DATE_RE.sub(" ", stem_of(f["name"]))))
            if len(fs) >= 2 and marked >= 1 and any(in_range(f["tsave"]) for f in fs) \
                    and not any(PRIVATE_RE.search(f["name"]) for f in fs):
                fs.sort(key=lambda f: f["tsave"])
                fam_all.append({"project": p["name"], "cat": cat, "count": len(fs),
                                "name": clean_title(stem_of(min(fs, key=lambda f: len(f["name"]))["name"]))
                                or stem_of(fs[0]["name"]),
                                "files": [f["name"] for f in fs], "first": fs[0]["tsave"].date().isoformat(),
                                "last": fs[-1]["tsave"].date().isoformat(),
                                "finals": sum(len(FINAL_RE.findall(stem_of(f["name"]))) for f in fs)})

    my_commits.sort(key=lambda c: c["dt"])
    range_commits = [c for c in my_commits if in_range(c["dt"])]
    for c in range_commits:
        events.append({"kind": "commit", "dt": c["dt"], "pid": c["pid"], "pname": c["pname"], "msg": c["subject"],
                       "hash": c["h"][:7], "add": c["add"], "del": c["del"], "cat": "code", "ccat": c["cat"],
                       "bulk": False})
    events.sort(key=lambda e: e["dt"])
    # 「时刻」只从像人手的事件里挑：提交，或同一分钟只改了少量文件的保存（排除拷贝、解压、批量格式化）
    real_events = [e for e in events if e["kind"] == "commit" or e.get("n", 1) <= 6] \
        or [e for e in events if not e.get("bulk")] or events

    # ── 6. 汇总统计
    daily = collections.defaultdict(lambda: [0, 0])
    hourly, weekday = [0] * 24, [0] * 7
    for e in events:
        daily[e["dt"].date().isoformat()][0 if e["kind"] == "commit" else 1] += 1
        hourly[e["dt"].hour] += 1
        weekday[e["dt"].weekday()] += 1
    active_dates = sorted(dt.date.fromisoformat(d) for d in daily)

    months = []
    cur = dt.date(since.year, since.month, 1)
    while cur <= until:
        months.append(cur.strftime("%Y-%m"))
        cur = dt.date(cur.year + (cur.month == 12), cur.month % 12 + 1, 1)
    month_events = {m: [] for m in months}
    for e in events:
        k = e["dt"].strftime("%Y-%m")
        if k in month_events:
            month_events[k].append(e)

    def moment(e):
        if not e:
            return None
        d = e["dt"]
        m = {"kind": e["kind"], "date": d.date().isoformat(), "time": hm(d), "weekday": d.weekday(),
             "hour": d.hour, "project": e["pname"], "cat": e.get("cat", "code")}
        if e["kind"] == "commit":
            m.update({"message": short(e.get("msg"), 90), "hash": e.get("hash", ""), "add": e.get("add", 0),
                      "del": e.get("del", 0)})
        else:
            m.update({"file": e.get("file", ""), "name": e.get("file", "").rsplit("/", 1)[-1], "files": e.get("n", 1)})
        return m

    def pick(cands, key, prefer_commit=True, reverse=True):
        if not cands:
            return None
        if prefer_commit:
            cs = [e for e in cands if e["kind"] == "commit"]
            if cs:
                cands = cs
        return sorted(cands, key=key, reverse=reverse)[0]

    first_ev = real_events[0] if real_events else None
    last_ev = real_events[-1] if real_events else None
    nights = [e for e in real_events if is_night(e["dt"])]
    latest_night = pick(nights, key=lambda e: (night_key(e["dt"]), e["dt"]))
    night_top, seen_nd = [], set()
    for e in sorted(nights, key=lambda e: night_key(e["dt"]), reverse=True):
        nd = (e["dt"] - dt.timedelta(hours=5)).date()
        if nd not in seen_nd:
            seen_nd.add(nd)
            night_top.append(e)
        if len(night_top) >= 6:
            break
    mornings = [e for e in real_events if 5 <= e["dt"].hour < 8]
    earliest = pick(mornings, key=lambda e: (e["dt"].hour * 60 + e["dt"].minute), reverse=False)

    by_day = collections.defaultdict(list)
    for e in events:
        by_day[e["dt"].date()].append(e)
    busiest = None
    if by_day:
        bd, evs = max(by_day.items(), key=lambda kv: (len(kv[1]), kv[0]))
        evs = sorted(evs, key=lambda e: e["dt"])
        busiest = {"date": bd.isoformat(), "weekday": bd.weekday(), "count": len(evs),
                   "commits": sum(1 for e in evs if e["kind"] == "commit"),
                   "first": hm(evs[0]["dt"]), "last": hm(evs[-1]["dt"]),
                   "projects": [n for n, _ in collections.Counter(e["pname"] for e in evs).most_common(3)],
                   "items": [{"time": hm(e["dt"]), "kind": e["kind"], "project": e["pname"], "cat": e.get("cat"),
                              "text": short(e.get("msg") if e["kind"] == "commit"
                                            else e.get("file", "").rsplit("/", 1)[-1], 60)}
                             for e in evs[:80]]}

    streak = brk = None
    if active_dates:
        best_len, best_s, best_e = 1, active_dates[0], active_dates[0]
        run_s = prev = active_dates[0]
        gap_best = (0, None, None)
        for d in active_dates[1:]:
            if (d - prev).days == 1:
                if (d - run_s).days + 1 > best_len:
                    best_len, best_s, best_e = (d - run_s).days + 1, run_s, d
            else:
                gap = (d - prev).days - 1
                if gap > gap_best[0]:
                    gap_best = (gap, prev + dt.timedelta(days=1), d - dt.timedelta(days=1))
                run_s = d
            prev = d
        streak = {"days": best_len, "start": best_s.isoformat(), "end": best_e.isoformat()}
        if gap_best[0] >= 4:
            brk = {"days": gap_best[0], "start": gap_best[1].isoformat(), "end": gap_best[2].isoformat()}

    # 前后文：把「那一刻」还原成「那一段」，写场景和「还记得吗」那一页用
    night_session = None          # 最晚那一晚：从几点开始、一共几次（中间停顿不超过两小时算同一段）
    if latest_night:
        nd = (latest_night["dt"] - dt.timedelta(hours=5)).date()
        same = sorted((e for e in events if (e["dt"] - dt.timedelta(hours=5)).date() == nd
                       and e["dt"] <= latest_night["dt"]), key=lambda e: e["dt"])
        run = same[-1:]
        for e in reversed(same[:-1]):
            if (run[0]["dt"] - e["dt"]).total_seconds() > 2 * 3600:
                break
            run.insert(0, e)
        if len(run) >= 2:
            night_session = {"start": hm(run[0]["dt"]), "count": len(run)}
    comeback = None               # 最长那次休息之后，回来的第一件事
    if brk:
        b_end = dt.date.fromisoformat(brk["end"])
        comeback = next((e for e in real_events if e["dt"].date() > b_end), None)
    if streak and streak["days"] >= 3:   # 连续最久的那段时间，主要在哪两个项目
        s0, s1 = dt.date.fromisoformat(streak["start"]), dt.date.fromisoformat(streak["end"])
        streak["projects"] = [n for n, _c in collections.Counter(
            e["pname"] for e in events if s0 <= e["dt"].date() <= s1).most_common(2)]
    commit_evs = [e for e in events if e["kind"] == "commit"]
    ms_evs, ms_unit = (commit_evs, "commit") if len(commit_evs) >= 100 else (real_events, "event")   # 办公文件为主时按足迹算
    milestones = [dict(moment(ms_evs[n - 1]), n=n, unit=ms_unit) for n in (100, 500, 1000, 2000, 5000) if len(ms_evs) >= n]
    first_by_proj = {}            # 每个项目今年的第一个足迹；文档的「新建」时间常常早于这个文件名，所以先看提交和保存
    for e in [x for x in real_events if x["kind"] != "create"] + real_events:
        first_by_proj.setdefault(e["pname"], e)
    year_ago = None               # 一年前的今天（前后一周内最近的一次提交）
    ya = today - dt.timedelta(days=365)
    near = [c for c in my_commits if abs((c["dt"].date() - ya).days) <= 7 and not in_range(c["dt"])]
    if near:
        c = min(near, key=lambda c: (abs((c["dt"].date() - ya).days), c["dt"]))
        year_ago = {"kind": "commit", "date": c["dt"].date().isoformat(), "time": hm(c["dt"]), "weekday": c["dt"].weekday(),
                    "hour": c["dt"].hour, "project": c["pname"], "cat": "code", "message": short(c["subject"], 90)}
    else:                         # 没有提交记录：看一年前那几天最后保存过的文件
        old_files = [(f, p) for p in projects if p["source"] == "files" for f in p.get("files", [])
                     if f.get("mine") and f.get("tsave") and abs((f["tsave"].date() - ya).days) <= 7 and not in_range(f["tsave"])]
        if old_files:
            f, p = min(old_files, key=lambda x: (abs((x[0]["tsave"].date() - ya).days), CAT_PRIORITY.get(x[0]["cat"], 5), x[0]["rel"]))
            year_ago = {"kind": "save", "date": f["tsave"].date().isoformat(), "time": hm(f["tsave"]), "weekday": f["tsave"].weekday(),
                        "hour": f["tsave"].hour, "project": p["name"], "cat": f["cat"], "file": f["rel"],
                        "name": f["rel"].rsplit("/", 1)[-1], "files": 1}

    # 每个月、每一周挑几条有代表性的原话（提交信息或文件名）：H5 里点开月份、点日历上的一周时显示
    def sample_events(evs, k):
        seen, cands = set(), []
        for e in evs:
            if e["kind"] == "commit":
                txt = (e.get("msg") or "").strip()
                key = CONVENTIONAL_RE.sub("", txt, count=1).strip().lower()
                if len(key) < 3 or key in LAZY_SET or txt.lower().startswith(("merge ", "revert ")):
                    continue
            else:
                if e.get("n", 1) > 6:
                    continue
                txt = e.get("file", "").rsplit("/", 1)[-1]
                key = txt.lower()
            if txt and key not in seen:
                seen.add(key)
                cands.append({"date": e["dt"].date().isoformat(), "kind": e["kind"], "project": e["pname"],
                              "cat": e.get("cat", "code"), "text": short(txt, 60)})
        def tier(c):
            """越小越能让人想起那段时间：0 提交和文档；1 另存出来的版本（带着最初的新建时间，日期和文件名对不上）；
            2 例行的文件（周报、例会）和单独保存的代码、图片、视频"""
            if c["kind"] == "commit":
                return 0
            if c["cat"] in ("code", "image", "media") or ROUTINE_RE.search(c["text"]):
                return 2
            return 1 if c["kind"] == "create" and VER_RE.search(c["text"]) else 0

        chosen = []
        for t in (0, 1, 2):          # 先用最好的一层，不够 k 条再往下一层补；每层里按时间均匀取
            need = k - len(chosen)
            if need <= 0:
                break
            grp = [c for c in cands if tier(c) == t]
            if len(grp) > need:
                grp = [grp[len(grp) // 2]] if need == 1 else [grp[round(i * (len(grp) - 1) / (need - 1))] for i in range(need)]
            chosen += grp
        return sorted(chosen, key=lambda c: c["date"])

    week_events = collections.defaultdict(list)
    for e in events:
        week_events[(e["dt"].date() - dt.timedelta(days=e["dt"].weekday())).isoformat()].append(e)
    weeks_out = {}
    for monday, evs in sorted(week_events.items()):
        one = sample_events(evs, 1)
        weeks_out[monday] = dict({"project": collections.Counter(e["pname"] for e in evs).most_common(1)[0][0]},
                                 **({"text": one[0]["text"], "kind": one[0]["kind"]} if one else {}))

    hmap = holiday_map(range(since.year, until.year + 1))
    hol = collections.defaultdict(list)
    for e in real_events:
        name = hmap.get(e["dt"].date())
        if name:
            hol[(name, e["dt"].date())].append(e)
    holidays = []
    for (name, d), evs in sorted(hol.items(), key=lambda kv: (-HOLIDAY_RANK.get(kv[0][0], 3), kv[0][1])):
        evs.sort(key=lambda e: (e["kind"] != "commit", e["dt"]))
        holidays.append({"name": name, "date": d.isoformat(), "weekday": d.weekday(), "count": len(evs),
                         "items": [moment(e) for e in evs[:3]]})
    holidays = holidays[:6]

    cats = collections.Counter(c["cat"] for c in range_commits)
    lang_year = collections.Counter()
    for c in range_commits:
        lang_year.update(c["langs"])
    file_proj_year_lines = 0
    for p in projects:
        if p["source"] == "files":
            for f in p["files"]:
                if f["cat"] == "code" and f["mine"] and in_range(f["tsave"]):
                    file_proj_year_lines += f["lines"]
                    if f["lang"]:
                        lang_year[f["lang"]] += f["lines"]
    total_lang = sum(lang_year.values()) or 1
    languages = [{"name": n, "color": LANG_COLOR.get(n, "#8B949E"), "lines": v, "share": round(v / total_lang, 4)}
                 for n, v in lang_year.most_common(8)]

    # 和 bug 交手：同一仓库里、相邻不超过 3 小时的「修复/调试」提交串
    battle = None
    fixish = [c for c in range_commits if c["cat"] in ("fix", "revert") or DEBUG_RE.search(c["subject"])]
    by_repo = collections.defaultdict(list)
    for c in fixish:
        by_repo[c["pid"]].append(c)
    best_score = None
    for pid, cs in by_repo.items():
        cluster = []
        for c in cs + [None]:
            if c is not None and (not cluster or c["dt"] - cluster[-1]["dt"] <= dt.timedelta(hours=3)):
                cluster.append(c)
                continue
            nfix = sum(1 for x in cluster if x["cat"] == "fix")
            if len(cluster) >= 3 and nfix >= 2:
                dur = (cluster[-1]["dt"] - cluster[0]["dt"]).total_seconds() / 60
                fc = collections.Counter(pth for x in cluster for pth in set(x["paths"]))
                focus = (fc.most_common(1)[0][1] / len(cluster)) if fc else 0.3
                other_day = 0 if (busiest and cluster[0]["dt"].date().isoformat() == busiest["date"]) else 1
                score = (other_day, nfix * (0.4 + focus), dur)
                if dur >= 20 and (best_score is None or score > best_score):
                    best_score = score
                    battle = {"project": cluster[0]["pname"], "date": cluster[0]["dt"].date().isoformat(),
                              "weekday": cluster[0]["dt"].weekday(), "start": hm(cluster[0]["dt"]),
                              "end": hm(cluster[-1]["dt"]),
                              "endDate": cluster[-1]["dt"].date().isoformat(),
                              "minutes": int(dur), "count": len(cluster), "fixes": nfix,
                              "files": [pth for pth, _ in fc.most_common(3)],
                              "commits": [{"time": hm(x["dt"]), "message": short(x["subject"], 70),
                                           "cat": x["cat"]} for x in cluster]}
            cluster = [c] if c is not None else []

    file_touch = collections.Counter()
    for c in range_commits:
        for pth in set(c["paths"]):
            file_touch[(c["pname"], pth)] += 1
    top_files = [{"project": k[0], "path": k[1], "commits": v} for k, v in file_touch.most_common(8)]

    # 关键词：提交信息 + 今年动过的文档标题
    doc_titles = []
    seen_fam = set()
    for p in projects:
        for f in p.get("files", []):
            if f["mine"] and f["cat"] in DOC_CATS and in_range(f["tsave"]) and not PRIVATE_RE.search(f["name"]):
                k = family_key(stem_of(f["name"])) or stem_of(f["name"])
                if k not in seen_fam:
                    seen_fam.add(k)
                    doc_titles.append(clean_title(stem_of(f["name"])))
    kw, kw_display, bigrams = keyword_counts([c["subject"] for c in range_commits] + doc_titles)
    keywords = [[kw_display.get(w, w), n] for w, n in kw.most_common(40) if n >= 2] \
        or [[kw_display.get(w, w), n] for w, n in kw.most_common(20)]

    emotional = []
    for c in range_commits:
        hits = EMO_RE.findall(c["subject"])
        if hits:
            emotional.append((len(hits) + c["subject"].count("!") + c["subject"].count("！"), c))
    emotional.sort(key=lambda x: (-x[0], x[1]["dt"]))
    emotional = [{"date": c["dt"].date().isoformat(), "time": hm(c["dt"]), "project": c["pname"],
                  "message": short(c["subject"], 80)} for _, c in emotional[:16]]
    lazy = collections.Counter()
    for c in range_commits:
        s = c["subject"].strip().lower()
        if s in LAZY_SET or len(s) <= 2:
            lazy[c["subject"].strip() or "(空)"] += 1
    lazy = [[w, n] for w, n in lazy.most_common(6)]
    for c in range_commits:
        c["bodyClean"] = TRAILER_RE.sub("", c["body"]).strip()
    longest_msg = max(range_commits, key=lambda c: len(c["subject"]) + len(c["bodyClean"]), default=None)

    # 队友 & AI 伙伴（git）
    my_days_repo = collections.defaultdict(set)
    for c in range_commits:
        my_days_repo[c["pid"]].add(c["dt"].date())
    team = {}

    def team_slot(key, disp, kind):
        t = team.setdefault(key, {"names": collections.Counter(), "kind": kind, "commits": 0, "repos": set(),
                                  "days": set(), "pair": 0, "docs": 0})
        t["names"][disp] += 1
        return t

    for pid in my_days_repo:
        for (n, e, d, _s) in team_rows.get(pid, []):
            if ident.match(n, e):
                continue
            kind = classify_author(n, e)
            if kind == "bot":
                continue
            disp = ai_brand(n, e) if kind == "ai" else (n or e.split("@")[0])
            t = team_slot(disp.strip().lower(), disp, kind)
            t["commits"] += 1
            t["repos"].add(pid)
            if d.date() in my_days_repo[pid]:
                t["days"].add(d.date())
    ai_coauthored = 0
    for c in range_commits:
        has_ai = False
        for n, e in COAUTHOR_RE.findall(c["body"]):
            if ident.match(n, e):
                continue
            kind = classify_author(n, e)
            if kind == "bot":
                continue
            has_ai = has_ai or kind == "ai"
            disp = ai_brand(n, e) if kind == "ai" else n
            t = team_slot(disp.strip().lower(), disp, kind)
            t["pair"] += 1
            t["repos"].add(c["pid"])
            t["days"].add(c["dt"].date())
        ai_coauthored += 1 if has_ai else 0
    # 文档里的协作者：文件最后由谁保存、由谁创建
    for who, c in collab.items():
        kind = classify_author(who, "")
        t = team_slot(who.strip().lower(), who, "ai" if kind == "ai" else "human")
        t["docs"] += len(c["docs"])
        t["repos"].update(c["projects"])
    pid_name = {p["id"]: p["name"] for p in projects}

    def team_out(t):
        return {"name": t["names"].most_common(1)[0][0], "kind": t["kind"], "commits": t["commits"],
                "pair": t["pair"], "docs": t["docs"], "sharedDays": len(t["days"]),
                "projects": sorted(pid_name.get(x, x) for x in t["repos"])}

    humans = sorted((t for t in team.values() if t["kind"] == "human"),
                    key=lambda t: (len(t["days"]) + t["docs"], t["commits"] + t["pair"]), reverse=True)
    ais = sorted((t for t in team.values() if t["kind"] == "ai"),
                 key=lambda t: t["commits"] + t["pair"], reverse=True)
    teammates = [team_out(t) for t in humans[:8]]
    ai_partners = [team_out(t) for t in ais[:4]]
    ai_authored = sum(t["commits"] for t in ais)

    team_night = None
    nights_map = collections.defaultdict(lambda: collections.defaultdict(list))
    for pid in my_days_repo:
        for (n, e, d, s) in team_rows.get(pid, []):
            if not (d.hour >= 21 or d.hour < 5):
                continue
            if classify_author(n, e) == "bot":
                continue
            who = "__me__" if ident.match(n, e) else (n or e).strip()
            nd = d.date() if d.hour >= 21 else d.date() - dt.timedelta(days=1)
            nights_map[(pid, nd)][who].append((d, s))
    cands = [(k, v) for k, v in nights_map.items() if "__me__" in v and len(v) >= 2]
    if cands:
        (pid, nd), v = max(cands, key=lambda kv: (len(kv[1]), sum(len(x) for x in kv[1].values())))
        allc = sorted(((d, who, s) for who, lst in v.items() for (d, s) in lst), key=lambda x: x[0])
        team_night = {"project": pid_name.get(pid, pid), "date": nd.isoformat(), "weekday": nd.weekday(),
                      "start": hm(allc[0][0]), "end": hm(allc[-1][0]),
                      "endNextDay": allc[-1][0].date() > nd, "total": len(allc),
                      "people": [{"name": ("你" if w == "__me__" else w), "me": w == "__me__", "commits": len(l),
                                  "ai": w != "__me__" and bool(AI_RE.search(w))}
                                 for w, l in sorted(v.items(), key=lambda kv: -len(kv[1]))],
                      "messages": [{"time": hm(d), "who": ("你" if w == "__me__" else w), "message": short(s, 60)}
                                   for d, w, s in allc[:10]]}

    # ── 7. 文档统计
    my_docs = [(p, f) for p in projects for f in p.get("files", []) if f["mine"] and in_range(f["tsave"])]
    office_docs = [(p, f) for p, f in my_docs if f["cat"] in OFFICE_CATS]
    by_type = collections.Counter(f["cat"] for _p, f in my_docs)

    def dmeta(f, k):
        return (f["meta"] or {}).get(k) or 0

    docs = {
        "touched": len(office_docs),
        "created": sum(1 for e in events if e["kind"] == "create"),
        "types": [{"key": k, "label": CAT_LABEL[k], "count": v, "color": CAT_COLOR[k]}
                  for k, v in by_type.most_common() if k != "code"],
        "words": sum(dmeta(f, "words") for _p, f in office_docs if f["cat"] == "word")
        + sum(f["words"] for _p, f in my_docs if f["cat"] == "note"),
        "pages": sum(dmeta(f, "pages") for _p, f in office_docs if f["cat"] == "word"),
        "slides": sum(dmeta(f, "slides") for _p, f in office_docs if f["cat"] == "ppt"),
        "sheets": by_type.get("excel", 0), "pdfs": by_type.get("pdf", 0),
        "pdfPages": sum(dmeta(f, "pages") for _p, f in office_docs if f["cat"] == "pdf"),
        "editMinutes": sum(dmeta(f, "editMin") for _p, f in office_docs),
        "finals": finals_ct,
        "families": [],
        "mostRevised": None, "longestEdit": None,
    }
    rev = [(p, f) for p, f in office_docs if dmeta(f, "revision") >= 5]
    if rev:
        p, f = max(rev, key=lambda pf: dmeta(pf[1], "revision"))
        docs["mostRevised"] = {"name": f["name"], "project": p["name"], "cat": f["cat"],
                               "revision": dmeta(f, "revision"), "editMin": dmeta(f, "editMin"),
                               "date": f["tsave"].date().isoformat()}
    ed = [(p, f) for p, f in office_docs if dmeta(f, "editMin") >= 60]
    if ed:
        p, f = max(ed, key=lambda pf: dmeta(pf[1], "editMin"))
        docs["longestEdit"] = {"name": f["name"], "project": p["name"], "cat": f["cat"],
                               "revision": dmeta(f, "revision"), "editMin": dmeta(f, "editMin"),
                               "date": f["tsave"].date().isoformat()}
    fam_all.sort(key=lambda x: (x["count"], x["finals"]), reverse=True)
    docs["families"] = fam_all[:5]

    # ── 8. 项目卡片
    def proj_langs(counter, k=4):
        tot = sum(counter.values()) or 1
        return [{"name": n, "color": LANG_COLOR.get(n, "#8B949E"), "share": round(v / tot, 3)}
                for n, v in counter.most_common(k)]

    def cat_mix(fs, k=4):
        ct = collections.Counter(f["cat"] for f in fs)
        tot = sum(ct.values()) or 1
        return [{"name": CAT_LABEL[c], "color": CAT_COLOR[c], "share": round(v / tot, 3)} for c, v in ct.most_common(k)]

    proj_out, old_out, new_out, foreign_out = [], [], [], []
    for p in projects:
        mine_all = p.get("mine", [])
        if p["source"] == "git" and not mine_all:
            foreign_out.append(p)
            continue
        if p["source"] == "git":
            my_first, my_last = mine_all[0]["dt"], mine_all[-1]["dt"]
            in_r = [c for c in mine_all if in_range(c["dt"])]
            evs_r = in_r
            created = min(p["firstAll"], my_first)
        else:
            mf = [f for f in p["files"] if f["mine"]] or p["files"]
            my_first = min(min(f["born"] for f in mf), min(f["tsave"] for f in mf))
            my_last = max(f["tsave"] for f in mf)
            evs_r = p.get("saveEvents", [])
            in_r = []
            created = p["firstAll"]
        monthly = [0] * len(months)
        for e in evs_r:
            k = e["dt"].strftime("%Y-%m")
            if k in month_events:
                monthly[months.index(k)] += 1
        langs_year = collections.Counter()
        for c in in_r:
            langs_year.update(c["langs"])
        files_r = [f for f in p.get("files", []) if f["mine"] and in_range(f["tsave"])]
        basis = files_r or [f for f in p.get("files", []) if f["mine"]]
        n_doc = sum(1 for f in files_r if f["cat"] in OFFICE_CATS)
        n_work = sum(1 for f in basis if f["cat"] != "code")
        n_code = sum(1 for f in basis if f["cat"] == "code")
        if p["source"] == "files" and n_work >= n_code and basis:
            card_langs = cat_mix(basis)
        else:
            card_langs = proj_langs(langs_year if sum(langs_year.values()) else p.get("langStock", collections.Counter()))
        recent = sorted(files_r, key=lambda f: f["tsave"], reverse=True)
        card = {"id": p["id"], "name": p["name"], "source": p["source"],
                "description": p.get("description", ""), "readmeTitle": p.get("readmeTitle", ""),
                "languages": card_langs, "loc": p.get("loc", 0), "created": created.date().isoformat(),
                "myFirst": my_first.date().isoformat(), "myLast": my_last.date().isoformat(),
                "contributors": p.get("contributors", 1), "remote": p.get("remote", ""),
                "isNew": since <= created.date() <= until,
                "events": len(evs_r), "commits": len(in_r),
                "linesAdded": sum(c["add"] for c in in_r), "linesDeleted": sum(c["del"] for c in in_r),
                "activeDays": len({e["dt"].date() for e in evs_r}), "monthly": monthly,
                "docs": n_doc, "files": len(files_r),
                "docWords": sum(dmeta(f, "words") for f in files_r if f["cat"] == "word"),
                "slides": sum(dmeta(f, "slides") for f in files_r if f["cat"] == "ppt"),
                "tags": len(p.get("tagsInRange", [])), "commitsAll": len(mine_all) if p["source"] == "git" else 0,
                "recentFiles": [f["name"] for f in recent[:6]]}
        if evs_r:
            proj_out.append(card)
            if card["isNew"]:
                new_out.append(card)
        elif my_last.date() < since:
            old_out.append(card)
    proj_out.sort(key=lambda c: (c["events"], c["linesAdded"]), reverse=True)
    old_out.sort(key=lambda c: c["created"])
    new_out.sort(key=lambda c: c["created"])

    month_out = []
    for m in months:
        evs = month_events[m]
        top = collections.Counter(e["pname"] for e in evs).most_common(3)
        month_out.append({"month": m, "events": len(evs), "commits": sum(1 for e in evs if e["kind"] == "commit"),
                          "activeDays": len({e["dt"].date() for e in evs}),
                          "projects": [{"name": n, "events": c} for n, c in top],
                          "samples": sample_events(evs, 4),
                          "future": dt.date.fromisoformat(m + "-01") > today})

    # ── 9. 生涯 & 财富
    career_first = None
    cands = []
    if my_commits:
        c0 = my_commits[0]
        cands.append((c0["dt"], {"kind": "commit", "date": c0["dt"].date().isoformat(), "project": c0["pname"],
                                 "message": short(c0["subject"], 70)}))
    for p in projects:
        if p["source"] == "files":
            mf = [f for f in p["files"] if f["mine"]]
            if mf:
                f0 = min(mf, key=lambda f: min(f["born"], f["tsave"]))
                d0 = min(f0["born"], f0["tsave"])
                cands.append((d0, {"kind": "save", "date": d0.date().isoformat(), "project": p["name"],
                                   "file": f0["rel"], "name": f0["name"]}))
    if cands:
        career_first = min(cands, key=lambda x: x[0])[1]
    years = (until.year - int(career_first["date"][:4]) + 1) if career_first else 1
    git_added_all = sum(c["add"] for c in my_commits)
    file_loc_all = sum(p.get("loc", 0) for p in projects if p["source"] == "files")
    year_lines_git = sum(c["add"] for c in range_commits)
    year_lines = year_lines_git + file_proj_year_lines
    my_projects = [p for p in projects if not (p["source"] == "git" and not p.get("mine"))]

    span = (until - since).days + 1
    psince, puntil = since - dt.timedelta(days=span), since - dt.timedelta(days=1)
    prev_c = [c for c in my_commits if psince <= c["dt"].date() <= puntil]
    prev = {"since": psince.isoformat(), "until": puntil.isoformat(), "commits": len(prev_c),
            "activeDays": len({c["dt"].date() for c in prev_c}),
            "linesAdded": sum(c["add"] for c in prev_c)} if prev_c else None

    # 工作区画像：决定 H5 里说「提交」还是「保存」，以及出现哪些页面
    mix = collections.Counter(e.get("cat", "code") for e in events)
    tot_ev = sum(mix.values()) or 1
    office_n = sum(mix[c] for c in OFFICE_CATS)
    creative_n = mix["design"] + mix["image"] + mix["media"]
    if len(range_commits) >= 0.5 * tot_ev and range_commits:
        persona = "code"
    elif office_n >= 0.35 * tot_ev and office_n:
        persona = "office"
    elif creative_n >= 0.4 * tot_ev and creative_n:
        persona = "creative"
    elif mix["code"] >= 0.5 * tot_ev and mix["code"]:
        persona = "code"
    else:
        persona = "mixed"
    verb = "提交" if range_commits and len(range_commits) >= 0.5 * tot_ev else "保存"

    # 称呼：写代码为主的人先用 git 名；其他人先用应用里的用户名，再用电脑用户名
    name_cands = {}
    if range_commits or my_commits:
        name_cands["git"] = usable_name(
            collections.Counter(c["name"] for c in (range_commits or my_commits)).most_common(1)[0][0])
    if not name_cands.get("git") and has_git and not a.no_auto_identity:
        name_cands["gitConfig"] = usable_name(git_config("user.name", scope="--global"))
    name_cands["account"] = account_name
    name_cands["os"] = os_names[0] if os_names else ""
    mine_authors = sorted((c, n) for n, c in author_ct.items() if n.lower() in doc_me and usable_name(n))
    name_cands["doc"] = mine_authors[-1][1] if mine_authors else ""
    name_order = (["git", "gitConfig", "account", "os", "doc"] if persona == "code"
                  else ["account", "os", "doc", "git", "gitConfig"])
    name_from = next((k for k in name_order if name_cands.get(k)), "")
    display_name = name_cands[name_from] if name_from else ""
    name_info = {"from": name_from, "order": name_order,
                 "cands": {k: v for k, v in name_cands.items() if v}}

    totals = {
        "events": len(events), "commits": len(range_commits),
        "saves": sum(1 for e in events if e["kind"] != "commit"),
        "activeDays": len(active_dates), "projects": len(proj_out), "projectsAll": len(my_projects),
        "newProjects": len(new_out), "linesAdded": year_lines_git, "linesDeleted": sum(c["del"] for c in range_commits),
        "filesChanged": len({(c["pid"], pth) for c in range_commits for pth in c["paths"]})
        + sum(e.get("n", 1) for e in events if e["kind"] == "save"),
        "nightEvents": sum(1 for e in real_events if is_night(e["dt"])),
        "deepNightEvents": sum(1 for e in real_events if e["dt"].hour < 5),
        "weekendEvents": sum(1 for e in events if e["dt"].weekday() >= 5),
        "weekendDays": sum(1 for d in active_dates if d.weekday() >= 5),
        "fixCommits": cats.get("fix", 0), "featCommits": cats.get("feat", 0),
        "tags": sum(len(p.get("tagsInRange", [])) for p in projects if p.get("mine")),
        "aiCoauthored": ai_coauthored, "aiAuthored": ai_authored,
    }

    # 写新年签用的「特质」
    traits = []
    night_share = totals["nightEvents"] / tot_ev
    if night_share >= 0.22 or totals["deepNightEvents"] >= 20:
        traits.append("night")
    if totals["weekendDays"] >= 15:
        traits.append("weekend")
    if len(proj_out) >= 5:
        traits.append("many")
    if len(new_out) >= 2:
        traits.append("new")
    if (docs["families"] and docs["families"][0]["count"] >= 4) or finals_ct >= 5 or \
            (docs["mostRevised"] and docs["mostRevised"]["revision"] >= 30):
        traits.append("versions")
    if battle:
        traits.append("bug")
    if len(teammates) >= 2:
        traits.append("team")
    if range_commits and ai_coauthored >= max(5, 0.3 * len(range_commits)):
        traits.append("ai")
    if brk and brk["days"] >= 10:
        traits.append("rest")
    if streak and streak["days"] >= 14:
        traits.append("streak")
    if prev and len(range_commits) > prev["commits"] * 1.3:
        traits.append("growth")
    if len(events) < 60:
        traits.append("light")

    def first_of(name):
        m = moment(first_by_proj.get(name))
        return {k: m[k] for k in ("kind", "date", "time", "cat", "message", "file", "name") if k in m} if m else None

    data = {
        "version": VERSION,
        "meta": {"label": label, "labelBig": label_big, "labelSmall": label_small, "nextLabel": next_label,
                 "since": since.isoformat(), "until": until.isoformat(), "today": today.isoformat(),
                 "end": end_eff.isoformat(), "daysTotal": span,
                 "daysElapsed": max(0, (end_eff - since).days + 1), "partial": until > today,
                 "persona": persona, "verb": verb,
                 "generatedAt": dt.datetime.now().astimezone().isoformat(timespec="seconds")},
        "me": {"name": display_name or "你"},
        "totals": totals,
        "prev": prev,
        "daily": {k: v for k, v in sorted(daily.items())},
        "hourly": hourly, "weekday": weekday, "months": month_out, "weeks": weeks_out,
        "mix": [{"key": k, "label": CAT_LABEL.get(k, k), "count": v, "color": CAT_COLOR.get(k, "#8B949E")}
                for k, v in mix.most_common()],
        "categories": [{"key": k, "label": CATEGORY_LABEL.get(k, k), "count": v} for k, v in cats.most_common()],
        "languages": languages,
        "moments": {"first": moment(first_ev), "last": moment(last_ev),
                    "latestNight": dict(moment(latest_night), session=night_session) if night_session else moment(latest_night),
                    "earliestMorning": moment(earliest), "busiestDay": busiest, "bugBattle": battle,
                    "teamNight": team_night, "streak": streak, "break": brk,
                    "comeback": moment(comeback), "milestones": {"items": milestones} if milestones else None,
                    "yearAgo": year_ago},
        "nightTop": [moment(e) for e in night_top],
        "holidays": holidays,
        "topFiles": top_files,
        "keywords": keywords,
        "emotional": emotional, "lazy": lazy,
        "teammates": teammates, "aiPartners": ai_partners,
        "docs": docs,
        "traits": traits,
        "projects": proj_out[:12], "newProjects": [dict({"name": c["name"], "created": c["created"]},
                                                           **({"first": first_of(c["name"])} if first_of(c["name"]) else {}))
                                                      for c in new_out],
        "oldProjects": old_out[:8],
        "career": {"first": career_first, "years": max(1, years), "commitsAll": len(my_commits),
                   "projectsAll": len(my_projects)},
        "wealth": {"yearLines": year_lines, "yearLinesGit": year_lines_git, "yearLinesFiles": file_proj_year_lines,
                   "allLines": git_added_all + file_loc_all, "allLinesGit": git_added_all,
                   "allLinesFiles": file_loc_all, "docWords": docs["words"], "docPages": docs["pages"],
                   "slides": docs["slides"]},
    }

    data["meta"]["privateFiles"] = sum(1 for p in projects for f in p.get("files", [])
                                       if f.get("mine") and PRIVATE_RE.search(f["rel"]))
    redact(data)
    data_path = os.path.join(a.outdir, "data.json")
    with open(data_path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    brief = mask_private(build_brief(data, projects, proj_out, old_out, foreign_out, ident, range_commits, bigrams,
                                     scanned, since, until, today, longest_msg, author_ct, doc_me_guess, doc_me,
                                     name_info))
    brief_path = os.path.join(a.outdir, "brief.md")
    with open(brief_path, "w", encoding="utf-8") as f:
        f.write(brief)
    if not a.quiet:
        print(brief)
    log("\n✅ 已生成 %s 和 %s" % (os.path.abspath(data_path), os.path.abspath(brief_path)))
    return 0


# ───────────────────────────── 隐私 ─────────────────────────────

KNOWN_EXT = (set(EXT_LANG) | TEXT_EXT | set(OFFICE_TYPES) | DESIGN_EXT | MEDIA_EXT | IMAGE_EXT | NOTE_EXT
             | {".csv", ".json", ".xml", ".html", ".sql", ".log", ".zip", ".rar", ".7z",
                ".pem", ".p12", ".pfx", ".keystore", ".kdbx", ".env"})
FILE_TOKEN_RE = re.compile(r"[^\s「」『』《》“”\"'‘’，,。、：:；;（）()\[\]<>|/\\]*(\.[A-Za-z0-9]{1,10})(?![A-Za-z0-9])")


def mask_private(text):
    """把文本里涉及隐私的文件名换成「私密文件.扩展名」；只动文件名，提交信息里的其它文字不变。"""
    if not isinstance(text, str) or "." not in text:
        return text

    def sub(m):
        tok, ext = m.group(0), m.group(1).lower()
        if tok.lower().startswith(".env"):
            return PRIVATE_NAME
        if ext not in KNOWN_EXT or not PRIVATE_RE.search(tok):
            return tok
        return PRIVATE_NAME + m.group(1)
    return FILE_TOKEN_RE.sub(sub, text)


def redact(node):
    """data.json 会原样嵌进可以分享的 H5：所有字符串过一遍 mask_private，涉及隐私的关键词直接去掉。"""
    if isinstance(node, dict):
        for k, v in node.items():
            if k == "keywords" and isinstance(v, list):
                node[k] = [x for x in v if not (x and PRIVATE_RE.search(str(x[0] if isinstance(x, list) else x)))]
            elif k == "recentFiles" and isinstance(v, list):
                seen, out = set(), []
                for x in (mask_private(x) for x in v):
                    if x not in seen:
                        seen.add(x)
                        out.append(x)
                node[k] = out
            elif isinstance(v, str):
                node[k] = mask_private(v)
            else:
                redact(v)
    elif isinstance(node, list):
        for i, v in enumerate(node):
            if isinstance(v, str):
                node[i] = mask_private(v)
            else:
                redact(v)


# ───────────────────────────── 摘要（给 Agent 看） ─────────────────────────────

TITLE_ANGLES = [
    ("一句原话", "从提交信息或文件名里挑一句他自己写的话，化用成称号"),
    ("一个时刻", "最晚的深夜、最早的清晨，或者他最常出现的那个钟点"),
    ("一个物件", "保存最多的那个文件、改得最多的那份代码、某一张表"),
    ("一个项目", "今年最用力的那个项目：它的名字，或者它做的事"),
    ("一个习惯", "周末、连续、改稿、偷懒的提交信息，挑最像他的一个"),
    ("一个反差", "数据里两件放在一起很有意思的事"),
]
VERSE_IMAGERY = ["节气", "饭菜和茶", "花和树", "山和路", "车站与远行", "书信", "天气", "棋局", "河与船", "四季", "旧物", "厨房里的小事"]

def build_brief(data, projects, proj_out, old_out, foreign_out, ident, range_commits, bigrams, roots,
                since, until, today, longest_msg, author_ct, doc_me_guess, doc_me, name_info):
    T, M, meta, DOC = data["totals"], data["moments"], data["meta"], data["docs"]
    L = []
    w = L.append
    persona_cn = {"code": "以写代码为主", "office": "以办公文档为主", "creative": "以设计 / 图片 / 视频为主",
                  "mixed": "代码和文件都有"}[meta["persona"]]

    def what(m):
        if m["kind"] == "commit":
            return '提交「%s」' % m["message"]
        return ("新建了 %s" if m["kind"] == "create" else "保存了 %s") % m.get("file", "")

    def mline(m):
        if not m:
            return "—"
        return "%s %s %s [%s] %s" % (m["date"], m["time"], WD_CN[m["weekday"]], m["project"], what(m))

    w("# 年度总结 · 数据摘要（%s）" % meta["label"])
    w("")
    w("- 区间：%s → %s%s；新年签年份：%s" % (since, until, "（今天 %s，进行中）" % today if meta["partial"] else "",
                                      meta["nextLabel"]))
    w("- 扫描：%s" % "、".join(roots))
    n_git = sum(1 for p in projects if p["source"] == "git")
    w("- 项目：共 %d 个（git %d 个、无 git %d 个）；区间内有足迹的 %d 个；不属于你的 git 仓库 %d 个"
      % (len(projects), n_git, len(projects) - n_git, len(proj_out), len(foreign_out)))
    w("- 工作区画像：**%s**（H5 里用「%s」这个说法）；足迹构成：%s"
      % (persona_cn, meta["verb"], "、".join("%s %d" % (x["label"], x["count"]) for x in data["mix"]) or "—"))
    src_cn = {"git": "git 提交里的名字", "gitConfig": "git 设置里的名字", "account": "应用里的用户名",
              "os": "电脑用户名", "doc": "文档作者"}
    nm, nf = data["me"]["name"], name_info["from"]
    others = ["%s「%s」" % (src_cn[k], v) for k, v in name_info["cands"].items() if v != nm]
    if nf:
        w("- 称呼：**%s**（来自%s。规则：写代码为主的人先用 git 名，其他人先用应用里的用户名、再用电脑用户名）%s。"
          "用户说了想怎么被称呼，或者是给别人做的，写进 story.json 的 name"
          % (nm, (" " if src_cn[nf][0].isascii() else "") + src_cn[nf],
             "；其他候选：" + "、".join(others) if others else ""))
    else:
        w("- 称呼：没找到能用的名字，H5 里会称呼「你」。知道用户的名字或应用里的用户名，就写进 story.json 的 name")
    ids = sorted(ident.emails | ident.names)
    w("- 你的 git 身份：%s → 区间内 %d 次提交，全部时间 %d 次"
      % ("、".join(mask_email(x) if "@" in x else x for x in ids) or "（未设置）", T["commits"],
         data["career"]["commitsAll"]))
    if author_ct:
        w("- 文档作者统计：%s；%s"
          % ("、".join("%s×%d" % (n, c) for n, c in author_ct.most_common(6)),
             ("推断「%s」是你（不对就用 --me 指定你的名字后重跑）" % doc_me_guess) if doc_me_guess
             else "按 git 名字 / --me 识别你的文档"))
    if meta.get("privateFiles"):
        w("- 隐私：%d 个文件的名字涉及薪酬、证件、简历、密码等，H5 和本摘要里都显示为「%s」（次数和时间照常统计）。"
          "写文案时不要猜它是什么；文字版需要提到时留【待补充】，交付时问用户" % (meta["privateFiles"], PRIVATE_NAME))
    if foreign_out:
        w("- ⚠ 以下 git 仓库没有匹配到你的提交（如果其实是你，用 --me 补充身份后重跑）：")
        for p in foreign_out[:10]:
            w("  - %s：%s" % (p["id"], "，".join("%s×%d" % (n, c) for n, c in p.get("topAuthors", []))))
    if T["events"] == 0:
        w("- ⚠ 区间内没有任何足迹——先确认路径、年份和身份，再决定是否继续。")
    w("")
    w("## 总览")
    w("| 指标 | 数值 |")
    w("|---|---|")
    rows = [("足迹总数", T["events"]), ("git 提交", T["commits"]), ("文件保存 / 新建事件", T["saves"]),
            ("活跃天数", "%d / %d 天" % (T["activeDays"], meta["daysElapsed"])),
            ("有足迹的项目", "%d（今年新开 %d）" % (T["projects"], T["newProjects"]))]
    if T["commits"]:
        rows += [("新增 / 删除代码行", "+%d / −%d" % (T["linesAdded"], T["linesDeleted"])),
                 ("修复 / 新功能提交", "%d / %d" % (T["fixCommits"], T["featCommits"])),
                 ("你的提交里署了 AI 合著的 / AI 自己提交的", "%d / %d" % (T["aiCoauthored"], T["aiAuthored"]))]
    if DOC["touched"] or DOC["types"]:
        rows += [("今年动过的 Word/PPT/Excel/PDF", "%d 份（新建 %d）" % (DOC["touched"], DOC["created"])),
                 ("文档字数（Word + 笔记，含往年写的部分）", DOC["words"]),
                 ("Word 页数 / PPT 页数 / PDF 页数", "%d / %d / %d" % (DOC["pages"], DOC["slides"], DOC["pdfPages"])),
                 ("文件里记录的累计编辑时长", "%.1f 小时" % (DOC["editMinutes"] / 60.0)),
                 ("文件名里出现「最终 / 终稿 / 定稿 / final」", "%d 次" % DOC["finals"])]
    rows += [("夜里（22–5 点）足迹", "%d（午夜后 %d）" % (T["nightEvents"], T["deepNightEvents"])),
             ("周末足迹", "%d（%d 个周末日）" % (T["weekendEvents"], T["weekendDays"])),
             ("这些项目里最早的足迹", "%s（第 %d 年）" % ((data["career"]["first"] or {}).get("date", "—"),
                                               data["career"]["years"]))]
    for k, v in rows:
        w("| %s | %s |" % (k, v))
    if data["prev"]:
        w("| 上一周期提交（%s→%s） | %d 次 / %d 天 |" % (data["prev"]["since"], data["prev"]["until"],
                                                    data["prev"]["commits"], data["prev"]["activeDays"]))
    hours = data["hourly"]
    if sum(hours):
        peak = max(range(24), key=lambda h: hours[h])
        w("")
        w("- 小时分布（0→23）：%s；高峰 %d 点" % (" ".join(str(x) for x in hours), peak))
        w("- 星期分布（一→日）：%s" % " ".join(str(x) for x in data["weekday"]))
    if data["categories"]:
        w("- 提交类型：%s" % "，".join("%s %d" % (c["label"], c["count"]) for c in data["categories"]))
    if data["languages"]:
        w("- 今年的语言（按行）：%s" % "，".join("%s %.0f%%" % (l["name"], l["share"] * 100) for l in data["languages"]))
    w("")
    w("## 关键时刻")
    w("- 第一个足迹：%s" % mline(M["first"]))
    w("- 最后一个足迹：%s" % mline(M["last"]))
    w("- 最晚的深夜：%s" % mline(M["latestNight"]))
    if data["nightTop"]:
        w("- 其他深夜：")
        for m in data["nightTop"][1:6]:
            w("  - %s" % mline(m))
    w("- 最早的清晨：%s" % mline(M["earliestMorning"]))
    if M["streak"]:
        w("- 最长连续：%d 天（%s → %s）" % (M["streak"]["days"], M["streak"]["start"], M["streak"]["end"]))
    if M["break"]:
        w("- 最长休息：%d 天（%s → %s）" % (M["break"]["days"], M["break"]["start"], M["break"]["end"]))
    b = M["busiestDay"]
    if b:
        w("- 最忙的一天：%s %s，%d 个足迹（%s → %s），项目：%s"
          % (b["date"], WD_CN[b["weekday"]], b["count"], b["first"], b["last"], "、".join(b["projects"])))
        for it in b["items"][:6]:
            w("  - %s [%s] %s" % (it["time"], it["project"], it["text"]))
    bb = M["bugBattle"]
    if bb:
        w("- 和 bug 交手：%s %s [%s] %s → %s（%d 分钟，%d 次提交，其中修复 %d 次），文件：%s"
          % (bb["date"], WD_CN[bb["weekday"]], bb["project"], bb["start"], bb["end"], bb["minutes"],
             bb["count"], bb["fixes"], "、".join(bb["files"]) or "—"))
        for c in bb["commits"]:
            w("  - %s %s" % (c["time"], c["message"]))
    tn = M["teamNight"]
    if tn:
        w("- 一起熬的夜：%s 夜 [%s] %s → %s%s，共 %d 次提交；%s"
          % (tn["date"], tn["project"], tn["start"], "次日 " if tn["endNextDay"] else "", tn["end"], tn["total"],
             "、".join("%s×%d" % (p["name"], p["commits"]) for p in tn["people"])))
        for m in tn["messages"][:8]:
            w("  - %s %s：%s" % (m["time"], m["who"], m["message"]))
    if data["holidays"]:
        w("- 节日里的足迹：")
        for h in data["holidays"]:
            w("  - %s（%s）：%s" % (h["name"], h["date"], "；".join(mline(x) for x in h["items"][:2])))
    ctx = []
    ln = M["latestNight"]
    if ln and ln.get("session"):
        ctx.append("最晚那一晚：从 %s 开始，到 %s，一共 %d 个足迹" % (ln["session"]["start"], ln["time"], ln["session"]["count"]))
    if M["streak"] and M["streak"].get("projects"):
        ctx.append("最长连续的那 %d 天：主要在 %s" % (M["streak"]["days"], "、".join(M["streak"]["projects"])))
    if M.get("comeback") and M["break"]:
        ctx.append("歇了 %d 天之后，回来的第一件事：%s" % (M["break"]["days"], mline(M["comeback"])))
    firsts = [(c["name"], c["first"]) for c in data["newProjects"] if c.get("first")]
    if firsts:
        ctx.append("新项目的第一个足迹：%s" % "；".join(
            "%s（%s）「%s」" % (n, f["date"][5:], short(f.get("message") or f.get("name") or "", 30)) for n, f in firsts[:6]))
    for m in (M.get("milestones") or {}).get("items") or []:
        ctx.append("今年的第 %d %s：%s" % (m["n"], "次提交" if m.get("unit") != "event" else "个足迹", mline(m)))
    if M.get("yearAgo"):
        ctx.append("一年前的今天前后：%s" % mline(M["yearAgo"]))
    if ctx:
        w("")
        w("## 前后文（写场景用：页面上的卡片只有一个时刻，这些是它的前因后果）")
        for x in ctx:
            w("- " + x)
    if DOC["families"] or DOC["mostRevised"] or DOC["longestEdit"]:
        w("")
        w("## 改稿（最终版的最终版）")
        for fm in DOC["families"]:
            w("- [%s] 「%s」%d 个版本（%s → %s）：%s" % (fm["project"], fm["name"], fm["count"], fm["first"], fm["last"],
                                                  " → ".join(fm["files"][:9])))
        if DOC["mostRevised"]:
            x = DOC["mostRevised"]
            w("- 保存次数最多：[%s] %s，保存 %d 次，累计编辑 %.1f 小时" % (x["project"], x["name"], x["revision"],
                                                             x["editMin"] / 60.0))
        if DOC["longestEdit"]:
            x = DOC["longestEdit"]
            w("- 编辑最久：[%s] %s，累计编辑 %.1f 小时（%d 次保存）" % (x["project"], x["name"], x["editMin"] / 60.0,
                                                           x["revision"]))
    if data["teammates"] or data["aiPartners"]:
        w("")
        w("## 一起工作的人")
        for t in data["teammates"]:
            bits = []
            if t["commits"]:
                bits.append("%d 次提交、同一天并肩 %d 天" % (t["commits"], t["sharedDays"]))
            if t["pair"]:
                bits.append("结对 %d 次" % t["pair"])
            if t["docs"]:
                bits.append("和你改过同 %d 份文件" % t["docs"])
            w("- %s：%s；项目 %s" % (t["name"], "，".join(bits) or "—", "、".join(t["projects"])))
        if data["aiPartners"]:
            w("- AI 伙伴：%s" % "；".join("%s（自己提交 %d 次，和你合著 %d 次）" % (t["name"], t["commits"], t["pair"])
                                        for t in data["aiPartners"]))
    w("")
    w("## 今年的项目（按足迹排序）")
    byid = {p["id"]: p for p in projects}
    for i, c in enumerate(proj_out[:14], 1):
        p = byid[c["id"]]
        w("### %d. %s  ·  %s" % (i, c["name"], "git" if c["source"] == "git" else "文件"))
        w("- 路径：%s" % p["path"])
        desc_bits = []
        if p.get("manifestName"):
            desc_bits.append("名称「%s」" % p["manifestName"])
        if p.get("readmeTitle"):
            desc_bits.append("README 标题「%s」" % p["readmeTitle"])
        if p.get("description"):
            desc_bits.append("描述「%s」" % p["description"])
        if desc_bits:
            w("- 信息：%s" % "；".join(desc_bits))
        w("- 构成：%s；代码约 %d 行" % ("、".join("%s %.0f%%" % (l["name"], l["share"] * 100)
                                           for l in c["languages"]) or "—", c["loc"]))
        if c["source"] == "git":
            w("- 今年：%d 次提交，+%d/−%d 行，%d 个活跃日；全部 %d 次提交；协作者 %d 人%s"
              % (c["commits"], c["linesAdded"], c["linesDeleted"], c["activeDays"], c["commitsAll"],
                 c["contributors"], "；今年 tag %d 个" % c["tags"] if c["tags"] else ""))
        else:
            w("- 今年：%d 个保存/新建事件，%d 个活跃日；动过 %d 个文件（其中文档 %d 份%s）"
              % (c["events"], c["activeDays"], c["files"], c["docs"],
                 "，PPT %d 页" % c["slides"] if c["slides"] else ""))
            if c["recentFiles"]:
                w("- 今年动过的文件（最近的在前）：%s" % "、".join("「%s」" % n for n in c["recentFiles"]))
        w("- 诞生：%s；你最早 %s，最近 %s%s" % (c["created"], c["myFirst"], c["myLast"], "；今年新开 ✨" if c["isNew"] else ""))
        w("- 月度：%s" % " ".join(str(x) for x in c["monthly"]))
        mine = [x for x in range_commits if x["pid"] == c["id"]]
        if mine:
            w("- 代表性提交：%s" % " / ".join("「%s」" % short(x["subject"], 50) for x in sample_subjects(mine, 8)))
        if not desc_bits and c["source"] == "git":
            w("- （没有 README / 描述：读一两个入口文件来理解它是做什么的）")
    if len(proj_out) > 14:
        w("- ……另有 %d 个项目：%s" % (len(proj_out) - 14, "、".join(c["name"] for c in proj_out[14:])))
    if old_out:
        w("")
        w("## 旧项目（区间内没动过）")
        for c in old_out[:10]:
            p = byid[c["id"]]
            w("- %s（%s）：%s → %s；%s；%s；路径 %s"
              % (c["name"], "git" if c["source"] == "git" else "文件", c["myFirst"], c["myLast"],
                 "、".join(l["name"] for l in c["languages"]) or "—",
                 p.get("description") or p.get("readmeTitle") or "无描述", p["path"]))
    w("")
    w("## 每个月")
    for m in data["months"]:
        mc = [x for x in range_commits if x["dt"].strftime("%Y-%m") == m["month"]]
        proj = "、".join("%s×%d" % (x["name"], x["events"]) for x in m["projects"]) or "—"
        line = "- %s：%d 个足迹，%d 天；%s" % (m["month"], m["events"], m["activeDays"], proj)
        if m["future"]:
            line += "（尚未到来）"
        w(line)
        if mc:
            w("  - " + " / ".join("「%s」" % short(x["subject"], 40) for x in sample_subjects(mc, 6)))
    w("")
    w("## 文案素材")
    if data["emotional"]:
        w("- 带情绪的提交：")
        for e in data["emotional"][:10]:
            w("  - %s %s [%s] %s" % (e["date"], e["time"], e["project"], e["message"]))
    if data["lazy"]:
        w("- 偷懒的提交信息：%s" % "，".join("「%s」×%d" % (x, n) for x, n in data["lazy"]))
    if longest_msg:
        w("- 写得最长的一条提交（%d 字）：%s" % (len(longest_msg["subject"]) + len(longest_msg["bodyClean"]),
                                           short(longest_msg["subject"] + " " + longest_msg["bodyClean"], 90)))
    if data["topFiles"]:
        w("- 改得最多的代码文件：%s" % "，".join("%s/%s ×%d" % (f["project"], f["path"], f["commits"])
                                           for f in data["topFiles"][:5]))
    if data["keywords"]:
        w("- 关键词候选（来自提交信息和文件名）：%s" % " · ".join("%s %d" % (k, n) for k, n in data["keywords"][:25]))
    bg = [(k, n) for k, n in bigrams.most_common(30) if n >= 3][:15]
    if bg:
        w("- 中文高频二字（仅供参考，可能是半个词）：%s" % " · ".join("%s %d" % x for x in bg))
    w("")
    w("## 新年签素材（写 %s 年度关键词用）" % meta["nextLabel"])
    trait_cn = {"night": "深夜足迹多（午夜后 %d 次）" % T["deepNightEvents"],
                "weekend": "周末也在工作（%d 个周末日）" % T["weekendDays"],
                "many": "同时推进很多项目（%d 个）" % T["projects"],
                "new": "今年新开了 %d 个项目" % T["newProjects"],
                "versions": "改稿很多（文件名里 %d 次「最终」）" % DOC["finals"],
                "bug": "和 bug 缠斗过", "team": "有固定并肩的伙伴",
                "ai": "和 AI 合作很多（%d 次合著）" % T["aiCoauthored"],
                "rest": "有过一段长休息（%d 天）" % ((M["break"] or {}).get("days", 0)),
                "streak": "连续很多天没有停（最长 %d 天）" % ((M["streak"] or {}).get("days", 0)),
                "growth": "比上一年产出明显更多", "light": "这一年足迹不多"}
    w("- 特质：%s" % ("；".join(trait_cn[t] for t in data["traits"]) or "（没有特别突出的特质：从下面的素材里找签的关键词）"))
    w("")
    w("## 称号和签的素材（只属于这个人的词）")
    def said_of(m):
        return m.get("message") if m.get("kind") == "commit" else os.path.basename(m.get("file") or "")

    said = [e["message"] for e in data["emotional"][:4]] + [fm["files"][-1] for fm in DOC["families"][:2] if fm.get("files")]
    said += [said_of(m) for m in data["nightTop"][:3]] + [said_of(h["items"][0]) for h in data["holidays"][:3] if h["items"]]
    said += [x for x, _n in data["lazy"][:2]] + [said_of(m) for m in (M["first"], M["last"]) if m]
    said = list(dict.fromkeys(x for x in said if x and x != PRIVATE_NAME))
    if said:
        w("- 原话（提交信息、文件名）：%s" % "，".join("「%s」" % short(x, 36) for x in said[:9]))
    things = []
    for x, what in ((DOC["mostRevised"], "保存 %d 次"), (DOC["longestEdit"], "编辑 %.1f 小时")):
        if x and x["name"] not in " ".join(things):
            things.append("%s（%s）" % (x["name"], what % (x["revision"] if "保存" in what else x["editMin"] / 60.0)))
    things += ["%s（%d 次提交）" % (f["path"].rsplit("/", 1)[-1], f["commits"]) for f in data["topFiles"][:2]]
    if things:
        w("- 物件：%s" % "；".join(things))
    if data["keywords"]:
        w("- 常写的词：%s" % "、".join(k for k, _n in data["keywords"][:10]))
    marks = []
    if M["latestNight"]:
        marks.append("最晚 %s %s" % (M["latestNight"]["date"][5:], M["latestNight"]["time"]))
    if M["earliestMorning"]:
        marks.append("最早 %s" % M["earliestMorning"]["time"])
    if sum(data["hourly"]):
        marks.append("最常出现在 %d 点" % max(range(24), key=lambda h: data["hourly"][h]))
    if M["streak"]:
        marks.append("最长连续 %d 天" % M["streak"]["days"])
    if M["break"]:
        marks.append("最长休息 %d 天" % M["break"]["days"])
    if data["holidays"]:
        marks.append("、".join(h["name"] for h in data["holidays"][:4]) + "都有足迹")
    if marks:
        w("- 时刻和数字：%s" % "；".join(marks))
    w("")
    # 每次运行随机给一组角度：同一份数据、同一份指南，Agent 容易每次写出同一份文案。
    # 只影响 brief.md，不影响 data.json；设置环境变量 ANNUAL_SUMMARY_SEED 可以固定（测试用）。
    rng = random.Random(os.environ.get("ANNUAL_SUMMARY_SEED"))
    opens = [(k, v) for k, v in (("第一个足迹", M["first"]), ("最晚的那个深夜", M["latestNight"]),
                                ("最忙的那一天", M["busiestDay"]), ("和 bug 缠斗的那天", M["bugBattle"]),
                                ("一起熬夜的那晚", M["teamNight"]), ("最长的那次休息", M["break"]),
                                ("节日里的一个足迹", data["holidays"]),
                                ("改得最多的那份文件", DOC["mostRevised"] or DOC["families"] or data["topFiles"]),
                                ("最后一个足迹，倒着讲回去", M["last"])) if v]
    angle, hint = rng.choice(TITLE_ANGLES)
    w("## 这次的写法提示（每次运行随机给，换个角度写，别和别人写成一样）")
    w("- 称号：这次先从「%s」想起：%s。想不出好的再换角度，但不要从现成的称号里挑。" % (angle, hint))
    if opens:
        w("- 信：这次从「%s」写起，不一定先自我介绍。" % rng.choice(opens)[0])
    w("- 新年签：签文的意象这次多用「%s」；关键词从上面的素材里找。" % rng.choice(VERSE_IMAGERY))
    w("- 每写一句都问一下：换一个人，这句话还成立吗？成立就是套话。")
    w("")
    w("## 页面预计")
    pages = ["cover", "first", "numbers", "city", "timeline", "rhythm", "night"]
    if data["holidays"]:
        pages.append("holiday")
    if M["bugBattle"]:
        pages.append("bug")
    if DOC["families"] or DOC["mostRevised"] or DOC["longestEdit"]:
        pages.append("versions")
    pages.append("busiest")
    n_recall = (len(data["emotional"]) + max(len(data["nightTop"]) - 1, 0) + bool(M.get("comeback"))
                + len((M.get("milestones") or {}).get("items") or []) + sum(1 for c in data["newProjects"] if c.get("first")))
    if n_recall >= 3:
        pages.append("recall")
    pages += ["together", "projects"]
    if data["oldProjects"] or data["career"]["years"] >= 2:
        pages.append("oldtimes")
    pages.append("wealth")
    if len(data["keywords"]) >= 6:
        pages.append("keywords")
    pages += ["badge", "letter", "finale", "fortune"]
    w("- " + " → ".join(pages))
    w("- 下一步：按 references/story-schema.md 写 story.json（含新年签），再运行 render.py；需要文字版就按 references/report.md 写")
    return "\n".join(L) + "\n"


if __name__ == "__main__":
    sys.exit(main())
