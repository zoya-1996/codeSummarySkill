# story.json 字段说明

story.json 是你写给 H5 的文案。**所有字段都可选**：没写的地方会用模板里的默认文案兜底，所以可以先写最有价值的几页，再逐步补全。完整示例：`assets/demo-office-story.json`（办公）、`assets/demo-code-story.json`（程序员）。

## 顶层结构

```json
{
  "name": "林夕",                        // 称呼，写了就优先用。不写时：写代码为主取 git 名，其他人取应用里的用户名、电脑用户名或文档作者名（见 brief 的「称呼」）
  "title": "改到第七版的一年",                // 封面标题（也用于海报）
  "mode": "full",                         // full：完整年度总结（默认）；fortune：只出新年签
  "skip": ["keywords"],                   // 不想要的页面（cover / finale 不能跳过）
  "pages": { "<页面id>": { ... } },       // 每页的文案，见下表
  "poster": { "quote": "106 份文件，239 个小时，最后一版叫「打死不改版」。" },  // 用户还没抽签时海报上的一句话
  "share": { "pages": { "letter": { "paragraphs": ["……"] } } }      // 只给分享版用的文案，见文末
}
```

## 通用的页面字段

| 字段 | 类型 | 说明 |
|---|---|---|
| `kicker` | string | 页眉小字（如「深夜」）。一般不用改 |
| `headline` | string | 大标题。支持 `**高亮**` 和 `\n` 换行；每行最多 13 个汉字（数字、字母算半个） |
| `body` | string[] | 正文段落，1–3 段，每段 ≤90 字。支持 `**高亮**` |

## 页面一览（按出场顺序）

| id | 什么时候出现 | 用到的数据 | 额外字段 |
|---|---|---|---|
| `cover` | 总是 | 年份、标签 | `title`、`subtitle` |
| `first` | 有足迹 | moments.first | — |
| `numbers` | 总是 | totals、docs、mix | — |
| `city` | 有足迹 | daily（每周一栋楼、每天一扇窗）、streak / break、weeks（点一周时显示那周的主要项目和一条原话） | — |
| `timeline` | ≥ 2 个月 | months（含每月的 samples：点开月份时显示的当月原话） | `items`：`{"2026-03": "培训手册写了 2.3 万字"}`，键是 `YYYY-MM`，值 6–16 字 |
| `rhythm` | 有足迹 | hourly、weekday | `persona`：性格标签，如「夜猫子」「早起鸟」「晚风派」（含「鸟 / 猫」会写成「你是一只…」） |
| `night` | 总是（没有深夜足迹时变成「你把夜晚留给了自己」） | latestNight、deepNightEvents | — |
| `holiday` | 有节日足迹 | holidays（最多 4 个） | — |
| `bug` | 程序员，有「和 bug 交手」 | bugBattle、topFiles | — |
| `versions` | 有「改了好几版」的文件，或保存很多次的文档 | docs.families、mostRevised、longestEdit、finals | — |
| `busiest` | 有足迹 | busiestDay（时间条可以拖着回放当天的每一个足迹） | — |
| `recall` | 能挑出 ≥ 3 张牌 | emotional、nightTop、moments.comeback / milestones、newProjects（自动挑 5 张，别的页面出现过的原话不重复） | `items`：自己挑 4–6 张，`[{"text": "求求你别再报错了", "date": "2026-03-25", "time": "17:42", "project": "pay-service", "note": "连续亮灯 27 天里的第 24 天"}]`；`text`、`date` 必填，`note` ≤22 字，文件名加 `"doc": true` |
| `together` | 总是（没有同伴时是「一个人走了很远」） | teammates（含文档协作者）、aiPartners、teamNight | — |
| `projects` | 有活跃项目 | projects（最多 8 张卡片） | `items`：`{"<项目 id 或名字>": "一句话介绍"}`，建议 20–45 字 |
| `oldtimes` | 有旧项目，或写代码 ≥ 2 年 | oldProjects（最多 4 张拍立得）、career.first | `items`：同上，建议 ≤30 字 |
| `wealth` | 有代码行数或文档字数 / 页数 | wealth、docs（自动换算 A4 页数、厘米、《活着》本数） | — |
| `keywords` | 关键词 ≥ 6 个 | keywords（来自提交信息和文件名） | `words`：自定义词云，`[["品牌", 7], ["复盘", 5]]` 或按重要性排序的 `["品牌", "复盘", …]` |
| `badge` | 总是 | 默认称号从数据推导（通用兜底，最好自己写） | `title`（2–6 个汉字，4 字最佳，用他自己的词，见 copywriting.md「年度称号」）、`desc`（一句话，交代称号从哪来）、`tags`（2–4 个） |
| `letter` | 总是 | 默认会用关键时刻拼一封信 | `greeting`、`paragraphs`（4–6 段）、`signature` |
| `finale` | 总是 | moments.last | — |
| `fortune` | 总是（最后一页） | traits（没写签时用内置签库按特质挑） | `lots`：见下 |

