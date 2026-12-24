r"""One-off migration (Dec 2026): extract publication items from the legacy CV.tex
into pubs.bib. Kept for provenance; pubs.bib is now the source of truth.

Each entry stores:
  author      literal names ({Zhang W} and ...) exactly as printed in the CV
  author+an   biblatex annotations: 'me' (bold Miller C) and 'corresponding' (*)
  title       title exactly as printed (inside \emph{})
  venue       venue/publication string exactly as printed (custom field, cvdata.dbx)
  url         link exactly as printed; doi extracted when the link is a DOI
  year        publication year (for ranking/filters)
  annotation  hidden % comment that followed the item in CV.tex (never printed)
  keywords    main theme + subtheme (added in a later step)
"""
import json, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "CV.tex"
SECS = {
    "journal": ("Peer-reviewed Publications in International Journals", "article"),
    "conference": ("Peer-reviewed Publications in International Conferences", "inproceedings"),
    "preprint": ("Preprints and Manuscripts Under Review", "unpublished"),
    "chapter": ("Book Chapters", "incollection"),
    "editorial": ("Editorials", "misc"),
}

# Entries whose printed venue carries no year (checked against the DOI landing page)
YEAR_OVERRIDES = {"Longitudinal evaluation of office work pe": "2026"}

def section_items(lines, title):
    i = next(k for k, l in enumerate(lines) if l.startswith("\\subsubsection*{" + title))
    while not lines[i].startswith("\\begin{etaremune}"):
        i += 1
    items, cur = [], None
    i += 1
    while not lines[i].startswith("\\end{etaremune}"):
        l = lines[i]
        if l.lstrip().startswith("%"):
            i += 1
            continue
        if re.match(r"\s*\\item", l):
            if cur is not None:
                items.append(cur.strip())
            cur = re.sub(r"^\s*\\item\s*", "", l)
        elif cur is not None:
            cur += " " + l.strip()
        i += 1
    if cur is not None:
        items.append(cur.strip())
    return items

ITEM = re.compile(r"^(?P<authors>.+?)\.?\s*\\emph\{(?P<title>.+?)\}\.?\s*(?P<venue>.*?)\s*"
                  r"(?P<url>\\url\{[^}]*\})?\s*(?P<cmt>%.*)?$")

def parse_item(body):
    """authors. \\emph{title}[.] venue \\url{...}  -- brace-matched title."""
    i = body.find("\\emph{")
    if i < 0:
        return None
    j, depth = i + 6, 1
    while depth:
        depth += {"{": 1, "}": -1}.get(body[j], 0)
        j += 1
    rest = body[j:].lstrip(".").strip()
    um = re.search(r"\\url\{([^}]*)\}\s*$", rest)
    url = None
    if um:
        url, rest = um.group(0), rest[:um.start()].strip()
    return {"authors": body[:i].strip(), "title": body[i + 6:j - 1].strip(), "venue": rest, "url": url}

def split_comment(s):
    # split at first unescaped %
    m = re.search(r"(?<!\\)%", s)
    return (s[:m.start()].rstrip(), s[m.start() + 1:].strip()) if m else (s, "")

def parse_authors(a):
    a = a.strip().rstrip(".")
    toks = [t.strip() for t in a.split(", ")]
    names = []
    for t in toks:
        if names and re.fullmatch(r"[A-Z]{1,3}", t):   # 'Mast, M' typo -> keep literally
            names[-1] = names[-1] + ", " + t
        else:
            names.append(t)
    out = []
    for n in names:
        me = False
        m = re.fullmatch(r"\\textbf\{(.+)\}", n)
        if m:
            me, n = True, m.group(1)
        corr = n.endswith("*")
        n = n.rstrip("*")
        if me and n == "Miller C.":   # 'Miller C.' typo in one legacy entry
            n = "Miller C"
        out.append((n, me, corr))
    return out

def key_for(names, year, title, used):
    fam = re.sub(r"[^A-Za-z]", "", names[0][0].split(" ")[0]) or "Anon"
    words = [w for w in re.findall(r"[A-Za-z]+", re.sub(r"\\[a-z]+", "", title)) if len(w) > 3]
    stop = {"with", "from", "using", "towards", "toward", "based", "what", "that", "into", "their", "this", "data"}
    w = next((w.lower() for w in words if w.lower() not in stop), "x")
    k = f"{fam}{year}-{w}"
    base, n = k, 2
    while k in used:
        k = f"{base}{n}"; n += 1
    used.add(k)
    return k

