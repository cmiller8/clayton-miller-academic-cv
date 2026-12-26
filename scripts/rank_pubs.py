#!/usr/bin/env python3
"""Rank publications per subtheme for the polished CVs (cv-long / cv-short).

Steps
  1. Read pubs.bib (journal = @article, conference = @inproceedings are ranked;
     preprints, chapters and editorials are not).
  2. Citation counts -> data/citations.csv
       by DOI from OpenAlex, falling back to Crossref; entries without a DOI are
       matched on title in OpenAlex (source column says which was used).
       Fetched only with --fetch (or when data/citations.csv does not exist);
       otherwise the committed CSV is reused so builds are reproducible.
  3. Score = metric x role multiplier
       metric     = cited_by_count / max(1, current_year - pub_year + 1)
                    or, if data/scival_export.csv exists and has the DOI, its FWCI
       multiplier = 1.5 if Miller C is first, corresponding (*) or last author
       discount   = other_professor_discount (data/short_pubs.yml, e.g. 0.8) if the last
                    or a corresponding author other than Miller C is in other_professors
                    and Miller C is neither corresponding nor last author (switch:
                    discount_even_if_miller_corresponding_or_last)
  4. Per subtheme: pinned papers from data/short_pubs.yml first (in the given
     order), then by score; excluded papers are dropped.
     Long CV = top 10, short CV = first 5 of the same list; each subtheme list is
     then printed newest first (ties within a year keep their rank order).
  5. Writes data/ranked_pubs.csv, generated/pubs_long.tex, generated/pubs_short.tex
     and prints the top-10 table.

Usage
  python3 scripts/rank_pubs.py --fetch     # yearly: refresh citations, then rank
  python3 scripts/rank_pubs.py             # re-rank from committed citations.csv
  options: --year 2027 (current year for the age term), --top-long 10, --top-short 5
"""
import argparse
import csv
import datetime as dt
import difflib
import json
import re
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
BIB = ROOT / "pubs.bib"
CIT = ROOT / "data/citations.csv"
SCIVAL = ROOT / "data/scival_export.csv"
PINS = ROOT / "data/short_pubs.yml"
THEMES = ROOT / "data/themes.yml"
RANKED = ROOT / "data/ranked_pubs.csv"
GEN = ROOT / "generated"
MAILTO = "cmiller@smu.edu.sg"
RANKED_TYPES = {"article": "journal", "inproceedings": "conference"}


# ----------------------------------------------------------------------------- bib
def parse_bib(path=BIB):
    """Minimal parser for the one-field-per-line format used in pubs.bib."""
    entries = []
    for m in re.finditer(r"^@(\w+)\{([^,]+),\n(.*?)\n\}", Path(path).read_text(), flags=re.M | re.S):
        e = {"type": m.group(1).lower(), "key": m.group(2).strip()}
        for fm in re.finditer(r"^\s*([\w+]+)\s*=\s*\{(.*)\},?\s*$", m.group(3), flags=re.M):
            e[fm.group(1).lower()] = fm.group(2)
        # "Zhang, W and van Ameijde, J" -> ["Zhang W", "van Ameijde J"] (the form used in data/*.yml)
        e["names"] = [re.sub(r"[{}]", "", n).replace(", ", " ")
                      for n in re.split(r"\s+and\s+", e.get("author", "")) if n.strip()]
        ann = {}
        for part in e.get("author+an", "").split(";"):
            if "=" in part:
                i, tags = part.split("=", 1)
                ann[int(i)] = tags.replace(",", " ").split()
        for i, nm in enumerate(e["names"], 1):  # Miller C is matched by name (bold in the preamble)
            if nm == "Miller C":
                ann.setdefault(i, []).append("me")
        e["ann"] = ann
        kw = [k.strip() for k in e.get("keywords", "").split(",") if k.strip()]
        e["theme"] = next((k for k in kw if re.fullmatch(r"[AB]", k)), "")
        e["subtheme"] = next((k for k in kw if re.fullmatch(r"[AB]\d", k)), "")
        entries.append(e)
    return entries