> `items` 的键用 brief.md 里显示的项目名（就是 data.json 里 `projects[].id`，通常等于文件夹名；根目录下散落的文件是「文件夹名（散落文件）」）。

## 新年签：`pages.fortune.lots`

```json
"fortune": {
  "lots": [
    {"word": "轮空", "verse": "排班表上，这回轮空。", "reading": "除夕晚上 8 点，你还在排春节的值班表。2027 的春节，值班表上没有你。", "level": "上上签"},
    {"word": "平账", "verse": "收支两平，心里不慌。", "reading": "那张预算表存了 87 次、改了 15 个小时。2027 的预算表，存 30 次就对上。", "level": "上吉"}
  ]
}
```

- 写 6–8 支；`word` 1–4 字，`verse` ≤16 字，`reading` ≤50 字；`level` 用 上上签 / 上吉 / 大吉 / 中吉。
- 用户第一次抽到的是「正签」，会记在他的浏览器里，海报上也用正签；之后可以「再抽一支」抽着玩。
- 没写 `lots` 时，H5 会从内置签库里按 data.json 的 `traits` 挑 6–8 支，解签里会自动填入数据。

## 只出新年签（mode: fortune）

```json
{
  "mode": "fortune",
  "name": "小满",
  "pages": { "fortune": { "lots": [ … ] } }
}
```

可以没有 data.json：`python3 scripts/render.py --mode fortune --story story.json --year 2027 --out fortune.html`。页面只有一张封面和一页抽签，海报是一张单独的签。示例（签是根据对话写的）：`assets/demo-fortune-story.json`。

## 分享版：`share`

render.py 默认在 index.html 旁边同时生成 share.html（分享版），发公开链接时默认用它。分享版会自动：文件名、提交信息、项目名、同事名字打码或换成「项目 A」「同事 A」；不出现 `recall`、`projects`、`oldtimes`、`keywords` 四页；`cover`、`numbers`、`rhythm`、`wealth`、`badge`、`fortune` 保留你写的文案（里面提到的名字同样替换），其余页面的 `body`、`items`、`paragraphs` 换回模板文案。

**分享版的信默认都要写**（`share.pages.letter`，写法见 copywriting.md「分享版的信」）；其他页想在分享版里也用你写的文案，同样写在 `share` 里。字段和普通页面一样，只在分享版生效：

```json
"share": {
  "title": "改到第七版的一年",
  "pages": {
    "letter": { "paragraphs": ["我是那张被你保存了 87 次的表。……"] },
    "night":  { "body": ["这一年最晚的一次，是凌晨 2:16。……"] },
    "badge":  { "desc": "同一个时区问题，你一年吐槽了 3 次。", "tags": ["三个感叹号", "连亮 27 天"] }
  },
  "skip": ["holiday"]
}
```

写分享版文案时只写时间、数字和感受，不写文件名、提交内容、项目和客户名字、同事名字。

## 格式规则

- `**文字**` → 灯光色高亮。每页最多两处。
- `\n` → 换行。标题超过一行时，用它断在逗号后。
- 不要写 HTML；所有文字都会被转义。
- 引号用中文「」。
- 文案里提到的数字要和 brief.md 一致（render.py 不会替你核对数字）。
