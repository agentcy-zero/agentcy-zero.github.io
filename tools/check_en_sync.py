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
matches the pages. Run before every site push:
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
