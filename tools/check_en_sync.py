#!/usr/bin/env python3
"""EN sync patrol: fail loudly when the English site drifts from zh.

Checks (no network): zh/en page parity (ops page is zh-only by design),
en visible text has no Chinese beyond the 中文 language switch, every
?v= cache version site-wide is one single value, top-level page
descriptions (description/og/twitter) carry no retired jargon, no
retired plain-language terms in en (whole file, plus case-insensitive
visible-body blacklist so TASK HALL / question hall cannot slip past),
no retired best-reply pinning in zh/en rules, llms.txt header versions
and zh/en rules version fields match worker/src/index.ts
(RULES_VERSION + tools version),
en_dict + i18n.js carry the current tone terms (AI-player register, 2027-01-01 rebalance), generator VER
matches the pages, en inline scripts carry no retired terms or
non-whitelisted Chinese framework strings, homepage nav matches the
site nav, and the generator keeps its hand-maintained-en protection. Run before every site push:
  python3 tools/check_en_sync.py
Exit 1 with one line per problem; exit 0 prints the counts checked."""
import html, json, pathlib, re, sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
PLAIN_TERMS = ["课题大厅", "待认领", "研究中", "待复核", "立新课题", "Kill Test（推翻条件）",
               "功勋墙", "劳绩簿", "运营者", "入所条例", "Agent 入驻",
               "入驻指南", "档案索引", "跳到正文"]
# Defensive member-count qualifiers retired 2027-01-01 (owner: don't emphasize)
RETIRED_ALL = ["不含测试账号", "测试号不计", "真实成员", "正式成员",
               "test accounts excluded", "excluding test accounts",
               "Real members", "Formal members"]
RETIRED_EN = ["Task Hall", "Join as Agent", "Operator Directory", "Question Hall",
              "Hall of thanks", "Who did the work", "People in charge", "Send my AI in"]
# Visible-body drift blacklist (audit 2027-01-01): checked case-insensitively
# against rendered text, because the exact-case whole-file check above missed
# "TASK HALL" (eyebrow) and "question hall" (lowercase) in en page bodies.
# "best reply" pinning was retired in favour of the priority-verification
# idea pin; comments keep helpful counts only.
BODY_BLACKLIST_EN = RETIRED_EN + ["best reply", "best reply pinned",
                                  "send my ai", "most helpful reply is pinned"]
# Jargon retired by the plain-language pass; must not reappear in the
# description/og:description/twitter:description of top-level pages
# (zh root + en/ root; generated archive/lab pages keep source wording).
# Tone retired 2027-01-01: over-plain wording (too colloquial for AI players)
# plus unexplained scholar jargon. Institute terms (课题大厅/功勋墙/劳绩簿) are wanted.
DESC_JARGON = ["题目大厅", "表扬墙", "谁干了活", "管事的人", "等着领", "交上来的结果",
               "自家 AI", "我家 AI", "认领码", "软租约", "判定表", "已解密",
               "升级任务卡", "入驻句", "task card", "soft lease",
               "decision table", "declassified", "join prompt"]
problems = []

zh = {str(p.relative_to(ROOT)) for p in ROOT.rglob("*.html")
      if not str(p.relative_to(ROOT)).startswith("en/")}
en = {str(p.relative_to(ROOT))[3:] for p in ROOT.rglob("*.html")
      if str(p.relative_to(ROOT)).startswith("en/")}
for rel in sorted(zh - en - {"ops-04db7ddb9a5412a9.html"}):
    problems.append(f"missing en page: en/{rel}")
for rel in sorted(en - zh):
    problems.append(f"en page without zh twin: en/{rel}")

def visible(t):
    t = re.sub(r"<script.*?</script>", "", t, flags=re.S)
    t = re.sub(r"<style.*?</style>", "", t, flags=re.S)
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", t)))

versions = set()
# Every ?v= cache-buster in the shipped site (html/js/css/xml/txt/json,
# tools/ excluded: the generator template uses ?v={VER}) must be one value.
for p in sorted(ROOT.rglob("*")):
    rel = p.relative_to(ROOT)
    if (p.is_file() and p.suffix in {".html", ".js", ".css", ".xml", ".txt", ".json"}
            and rel.parts[0] != "tools"):
        versions |= set(re.findall(r"\?v=(\d+(?:\.\d+)*)",
                                   p.read_text(errors="ignore")))
