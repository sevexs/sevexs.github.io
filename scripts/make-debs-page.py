#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""从 Packages 索引生成插件下载页 debs.html（带分类）。

由 scripts/make-index.sh 在 CI 中自动调用，保证每次 push 新 deb 后
下载页与索引同步更新，无需手工维护。

分类判定优先级（从上到下，命中即停）：
  1. groups[].packages  —— 显式指定包标识
  2. groups[].sections  —— deb 的 control 里 Section 字段命中该组声明的值
  3. groups[].keywords  —— 关键词匹配（插件名 + 描述 + 包标识，忽略大小写）
  4. deb 自带的 Section —— 非通用值（插件/Tweaks/...）时自动新建一个同名分类
  5. fallback           —— 以上都没命中

所以“自建分类”有两条路，都不用改脚本：
  · 打包时在 control 里写  Section: 游戏增强   → 页面自动出现「游戏增强」分组
  · 编辑 scripts/categories.json：groups 里加一行 "游戏增强" 即可（想要描述/关键词再写成对象）
分组顺序：categories.json 里 groups 的顺序 → Section 自动发现的组（按插件数降序）→ fallback。
配置写坏（少逗号等）时会直接报错退出，debs.html 保留旧版本，不会生成半成品页面。

用法：python3 scripts/make-debs-page.py
可选环境变量：REPO_URL（默认 https://sevexs.github.io/）
"""
import datetime
import html
import json
import os
import sys
import urllib.parse

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PKG_PATH = os.path.join(ROOT, "Packages")
OUT_PATH = os.path.join(ROOT, "debs.html")
CAT_PATH = os.path.join(ROOT, "scripts", "categories.json")

STAMP = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8))).strftime("%m-%d %H:%M")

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


DEFAULTS = {
    "groups": [],
    "fallback": "其他",
    # 这些 Section 太泛，不作为分类名，交给关键词兜底
    "generic_sections": ["", "插件", "Tweaks", "System", "Utilities", "其他", "杂项", "未知"],
    # 是否允许用 deb 自带的 Section 自动新建分类
    "auto_section": True,
}


def load_categories():
    """读取分类配置。返回 None 表示配置写坏了（调用方应停止生成、保留旧页面）。"""
    if not os.path.isfile(CAT_PATH):
        return dict(DEFAULTS)
    try:
        with open(CAT_PATH, encoding="utf-8") as f:
            data = json.load(f)
    except Exception as e:
        print("categories.json 解析失败: %s" % e, file=sys.stderr)
        print("→ 多半是少了逗号/引号。debs.html 保持旧版本不变，修好后重新 push 即可。", file=sys.stderr)
        return None
    for k, v in DEFAULTS.items():
        data.setdefault(k, v)

    # 允许 groups 里直接写字符串，等价于 {"name": "..."}，少写几个字段也不容易写错
    groups = []
    for g in data.get("groups", []):
        if isinstance(g, str):
            g = {"name": g}
        if not isinstance(g, dict) or not str(g.get("name", "")).strip():
            print("categories.json 里有无效分组，已跳过: %r" % (g,), file=sys.stderr)
            continue
        g["name"] = str(g["name"]).strip()
        for key in ("keywords", "packages", "sections"):
            v = g.get(key)
            if isinstance(v, str):
                g[key] = [v]
            elif not isinstance(v, list):
                g[key] = []
        groups.append(g)
    data["groups"] = groups
    return data


def classify(pkg, cats):
    """返回 (分类名, 是否由 Section 自动发现)。"""
    ident = pkg["ident"]

    # 1. 显式指定包标识
    for g in cats["groups"]:
        if ident in g.get("packages", []):
            return g["name"], False

    sec = (pkg.get("section") or "").strip()
    secl = sec.lower()

    # 2. 分组里声明的 Section 值（也允许直接写分组名）
    for g in cats["groups"]:
        if g["name"].strip().lower() == secl:
            return g["name"], False
        for s in g.get("sections", []):
            if s and s.strip().lower() == secl:
                return g["name"], False

    # 3. 关键词兜底
    text = (pkg["name"] + " " + pkg["desc"] + " " + ident).lower()
    for g in cats["groups"]:
        for kw in g.get("keywords", []):
            if kw and kw.lower() in text:
                return g["name"], False

    # 4. deb 自带 Section → 自动新建分类
    generic = {s.strip().lower() for s in cats.get("generic_sections", [])}
    known = {g["name"] for g in cats["groups"]} | {cats["fallback"]}
    if cats.get("auto_section") and sec and secl not in generic and sec not in known:
        return sec, True

    return cats["fallback"], False


def human_size(n):
    if n >= 1048576:
        return "%.1f MB" % (n / 1048576.0)
    if n >= 1024:
        return "%d KB" % round(n / 1024.0)
    return "%d B" % n


def card_html(p):
    initial = p["name"][:1] if p["name"] else "?"
    return (
        '      <a class="card" href="{url}" download>\n'
        '        <div class="ico">{initial}</div>\n'
        '        <div class="body">\n'
        '          <div class="row1"><span class="nm">{name}</span>'
        '<span class="ver">v{ver}</span></div>\n'
        '          <div class="desc">{desc}</div>\n'
        '          <div class="meta">{arch} · {size} · {author}</div>\n'
        "        </div>\n"
        '        <div class="dl">下载</div>\n'
        "      </a>".format(
            url=html.escape(p["url"], quote=True),
            initial=html.escape(initial),
            name=html.escape(p["name"]),
            ver=html.escape(p["version"]),
            desc=html.escape(p["desc"] or p["ident"]),
            arch=html.escape(p["arch"] or "-"),
            size=human_size(p["size"]),
            author=html.escape(p["author"] or "-"),
        )
    )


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
        try:
            size = int(d.get("Size", "0") or 0)
        except ValueError:
            size = 0
        pkgs.append(
            {
                "name": d.get("Name") or d["Package"],
                "version": d.get("Version", ""),
                "desc": d.get("Description", "").replace("\n", " ").strip(),
                "author": d.get("Author") or d.get("Maintainer") or "",
                "size": size,
                "url": REPO_URL + urllib.parse.quote(filename),
                "ident": d["Package"],
                "arch": d.get("Architecture", "").replace("iphoneos-", ""),
                "section": d.get("Section", ""),
            }
        )

    cats = load_categories()
    if cats is None:
        return 1
    groups_cfg = cats["groups"]
    fallback = cats["fallback"]
    order = [g["name"] for g in groups_cfg]
    if fallback not in order:
        order.append(fallback)

    desc_map = {g["name"]: g.get("desc", "") for g in groups_cfg}
    desc_map[fallback] = cats.get("fallback_desc", "")

    buckets = {}
    auto_names = set()
    for p in pkgs:
        name, is_auto = classify(p, cats)
        buckets.setdefault(name, []).append(p)
        if is_auto:
            auto_names.add(name)

    # Section 自动发现的分类排在 fallback 之前，按插件数降序
    if auto_names:
        autos = sorted(auto_names, key=lambda n: (-len(buckets[n]), n))
        idx = order.index(fallback)
        order = order[:idx] + autos + order[idx:]

    sections = []
    chips = []
    total = len(pkgs)

    for name in order:
        items = buckets.get(name)
        if not items:
            continue
        items.sort(key=lambda x: x["name"].lower())
        desc = desc_map.get(name, "")
        chips.append(
            '    <button class="chip" data-g="{n}">{n} <b>{c}</b></button>'.format(
                n=html.escape(name), c=len(items)
            )
        )
        sections.append(
            '  <section class="group collapsed" data-g="{n}">\n'
            '    <div class="gh" role="button" tabindex="0">\n'
            '      <h2>{n}</h2><span class="cnt">{c}</span>'
            '<span class="dsc">{d}</span><span class="arw">›</span>\n'
            "    </div>\n"
            '    <div class="cards">\n'
            "{cards}\n"
            "    </div>\n"
            "  </section>".format(
                n=html.escape(name),
                c=len(items),
                d=html.escape(desc),
                cards="\n".join(card_html(p) for p in items),
            )
        )

    page = """<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<meta name="theme-color" content="#0d1117">
