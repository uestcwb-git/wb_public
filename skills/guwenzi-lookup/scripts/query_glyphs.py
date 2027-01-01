#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
古文字字形查询脚本（零依赖，Python 3.8+）

数据来源：汉典 zdic.net「字源字形」「说文解字」栏目。
字形为权威著录图片（SVG），图下出处如「合11028」=《甲骨文合集》、
「集成2594」=《殷周金文集成》、「睡.效60」=《睡虎地秦简》。

用法：
  python query_glyphs.py 马                          # 查一个字，输出 Markdown
  python query_glyphs.py 轻寒一剪梅 --max 3           # 批量查，每种书体最多 3 个字形
  python query_glyphs.py 龙福 --download ./glyphs     # 同时把字形图片下载到目录
  python query_glyphs.py 马 --format json             # 输出 JSON

注意：
  - 汉典图片服务器有防盗链，直接在浏览器/HTML 里引用远程 URL 会 403；
    需要图片文件时务必加 --download 参数（脚本会带 Referer 下载）。
  - 部分字没有金文/大篆/甲骨文字形（需有出土实物收录），输出中如实标注，不要仿写冒充。
"""

import argparse
import json
import os
import re
import sys
import tempfile
import time
import urllib.request

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/120.0 Safari/537.36")
IMG_HOST = "https://img.zdic.net"
PAGE_CACHE = os.path.join(tempfile.gettempdir(), "guwenzi_cache")
os.makedirs(PAGE_CACHE, exist_ok=True)

# 书体分组定义（顺序即展示顺序）
GROUP_DEFS = [
    {"key": "xiaozhuan", "title": "小篆", "types": ["xiaozhuan"],
     "note": "《说文解字》小篆"},
    {"key": "dazhuan", "title": "大篆（战国文字）", "types": ["chuwenzi", "chuanchao"],
     "note": "战国楚系简帛、传抄古文等，属大篆体系"},
    {"key": "jinwen", "title": "金文", "types": ["jinwen"],
     "note": "商周青铜器铭文"},
    {"key": "qinli", "title": "隶书（秦隶·早期）", "types": ["qinwenzi"],
     "note": "秦系简牍，早期隶书"},
    {"key": "jiaguwen", "title": "甲骨文", "types": ["jiaguwen"],
     "note": "商代甲骨文"},
]


def strip_tags(s):
    s = re.sub(r"<[^>]+>", "", s)
    for a, b in (("&nbsp;", " "), ("&amp;", "&"), ("&lt;", "<"),
                 ("&gt;", ">"), ("&quot;", '"')):
        s = s.replace(a, b)
    s = re.sub(r"&#x?[0-9a-fA-F]+;", "", s)
    return s.strip()


def http_get(url, referer=None, binary=False):
    req = urllib.request.Request(url, headers={
        "User-Agent": UA,
        "Referer": referer or "https://zdic.net/",
        "Accept-Language": "zh-CN,zh;q=0.9",
    })
    with urllib.request.urlopen(req, timeout=20) as r:
        data = r.read()
    return data if binary else data.decode("utf-8", "replace")


def get_char_page(ch):
    cp = format(ord(ch), "04X")
    cache = os.path.join(PAGE_CACHE, cp + ".html")
    if os.path.exists(cache):
        with open(cache, encoding="utf-8") as f:
            return f.read()
    html = http_get("https://zdic.net/hans/" + urllib.parse.quote(ch))
    with open(cache, "w", encoding="utf-8") as f:
        f.write(html)
    return html


def cut_section(html, sec_id):
    start = html.find('id="' + sec_id + '"')
    if start < 0:
        return ""
    begin = html.rfind("<section", 0, start)
    nxt = html.find("<section", start + 10)
    return html[begin:nxt] if nxt > begin else html[begin:]


def parse_glyph_groups(zyzx_html):
    groups = []
    if not zyzx_html:
        return groups
    for part in zyzx_html.split("<details")[1:]:
        tm = re.search(r'data-script-type="([^"]+)"', part)
        nm = re.search(r'<span class="phon-group__name">([^<]+)</span>', part)
        if not tm:
            continue
        glyphs = []
        fig_re = re.compile(
            r'<figure class="glyph-grid__item">[\s\S]*?'
            r'<img src="(https://img\.zdic\.net/[^"]+)"[\s\S]*?'
            r'(?:<figcaption class="glyph-grid__caption"[^>]*>([\s\S]*?)</figcaption>)?'
            r"</figure>")
        for m in fig_re.finditer(part):
            glyphs.append({"src": m.group(1),
                           "caption": strip_tags(m.group(2)) if m.group(2) else ""})
        if glyphs:
            groups.append({"type": tm.group(1),
                           "name": nm.group(1) if nm else tm.group(1),
                           "glyphs": glyphs})
    return groups


def parse_evolution(zyzx_html):
    out = []
    if not zyzx_html:
        return out
    known = ("甲骨文", "金文", "楚系简帛", "说文", "秦系简牍", "楷书")
    item_re = re.compile(
        r'<div class="glyph-evolution__item">[^<]*<a[^>]*>\s*'
        r'<img src="(https://img\.zdic\.net/[^"]+)"[^>]*alt="([^"]*)"[^>]*>'
        r'[\s\S]{0,200}?<span class="glyph-evolution__label">([^<]+)</span>'
        r'|<div class="glyph-evolution__item">[^<]*<span class="glyph-evolution__link">\s*'
        r'<img src="(https://img\.zdic\.net/[^"]+)"[^>]*alt="([^"]*)"[^>]*>'
        r'[\s\S]{0,200}?<span class="glyph-evolution__label">([^<]+)</span>')
    for m in item_re.finditer(zyzx_html):
        src = m.group(1) or m.group(4)
        label = (m.group(3) or m.group(6) or "").strip()
        if label in known:
            out.append({"src": src, "label": label})
    return out


def parse_shuowen(html):
    result = {"refChar": None, "shuowen": []}
    swjz = cut_section(html, "swjz")
    if not swjz:
        return result
    rm = re.search(r'请参考「<a href="/hans/[^"]+"[^>]*>([^<]+)</a>', swjz)
    if rm:
        result["refChar"] = rm.group(1)
    xm = re.search(r'<img src="(https://img\.zdic\.net/swxz/[^"]+)"', swjz)
    if xm:
        result["shuowen"].append({"src": xm.group(1), "kind": "xiaozhuan"})
    p_re = re.compile(r'<p><img[^>]*src="(https://img\.zdic\.net/xz/swdz/[^"]+)"[\s\S]*?</p>')
    for m in p_re.finditer(swjz):
        text = strip_tags(m.group(0))
        kind = "zhouwen" if re.search(r"籒|籀", text) else (
            "guwen" if "古文" in text else "zhuanwen")
        result["shuowen"].append({"src": m.group(1), "kind": kind})
    return result


def query_char(ch, max_per_script=8, depth=0):
    html = get_char_page(ch)
    groups = parse_glyph_groups(cut_section(html, "zyzx"))
    evolution = parse_evolution(cut_section(html, "zyzx"))
    sw = parse_shuowen(html)

    ref_char = None
    if sw["refChar"] and depth < 1:
        ref_char = sw["refChar"]
        try:
            time.sleep(0.3)
            sub = query_char(ref_char, 0, depth + 1)
            sw["shuowen"].extend(sub["shuowen"])
        except Exception:
            pass

    extra = {"xiaozhuan": [], "dazhuan": []}
    for g in sw["shuowen"]:
        if g["kind"] in ("xiaozhuan", "zhuanwen"):
            extra["xiaozhuan"].append({"src": g["src"], "caption": "《说文解字》"})
        elif g["kind"] == "zhouwen":
            extra["dazhuan"].append({"src": g["src"], "caption": "《说文解字》籀文"})
        elif g["kind"] == "guwen":
            extra["dazhuan"].append({"src": g["src"], "caption": "《说文解字》古文"})

    scripts = []
    for d in GROUP_DEFS:
        glyphs = []
        for grp in groups:
            if grp["type"] in d["types"]:
                for g in grp["glyphs"]:
                    glyphs.append({
                        "src": g["src"],
                        "caption": grp["name"] + ((" · " + g["caption"]) if g["caption"] else ""),
                    })
        glyphs.extend(extra.get(d["key"], []))
        seen, uniq = set(), []
        for g in glyphs:
            if g["src"] not in seen:
                seen.add(g["src"])
                uniq.append(g)
        scripts.append({
            "key": d["key"], "title": d["title"], "note": d["note"],
            "glyphs": uniq[:max_per_script], "count": len(uniq),
        })

    return {
        "char": ch, "refChar": ref_char, "scripts": scripts,
        "evolution": evolution,
    }


def download_glyphs(result, out_dir):
    os.makedirs(out_dir, exist_ok=True)
    n = 0
    for s in result["scripts"]:
        for i, g in enumerate(s["glyphs"]):
            fname = "%s_%s_%02d.svg" % (result["char"], s["key"], i + 1)
            path = os.path.join(out_dir, fname)
            try:
                data = http_get(g["src"], binary=True)
                with open(path, "wb") as f:
                    f.write(data)
                g["local"] = path
                n += 1
            except Exception as e:
                g["error"] = str(e)
    # 楷书代表字形（在 evolution 里）
    for e in result["evolution"]:
        if e["label"] == "楷书":
            path = os.path.join(out_dir, "%s_kaishu.svg" % result["char"])
            try:
                with open(path, "wb") as f:
                    f.write(http_get(e["src"], binary=True))
                e["local"] = path
                n += 1
            except Exception:
                pass
    return n


def render_md(results):
    lines = []
    for r in results:
        lines.append("## 「%s」" % r["char"])
        if r["refChar"]:
            lines.append("> 《说文》未收此字头，已并入「%s」的字形。" % r["refChar"])
        if r["evolution"]:
            evo = []
            for e in r["evolution"]:
                loc = "（已下载: %s）" % e["local"] if e.get("local") else ""
                evo.append("%s%s" % (e["label"], loc))
            lines.append("字源演变: " + " → ".join(evo))
        for s in r["scripts"]:
            if not s["count"]:
                lines.append("- **%s**：暂无字形（需有出土实物收录）" % s["title"])
                continue
            lines.append("- **%s**（%d 个字形）" % (s["title"], s["count"]))
            for g in s["glyphs"]:
                loc = " → 本地文件: %s" % g["local"] if g.get("local") else ""
                lines.append("  - 出处「%s」 图片: %s%s" % (g["caption"] or "—", g["src"], loc))
        lines.append("")
    lines.append("数据来源：汉典（zdic.net），字形出自《说文解字》《甲骨文合集》《殷周金文集成》等专业著录。")
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser(description="古文字字形查询（汉典权威字形）")
    ap.add_argument("chars", help="要查询的汉字（可多个，如：轻寒一剪梅）")
    ap.add_argument("--max", type=int, default=8, help="每种书体最多返回的字形数（默认 8）")
    ap.add_argument("--download", metavar="DIR", help="把字形图片下载到指定目录")
    ap.add_argument("--format", choices=["md", "json"], default="md", help="输出格式")
    args = ap.parse_args()

    chars = [c for c in args.chars if "\u4e00" <= c <= "\u9fff" or
             "\u3400" <= c <= "\u4dbf" or "\uf900" <= c <= "\ufaff"][:12]
    if not chars:
        print("没有识别到汉字", file=sys.stderr)
        sys.exit(1)

    results = []
    for ch in chars:
        try:
            results.append(query_char(ch, args.max))
            time.sleep(0.3)
        except Exception as e:
            results.append({"char": ch, "error": "查询失败: %s" % e})

    if args.download:
        total = 0
        for r in results:
            if "error" not in r:
                total += download_glyphs(r, args.download)
        print("已下载 %d 张字形图片" % total, file=sys.stderr)

    if args.format == "json":
        print(json.dumps(results, ensure_ascii=False, indent=2))
    else:
        print(render_md(results))


if __name__ == "__main__":
    main()