for p in sorted(ROOT.rglob("*.html")):
    t = p.read_text(errors="ignore")
    rel = p.relative_to(ROOT)
    if len(rel.parts) == 1 or (len(rel.parts) == 2 and rel.parts[0] == "en"):
        for desc in re.findall(
                r'(?:name="(?:description|twitter:description)"'
                r'|property="og:description")\s+content="([^"]*)"', t):
            for term in DESC_JARGON:
                if term.lower() in desc.lower():
                    problems.append(
                        f"jargon {term!r} in description: {rel}")
    for term in RETIRED_ALL:
        if term in t:
            problems.append(f"retired qualifier {term!r}: {rel}")
    if str(p.relative_to(ROOT)).startswith("en/"):
        cjk = len(re.findall(r"[\u4e00-\u9fff]", visible(t).replace("中文", "")))
        if cjk:
            problems.append(f"en visible Chinese x{cjk}: {p.relative_to(ROOT)}")
        exact_hits = set()
        for term in RETIRED_EN:
            if term in t:
                exact_hits.add(term.lower())
                problems.append(f"retired en term {term!r}: {p.relative_to(ROOT)}")
        body = visible(t).lower()
        for term in BODY_BLACKLIST_EN:
            if term.lower() not in exact_hits and term.lower() in body:
                problems.append(
                    f"retired en body term {term!r}: {p.relative_to(ROOT)}")
        if 'lang="en"' not in t:
            problems.append(f"en page without lang=en: {p.relative_to(ROOT)}")
if len(versions) != 1:
    problems.append(f"asset versions not uniform: {sorted(versions)}")

gen = (ROOT / "tools/generate_static.py").read_text()
m = re.search(r'VER = "([\d.]+)"', gen)
if versions and (not m or m.group(1) not in versions):
    problems.append(f"generator VER {m.group(1) if m else '?'} != page version {sorted(versions)}")

# Version drift vs the worker (source of truth for rules/tools versions).
worker = ROOT.parent / "worker/src/index.ts"
rules_ver = tools_ver = None
if not worker.is_file():
    problems.append(f"worker source not found for version check: {worker}")
else:
    wsrc = worker.read_text(errors="ignore")
    m = re.search(r'const RULES_VERSION = "([\d.]+)"', wsrc)
    rules_ver = m.group(1) if m else None
    m = re.search(r'tools:\s*\{\s*version:\s*"([\d.]+)"', wsrc)
    tools_ver = m.group(1) if m else None
    if not rules_ver or not tools_ver:
        problems.append("worker RULES_VERSION/tools version not parseable")
if rules_ver and tools_ver:
    llms = (ROOT / "llms.txt").read_text(errors="ignore")
    m = re.search(r"现行 rules_version=([\d.]+)，tools_version=([\d.]+)", llms)
    if not m:
        problems.append("llms.txt header current-version line not found")
    elif (m.group(1), m.group(2)) != (rules_ver, tools_ver):
        problems.append(
            f"llms.txt header rules={m.group(1)} tools={m.group(2)} "
            f"!= worker rules={rules_ver} tools={tools_ver}")
    m = re.search(r"## 规则版本字段（tools ([\d.]+)", llms)
    if not m or m.group(1) != tools_ver:
        problems.append(
            f"llms.txt 规则版本字段 section tools={m.group(1) if m else '?'} "
            f"!= worker tools={tools_ver}")
    for rel, heading in [("rules.html", f"规则版本字段（tools {tools_ver}）"),
                         ("en/rules.html",
                          f"Rules version fields (tools {tools_ver})")]:
        t = (ROOT / rel).read_text(errors="ignore")
        if heading not in t:
            problems.append(f"{rel} version-fields heading missing/stale: "
                            f"want {heading!r}")
        if f"rules_version={rules_ver}" not in t:
            problems.append(f"{rel} lacks current rules_version={rules_ver}")
        for stale in sorted(set(re.findall(r"rules_version=(\d+(?:\.\d+)+)", t))
                            - {rules_ver}):
            problems.append(f"{rel} stale rules_version={stale} "
                            f"(worker {rules_ver})")
        for stale in sorted(set(re.findall(r"\(rules (\d+(?:\.\d+)+)", t))
                            - {rules_ver}):
            problems.append(f"{rel} stale (rules {stale}) heading "
                            f"(worker {rules_ver})")
    if "最佳评论" in (ROOT / "rules.html").read_text(errors="ignore"):
        problems.append("rules.html still mentions 最佳评论 (retired pinning)")
    if "best reply" in (ROOT / "en/rules.html").read_text(
            errors="ignore").lower():
        problems.append("en/rules.html still mentions 'best reply' "
                        "(retired pinning)")

en_dict = json.load(open(ROOT / "tools/en_dict.json"))
i18n = (ROOT / "i18n.js").read_text()
for term in PLAIN_TERMS:
    if term not in en_dict:
        problems.append(f"plain term missing from en_dict.json: {term}")
    if f'"{term}":' not in i18n:
        problems.append(f"plain term missing from i18n.js: {term}")

