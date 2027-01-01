#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
名家书法单字查询脚本（零依赖，Python 3.8+）

数据来源：汉典书法 sf.zdic.net（历代名家碑帖单字图库）。
每个字形都是**单字裁剪图**（不是整篇字帖），带出处标注，
如「宋 米芾《来戏帖》」「汉 《曹全碑》」「近现代 王福庵《说文部首》」。

用法：
  python query_calligraphy.py 马                       # 查一个字，输出 Markdown
  python query_calligraphy.py 轻寒一剪梅 --max 3        # 批量查
  python query_calligraphy.py 福 --download ./shufa    # 下载单字图片到目录
  python query_calligraphy.py 马 --script 行书,楷书     # 只看指定书体
  python query_calligraphy.py 马 --format json         # 输出 JSON

书体归类说明：按出处文字归类（篆/隶/楷/行/草/甲骨），无法归类的
归入「其他」，出处原文始终完整展示，交由用户自行判断。
"""

import argparse
import json
import re
import sys
import time
import urllib.parse
import urllib.request

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/120.0 Safari/537.36")
BASE = "https://sf.zdic.net"
_OPENER = None

# 知名碑帖 → 书体（标题含关键词即命中）
WORK_RULES = {
    "隶书": ["曹全碑", "乙瑛碑", "礼器碑", "张迁碑", "史晨碑", "石门颂", "西狭颂",
            "华山碑", "居延", "武威汉简", "鲜于璜", "衡方碑", "张景碑"],
    "楷书": ["九成宫", "多宝塔", "玄秘塔", "神策军", "颜勤礼", "颜家庙", "自书告身",
            "雁塔圣教", "张猛龙", "董美人", "爨宝子", "爨龙颜", "龙门二十品",
            "郑文公", "张黑女", "刁遵", "元倪墓志", "乐毅论", "黄庭经",
            "洛神赋十三行", "灵飞经"],
    "行书": ["兰亭", "集王圣教", "祭侄文稿", "寒食帖", "蜀素帖", "苕溪诗", "快雪时晴",
            "中秋帖", "伯远帖", "奉桔", "丧乱帖", "平复帖", "张好好诗", "落花诗",
            "来戏帖", "韩马帖", "纨扇", "赤壁赋"],
    "草书": ["自叙帖", "书谱", "古诗四帖", "诸上座", "廉颇蔺相如", "急就章", "出师颂"],
    "篆书": ["散氏盘", "毛公鼎", "大盂鼎", "大克鼎", "虢季子白盘", "石鼓文",
            "说文", "泰山刻石", "峄山碑", "琅琊台", "三坟记", "城隍庙碑"],
    "甲骨文": ["牛骨", "龟甲", "甲骨"],
}

# 名家默认书体（标题无书体信息、且不匹配上述碑帖时的兜底）
AUTHOR_DEFAULT = {
    "行书": ["王羲之", "王献之", "米芾", "苏轼", "黄庭坚", "赵孟頫", "董其昌",
            "文徵明", "王铎", "唐寅", "杜牧", "吴琚", "蔡襄", "鲜于枢",
            "陆机", "李邕", "祝允明"],
    "楷书": ["颜真卿", "欧阳询", "柳公权", "虞世南", "褚遂良", "智永", "钟绍京",
            "赵佶", "文徵明", "成亲王"],
    "篆书": ["邓石如", "吴让之", "赵之谦", "吴昌硕", "王福庵", "李斯", "李阳冰",
            "杨沂孙", "吴大澂"],
    "隶书": ["金农", "伊秉绶", "郑簠", "桂馥", "陈鸿寿", "何绍基"],
    "草书": ["张旭", "怀素", "孙过庭", "黄慎", "祝允明", "傅山"],
}

# 基础关键词规则（标题直接带书体字样，优先级最高）
SCRIPT_RULES = [
    ("甲骨文", ["甲骨"]),
    ("篆书", ["篆", "金文", "钟鼎"]),
    ("草书", ["草"]),
    ("行书", ["行"]),
    ("楷书", ["楷", "魏碑", "墓志", "小楷", "写经", "碑"]),
    ("隶书", ["隶", "简帛", "简牍", "帛书", "汉简"]),
]


def classify(title):
    # 1) 碑帖映射（比关键词更准，如《曹全碑》→隶书、《颜勤礼碑》→楷书）
    for name, keys in WORK_RULES.items():
        if any(k in title for k in keys):
            return name
    # 2) 关键词规则
    for name, keys in SCRIPT_RULES:
        if any(k in title for k in keys):
            return name
    # 3) 名家默认书体（如「宋 米芾《韩马帖》」→行书）
    for name, authors in AUTHOR_DEFAULT.items():
        if any(a in title for a in authors):
            return name
    return "其他"


def http_get(url, data=None, referer=None):
    req = urllib.request.Request(url, headers={
        "User-Agent": UA,
        "Referer": referer or BASE + "/",
    })
    with urllib.request.urlopen(req, timeout=20) as r:
        return r.read()


def search_char_page(ch):
    """POST 搜索并返回结果页 HTML（自动跟随重定向，携带会话 Cookie）"""
    import http.cookiejar
    global _OPENER
    if _OPENER is None:
        cj = http.cookiejar.CookieJar()
        _OPENER = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))

    data = urllib.parse.urlencode({
        "classid": "33", "show": "simtra", "tp": "tp1", "keyboard": ch,
    }).encode()
    req = urllib.request.Request(
        BASE + "/e/search/index.php", data=data,
        headers={"User-Agent": UA, "Referer": BASE + "/"})
    resp = _OPENER.open(req, timeout=25)
    return resp.read().decode("utf-8", "replace")


def parse_glyphs(html):
    glyphs = []
    for m in re.finditer(r"<img[^>]*src='(/d/file/[^']+)'[^>]*title='([^']*)'", html):
        title = m.group(2).strip()
        glyphs.append({
            "src": BASE + m.group(1),
            "title": title,
            "script": classify(title),
        })
    # 兼容双引号写法
    for m in re.finditer(r'<img[^>]*src="(/d/file/[^"]+)"[^>]*title="([^"]*)"', html):
        title = m.group(2).strip()
        if not any(g["src"].endswith(m.group(1)) for g in glyphs):
            glyphs.append({
                "src": BASE + m.group(1),
                "title": title,
                "script": classify(title),
            })
    return glyphs


def query_char(ch):
    html = search_char_page(ch)
    glyphs = parse_glyphs(html)
    if not glyphs:
        raise RuntimeError("未找到「%s」的书法字形" % ch)
    return {"char": ch, "glyphs": glyphs}


def download(result, out_dir):
    import os
    os.makedirs(out_dir, exist_ok=True)
    n = 0
    for i, g in enumerate(result["glyphs"]):
        ext = ".jpg" if ".jpg" in g["src"] else ".png"
        fname = "%s_%02d%s" % (result["char"], i + 1, ext)
        path = os.path.join(out_dir, fname)
        try:
            with open(path, "wb") as f:
                f.write(http_get(g["src"]))
            g["local"] = path
            n += 1
        except Exception as e:
            g["error"] = str(e)
    return n


def render_md(results, script_filter=None, max_per=4):
    lines = []
    for r in results:
        if "error" in r:
            lines.append("## 「%s」\n%s\n" % (r["char"], r["error"]))
            continue
        lines.append("## 「%s」名家书法单字" % r["char"])
        # 按书体分组
        buckets = {}
        for g in r["glyphs"]:
            buckets.setdefault(g["script"], []).append(g)
        order = ["甲骨文", "篆书", "隶书", "楷书", "行书", "草书", "其他"]
        for name in order:
            if name not in buckets:
                continue
            if script_filter and name not in script_filter:
                continue
            lines.append("- **%s**（%d 张）" % (name, len(buckets[name])))
            for g in buckets[name][:max_per]:
                loc = " → 本地文件: %s" % g["local"] if g.get("local") else ""
                lines.append("  - 「%s」 图片: %s%s" % (g["title"], g["src"], loc))
        lines.append("")
    lines.append("数据来源：汉典书法（sf.zdic.net），图片为历代名家碑帖的单字裁剪图，出处见各图标注。")
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser(description="名家书法单字查询（汉典书法）")
    ap.add_argument("chars", help="要查询的汉字（可多个，如：轻寒一剪梅）")
    ap.add_argument("--max", type=int, default=4, help="每种书体最多展示的字形数（默认 4）")
    ap.add_argument("--script", help="只看指定书体，逗号分隔，如：行书,草书")
    ap.add_argument("--download", metavar="DIR", help="把单字图片下载到指定目录")
    ap.add_argument("--format", choices=["md", "json"], default="md", help="输出格式")
    args = ap.parse_args()

    chars = [c for c in args.chars if "\u4e00" <= c <= "\u9fff" or
             "\u3400" <= c <= "\u4dbf" or "\uf900" <= c <= "\ufaff"][:12]
    if not chars:
        print("没有识别到汉字", file=sys.stderr)
        sys.exit(1)

    script_filter = set(args.script.replace("，", ",").split(",")) if args.script else None

    results = []
    for ch in chars:
        try:
            r = query_char(ch)
            results.append(r)
            time.sleep(0.4)
        except Exception as e:
            results.append({"char": ch, "error": str(e)})

    if args.download:
        total = 0
        for r in results:
            if "error" not in r:
                total += download(r, args.download)
        print("已下载 %d 张单字图片" % total, file=sys.stderr)

    if args.format == "json":
        print(json.dumps(results, ensure_ascii=False, indent=2))
    else:
        print(render_md(results, script_filter, args.max))


if __name__ == "__main__":
    main()
