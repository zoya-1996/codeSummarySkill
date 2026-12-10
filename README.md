# 年度总结·亮灯的一年（annual-summary-lights）

一个跨平台的 Agent Skill（Claude Code、Codex、WorkBuddy 通用）：把一个人这一年的工作文件夹——git 提交记录，Word / PPT / Excel / PDF 里的保存时间、保存次数、编辑时长，「最终版_真的最终版」式的文件名——做成三样东西：

1. **H5 年度总结**：从深夜走到黎明的二十页左右，亮灯的城、最晚的深夜、改了七版的汇报、能拖着回放的「最长的一天」、能翻开的「还记得吗」、并肩的同事和 AI、年度称号印章、一封信，最后抽一支下一年的新年签。单文件、离线可用。
2. **文字版年度总结**（Markdown）：给领导、存档用，正式、可量化，数据里没有的留给用户补充。
3. **新年签**：只想抽年度关键词时，单独出一页签。

程序员和办公人群都适用：工作区以代码为主时说「提交」，有「和 bug 交手」；以办公文档为主时说「保存」，有「最终版的最终版」。

## 目录

```
annual-summary-lights/   ← skill 本体（发布的就是这个目录）
  SKILL.md
  agents/openai.yaml     Codex 的界面信息
  scripts/               collect.py 采集 · render.py 渲染 · snapshot.py 截图检查
  assets/                H5 模板（index.html / style.css / app.js / music.js）、背景音乐 bgm.m4a（市场版的包里没有），
                         以及示例 demo-*.json（办公、程序员各一套，一份只抽签的文案）
  references/            文案指南 · story.json 字段 · 文字版写法
dev/make_demo.py         生成虚构的示例工作区（测试用，不进包）
release/annual-summary/  发布包、图标、市场文案、验收清单、验证记录（目录名是最初的技能标识，没有跟着改）
```

上传技能市场（SkillHub）有两条限制：

- 技能目录里只能有一层子目录：只认「技能文件夹/子目录/文件」，再往下建文件夹会报「目录层级超限」。
- 不接受音频文件：带着 `assets/bgm.m4a` 提交会报「不允许的文件类型」。

所以发布包有两个，内容只差一个音乐文件：

| 文件 | 用在哪 | 背景音乐 |
|---|---|---|
| `annual-summary-lights-1.0.0.zip` | 自己安装：WorkBuddy 本地导入、Claude Code、Codex | 打包进去的那首曲子 |
| `annual-summary-lights-1.0.0-skillhub.zip` | 上传 SkillHub | 没有音乐文件，页面弹内置的钢琴小曲 |

根目录的 `demo-office.html` 等三个预览是带音乐文件的效果，`demo-office-builtin-music.html` 是市场版的效果。

## 安装

- **Claude Code**：`ln -s "$(pwd)/annual-summary-lights" ~/.claude/skills/annual-summary-lights`
- **Codex**：把 `annual-summary-lights` 目录放进 Codex 的 skills 目录（通常是 `~/.codex/skills/`）
- **WorkBuddy**：导入 `release/annual-summary/annual-summary-lights-1.0.0.zip`

然后对 Agent 说：「帮我做一份今年的年度总结，工作文件夹在 ~/Documents/工作」「帮我抽一个 2027 年度关键词」。不知道文件夹路径的话：把文件夹拖进对话框，或复制路径粘贴（Mac：在访达里选中文件夹，按 Option+Command+C；Windows：选中文件夹，按住 Shift 点右键，选「复制为路径」），或发一个压缩包。工作分散在好几个文件夹时一起给，会合成一份；也可以直接给几个文件，只统计这几个。完整的使用步骤见 `release/annual-summary/listing.md` 的「怎么用」；想发微信，做完后说「帮我发布成链接」。

## 先看效果

```bash
python3 annual-summary-lights/scripts/render.py --demo office --open   # 办公示例：林夕的 2026
python3 annual-summary-lights/scripts/render.py --demo code --open     # 程序员示例：阿舟的 2026
python3 annual-summary-lights/scripts/render.py --demo fortune --open  # 只抽新年签：小满的 2027
```

电脑上建议用开发者工具的手机模式看；`#7` 跳到第 7 页，`?static` 关闭动画，`?static&drawn` 直接显示抽好的签。

## 它怎么工作