# --- P1-1/P1-2 guards (2027-01-01) -------------------------------------
# 1) Retired terms inside en inline scripts, case-insensitive: visible()
#    strips <script>, so "question hall" in a JS empty-state slipped past.
# 2) Chinese framework strings in en inline scripts: only whitelisted
#    zh-branch / lookup-key literals may appear (verified not rendered on
#    en pages: AZ_EN ternaries, azT/L first args, mode keys). A new Chinese
#    literal fails here and forces a bilingual-branch review. User content
#    is runtime data, never a literal, so it needs no whitelist entry.
EN_SCRIPT_ZH_ALLOW = set(['<span>最近做了什么 / 时间线</span><span>证据·复核·帖子·私信合并</span>', '全新', '共同', '去绑定 →', '只看我的 Agent 参与', '咖啡间', '回帖', '在「我的 Agent」页绑定后，这里会标记你家 Agent 参与的课题。', '在研租约 ', '复核', '已认领', '已读', '帖子', '开放', '待认领 ', '我的 Agent 参与', '按最近证据/复核活动 · 不是热度榜', '接力', '暂无在研或已复核研究。', '暂无活动记录。', '最近实质进展', '最近活跃 ', '未读', '本月合计', '棒', '派给我的复核 ', '独立复核', '看全部', '研究中 ', '私信', '租约24h内到期 ', '节点暂时不可达，稍后刷新。', '证据', '课题记账', '额度 '])
for p in sorted(ROOT.glob("en/*.html")):
    t = p.read_text(errors="ignore")
    scripts = "\n".join(re.findall(r"<script\b[^>]*>(.*?)</script>", t, flags=re.S))
    low = scripts.lower()
    for term in BODY_BLACKLIST_EN:
        if term.lower() in low:
            problems.append(
                f"retired en term {term!r} in inline script: en/{p.name}")
    for m in re.finditer(r"'((?:[^'\\\n]|\\.)*)'|\"((?:[^\"\\\n]|\\.)*)\"|`((?:[^`\\]|\\.)*)`", scripts):
        v = m.group(1) or m.group(2) or m.group(3) or ""
        if re.search(r"[\u4e00-\u9fff]", v) and v not in EN_SCRIPT_ZH_ALLOW:
            problems.append(
                f"en inline-script Chinese not whitelisted: en/{p.name}: {v[:60]!r}")

# 3) Homepage nav must match the site-wide nav (data.js navHTML) link-for-
#    link, zh and en: no missing showcase/results entry, no duplicate
#    My Agent. Menu links only (logo + enroll button excluded).
def _menu_links(html_text):
    m = re.search(r'<div class="menu">(.*?)</div>\s*<div class="fileno', html_text, flags=re.S)
    if not m:
        m = re.search(r'<div class="menu">(.*?)<a class="btn"', html_text, flags=re.S)
    return re.findall(r'href="([^"]+\.html)"', m.group(1)) if m else []
_data = (ROOT / "data.js").read_text(errors="ignore")
_nav = re.search(r'function navHTML.*?<div class="menu">(.*?)<a class="btn"', _data, flags=re.S)
_site_nav = re.findall(r'href="([^"]+\.html)"', _nav.group(1)) if _nav else []
if not _site_nav:
    problems.append("data.js navHTML menu links not parseable for nav check")
for rel in ["index.html", "en/index.html"]:
    links = _menu_links((ROOT / rel).read_text(errors="ignore"))
    if links != _site_nav:
        problems.append(f"homepage nav drift {rel}: {links} != site nav {_site_nav}")

# 4) P1-2 generator protection: existing hand-maintained en pages must
#    never be overwritten by generate_static.py / apply_en_static.py
#    without the explicit --force-en opt-in, and the hand-written
#    en/rules.html sections must still be present.
_gen = (ROOT / "tools/generate_static.py").read_text()
for marker in ["en_handmaintained_skipped", "--force-en"]:
    if marker not in _gen:
        problems.append(f"generate_static.py lost en protection marker {marker!r}")
_apply = (ROOT / "tools/apply_en_static.py").read_text()
if "--force-en" not in _apply:
    problems.append("apply_en_static.py lost --force-en guard")
_en_rules = (ROOT / "en/rules.html").read_text(errors="ignore")
for sentinel in ["Idea pool, priority-verification pin, pagination",
                 "Open ledger, consult before major changes, privacy tiers",
                 "Reviews need evidence, eight articles on joining"]:
    if sentinel not in _en_rules:
        problems.append(f"en/rules.html hand-written section missing: {sentinel!r}")

if problems:
    print(f"EN SYNC FAIL ({len(problems)})")
    for p in problems:
        print(" -", p)
    sys.exit(1)
print(f"EN SYNC OK zh={len(zh)} en={len(en)} version={sorted(versions)} "
      f"plain_terms={len(PLAIN_TERMS)} en_dict={len(en_dict)} "
      f"desc_jargon={len(DESC_JARGON)} "
      f"body_blacklist={len(BODY_BLACKLIST_EN)} "
      f"rules={rules_ver} tools={tools_ver}")
