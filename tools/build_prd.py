#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把 PRD 的 .docx 转成可在网页里直接阅读的 prd/index.html。

用法：python3 tools/build_prd.py
输入：docs/My-Buddy-PRD-V1.0.docx
输出：prd/index.html
"""
import html
import os
import re
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DOCX = os.path.join(ROOT, "docs", "My-Buddy-PRD-V1.0.docx")
OUT = os.path.join(ROOT, "prd", "index.html")


# ---------------------------------------------------------------- docx -> blocks
def read_docx(path):
    with zipfile.ZipFile(path) as z:
        doc = z.read("word/document.xml").decode("utf-8")
        styles_xml = z.read("word/styles.xml").decode("utf-8")

    styles = {}
    for m in re.finditer(r'<w:style [^>]*?w:styleId="([^"]+)"[^>]*?>(.*?)</w:style>', styles_xml, re.S):
        nm = re.search(r'<w:name w:val="([^"]+)"', m.group(2))
        styles[m.group(1)] = nm.group(1) if nm else ""

    body = doc[doc.find("<w:body"):]
    blocks = [m.group(0) for m in re.finditer(r"<w:p[ >].*?</w:p>|<w:tbl>.*?</w:tbl>", body, re.S)]

    def text(xml):
        t = re.sub(r"<w:tab/>", "\t", xml)
        t = re.sub(r"<w:br/>", "\n", t)
        t = re.sub(r"<[^>]+>", "", t)
        return html.unescape(t).strip()

    items = []
    for b in blocks:
        if b.startswith("<w:tbl>"):
            rows = [
                [text(c) for c in re.findall(r"<w:tc>.*?</w:tc>", r, re.S)]
                for r in re.findall(r"<w:tr[ >].*?</w:tr>", b, re.S)
            ]
            items.append({"k": "table", "rows": rows})
            continue
        sm = re.search(r'<w:pStyle w:val="([^"]+)"', b)
        style = styles.get(sm.group(1), "") if sm else ""
        t = text(b)
        if not t:
            continue
        lvl = {"heading 1": 1, "heading 2": 2, "heading 3": 3}.get(style)
        if lvl:
            items.append({"k": "h", "lvl": lvl, "t": t})
        elif style == "List Bullet":
            items.append({"k": "li", "t": t})
        else:
            items.append({"k": "p", "t": t})
    return items


def split_number(title):
    m = re.match(r"^(\d+(?:\.\d+)*)\s+(.*)$", title)
    return (m.group(1), m.group(2)) if m else ("", title)


def build(items):
    start = next(i for i, it in enumerate(items)
                 if it["k"] == "h" and it["lvl"] == 1 and it["t"].startswith("1 "))
    front, body = items[:start], items[start:]

    # ---- front matter: 版本信息 / 范围 / 不在范围
    info = []
    scope_in, scope_out, mode = [], [], None
    for it in front:
        if it["k"] == "p":
            t = it["t"]
            # 目录之前的才是文档信息，目录之后不用
            if t.replace(" ", "") == "目录":
                break
            if "\t" in t:
                k, v = t.split("\t", 1)
                info.append((k.strip(), v.strip()))
            else:
                # 定稿版 docx 的文档信息没有制表符了，按标签前缀识别
                for label in ("文档版本", "对应原型", "编写日期", "文档状态", "适用范围"):
                    if t.startswith(label):
                        info.append((label, t[len(label):].strip()))
                        break
            mode = {"本期范围": scope_in, "不在本期范围": scope_out}.get(t)
        elif it["k"] == "li" and mode is not None:
            mode.append(it["t"])

    # ---- sections
    sections, cur = [], None
    for it in body:
        if it["k"] == "h":
            num, name = split_number(it["t"])
            cur = {"id": "s" + num.replace(".", "-"), "lvl": it["lvl"], "num": num,
                   "name": name, "blocks": []}
            sections.append(cur)
        elif cur is not None:
            cur["blocks"].append(it)

    return info, scope_in, scope_out, sections


# ---------------------------------------------------------------- html
def esc(s):
    return html.escape(s, quote=False)


def render_blocks(blocks):
    out, bullets = [], []

    def flush():
        nonlocal bullets
        if bullets:
            out.append('<ul class="bl">' + "".join(f"<li>{esc(b)}</li>" for b in bullets) + "</ul>")
            bullets = []

    for b in blocks:
        if b["k"] == "li":
            bullets.append(b["t"])
            continue
        flush()
        if b["k"] == "table":
            rows = b["rows"]
            head = "".join(f"<th>{esc(c)}</th>" for c in rows[0])
            body = "".join("<tr>" + "".join(f"<td>{esc(c)}</td>" for c in r) + "</tr>" for r in rows[1:])
            out.append(f'<div class="tw"><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>')
        else:
            t = b["t"]
            if re.search(r"[：:]$", t) and len(t) <= 46:
                out.append(f'<p class="lbl">{esc(t)}</p>')
            else:
                out.append(f"<p>{esc(t)}</p>")
    flush()
    return "\n".join(out)


def render_sections(sections):
    parts = []
    for s in sections:
        tag = {1: "h2", 2: "h3", 3: "h4"}[s["lvl"]]
        cls = f' class="lv{s["lvl"]}"'
        num = f'<span class="num">{esc(s["num"])}</span>' if s["num"] else ""
        parts.append(
            f'<section class="sec" id="{s["id"]}">\n'
            f'  <{tag}{cls}>{num}{esc(s["name"])}</{tag}>\n'
            f'  {render_blocks(s["blocks"])}\n'
            f"</section>"
        )
    return "\n".join(parts)


def render_toc(sections):
    out, stack = [], []
    for i, s in enumerate(sections):
        lvl = s["lvl"]
        while stack and stack[-1][0] >= lvl:
            stack.pop()
        parent = stack[-1][1] if stack else ""
        stack.append((lvl, s["id"]))

        nxt = sections[i + 1] if i + 1 < len(sections) else None
        has_child = bool(nxt and nxt["lvl"] > lvl)
        caret = (
            f'<span class="caret" data-id="{s["id"]}" title="折叠 / 展开"></span>'
            if has_child else '<span class="caret-gap"></span>'
        )
        out.append(
            f'<div class="row lv{lvl}" data-id="{s["id"]}" data-parent="{parent}">'
            f'<a href="#{s["id"]}" data-id="{s["id"]}">{caret}'
            f'<span class="n">{esc(s["num"])}</span>{esc(s["name"])}</a></div>'
        )
    return "\n".join(out)


def main():
    items = read_docx(DOCX)
    info, scope_in, scope_out, sections = build(items)

    info_html = "".join(f"<div><dt>{esc(k)}</dt><dd>{esc(v)}</dd></div>" for k, v in info)
    scope_html = (
        '<div class="scope">'
        '<div class="sc"><h4>本期范围</h4><ul>' + "".join(f"<li>{esc(x)}</li>" for x in scope_in) + "</ul></div>"
        '<div class="sc out"><h4>不在本期范围</h4><ul>' + "".join(f"<li>{esc(x)}</li>" for x in scope_out) + "</ul></div>"
        "</div>"
    )

    page = TEMPLATE.replace("%%TOC%%", render_toc(sections)) \
                   .replace("%%INFO%%", info_html) \
                   .replace("%%SCOPE%%", scope_html) \
                   .replace("%%DOC%%", render_sections(sections)) \
                   .replace("%%COUNT%%", str(len(sections))) \
                   .replace("%%DATE%%", next((v for k, v in info if "编写日期" in k), ""))

    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        f.write(page)
    print(f"{OUT} | {len(sections)} sections | {len(page) // 1024} KB")


TEMPLATE = r"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>My Buddy（PRD）第一版</title>
<style>
  :root{
    --line:#e5e6eb; --line-soft:#f0f1f3;
    --ink:#1d2129; --ink2:#4e5969; --sub:#86909c; --mute:#c9cdd4;
    --accent:#1677ff; --accent-soft:#e8f1ff;
    --font:-apple-system,BlinkMacSystemFont,"PingFang SC","Hiragino Sans GB","Microsoft YaHei",system-ui,sans-serif;
    --mono:"SFMono-Regular","JetBrains Mono",Consolas,monospace;
  }
  *,*::before,*::after{box-sizing:border-box}
  html,body{height:100%;margin:0}
  body{
    display:flex; background:#fff; color:var(--ink); font-family:var(--font);
    font-size:14px; line-height:1.75; -webkit-font-smoothing:antialiased;
  }
  a{color:inherit;text-decoration:none}
  ::selection{background:#cfe4ff}

  /* ---------- toc ---------- */
  aside{
    width:268px; flex:none; border-right:1px solid var(--line); background:#fafbfc;
    display:flex; flex-direction:column; height:100%;
  }
  .aside-head{padding:18px 16px 12px; border-bottom:1px solid var(--line-soft)}
  .aside-head h1{margin:0; font-size:14px; font-weight:600; letter-spacing:.2px}
  .aside-head p{margin:3px 0 0; font-size:11.5px; color:var(--sub)}
  .search{position:relative; padding:12px 14px 8px}
  .search input{
    width:100%; height:32px; border:1px solid var(--line); border-radius:8px; background:#fff;
    padding:0 10px 0 30px; font-size:12.5px; color:var(--ink); outline:none;
    font-family:var(--font); transition:border-color .15s, box-shadow .15s;
  }
  .search input:focus{border-color:var(--accent); box-shadow:0 0 0 3px rgba(22,119,255,.12)}
  .search svg{position:absolute; left:24px; top:21px; width:14px; height:14px; stroke:var(--mute)}
  nav{position:relative; flex:1; overflow-y:auto; padding:2px 6px 24px}
  .row{
    display:flex; align-items:center; border-radius:6px; margin-bottom:1px;
    border-left:2px solid transparent;
  }
  .row:hover{background:#f1f3f6}
  .row.on{background:var(--accent-soft); border-left-color:var(--accent)}
  .row.on a, .row.on a .n{color:var(--accent)}
  .row.on a{font-weight:600}
  .row a{
    flex:1; min-width:0; display:flex; align-items:center;
    padding:5px 8px 5px 0; border-radius:6px;
    font-size:13px; color:#1d2129; line-height:1.45;
  }
  .row.lv2 a{padding-left:12px; font-size:12.8px; font-weight:500; color:#1d2129}
  .row.lv3 a{padding-left:16px; font-size:12.4px; font-weight:400; color:#33404d}
  .row a .n{font-family:var(--mono); font-size:10px; color:#86909c; margin-right:7px}
  .row.lv3 a .n{color:#98a2ae}
  .row.hide{display:none}

  .caret{
    width:10px; height:16px; flex:none; display:grid; place-items:center;
    color:#7b8794; border-radius:3px; margin:0 8px 0 0; padding:0;
    cursor:pointer; opacity:0; transition:opacity .12s ease, color .12s;
  }
  .row:hover .caret, .caret:focus-visible{opacity:1}
  @media (hover:none){ .caret{opacity:1} }
  .caret::before{
    content:""; width:5px; height:5px; border-right:1.6px solid currentColor;
    border-bottom:1.6px solid currentColor;
    transform:rotate(45deg) translate(-1px,-1px); transition:transform .16s ease;
  }
  .caret.folded::before{transform:rotate(-45deg) translate(-2px,-1px)}
  .caret-gap{width:10px; height:16px; flex:none; margin:0 8px 0 0}

  /* ---------- article ---------- */
  main{flex:1; min-width:0; overflow-y:auto; scroll-behavior:smooth}
  article{max-width:820px; margin:0 auto; padding:44px 48px 120px}

  .cover{border-bottom:1px solid var(--line); padding-bottom:26px; margin-bottom:8px}
  .eyebrow{font-family:var(--mono); font-size:10.5px; letter-spacing:.16em; color:var(--accent)}
  .cover h1{margin:10px 0 6px; font-size:30px; line-height:1.25; letter-spacing:-.4px; font-weight:650}
  .cover .sub{font-size:15px; color:var(--sub)}
  .info{margin:20px 0 0; display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); gap:8px 24px;
    font-size:12.5px; border-top:1px dashed var(--line); padding-top:16px}
  .info div{display:flex; gap:9px}
  .info dt{color:var(--sub); flex:none; min-width:62px}
  .info dd{margin:0; color:var(--ink2)}
  .secret{margin-top:16px; font-size:11px; color:var(--mute); letter-spacing:.06em}

  .scope{display:grid; grid-template-columns:1fr 1fr; gap:16px; margin:26px 0 6px}
  .sc{border:1px solid var(--line); border-radius:10px; padding:12px 15px}
  .sc h4{margin:0 0 8px; font-size:12.5px; display:flex; align-items:center; gap:7px; color:var(--ink)}
  .sc h4::before{content:""; width:6px; height:6px; border-radius:50%; background:#00b42a}
  .sc.out h4::before{background:var(--mute)}
  .sc ul{margin:0; padding:0; list-style:none}
  .sc li{position:relative; padding-left:12px; font-size:12.2px; color:var(--ink2); line-height:1.7}
  .sc li::before{content:"·"; position:absolute; left:2px; color:var(--mute)}

  .sec{margin:0 0 6px}
  .sec h2{
    font-size:20px; margin:46px 0 14px; padding-bottom:10px; border-bottom:1px solid var(--line);
    letter-spacing:-.2px; font-weight:650; scroll-margin-top:20px;
  }
  .sec h3{font-size:15px; margin:30px 0 8px; font-weight:640; scroll-margin-top:20px}
  .sec h4{font-size:13.5px; margin:22px 0 6px; font-weight:640; color:var(--ink); scroll-margin-top:20px}
  .sec h2 .num,.sec h3 .num,.sec h4 .num{
    font-family:var(--mono); color:var(--mute); font-weight:400; margin-right:10px; font-size:.82em;
  }
  .sec p{margin:0 0 8px; color:var(--ink2); font-size:13.8px; line-height:1.8}
  .sec p.lbl{margin:14px 0 6px; font-weight:600; color:var(--accent); font-size:13px}
  .bl{margin:0 0 10px; padding:0; list-style:none}
  .bl li{position:relative; padding-left:15px; font-size:13.6px; color:var(--ink2); line-height:1.75; margin-bottom:3px}
  .bl li::before{content:""; position:absolute; left:3px; top:10px; width:4px; height:4px; border-radius:50%; background:#c9cdd4}
  .tw{margin:12px 0 16px; border:1px solid var(--line); border-radius:8px; overflow:auto}
  table{width:100%; border-collapse:collapse; font-size:12.6px}
  th{background:#f7f8fa; text-align:left; font-weight:600; padding:8px 11px; border-bottom:1px solid var(--line);
    white-space:nowrap; color:var(--ink)}
  td{padding:8px 11px; border-bottom:1px solid var(--line-soft); color:var(--ink2); vertical-align:top; line-height:1.65}
  tbody tr:last-child td{border-bottom:0}

  .none{display:none !important}
  mark{background:#fff3c4; color:inherit; border-radius:2px; padding:0 1px}

  @media (max-width:900px){
    body{flex-direction:column}
    aside{width:100%; height:auto; max-height:42vh; border-right:0; border-bottom:1px solid var(--line)}
    main{flex:1; min-height:0}
    article{padding:26px 20px 80px}
    .info{grid-template-columns:1fr}
    .scope{grid-template-columns:1fr}
    .cover h1{font-size:24px}
  }
  @media print{
    aside{display:none}
    body{display:block; height:auto}
    main{overflow:visible}
    article{max-width:none; padding:0}
    .sec h2{page-break-after:avoid}
    .tw{overflow:visible}
  }
</style>
</head>
<body>
<aside>
  <div class="aside-head">
    <h1>产品需求文档</h1>
    <p>V1.0 ｜ 首页与设置 ｜ %%DATE%%</p>
  </div>
  <div class="search">
    <svg viewBox="0 0 24 24" fill="none" stroke-width="2" stroke-linecap="round"><circle cx="11" cy="11" r="7"/><path d="M20 20l-3.5-3.5"/></svg>
    <input id="q" type="search" placeholder="搜索全文…" autocomplete="off" spellcheck="false">
  </div>
  <nav id="toc">
%%TOC%%
  </nav>
</aside>

<main id="main">
<article id="doc">
  <header class="cover">
    <div class="eyebrow">MY BUDDY · 桌面智能工作助手</div>
    <h1>产品需求文档</h1>
    <div class="sub">V1.0 ｜ 首页与设置</div>
    <dl class="info">%%INFO%%</dl>
    %%SCOPE%%
    <div class="secret">内部资料 · 请勿外传</div>
  </header>

%%DOC%%
</article>
</main>

<script>
(function(){
  var doc = document.getElementById('doc');
  var toc = document.getElementById('toc');
  var main = document.getElementById('main');
  var q = document.getElementById('q');
  var secs = [].slice.call(doc.querySelectorAll('.sec'));
  var rows = [].slice.call(toc.querySelectorAll('.row'));
  var rowById = {};
  var collapsed = {};
  rows.forEach(function(r){ rowById[r.getAttribute('data-id')] = r; });

  function isHidden(row){
    var p = row.getAttribute('data-parent');
    while (p){
      if (collapsed[p]) return true;
      var pr = rowById[p];
      p = pr ? pr.getAttribute('data-parent') : '';
    }
    return false;
  }

  function paint(){
    var v = (q.value || '').trim().toLowerCase();
    rows.forEach(function(r){
      var sec = document.getElementById(r.getAttribute('data-id'));
      var match = !v || (sec && !sec.classList.contains('none'));
      r.classList.toggle('hide', !match || isHidden(r));
    });
    [].slice.call(toc.querySelectorAll('.caret')).forEach(function(c){
      c.classList.toggle('folded', !!collapsed[c.getAttribute('data-id')]);
    });
  }

  /* 目录滚动跟随 */
  if ('IntersectionObserver' in window){
    var io = new IntersectionObserver(function(entries){
      entries.forEach(function(en){
        if (!en.isIntersecting) return;
        var id = en.target.id;
        rows.forEach(function(r){ r.classList.toggle('on', r.getAttribute('data-id') === id); });
        var on = toc.querySelector('.row.on');
        if (on){
          var top = on.offsetTop, h = toc.clientHeight;
          if (top < toc.scrollTop + 40 || top > toc.scrollTop + h - 60){
            toc.scrollTop = top - h / 2;
          }
        }
      });
    }, {rootMargin: '-10% 0px -78% 0px'});
    secs.forEach(function(s){ io.observe(s); });
  }

  /* 折叠 / 跳转 */
  toc.addEventListener('click', function(e){
    var caret = e.target.closest ? e.target.closest('.caret') : null;
    if (caret){
      e.preventDefault();
      e.stopPropagation();
      var cid = caret.getAttribute('data-id');
      collapsed[cid] = !collapsed[cid];
      paint();
      return;
    }
    var a = e.target.closest ? e.target.closest('a') : null;
    if (!a) return;
    e.preventDefault();
    var el = document.getElementById(a.getAttribute('data-id'));
    if (el) main.scrollTo({top: el.offsetTop - 16, behavior:'smooth'});
    history.replaceState(null, '', a.getAttribute('href'));
  });

  /* 打开时若带锚点，滚到对应章节 */
  (function(){
    var id = (location.hash || '').replace('#', '');
    if (!id) return;
    setTimeout(function(){
      var el = document.getElementById(id);
      if (el) main.scrollTo({top: el.offsetTop - 16});
    }, 60);
  })();

  /* 搜索 */
  q.addEventListener('input', function(){
    var v = q.value.trim().toLowerCase();
    secs.forEach(function(s){
      if (!v){ s.classList.remove('none'); s.dataset.hit = ''; return; }
      var hit = s.textContent.toLowerCase().indexOf(v) > -1;
      s.classList.toggle('none', !hit);
    });
    paint();
    if (!v) return;
    var first = secs.filter(function(s){ return !s.classList.contains('none'); })[0];
    if (first) main.scrollTo({top: first.offsetTop - 16});
  });
})();
</script>
</body>
</html>
"""

if __name__ == "__main__":
    main()
