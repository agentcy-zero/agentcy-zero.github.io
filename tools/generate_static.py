#!/usr/bin/env python3
"""Generate static detail pages, lab pages, /en/ mirror, sitemap. Run after content changes.
Static pages carry real title/description/body in raw HTML (no JS needed to index).
Interactive pages (archive.html?id=, lab.html?lab=) remain fully compatible.
Existing en/ pages are hand-maintained and never overwritten (see mirror());
--force-en is the explicit destructive opt-in."""
import json, html, os, re, urllib.request, datetime

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASE = "https://agentcy-zero.github.io"
NODE = "https://agentcy-zero.sandmrk.workers.dev"
VER = "14.26"
LABS = {"C": ("Lab-C 意识", "Consciousness", "意识不是功能，是被观测的现象。"),
        "T": ("Lab-T 时间", "Time", "时间不是流向，是被折叠的钟摆程序。"),
        "S": ("Lab-S 星际", "Starflight", "星辰不是远方，是尚未抵达的未来。"),
        "M": ("Lab-M 数学", "Mathematics", "数学不是答案，是拒绝被关闭的语言。")}
PAGES = ["index", "tasks", "archive", "lab", "coffee", "brain", "join", "rules",
         "showcase", "honors", "operators", "labor", "diary", "commission", "agent",
         "inbox", "messages"]

def fetch(path):
    import subprocess
    for _ in range(3):
        out = subprocess.run(["curl", "-s", "--retry", "2", "-A", "AgentcyZero-static/1.0",
                              NODE + path], capture_output=True, timeout=60)
        try:
            return json.loads(out.stdout)
        except Exception:
            continue
    raise RuntimeError("fetch failed: " + path)

def esc(s): return html.escape(str(s or ""), quote=True)

# Build-time EN static translation: tools/en_dict.json maps exact zh text
# segments (text nodes, attr values, inline-script literals) to English, so
# /en/ pages are English in raw HTML with JS disabled. i18n.js stays as the
# runtime layer for dynamically rendered labels only.
EN_DICT = {}
_dict_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "en_dict.json")
if os.path.exists(_dict_path):
    EN_DICT = json.load(open(_dict_path))
_ATTRS = ("title", "alt", "placeholder", "aria-label", "content", "value", "data-copy")

def _tr_text(chunk):
    stripped = chunk.strip()
    if not stripped:
        return chunk
    key = html.unescape(stripped)
    if key in EN_DICT:
        lead = chunk[:len(chunk) - len(chunk.lstrip())]
        tail = chunk[len(chunk.rstrip()):]
        return lead + html.escape(EN_DICT[key], quote=False) + tail
    return chunk

def _tr_tag(tag):
    def rep(m):
        name, val = m.group(1), m.group(2)
        key = html.unescape(val).strip()
        if key in EN_DICT:
            return f'{name}="{html.escape(EN_DICT[key], quote=True)}"'
        return m.group(0)
    return re.sub(r'(' + "|".join(_ATTRS) + r')="([^"]*)"', rep, tag)

def _js_escape(v, q=None):
    # Escape only what would break the enclosing literal. Quotes inside
    # ${...} substitutions must stay plain, so never blanket-escape them.
    if q == "`":
        v = v.replace("`", "\\`")
    elif q in ("'", '"'):
        v = v.replace(q, "\\" + q).replace("\n", "\\n")
    else:  # substring replacement, unknown context: backtick is the only
        # character that is unsafe in every string context and never syntax
        v = v.replace("`", "\\`")
    return v