def my_role(e):
    n = len(e["names"])
    me = [i for i, t in e["ann"].items() if "me" in t]
    if not me:
        return ""
    i = me[0]
    roles = []
    if i == 1:
        roles.append("first")
    if "corresponding" in e["ann"][i]:
        roles.append("corresponding")
    if i == n and n > 1:
        roles.append("last")
    return "+".join(roles)


def other_prof(e, profs, own_too=False):
    """Name of another professor who is last or corresponding author, else ''.
    Unless own_too, papers where Miller C is corresponding or last author are never discounted."""
    n = len(e["names"])
    role = my_role(e)
    if not own_too and ("corresponding" in role or "last" in role):
        return ""
    for i, nm in enumerate(e["names"], 1):
        tags = e["ann"].get(i, [])
        if "me" in tags:
            continue
        if (i == n or "corresponding" in tags) and nm in profs:
            return nm
    return ""


def plain(s):
    s = re.sub(r"\\texttt\{(.*?)\}", r"\1", s)
    s = re.sub(r"\\[a-zA-Z]+\s*", "", s)
    return re.sub(r"[{}]", "", s)


# ----------------------------------------------------------------------------- citations
def get_json(url):
    req = urllib.request.Request(url, headers={"User-Agent": f"cv-rank/1.0 (mailto:{MAILTO})"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def openalex_doi(doi):
    d = get_json(f"https://api.openalex.org/works/https://doi.org/{urllib.parse.quote(doi)}?mailto={MAILTO}")
    return d.get("cited_by_count"), d.get("publication_year")


def crossref_doi(doi):
    d = get_json(f"https://api.crossref.org/works/{urllib.parse.quote(doi)}?mailto={MAILTO}")["message"]
    yr = (d.get("issued", {}).get("date-parts") or [[None]])[0][0]
    return d.get("is-referenced-by-count"), yr


def openalex_title(title, year):
    q = urllib.parse.quote(re.sub(r"[^\w\s-]", " ", title)[:200])
    d = get_json(f"https://api.openalex.org/works?search={q}&per-page=5&mailto={MAILTO}")
    best, best_r = None, 0.0
    for w in d.get("results", []):
        r = difflib.SequenceMatcher(None, title.lower(), (w.get("title") or "").lower()).ratio()
        if r > best_r and (not year or not w.get("publication_year") or abs(int(year) - w["publication_year"]) <= 2):
            best, best_r = w, r
    if best and best_r >= 0.9:
        doi = (best.get("doi") or "").replace("https://doi.org/", "")
        return best.get("cited_by_count"), best.get("publication_year"), doi
    return None, None, ""


def fetch_citations(entries, old):
    today = dt.date.today().isoformat()
    rows = []
    for e in entries:
        doi, title, year = e.get("doi", ""), plain(e.get("title", "")), e.get("year", "")
        cites, src, oa_year = None, "", None
        try:
            if doi:
                try:
                    cites, oa_year = openalex_doi(doi)
                    src = "openalex"
                except Exception:
                    cites, oa_year = crossref_doi(doi)
                    src = "crossref"
            else:
                cites, oa_year, found = openalex_title(title, year)
                src = f"openalex-title:{found}" if cites is not None else ""
        except Exception as ex:  # keep the previous value if the lookup fails
            print(f"  ! {e['key']}: {ex}", file=sys.stderr)
        if cites is None and e["key"] in old:
            r = dict(old[e["key"]])
            r["source"] = (r.get("source") or "") + " (stale)"
            rows.append(r)
            continue
        rows.append({"doi": doi, "title": title, "year": year,
                     "cited_by_count": "" if cites is None else cites, "fetch_date": today,
                     "key": e["key"], "source": src or "not found",
                     "source_year": oa_year or ""})
        time.sleep(0.12)
    return rows


def write_citations(rows):
    cols = ["doi", "title", "year", "cited_by_count", "fetch_date", "key", "source", "source_year"]
    with open(CIT, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        w.writerows(rows)


def read_citations():
    if not CIT.exists():
        return {}
    return {r["key"]: r for r in csv.DictReader(open(CIT))}


def read_scival():
    """DOI -> FWCI from a SciVal export (columns 'DOI' and 'Field-Weighted Citation Impact' or 'FWCI')."""
    if not SCIVAL.exists():
        return {}
    text = SCIVAL.read_text(encoding="utf-8-sig").splitlines()
    start = next((i for i, l in enumerate(text) if "DOI" in l and ("FWCI" in l or "Field-Weighted" in l)), None)
    if start is None:
        print("  ! data/scival_export.csv has no DOI/FWCI header; ignored", file=sys.stderr)
        return {}
    out = {}
    for r in csv.DictReader(text[start:]):
        doi = (r.get("DOI") or "").strip().lower()
        val = r.get("Field-Weighted Citation Impact") or r.get("FWCI") or ""
        try:
            out[doi] = float(val)
        except ValueError:
            pass
    return out


# ----------------------------------------------------------------------------- ranking
def rank(entries, cits, fwci, year, pins, excluded, profs=(), discount=1.0, own_too=False):
    scored = []
    for e in entries:
        if e["type"] not in RANKED_TYPES or not e["subtheme"]:
            continue
        c = cits.get(e["key"], {})
        cites = int(c["cited_by_count"]) if str(c.get("cited_by_count", "")).isdigit() else 0
        py = int(e.get("year") or year)
        age = max(1, year - py + 1)
        doi = e.get("doi", "").lower()
        if doi and doi in fwci:
            metric, basis = fwci[doi], "FWCI"
        else:
            metric, basis = cites / age, "cites/yr"
        role = my_role(e)
        mult = 1.5 if role else 1.0
        prof = other_prof(e, profs, own_too)
        disc = discount if prof else 1.0
        scored.append({**e, "cites": cites, "age": age, "metric": metric, "basis": basis,
                       "role": role, "mult": mult, "other_prof": prof, "disc": disc,
                       "score": metric * mult * disc,
                       "pinned": e["key"] in pins, "excluded": e["key"] in excluded})
    by_sub = {}
    for s in scored:
        by_sub.setdefault(s["subtheme"], []).append(s)
    for sub, lst in by_sub.items():
        pinned = sorted([s for s in lst if s["pinned"] and not s["excluded"]], key=lambda s: pins.index(s["key"]))
        rest = sorted([s for s in lst if not s["pinned"] and not s["excluded"]],
                      key=lambda s: (-s["score"], -int(s["year"]), s["key"]))
        ordered = pinned + rest
        for i, s in enumerate(ordered, 1):
            s["rank"] = i
        for s in lst:
            s.setdefault("rank", "")
        by_sub[sub] = ordered + [s for s in lst if s["excluded"]]
    return by_sub


# ----------------------------------------------------------------------------- output
def tex_list(by_sub, themes, n, scholar):
    out = [f"% Generated by scripts/rank_pubs.py on {dt.date.today().isoformat()} -- do not edit by hand.",
           "% Edit pubs.bib, data/themes.yml or data/short_pubs.yml and re-run the script.", ""]
    for t, tdef in themes.items():
        out.append(f"\\cvtheme{{{t}}}{{{tdef['name']}}}")
        for sub, sdef in tdef["subthemes"].items():
            lst = [s for s in by_sub.get(sub, []) if s["rank"]][:n]
            if not lst:
                continue
            out.append(f"\\cvsubtheme{{{sub}}}{{{sdef['name']}}}{{{sdef['description']}}}")
            out.append("\\begin{cvrankedpubs}")
            # the ranking picks the papers; they are printed newest first (rank breaks ties within a year)
            lst = sorted(lst, key=lambda s: (-int(s["year"]), s["rank"]))
            out += [f"  \\item \\fullcite{{{s['key']}}}" for s in lst]
            out.append("\\end{cvrankedpubs}")
        out.append("")
    out.append(f"\\cvsetscholarurl{{{scholar}}}")
    return "\n".join(out) + "\n"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--fetch", action="store_true", help="refresh data/citations.csv from OpenAlex/Crossref")
    ap.add_argument("--year", type=int, default=dt.date.today().year)
    ap.add_argument("--top-long", type=int, default=10)
    ap.add_argument("--top-short", type=int, default=5)
    a = ap.parse_args()

    entries = parse_bib()
    cfg = yaml.safe_load(open(THEMES))
    themes = cfg["themes"]
    pinscfg = yaml.safe_load(open(PINS)) or {}
    pins, excluded = list(pinscfg.get("pinned") or []), set(pinscfg.get("excluded") or [])
    profs = set(pinscfg.get("other_professors") or [])
    discount = float(pinscfg.get("other_professor_discount", 1.0))
    own_too = bool(pinscfg.get("discount_even_if_miller_corresponding_or_last", False))
    keys = {e["key"] for e in entries}
    for k in pins + list(excluded):
        if k not in keys:
            sys.exit(f"data/short_pubs.yml: unknown key {k}")

    old = read_citations()
    if a.fetch or not CIT.exists():
        print(f"Fetching citation counts for {len(entries)} entries ...")
        write_citations(fetch_citations(entries, old))
    cits = read_citations()
    fwci = read_scival()
    by_sub = rank(entries, cits, fwci, a.year, pins, excluded, profs, discount, own_too)

    # ranked_pubs.csv: every ranked candidate
    cols = ["subtheme", "rank", "in_long", "in_short", "key", "type", "year", "cites", "age", "basis",
            "metric", "role", "mult", "other_prof", "disc", "score", "pinned", "excluded", "title"]
    with open(RANKED, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        for sub in sorted(by_sub):
            for s in by_sub[sub]:
                w.writerow({**s, "type": RANKED_TYPES[s["type"]], "title": plain(s["title"]),
                            "metric": round(s["metric"], 2), "score": round(s["score"], 2),
                            "in_long": bool(s["rank"]) and s["rank"] <= a.top_long,
                            "in_short": bool(s["rank"]) and s["rank"] <= a.top_short})

    GEN.mkdir(exist_ok=True)
    (GEN / "pubs_long.tex").write_text(tex_list(by_sub, themes, a.top_long, cfg["google_scholar_url"]))
    (GEN / "pubs_short.tex").write_text(tex_list(by_sub, themes, a.top_short, cfg["google_scholar_url"]))

    # report
    unassigned = [e["key"] for e in entries if e["type"] in RANKED_TYPES and not e["subtheme"]]
    print("Excluded:", ", ".join(sorted(excluded)) or "none")
    for t, tdef in themes.items():
        for sub, sdef in tdef["subthemes"].items():
            lst = [s for s in by_sub.get(sub, []) if s["rank"]]
            print(f"\n{sub} {sdef['name']}  ({len(lst)} ranked candidates)")
            for s in lst[: a.top_long]:
                flag = "P" if s["pinned"] else ("S" if s["rank"] <= a.top_short else " ")
                print(f"  {s['rank']:>2}{flag} {s['score']:6.2f} = {s['metric']:5.2f} {s['basis']} x{s['mult']:.1f} x{s['disc']:.1f}"
                      f"  ({s['cites']} cites, {s['year']})  {s['names'][0]}: {plain(s['title'])[:70]}")
    print(f"\nNot ranked (no subtheme): {', '.join(unassigned) or 'none'}")
    print(f"Wrote {RANKED.relative_to(ROOT)}, generated/pubs_long.tex, generated/pubs_short.tex")


if __name__ == "__main__":
    main()