<title>0513源 · 插件下载</title>
<style>
*{{box-sizing:border-box;-webkit-tap-highlight-color:transparent}}
body{{font-family:-apple-system,BlinkMacSystemFont,"PingFang SC",sans-serif;background:#0d1117;color:#e6edf3;margin:0;padding:0 14px 28px;display:flex;flex-direction:column;min-height:100vh}}
header{{padding:24px 2px 12px;text-align:center}}
h1{{font-size:22px;margin:0 0 6px}}
.sub{{color:#8b949e;font-size:13px}}
.tip{{background:#161b22;border:1px solid #30363d;border-radius:10px;padding:10px 12px;font-size:12px;color:#8b949e;line-height:1.6;margin:12px 0}}
.tip b{{color:#58a6ff;font-weight:600}}
input#q{{width:100%;padding:11px 14px;border-radius:10px;border:1px solid #30363d;background:#161b22;color:#e6edf3;font-size:15px;outline:none}}
input#q:focus{{border-color:#1f6feb}}
.chips{{display:flex;flex-wrap:wrap;gap:8px;padding:12px 0 6px}}
.chip{{flex:0 0 auto;padding:7px 13px;border-radius:999px;border:1px solid #30363d;background:#161b22;color:#adbac7;font-size:13px;font-family:inherit;cursor:pointer;white-space:nowrap}}
.chip b{{font-weight:600;opacity:.65;margin-left:1px}}
.chip.on{{background:#1f6feb;border-color:#1f6feb;color:#fff}}
.chip.on b{{opacity:.85}}
.group{{margin:0 0 8px}}
.gh{{display:flex;align-items:center;gap:8px;padding:11px 12px;background:#161b22;border:1px solid #21262d;border-radius:12px;cursor:pointer;transition:.15s;-webkit-user-select:none;user-select:none}}
.gh:active{{background:#1c2128;border-color:#1f6feb}}
.gh h2{{font-size:15px;margin:0;font-weight:600;flex:0 0 auto}}
.gh .cnt{{font-size:11px;color:#8b949e;background:#21262d;border-radius:999px;padding:1px 7px;flex:0 0 auto}}
.gh .dsc{{font-size:11.5px;color:#6e7681;flex:1;min-width:0;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;text-align:right}}
.gh .arw{{color:#6e7681;font-size:17px;line-height:1;transform:rotate(90deg);transition:transform .18s;flex:0 0 auto;width:14px;text-align:center}}
.group.collapsed .gh .arw{{transform:rotate(0)}}
.cards{{padding-top:10px}}
.group.collapsed .cards{{display:none}}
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
.empty{{text-align:center;color:#6e7681;font-size:13px;padding:40px 0;display:none}}
footer{{text-align:center;color:#6e7681;font-size:11.5px;margin:auto 0 0;padding-top:22px;line-height:1.8}}
footer a{{color:#58a6ff;text-decoration:none}}
</style></head>
<body>
<header>
  <h1>0513源 · 插件下载</h1>
  <div class="sub">{total} 个插件 · {groups} 个分类 · 更新于 {stamp}</div>
</header>
<div class="tip">点分类标题展开插件；点<b>全部</b>一次展开所有分类。<br>下载后：<b>文件 App → 长按 deb → 分享 → 用签名工具打开</b>，即可注入。<br>越狱设备可直接在 Sileo / Zebra 添加源 <b>{repo}</b></div>
<input id="q" type="search" placeholder="搜索插件名 / 包标识">
<nav class="chips" id="chips">
    <button class="chip" data-g="*">全部 <b>{total}</b></button>
{chips}
</nav>
<div id="list">
{sections}
  <div class="empty" id="empty">没有匹配的插件</div>
</div>
<footer>
  <a href="{repo}">← 返回源主页</a><br>
  0513 &amp; 🏠 · 仅供个人学习使用
</footer>
<script>
(function(){{
  var chips=document.getElementById('chips'),
      groups=[].slice.call(document.querySelectorAll('.group')),
      q=document.getElementById('q'),
      empty=document.getElementById('empty'),
      cur=null;   // null=全部收纳；'*'=全部展开；其它=只展开该分类

  function paint(){{
    var v=(q.value||'').trim().toLowerCase(), searching=v.length>0, shown=0;
    groups.forEach(function(g){{
      var name=g.getAttribute('data-g'),
          cards=[].slice.call(g.querySelectorAll('.card')),
          hits=0;
      cards.forEach(function(c){{
        var ok=!searching||c.textContent.toLowerCase().indexOf(v)>-1;
        c.style.display=ok?'':'none';
        if(ok) hits++;
      }});
      var visible=searching?hits>0:true;
      g.style.display=visible?'':'none';
      if(visible) shown++;
      g.classList.toggle('collapsed', searching?false:(cur!=='*'&&cur!==name));
    }});
    empty.style.display=(searching&&shown===0)?'block':'none';
    [].slice.call(chips.querySelectorAll('.chip')).forEach(function(c){{
      c.classList.toggle('on', c.getAttribute('data-g')===cur);
    }});
  }}

  function select(g){{
    cur=(cur===g)?null:g;
    paint();
    if(cur&&cur!=='*'){{
      for(var i=0;i<groups.length;i++){{
        if(groups[i].getAttribute('data-g')===cur){{
          var r=groups[i].getBoundingClientRect();
          if(r.top>window.innerHeight*0.65) groups[i].scrollIntoView({{behavior:'smooth',block:'start'}});
          break;
        }}
      }}
    }}
  }}

  chips.addEventListener('click',function(e){{
    var b=e.target;
    while(b&&b!==chips&&!b.classList.contains('chip')) b=b.parentNode;
    if(!b||b===chips) return;
    select(b.getAttribute('data-g'));
  }});

  groups.forEach(function(g){{
    var h=g.querySelector('.gh');
    function fire(){{ select(g.getAttribute('data-g')); }}
    h.addEventListener('click',fire);
    h.addEventListener('keydown',function(e){{
      if(e.key==='Enter'||e.key===' '||e.key==='Spacebar'){{ e.preventDefault(); fire(); }}
    }});
  }});

  q.addEventListener('input',paint);
  paint();
}})();
</script>
</body></html>
""".format(
        total=total,
        groups=len(sections),
        stamp=STAMP,
        repo=html.escape(REPO_URL),
        chips="\n".join(chips),
        sections="\n".join(sections),
    )

    with open(OUT_PATH, "w", encoding="utf-8") as f:
        f.write(page)

    print("下载页已生成: debs.html（%d 个插件 / %d 个分类）" % (total, len(sections)))
    for name in order:
        if buckets.get(name):
            print("  · %s: %d" % (name, len(buckets[name])))
    return 0


if __name__ == "__main__":
    sys.exit(main())