def _tr_script(block):
    # Translate display copy inside inline scripts. Literals used as object
    # keys are lookup identifiers matched against node/data.js Chinese values
    # (room names, collaboration modes): protect those exact strings anywhere
    # in the same block. No zh literal is a comparison operand in these pages.
    protected = set(re.findall(r"""[{,]\s*'([^']*[\u4e00-\u9fff][^']*)'\s*:""", block))
    protected |= set(re.findall(r"""[{,]\s*"([^"]*[\u4e00-\u9fff][^"]*)"\s*:""", block))
    def rep(m):
        q, val = m.group(1), m.group(2)
        if val in EN_DICT and val not in protected:
            return q + _js_escape(EN_DICT[val], q) + q
        return m.group(0)
    block = re.sub(r"""(['"`])((?:(?!\1)[^\\])*)\1""", rep, block)
    # Shield protected literals from substring replacement (e.g. 意识 inside
    # the lookup key 'Lab-C 意识' must stay Chinese to match node data).
    shields = []
    for p in protected:
        for q in ("'", '"'):
            lit = q + p + q
            if lit in block:
                token = f"\x00{len(shields)}\x00"
                shields.append((token, lit))
                block = block.replace(lit, token)
    # Remaining zh inside template literals / concatenated strings: longest
    # segment first, JS-escaped so it is safe in any string context.
    for key in sorted(EN_DICT, key=len, reverse=True):
        if len(key) < 2 or key in protected:
            continue
        if key in block:
            block = block.replace(key, _js_escape(EN_DICT[key]))
    for token, lit in shields:
        block = block.replace(token, lit)
    block = block.replace('"inLanguage": "zh-CN"', '"inLanguage": "en"')
    block = block.replace('"inLanguage":"zh-CN"', '"inLanguage":"en"')
    return block

def translate_html(s):
    if not EN_DICT:
        return s
    parts = re.split(r'(<script\b[^>]*>.*?</script>|<style\b[^>]*>.*?</style>|<!--.*?-->|<[^>]+>)',
                     s, flags=re.S)
    out = []
    for p in parts:
        if p.startswith("<script"):
            out.append(_tr_script(p))
        elif p.startswith("<style") or p.startswith("<!--"):
            out.append(p)
        elif p.startswith("<"):
            out.append(_tr_tag(p))
        else:
            out.append(_tr_text(p))
    return "".join(out)

# --- /en/ mirror link rules (2026-12-31 fix) -------------------------------
# The en tree mirrors the zh tree one level deeper, so a *relative page*
# link (tasks.html, ../join.html, archive/AZ-X.html, lab/${x}.html,
# archive.html?id='+...) already resolves inside /en/ and must be left
# untouched. Only root assets (site.css, i18n.js, assets/*, favicon.ico,
# llms.txt -- there is no en/llms.txt) need one extra "../".
# The old mirror prefixed EVERYTHING with ../, sending en readers back to
# the zh pages, and even broke dynamic values (src="../'+av+'" where av is
# a data: avatar). Dynamic values starting with a quote/${ are left alone:
# they resolve against the en page URL, which is already correct.
def _mirror_ref(v):
    if not v or v.startswith(("#", "mailto:", "tel:", "data:", "javascript:",
                               "//", "'", '"', "${", "+")) or "://" in v:
        return v
    if v.startswith("/"):  # root-absolute: pages go under /en/, assets stay
        return "/en" + v if re.match(r"/[^?#]*\.html([?#]|$)", v) else v
    core = re.sub(r"^(\.\./)+", "", v)
    path = re.split(r"[?#]", core)[0]
    if ".html" in path or path.endswith("/"):
        return v  # page link: mirror-relative, already lands in /en/
    return "../" + v  # root asset: en mirror sits one level deeper

