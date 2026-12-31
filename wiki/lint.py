"""Check the wiki after a change: python wiki/lint.py (from the repo root, or pass the root). Exit 1 on an error.

Checks: every page is linked from index.md and CLAUDE.md's page list; every index link resolves; every index entry's
name is on its page; CLAUDE.md under 25 KB; no page over 40 KB (warning); log lines dated and naming a real page."""
import os, re, sys

root = sys.argv[1] if len(sys.argv) > 1 else os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
W = os.path.join(root, "wiki")
err, warn = [], []
pages = sorted(f[:-3] for f in os.listdir(W) if f.endswith(".md") and f not in ("index.md", "log.md"))
idx = open(os.path.join(W, "index.md"), encoding="utf-8").read()
cm = open(os.path.join(root, "CLAUDE.md"), encoding="utf-8").read()

links = set(re.findall(r"\]\(([a-z0-9-]+)\.md\)", idx))
for p in pages:
    if p not in links:
        err.append(f"index.md does not link {p}.md")
    if f"wiki/{p}.md" not in cm:
        err.append(f"CLAUDE.md page list does not name wiki/{p}.md")
for l in links - set(pages) - {"index", "log"}:
    err.append(f"index.md links {l}.md, which does not exist")

texts = {p: open(os.path.join(W, p + ".md"), encoding="utf-8").read() for p in pages}
cur = None
for line in idx.splitlines():
    m = re.match(r"## \[.*?\]\(([a-z0-9-]+)\.md\)", line)
    if m:
        cur = m.group(1)
        continue
    m = re.match(r"- (?:20\d\d-\d\d-\d\d|undated) · \*\*(.+?)\*\*", line)
    if m and cur in texts:
        name = m.group(1)
        if name not in texts[cur]:
            err.append(f"index entry '{name[:60]}' not found on {cur}.md")

kb = len(cm.encode("utf-8")) / 1024
if kb > 25:
    err.append(f"CLAUDE.md is {kb:.1f} KB (keep it under 25 KB; history goes in wiki/)")
for p, t in texts.items():
    if len(t.encode("utf-8")) > 40 * 1024:
        warn.append(f"{p}.md is {len(t.encode('utf-8')) / 1024:.1f} KB (over 40 KB: split it)")

for i, line in enumerate(open(os.path.join(W, "log.md"), encoding="utf-8").read().splitlines(), 1):
    if line.startswith("## "):
        m = re.match(r"## \[(20\d\d-\d\d-\d\d|undated)\] ([a-z0-9-]+) \| \S", line)
        if not m:
            err.append(f"log.md line {i} is not '## [YYYY-MM-DD] page | what changed'")
        elif m.group(2) not in pages and m.group(2) != "wiki":
            err.append(f"log.md line {i} names page '{m.group(2)}', which does not exist")

for w in warn:
    print("warning:", w)
for e in err:
    print("error:", e)
print(f"wiki: {len(pages)} pages, CLAUDE.md {kb:.1f} KB, {len(err)} errors, {len(warn)} warnings")
sys.exit(1 if err else 0)
