---
name: guwenzi-lookup
version: 1.0.0
display_name: 古文字与名家书法字形查询
display_name_en: Ancient Scripts & Calligraphy Glyph Lookup
description: 查询汉字的古文字与名家书法字形图片。古文字含小篆、大篆、金文、隶书/秦隶、甲骨文、楚系简帛、传抄古文、楷书（《说文解字》《甲骨文合集》《殷周金文集成》等权威著录）；名家书法含篆书、隶书、楷书、行书、草书的历代名家碑帖**单字裁剪图**（王羲之、颜真卿、欧阳询、柳公权、赵孟頫、米芾、《曹全碑》《九成宫》等，非整篇字帖）。支持单字/批量查询、按书体筛选、下载图片文件。当用户想查某个字的篆书/金文/隶书/甲骨文字形、想把文字转换成古文字或书法字体、想要名家书法单字图片、需要书法字图片文件做设计/排版，或提到古文字、篆书、金文、甲骨文、书法字典时使用。
description_zh: 查询任意汉字的小篆、大篆、金文、隶书、甲骨文等古文字字形，以及王羲之、颜真卿、米芾等历代名家的篆隶楷行草单字书法图，均带权威著录出处，可批量查询并下载图片文件，适用于学习临帖、设计排版。
description_en: Look up any Chinese character's glyphs in ancient scripts (small seal, large seal, bronze inscriptions, clerical, oracle bone) and single-character images from famous calligraphers' works (Wang Xizhi, Yan Zhenqing, Mi Fu, etc.), with authoritative source citations. Supports batch queries, script filtering, and image download.
---

# 古文字字形查询

查任意汉字在各古文字书体下的真实字形（图片形式），并给出权威著录出处。

## 书体范围

| 分组 | 说明 |
|---|---|
| 小篆 | 《说文解字》小篆（含古文、籀文变体） |
| 大篆（战国文字） | 楚系简帛、传抄古文、《说文》籀文/古文 |
| 金文 | 商周青铜器铭文 |
| 隶书（秦隶·早期） | 秦系简牍（睡虎地秦简等） |
| 甲骨文 | 商代甲骨文 |
| 楷书 | 字源演变中的代表字形 |

## 快速用法

```bash
# 【古文字】查一个字（输出 Markdown，含权威著录出处）
python scripts/query_glyphs.py 马

# 【古文字】批量查，每种书体最多 3 个字形
python scripts/query_glyphs.py 轻寒一剪梅 --max 3

# 【古文字】需要图片文件时必须加 --download（脚本自动处理防盗链）
python scripts/query_glyphs.py 福龙 --download ./glyphs

# 【名家书法】查历代名家碑帖单字图（篆/隶/楷/行/草，含甲骨）
python scripts/query_calligraphy.py 马

# 【名家书法】按书体筛选 + 下载单字图片
python scripts/query_calligraphy.py 福龙 --script 行书,楷书 --download ./shufa

# 【通用】程序化处理用 JSON（两个脚本都支持 --format json）
python scripts/query_glyphs.py 马 --format json
```

## 名家书法（query_calligraphy.py）

数据来自汉典书法（sf.zdic.net）。**每张图都是单字裁剪图**（可直接单独使用，不是整篇字帖），出处标注朝代+书家+作品，如「唐 颜真卿《颜勤礼碑》」「宋 米芾《来戏帖》」「汉 《曹全碑》」。

- 参数：`--script 篆书,隶书,楷书,行书,草书`（按书体筛选）；`--max N`（每种书体展示数，默认 4）；`--download DIR`（下载全部单字图）；`--format md|json`。
- 书体归类：按碑帖知识库+标题关键词+书家默认书体自动归类，无法归类的归入「其他」，出处原文始终完整展示。
- 下载的图片无需 Referer 即可正常使用（已下载到本地）。
- 库中无某字某书体时如实展示，不要用现代字体仿写冒充。

## 重要注意事项

1. **图片防盗链**：汉典图片服务器要求 Referer，远程 URL 直接放进 HTML/浏览器会 403。给用户图片文件时务必用 `--download` 下载到本地后再交付。
2. **查不到要如实说**：古文字须有出土实物收录。后造字（如「的、吗、她」）常无金文/大篆/甲骨文字形，输出中会标注"暂无"，向用户转述时不要仿写或用现代字体冒充。
3. **简繁并入**：简体字《说文》未收时脚本自动并入对应繁体的字形，结果里 `refChar` 字段标明（如 马→馬），转述时向用户说明。
4. **出处编号含义**：「合11028」=《甲骨文合集》编号；「集成2594」=《殷周金文集成》；「睡.效60」=《睡虎地秦简》；「仰25.3」「曾43」等为楚简著录。
5. 图片为 SVG 矢量图，可直接用于排版；如需 PNG，可用本地工具转换。

## 数据来源与用途声明

- 字形数据均来自**汉典（zdic.net / sf.zdic.net）**公开网页，源头为《说文解字》《甲骨文合集》《殷周金文集成》《睡虎地秦简》及历代碑帖等公开出版物/公有领域文献，本技能仅做检索与整理，供个人学习、临帖、设计参考。
- 不存储字库、不破解接口；查询结果附带原始出处，使用图片时请保留出处标注，勿用于违法违规用途。

## 网页版

`webapp/` 是完整的可部署网页版（Node.js 零依赖 + 移动端界面，含 PWA 添加到主屏幕、图片全屏保存、多字批量查询）。

需要发布成在线网页时：把 `webapp/` 整个目录复制到工作区，然后用 sites/发布应用能力部署（`node server.js`，监听 `PORT` 环境变量）。查询页结果分组顺序、书体范围可在 `server.js` 的 `GROUP_DEFS` 与 `index.html` 的 `GROUP_ORDER` 中调整。