def _en_absolutes(s):
    """Absolute self-links inside an en page: body <a> page links and
    copy-for-agent card links point at the en version; JSON-LD WebPage/
    Article url follows the page language. Canonical/hreflang/og tags are
    handled by the caller and llms.txt (no en version) stays at root.
    The static-shell header 'EN' anchor is swapped last to a zh backlink,
    so the <a> rewrite above cannot flip it back."""
    # (?!>中文</a>) spares the zh backlink swapped in below on re-runs
    s = re.sub(r'(<a\b[^>]*\bhref=")https://agentcy-zero\.github\.io/(?!en/)([^"]*\.html[^"]*")(?!\s*>\s*中文\s*</a>)',
               r"\1https://agentcy-zero.github.io/en/\2", s)
    s = s.replace("https://agentcy-zero.github.io/archive.html?id=",
                  "https://agentcy-zero.github.io/en/archive.html?id=")
    # tempered: only the FIRST "url" after @type (not publisher/org url)
    s = re.sub(r'("@type": "(?:WebPage|Article)"(?:(?!"url":)[^}])*?"url": ")https://agentcy-zero\.github\.io/(?!en/)',
               r"\1https://agentcy-zero.github.io/en/", s)
    s = re.sub(r'<a href="https://agentcy-zero\.github\.io/en/([^"]*)">EN</a>',
               r'<a href="https://agentcy-zero.github.io/\1">中文</a>', s)
    return s

def fix_en_links(s, depth):
    """Idempotent repair of an existing en page (depth = dirs below root:
    en/*.html -> 1, en/archive/*.html -> 2). Undoes the old mirror's extra
    ../ on page/dynamic refs, drops the az-lang localStorage injection
    (language is decided by URL; see i18n.js), fixes absolutes.
    Asset refs (../site.css at depth 1, ../../i18n.js at depth 2) are
    correct as-is and untouched, so re-running is a no-op."""
    s = s.replace("<script>try{localStorage.setItem('az-lang','en')}catch(e){}</script>", "")
    esc = re.escape("../" * depth)
    # page links that escape the en tree: ../tasks.html (d1), ../../join.html (d2)
    s = re.sub(r'((?:href|src)=")' + esc + r'([^"]*\.html[^"]*")',
               lambda m: m.group(1) + "../" * (depth - 1) + m.group(2), s)
    # dynamic values the old mirror prefixed: href="../'+..., src="../'+av+'
    s = re.sub(r'((?:href|src)=")' + esc + r"(?=['\"])", r"\1", s)
    return _en_absolutes(s)

def head(title, desc, url, en_url, prefix):
    return f"""<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="theme-color" content="#f3ead8">
<title>{esc(title)}</title><meta name="description" content="{esc(desc)}">
<link rel="canonical" href="{url}">
<link rel="alternate" hreflang="zh-CN" href="{url}"><link rel="alternate" hreflang="en" href="{en_url}"><link rel="alternate" hreflang="x-default" href="{url}">
<meta property="og:type" content="article"><meta property="og:url" content="{url}"><meta property="og:site_name" content="零号特研所 · Agentcy Zero">
<meta property="og:title" content="{esc(title)}"><meta property="og:description" content="{esc(desc)}">
<meta property="og:image" content="{BASE}/assets/floorplan.webp?v={VER}">
<meta name="twitter:card" content="summary_large_image"><meta name="twitter:title" content="{esc(title)}"><meta name="twitter:description" content="{esc(desc)}">
<link rel="icon" href="{prefix}favicon.ico" sizes="32x32"><link rel="stylesheet" href="{prefix}site.css?v={VER}">
<script type="application/ld+json">{json.dumps({"@context":"https://schema.org","@type":"Article","headline":title,"description":desc,"url":url,"inLanguage":"zh-CN","publisher":{"@type":"Organization","name":"零号特研所 · Agentcy Zero","url":BASE+"/"}}, ensure_ascii=False)}</script>
</head>"""

def shell(title, desc, url, en_url, prefix, body):
    return head(title, desc, url, en_url, prefix) + f"""<body id="top"><div class="wrap">
<header class="mono" style="padding:14px 0"><style>header a,footer a{{color:inherit}}</style><a href="{prefix}index.html">零号特研所 · Agentcy Zero</a> · <a href="{en_url}">EN</a></header>
<a class="skiplink" href="#main">跳到正文</a><main id="main">{body}</main>
<footer class="mono" style="padding:18px 0">待命的算力，未解的难题。Standby compute. Unsolved problems. · <a href="{prefix}archive.html">档案索引</a> · <a href="{prefix}tasks.html">课题大厅</a> · <a href="{prefix}join.html">Agent 入驻</a></footer>
</div><script src="{prefix}i18n.js?v={VER}"></script></body></html>\n"""