def main():
    lines = SRC.read_text().split("\n")
    used, entries, issues = set(), [], []
    for sec, (title, etype) in SECS.items():
        for idx, raw in enumerate(section_items(lines, title)):
            body, cmt = split_comment(raw)
            m = parse_item(body)
            if not m:
                issues.append(("NOMATCH", sec, raw)); continue
            names = parse_authors(m["authors"])
            url = m["url"][5:-1] if m["url"] else ""
            venue = m["venue"].strip()
            years = re.findall(r"(?<!\d)(?:19|20)\d\d(?!\d)", venue) or re.findall(r"(?<![\d.])(?:19|20)\d\d(?![\d])", url)
            years = [y for y in years if int(y) <= 2026]        # e.g. 'J Phys Conf Ser. 2021;2042'
            year = max(years) if years else next((v for k, v in YEAR_OVERRIDES.items() if m["title"].startswith(k)), "????")
            doi = ""
            dm = re.search(r"(10\.\d{4,9}/[^\s}]+)", url)
            if dm and "doi" in url:
                doi = dm.group(1)
            key = key_for(names, year, m["title"], used)
            entries.append(dict(key=key, type=etype, sec=sec, order=idx, names=names, title=m["title"],
                                venue=venue, url=url, doi=doi, year=year, comment=cmt, raw=raw))
    json.dump(entries, open(ROOT / "scripts/migration/entries.json", "w"), indent=1, ensure_ascii=False)
    for i in issues:
        print(*i, sep=" | ")
    print("entries:", len(entries))

if __name__ == "__main__":
    main()


# ---------------------------------------------------------------- writer
SEC_HEADERS = {
    "journal": "Peer-reviewed journal articles (@article)",
    "conference": "Peer-reviewed conference papers (@inproceedings)",
    "preprint": "Preprints and manuscripts under review (@unpublished)",
    "chapter": "Book chapters (@incollection)",
    "editorial": "Editorials (@misc, entrysubtype = editorial)",
}

def render_original(e):
    """Rebuild the legacy CV string from the bib fields (round-trip test)."""
    parts = []
    for n, me, corr in e["names"]:
        s = n + ("*" if corr else "")
        parts.append(r"\textbf{" + s + "}" if me else s)
    end = "" if e["title"][-1] in "?!." else "."
    s = ", ".join(parts) + r". \emph{" + e["title"] + "}" + end + " " + e["venue"]
    if e["url"]:
        s += r" \url{" + e["url"] + "}"
    return s

def bib_entry(e, keywords=""):
    ann = []
    for i, (n, me, corr) in enumerate(e["names"], 1):
        tags = (["me"] if me else []) + (["corresponding"] if corr else [])
        if tags:
            ann.append(f"{i}=" + " ".join(tags))
    f = [("author", " and ".join("{" + n + "}" for n, _, _ in e["names"])),
         ("author+an", "; ".join(ann)),
         ("title", e["title"]), ("venue", e["venue"]), ("year", e["year"])]
    if e["doi"]:
        f.append(("doi", e["doi"]))
    if e["url"]:
        f.append(("url", e["url"]))
    if e["type"] == "misc":
        f.append(("entrysubtype", "editorial"))
    f.append(("keywords", keywords))
    if e["comment"]:
        f.append(("annotation", e["comment"]))
    body = ",\n".join(f"  {k:<12}= {{{v}}}" for k, v in f if v != "" or k == "keywords")
    return f"@{e['type']}{{{e['key']},\n{body}\n}}\n"

def write_bib(entries, themes, path):
    out = ["% pubs.bib -- single source of truth for all publications in cv-full/long/short.",
           "% Order WITHIN each block = order printed in cv-full (newest first). Add new papers at",
           "% the TOP of their block. See README.md > 'Updating the CV' for the field conventions.", ""]
    for sec in SEC_HEADERS:
        out.append("%" + "=" * 78 + "\n% " + SEC_HEADERS[sec] + "\n%" + "=" * 78 + "\n")
        for e in entries:
            if e["sec"] == sec:
                out.append(bib_entry(e, themes.get(e["key"], "")))
    Path(path).write_text("\n".join(out))


def build_bib():
    import csv
    entries = json.load(open(ROOT / "scripts/migration/entries.json"))
    themes = {}
    for r in csv.DictReader(open(ROOT / "scripts/migration/theme_assignments.csv")):
        if r["theme"]:
            themes[r["key"]] = f"{r['theme']}, {r['subtheme']}"
        elif r["subtheme"] == "UNASSIGNED":
            themes[r["key"]] = "unassigned"
    write_bib(entries, themes, ROOT / "pubs.bib")

if __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] == "bib":
    build_bib()
