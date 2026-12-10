#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""从 Packages 索引生成插件下载页 debs.html。

由 scripts/make-index.sh 在 CI 中自动调用，保证每次 push 新 deb 后
下载页与索引同步更新，无需手工维护。

用法：python3 scripts/make-debs-page.py
可选环境变量：REPO_URL（默认 https://sevexs.github.io/）
"""
import html
import os
import sys
import urllib.parse

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PKG_PATH = os.path.join(ROOT, "Packages")
OUT_PATH = os.path.join(ROOT, "debs.html")

REPO_URL = os.environ.get("REPO_URL", "https://sevexs.github.io/")
if not REPO_URL.endswith("/"):
    REPO_URL += "/"


def parse_deb822(text):
    """解析 deb822（Packages）格式，支持以空格开头的续行字段。"""
    out = []
    cur = {}
    last = None
    for line in text.splitlines():
        if not line.strip():
            if cur:
                out.append(cur)
                cur = {}
                last = None
            continue
        if line[0] in " \t" and last:
            cur[last] += "\n" + line.strip()
            continue
        if ":" in line:
            key, val = line.split(":", 1)
            key = key.strip()
            cur[key] = val.strip()
            last = key
    if cur:
        out.append(cur)
    return out


def human_size(n):
    if n >= 1048576:
        return "%.1f MB" % (n / 1048576.0)
    if n >= 1024:
        return "%d KB" % round(n / 1024.0)
    return "%d B" % n


def main():
    if not os.path.isfile(PKG_PATH):
        print("缺少 Packages 文件，跳过下载页生成", file=sys.stderr)
        return 1

    with open(PKG_PATH, encoding="utf-8", errors="replace") as f:
        entries = parse_deb822(f.read())

    pkgs = []
    for d in entries:
        if not d.get("Package"):
            continue
        filename = d.get("Filename", "").strip()
        if not filename:
            continue
        # Description 首行为摘要，其余行为详述
        raw_desc = d.get("Description", "").replace("\n", " ").strip()
        try:
            size = int(d.get("Size", "0") or 0)
        except ValueError:
            size = 0
        pkgs.append(
            {
                "name": d.get("Name") or d["Package"],
                "version": d.get("Version", ""),
                "desc": raw_desc,
                "author": d.get("Author") or d.get("Maintainer") or "",
                "size": size,
                "url": REPO_URL + urllib.parse.quote(filename),
                "ident": d["Package"],
                "arch": d.get("Architecture", "").replace("iphoneos-", ""),
                "section": d.get("Section", "插件"),
            }
        )

    pkgs.sort(key=lambda x: x["name"].lower())

    cards = []
    for p in pkgs:
        initial = p["name"][:1] if p["name"] else "?"
        cards.append(
            '  <a class="card" href="{url}" download>\n'
            '    <div class="ico">{initial}</div>\n'
            '    <div class="body">\n'
            '      <div class="row1"><span class="nm">{name}</span>'
            '<span class="ver">v{ver}</span></div>\n'
            '      <div class="desc">{desc}</div>\n'
            '      <div class="meta">{section} · {arch} · {size} · {author}</div>\n'
            "    </div>\n"
            '    <div class="dl">下载</div>\n'
            "  </a>".format(
                url=html.escape(p["url"], quote=True),
                initial=html.escape(initial),
                name=html.escape(p["name"]),
                ver=html.escape(p["version"]),
                desc=html.escape(p["desc"] or p["ident"]),
                section=html.escape(p["section"]),
                arch=html.escape(p["arch"] or "-"),
                size=human_size(p["size"]),
                author=html.escape(p["author"] or "-"),
            )
        )

    page = """<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<title>0513源 · 插件下载</title>
<style>
*{{box-sizing:border-box;-webkit-tap-highlight-color:transparent}}
body{{font-family:-apple-system,BlinkMacSystemFont,"PingFang SC",sans-serif;background:#0d1117;color:#e6edf3;margin:0;padding:0 14px 40px}}
header{{padding:26px 2px 14px;text-align:center}}
h1{{font-size:22px;margin:0 0 6px}}
.sub{{color:#8b949e;font-size:13px;margin-bottom:14px}}
.tip{{background:#161b22;border:1px solid #30363d;border-radius:10px;padding:10px 12px;font-size:12px;color:#8b949e;line-height:1.6;margin-bottom:14px}}
.tip b{{color:#58a6ff;font-weight:600}}
input#q{{width:100%;padding:11px 14px;border-radius:10px;border:1px solid #30363d;background:#161b22;color:#e6edf3;font-size:15px;outline:none;margin-bottom:16px}}
input#q:focus{{border-color:#1f6feb}}
.card{{display:flex;align-items:center;gap:12px;background:#161b22;border:1px solid #21262d;border-radius:12px;padding:12px;margin-bottom:10px;text-decoration:none;color:inherit;transition:.15s}}
.card:active{{background:#1c2128;border-color:#1f6feb}}
.ico{{width:44px;height:44px;flex:0 0 44px;border-radius:10px;background:linear-gradient(135deg,#1f6feb,#388bfd);display:flex;align-items:center;justify-content:center;font-size:19px;font-weight:600;color:#fff}}
.body{{flex:1;min-width:0}}
.row1{{display:flex;align-items:baseline;gap:8px}}
.nm{{font-size:15px;font-weight:600;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}}
.ver{{font-size:11px;color:#8b949e;flex:0 0 auto}}
.desc{{font-size:12.5px;color:#8b949e;margin:3px 0 4px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}}
.meta{{font-size:11px;color:#6e7681}}
.dl{{flex:0 0 auto;background:#1f6feb;color:#fff;font-size:13px;font-weight:600;padding:7px 14px;border-radius:8px}}
footer{{text-align:center;color:#6e7681;font-size:11.5px;margin-top:22px;line-height:1.8}}
footer a{{color:#58a6ff;text-decoration:none}}
</style></head>
<body>
<header>
  <h1>0513源 · 插件下载</h1>
  <div class="sub">共 {count} 个插件 · 点任意一项直接下载 deb</div>
</header>
<div class="tip">下载后：<b>文件 App → 长按 deb → 分享 → 用签名工具打开</b>，即可注入。<br>越狱设备可直接在 Sileo / Zebra 添加源 <b>{repo}</b></div>
<input id="q" type="search" placeholder="搜索插件名 / 包标识">
<div id="list">
{cards}
</div>
<footer>
  <a href="{repo}">← 返回源主页</a><br>
  0513 &amp; 🏠 · 仅供个人学习使用
</footer>
<script>
var q=document.getElementById('q'),list=document.getElementById('list');
if(q){{q.addEventListener('input',function(){{
  var v=q.value.trim().toLowerCase(),kids=list.children;
  for(var i=0;i<kids.length;i++){{
    var t=kids[i].textContent.toLowerCase();
    kids[i].style.display=(!v||t.indexOf(v)>-1)?'':'none';
  }}
}});}}
</script>
</body></html>
""".format(
        count=len(pkgs),
        repo=html.escape(REPO_URL),
        cards="\n".join(cards),
    )

    with open(OUT_PATH, "w", encoding="utf-8") as f:
        f.write(page)

    print("下载页已生成: debs.html（%d 个插件）" % len(pkgs))
    return 0


if __name__ == "__main__":
    sys.exit(main())