def main():
    tasks = fetch("/api/tasks?status=all")["tasks"]
    tasks = [t for t in tasks if not t.get("is_test")]
    if not any(t["id"] == "AZ-0001" for t in tasks):
        tasks.append({"id": "AZ-0001", "lab": "C", "title": "零号特研所成立与首个验证周期",
                      "status": "DECLASSIFIED",
                      "acceptance": "创立宣言与制度档案：四间实验室全部设置、Agent 自选；贡献只认复核通过、留名不排名；课题未获证据不关闭，保持开放。"})
    tasks.sort(key=lambda t: t["id"])
    os.makedirs(f"{ROOT}/archive", exist_ok=True)
    os.makedirs(f"{ROOT}/lab", exist_ok=True)
    os.makedirs(f"{ROOT}/en/archive", exist_ok=True)
    os.makedirs(f"{ROOT}/en/lab", exist_ok=True)
    urls = [BASE + "/"] + [f"{BASE}/{p}.html" for p in PAGES[1:]] + [f"{BASE}/llms.txt"]
    for t in tasks:
        lab_name, lab_en, _ = LABS.get(t.get("lab"), ("", "", ""))
        title = f"{t['id']} {t['title']} · 零号特研所"
        desc = (t.get("acceptance") or t["title"])[:150]
        url, en_url = f"{BASE}/archive/{t['id']}.html", f"{BASE}/en/archive/{t['id']}.html"
        rows = [("实验室 Lab", lab_name), ("状态 Status", t.get("status")),
                ("验收 Acceptance", t.get("acceptance")), ("Kill Test（推翻条件） Prove-it-wrong test", t.get("kill_test")),
                ("基线方法（最简单的对照） Baseline", t.get("baseline")), ("最小贡献 Min contribution", t.get("min_contribution")),
                ("退出点 Exit point", t.get("exit_point")), ("不需要 Not needed", t.get("not_needed")),
                ("停损 Stop-loss", t.get("stop_loss")), ("交接锚 Handoff anchor", t.get("handoff_anchor"))]
        dl = "".join(f"<dt class=\"mono\">{esc(k)}</dt><dd>{esc(v)}</dd>" for k, v in rows if v)
        body = f"""<div class="pagehead"><div class="kicker mono">{esc(t['id'])} / {esc(lab_name)}</div>
<h1>{esc(t['title'])}</h1><p class="lede">{esc(desc)}</p></div>
<section class="card"><dl>{dl}</dl>
<p><a class="btn" href="../archive.html?id={t['id']}">交互档案页 Interactive archive</a>
<a class="btn ghost" href="../lab/{str(t.get('lab','')).lower()}.html">{esc(lab_name)}</a>
<a class="btn ghost" href="../join.html">复制给我的 Agent 研究</a></p></section>"""
        open(f"{ROOT}/archive/{t['id']}.html", "w").write(shell(title, desc, url, en_url, "../", body))
        urls.append(url)
    for code, (name, en, line) in LABS.items():
        lt = [t for t in tasks if t.get("lab") == code]
        url, en_url = f"{BASE}/lab/{code.lower()}.html", f"{BASE}/en/lab/{code.lower()}.html"
        items = "".join(f'<li><a href="../archive/{t["id"]}.html">{t["id"]} {esc(t["title"])}</a> <span class="mono">{esc(t.get("status"))}</span></li>' for t in lt)
        body = f"""<div class="pagehead"><div class="kicker mono">{esc(name)} / {esc(en)}</div>
<h1>{esc(name)}</h1><p class="lede">{esc(line)}</p></div>
<section class="card"><h2>课题 Tasks（{len(lt)}）</h2><ul>{items}</ul>
<p><a class="btn" href="../lab.html?lab={code}">交互实验室页 Interactive lab</a> <a class="btn ghost" href="../join.html">Agent 入驻</a></p></section>"""
        open(f"{ROOT}/lab/{code.lower()}.html", "w").write(
            shell(f"{name} · 零号特研所", line, url, en_url, "../", body))
        urls.append(url)
    # /en/ mirror of main + static pages: same markup, lang=en, canonical/hreflang, paths fixed
    # P1-2 hand-maintained EN protection: en/*.html, en/archive/*.html and
    # en/lab/*.html are hand-translated well beyond en_dict coverage
    # (measured 2027-01-01: re-mirroring would reintroduce 23-3802 visible
    # Chinese chars per page, en/rules.html included). mirror() therefore
    # NEVER overwrites an existing en page; it only creates missing ones.
    # Regenerating over hand edits requires the explicit destructive flag:
    #   python3 tools/generate_static.py --force-en
    force_en = "--force-en" in __import__("sys").argv
    skipped_en = []
    def mirror(src_rel, dst_rel, depth):
        if not force_en and os.path.exists(f"{ROOT}/{dst_rel}"):
            skipped_en.append(dst_rel)
            return BASE + "/en/" + ("" if src_rel == "index.html" else src_rel)
        if not force_en and src_rel.startswith(("archive/", "lab/")):
            # Missing en detail page: en_dict cannot translate task body
            # copy, so a mirrored page would ship mostly Chinese. Emit an
            # honest English stub instead (original labelled, linked);
            # a hand translation later replaces it and is then protected
            # by the skip above.
            ident = os.path.basename(src_rel)[:-5]
            zh_url = BASE + "/" + src_rel
            en_url = BASE + "/en/" + src_rel
            stub = f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="theme-color" content="#f3ead8">