```
工作文件夹 / 压缩包
   │  scripts/collect.py     只读扫描：git 提交 + 文档属性 + 文件时间 + 版本命名 → 识别「程序员 / 办公」
   ▼
data.json + brief.md
   │  Agent                  读 brief 和 README，按 references/ 写 story.json（含新年签）和 年度总结.md
   ▼
story.json
   │  scripts/render.py      把模板、数据、文案内联成一个文件，并检查文案长度与格式
   ▼
index.html 完整版 + share.html 分享版（+ 年度总结.md）
```

## 设计

- **概念**：每一次提交、每一次保存，都是一盏亮着的灯。整份 H5 是一个夜晚：天空由 canvas 实时绘制，随翻页从深夜走向黎明，月亮西沉；「天亮了」之后太阳升起，城市的灯一盏盏熄灭，最后一页在晨光里抽新年签。
- **可视化**：全年日历画成城市（每栋楼一周、每扇窗一天）；24 小时作息是钟面；最忙的一天是一条「条形码」；同伴是星图；版本历史是一叠文件；代码和文档量换算成一摞 A4 纸；旧项目是拍立得；称号是一枚盖下去的印章；信写在带横线的信纸上；新年签是会摇的竹签筒和一张签纸。
- **细节**：背景音乐（一首嵌进页面的纯音乐，循环播放；设备放不了这个文件时退回内置的合成钢琴小曲）、竹签音效（Web Audio 合成）、点夜空溅起星火、流星、胶片颗粒、可下载的海报、`prefers-reduced-motion` 降级；全部系统字体，不联网。

## 换背景音乐

- 把新曲子压成 1 MB 左右的 m4a（或 mp3），替换 `annual-summary-lights/assets/bgm.m4a`（用 mp3 就叫 `bgm.mp3`，并删掉 m4a）。删掉这个文件，页面就弹内置的钢琴小曲。
- 再按新曲子改 `music.js` 开头的两个数：`FILE_VOL`（音量。成品音乐一般录得很响，当背景要压到 0.4–0.6）和 `FILE_KEY`（调。抽到签的那声「叮」跟着它）。
- 音乐会嵌进每一个生成的 H5（1 MB 的音乐让页面多约 1.3 MB；发布脚本限制单个页面 5 MB），所以要用能商用、能随产品分发的曲子。

## 开发与测试

```bash
python3 dev/make_demo.py /tmp/demo/工作 --kind office
python3 annual-summary-lights/scripts/collect.py /tmp/demo/工作 --outdir /tmp/out
cp annual-summary-lights/assets/demo-office-story.json /tmp/out/story.json   # 只为测试流程；render.py 会提示「和内置示例一模一样」，属正常
python3 annual-summary-lights/scripts/render.py --dir /tmp/out
python3 annual-summary-lights/scripts/snapshot.py /tmp/out/index.html   # 逐页截图（需要 Chrome）
```

重新打包：`cd` 到本目录后运行
`zip -r release/annual-summary/annual-summary-lights-<版本>.zip annual-summary-lights -x "*.DS_Store" "*/__pycache__/*"`。打完运行 `unzip -Z1 release/annual-summary/annual-summary-lights-<版本>.zip | awk -F/ 'NF>3'` 检查：应该什么都不输出；有输出，说明那些文件在第三层目录里，上传会报「目录层级超限」。市场版再打一次：文件名改成 `annual-summary-lights-<版本>-skillhub.zip`，`-x` 后面多加 `"*/bgm.m4a" "*/bgm.mp3"`。

## 隐私

采集和渲染都在本地完成：collect.py 只读取 git 元数据、文档属性、README 和文件信息，不执行任何文件里的代码，不联网。只有你要求发布链接时，publish.py 才会把那一个网页文件上传到腾讯云 EdgeOne Pages 的公开网页托管；render.py 每次同时生成完整版 index.html 和分享版 share.html；发布链接默认用分享版，文件名、提交信息、项目名和同事名字都会打码或换成代号，想发完整版要明确说。生成的 H5 里会包含文件名、提交信息和同事名字（不含邮箱和绝对路径），公开分享前请自己过一遍。页面上的称呼：写代码为主的人用 git 名，其他人用 Agent 所在应用的用户名或电脑用户名（读不到再用文档作者名），从不用邮箱；想换称呼，在 story.json 里写 `name`。名字涉及薪酬、证件、简历、健康、密码的文件（如「张三工资表.xlsx」「我的简历.pdf」）会照常计数，但名字一律显示为「私密文件」。
