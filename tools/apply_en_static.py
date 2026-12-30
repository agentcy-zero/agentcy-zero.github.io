#!/usr/bin/env python3
"""Apply build-time EN static translation to existing en/**/*.html in place.
Idempotent. Same transform generate_static.py mirror() uses for fresh pages."""
import glob, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from generate_static import translate_html, ROOT

def main():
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
        s = translate_html(s)
        if s != orig:
            open(f, "w").write(s)
            changed += 1
    print(f"en files changed: {changed}")

if __name__ == "__main__":
    main()
