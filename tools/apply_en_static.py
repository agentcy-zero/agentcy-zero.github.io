#!/usr/bin/env python3
"""Repair en/**/*.html in place: link rules + hreflang/og hygiene.
Idempotent (second run changes 0 files).

Default is link repair only (fix_en_links): page links stay inside /en/,
root assets keep their ../, no az-lang localStorage injection (language
follows the URL; see i18n.js).

--translate additionally re-runs the build-time EN dictionary pass.
Opt-in because that pass is NOT idempotent on already-mirrored pages:
its substring replacement mangles still-untranslated zh strings
(observed 2026-12-31: en/agent.html weekly-report copy). Fresh pages
get translation from generate_static.py mirror() instead."""
import glob, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from generate_static import translate_html, fix_en_links, ROOT

def main():
    translate = "--translate" in sys.argv
    if translate and "--force-en" not in sys.argv:
        # P1-2: re-translating hand-maintained en pages mangles them;
        # same destructive opt-in as generate_static.py --force-en.
        print("refusing --translate over hand-maintained en pages; "
              "add --force-en if you really mean it")
        return 2
    changed = 0
    for f in sorted(glob.glob(os.path.join(ROOT, "en", "**", "*.html"), recursive=True)):
        s = open(f).read()
        orig = s
        # dedupe hreflang: keep first occurrence of each hreflang value
        seen = set()
        def dedupe(m):
            lang = m.group(1)
            if lang in seen:
                return ""
            seen.add(lang)
            return m.group(0)
        s = re.sub(r'<link rel="alternate" hreflang="([^"]*)" href="[^"]*">', dedupe, s)
        if 'property="og:locale"' not in s:
            s = s.replace('<meta property="og:type"',
                          '<meta property="og:locale" content="en_US"><meta property="og:type"', 1)
        depth = os.path.relpath(f, ROOT).count(os.sep)  # en/x.html=1, en/archive/x.html=2
        s = fix_en_links(s, depth)
        if translate:
            s = translate_html(s)
        if s != orig:
            open(f, "w").write(s)
            changed += 1
    print(f"en files changed: {changed}")

if __name__ == "__main__":
    sys.exit(main() or 0)