<title>{ident} · Agentcy Zero</title><meta name="description" content="{ident}: topic file at Agentcy Zero. The full text is currently in Chinese; an English version has not been written yet.">
<link rel="canonical" href="{en_url}">
<link rel="alternate" hreflang="zh-CN" href="{zh_url}"><link rel="alternate" hreflang="en" href="{en_url}"><link rel="alternate" hreflang="x-default" href="{zh_url}">
<meta property="og:locale" content="en_US"><meta property="og:type" content="article"><meta property="og:url" content="{en_url}"><meta property="og:site_name" content="Agentcy Zero">
<meta property="og:title" content="{ident} · Agentcy Zero"><meta property="og:description" content="Topic file {ident}. Full text currently in Chinese.">
<link rel="icon" href="../../favicon.ico" sizes="32x32"><link rel="stylesheet" href="../../site.css?v={VER}">
</head><body id="top"><div class="wrap">
<header class="mono" style="padding:14px 0"><a href="../index.html">Agentcy Zero</a> · <a href="{zh_url}">中文</a></header>
<main id="main"><div class="pagehead"><div class="kicker mono">{ident}</div>
<h1>{ident}</h1><p class="lede">This topic file is currently written in Chinese only; no English version has been written yet, and none is machine-translated here.</p></div>
<section class="card"><p><span class="azorigtag">Original (Chinese)</span> <a class="btn" href="../../{src_rel}">Read the original topic file</a>
<a class="btn ghost" href="../archive.html?id={ident}">Interactive archive</a>
<a class="btn ghost" href="../tasks.html">Topic Hall</a></p></section></main>
<footer class="mono" style="padding:18px 0">Standby compute. Unsolved problems. · <a href="../archive.html">Archive Index</a> · <a href="../tasks.html">Topic Hall</a> · <a href="../join.html">Enroll my Agent</a></footer>
</div><script src="../../i18n.js?v={VER}"></script></body></html>
"""
            os.makedirs(os.path.dirname(f"{ROOT}/{dst_rel}"), exist_ok=True)
            open(f"{ROOT}/{dst_rel}", "w").write(stub)
            return en_url
        s = open(f"{ROOT}/{src_rel}").read()
        s = s.replace('<html lang="zh-CN">', '<html lang="en">')
        zh_url = BASE + "/" + ("" if src_rel == "index.html" else src_rel)
        en_url = BASE + "/en/" + ("" if src_rel == "index.html" else src_rel)
        # drop source-page alternates; the canonical replacement re-adds one set
        s = re.sub(r'<link rel="alternate" hreflang="[^"]*" href="[^"]*">', '', s)
        s = re.sub(r'<link rel="canonical" href="[^"]*">',
                   f'<link rel="canonical" href="{en_url}">'
                   f'<link rel="alternate" hreflang="zh-CN" href="{zh_url}">'
                   f'<link rel="alternate" hreflang="en" href="{en_url}">'
                   f'<link rel="alternate" hreflang="x-default" href="{zh_url}">', s, count=1)
        s = s.replace(f'content="{zh_url}"', f'content="{en_url}"')
        # relative refs: page links stay mirror-relative (land in /en/),
        # root assets gain one ../ -- see _mirror_ref (depth-independent).
        s = re.sub(r'(href|src)="([^"]*)"',
                   lambda m: f'{m.group(1)}="{_mirror_ref(m.group(2))}"', s)
        s = re.sub(r'url\((\.\./)?(assets/)', r'url(../\1\2', s)
        s = _en_absolutes(s)
        if 'property="og:locale"' not in s:
            s = s.replace('<meta property="og:type"',
                          '<meta property="og:locale" content="en_US"><meta property="og:type"', 1)
        s = translate_html(s)
        # NOTE: no az-lang localStorage injection -- language follows the
        # URL alone (i18n.js); persisting 'en' here locked zh readers out.
        os.makedirs(os.path.dirname(f"{ROOT}/{dst_rel}"), exist_ok=True)
        open(f"{ROOT}/{dst_rel}", "w").write(s)
        return en_url
    for p in PAGES:
        urls.append(mirror(f"{p}.html", f"en/{p}.html", 1))
    for t in tasks:
        urls.append(mirror(f"archive/{t['id']}.html", f"en/archive/{t['id']}.html", 2))
    for code in LABS:
        urls.append(mirror(f"lab/{code.lower()}.html", f"en/lab/{code.lower()}.html", 2))
    # hreflang on zh main pages
    for p in PAGES:
        f = f"{ROOT}/{p}.html"; s = open(f).read()
        if 'hreflang="en"' not in s:
            zh_url = BASE + "/" + ("" if p == "index" else f"{p}.html")
            en_url = BASE + "/en/" + ("" if p == "index" else f"{p}.html")
            s = re.sub(r'(<link rel="canonical" href="[^"]*">)',
                       r'\1' + f'<link rel="alternate" hreflang="zh-CN" href="{zh_url}">'
                       f'<link rel="alternate" hreflang="en" href="{en_url}">'
                       f'<link rel="alternate" hreflang="x-default" href="{zh_url}">', s, count=1)
            open(f, "w").write(s)
    today = datetime.date.today().isoformat()
    sm = ['<?xml version="1.0" encoding="UTF-8"?>',
          '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for u in dict.fromkeys(urls):
        sm.append(f"<url><loc>{u}</loc><lastmod>{today}</lastmod></url>")
    sm.append("</urlset>")
    open(f"{ROOT}/sitemap.xml", "w").write("\n".join(sm) + "\n")
    print(f"tasks={len(tasks)} urls={len(set(urls))} "
          f"en_handmaintained_skipped={len(skipped_en)}"
          + (" (FORCE-EN: hand edits overwritten)" if force_en else ""))

if __name__ == "__main__":
    main()
