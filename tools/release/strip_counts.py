#!/usr/bin/env python3
"""Remove the owner's personal saves counts from README.md, docs/ and the web page.

Run by docs/LAUNCH.md's history rewrite as a `git filter-branch --tree-filter`, once per commit,
from the root of that commit's files. It also runs fine on a normal checkout.
Exit code 0 always; the rewrite checks the result with `--check` afterwards.
"""
import re, sys, pathlib

# Numbers that only ever described the owner's own library.
PERSONAL = r"5,869|5,659|4,933|5,877|5,900|5,831|5,834|3,044|2,318|2,700|1,389|1,323"

RULES = [
    # README table rows: "| LinkedIn  | 3,044 | Day ... |" -> "| LinkedIn  | Day ... |"
    (r"(?m)^(\|[^|\n]+)\|\s*\**[\d,]+\**\s*(\|[^\n]*\|)\s*$", r"\1\2"),
    (r"(?m)^\|\s*Platform\s*\|\s*Saves\s*\|", "| Platform  |"),
    (r"(?m)^\|-+\|-+:\|", "|-----------|"),
    (r"(?m)^\|\s*\*\*Total\*\*\s*\|[^\n]*\n", ""),
    # Web page placeholder count
    (r'(<b id="total">)[\d,]+(</b>)', r"\1\2"),
    (r'(<span id="asof">)saves, collected [A-Z][a-z]{2} \d{1,2}, \d{4}(</span>)', r"\1saves\2"),
    # Collection notes in docs/OMNISAVE.md
    (r"stopped at 355, but the request kept going", "stops early, but the request keeps going"),
    (r"Three empty pages in a row after about 2,700 entries[^|]*?LinkedIn shows no total\.",
     "Three empty pages in a row can come before the true end, so a later pass through the full saved list may find older saves. LinkedIn shows no total."),
    (r"Medium reports 307 entries, but only 242 distinct stories:[^|]*?\|",
     "Medium's entry count can be higher than the number of distinct stories: some stories appear more than once, and removed stories leave empty entries. |"),
    (r"Site reported no more pages at 984\.", "Stops when the site reports no more pages."),
    (r"Site reported no more items at 1,389\.", "Stops when the site reports no more items."),
    (r"An empty page at 210 likes, on Dec 5\.", "Stops at an empty page."),
    (r"were empty on this account", "can be empty"),
    (r"and was stopped at 1,323 saves", "and had to be stopped"),
    (r"The library is about 5,900 saves and 19 MB",
     "A real library of about 6,000 saves holds about 19 MB"),
    (r"on a real 5,877-save library", "on a real library of about 6,000 saves"),
]

FILES = ["README.md", "docs/OMNISAVE.md", "docs/MCP.md", "apps/omnisave-web/index.html"]


def clean(text):
    for pat, rep in RULES:
        text = re.sub(pat, rep, text)
    return text


def main(argv):
    check = "--check" in argv
    bad = []
    for f in FILES:
        p = pathlib.Path(f)
        if not p.is_file():
            continue
        s = p.read_text(encoding="utf-8")
        if check:
            for m in re.finditer(PERSONAL, s):
                bad.append(f"{f}: {s[max(0, m.start()-40):m.end()+20]!r}")
            continue
        t = clean(s)
        if t != s:
            p.write_text(t, encoding="utf-8")
    if check and bad:
        print("\n".join(bad))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
