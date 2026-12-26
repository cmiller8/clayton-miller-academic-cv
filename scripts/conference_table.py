#!/usr/bin/env python3
"""Build the conference-service table of the polished CVs from sections/service.tex.

The full list under 'Conference Organizational Leadership and Technical/Scientific
Committees' in sections/service.tex stays the single source (cv-full prints it as is).
This script reads it and writes generated/conference_table.tex: one row per conference
series with its roles (each with its years) and the years served. The series name links
to the most recent event of that series that has a link (\\href) in the list. In the
Role(s) column each year links to that year's event (the first \\href of its item), so
years there are listed one by one rather than as ranges.

  * roles  = bold text containing Chair/Member/Reviewer/Organizer (TPC abbreviated)
  * year   = the event date ('Nov. 2024', 'November 15-16, 2017', ...)
  * series = SERIES below, matched against the group heading (nested lists) or the item

If you add a conference that matches no series, the script stops and tells you
which item it could not place: add a (regex, display name) pair to SERIES.

Usage: python3 scripts/conference_table.py
"""
import re
import sys
from collections import OrderedDict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "sections/service.tex"
OUT = ROOT / "generated/conference_table.tex"
START = r"\subsubsection*{Conference Organizational Leadership"
END = r"\subsubsection*{Journal Peer Reviewer}"

# (regex on heading/item text, display name) -- first match wins
SERIES = [
    (r"BALANCES", "ACM BALANCES Workshop (at BuildSys)"),
    (r"ACM DATA", "ACM DATA Workshop (at BuildSys/SenSys)"),
    (r"BuildSys", "ACM BuildSys"),
    (r"AMLIES|SAFE-Energy", "ACM AMLIES / SAFE-Energy Workshops (at e-Energy)"),
    (r"e-Energy", "ACM e-Energy"),
    (r"IBPSA|Building Simulation", "IBPSA Building Simulation conferences (BS, ASim, eSim, Australasia)"),
    (r"Indoor Air", "Indoor Air Conference"),
    (r"Smart Cities Conference|ISC2", "IEEE International Smart Cities Conference (ISC2)"),
    (r"Annex 79", "IEA EBC Annex 79 Expert Meeting and OB-22 Symposium"),
    (r"Healthy Buildings", "Healthy Buildings Europe"),
    (r"ACADIA", "ACADIA"),
    (r"SimAUD", "SimAUD"),
    (r"ICPADS", "IEEE ICPADS"),
    (r"I3CE", "ASCE I3CE"),
]
ROLE_WORDS = re.compile(r"Chair|Member|Reviewer|Organizer")
ABBREV = [("Technical Program Committee", "TPC"), ("Local Organizing Committee", "LOC")]
DATE = re.compile(r"(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.?\s+"
                  r"(?:\d{1,2}(?:-\d{1,2})?,\s*)?((?:19|20)\d\d)")


HREF = re.compile(r"\\href\{([^}]*)\}")


def first_url(text):
    m = HREF.search(text)
    return m.group(1) if m else None


def plain(t):
    t = re.sub(r"\\href\{[^}]*\}", "", t)
    return re.sub(r"\s+", " ", t)


def items():
    """Yield (context, text) for every conference entry (nested items carry their heading)."""
    block = SRC.read_text().split(START, 1)[1].split(END, 1)[0]
    block = "\n".join(l for l in block.split("\n") if not l.lstrip().startswith("%"))
    block = block.split("\n", 1)[1]  # drop rest of heading line
    depth, heading, cur = 0, None, None
    entries = []
    for tok in re.split(r"(\\begin\{itemize\}|\\end\{itemize\}|\\item\b)", block):
        if tok == r"\begin{itemize}":
            depth += 1
            if depth == 2:
                heading, cur = cur, None
        elif tok == r"\end{itemize}":
            if cur is not None:
                entries.append((heading if depth == 2 else None, cur))
                cur = None
            depth -= 1
            if depth == 1:
                heading = None
        elif tok == r"\item":
            if cur is not None:
                entries.append((heading if depth == 2 else None, cur))
            cur = ""
        elif cur is not None:
            cur += tok
    return [(h, plain(t), first_url(t)) for h, t in entries]


def roles_of(text):
    out = []
    for b in re.findall(r"\\textbf\{((?:[^{}]|\{[^{}]*\})*)\}", text):
        b = re.sub(r"[{}]", "", b).strip()
        if not ROLE_WORDS.search(b):
            continue
        b = re.sub(r"\s+for\s+.*", "", b)  # 'Track Chair for Resilient ...' -> 'Track Chair'
        parts = [x.strip() for x in b.split(" and ")]
        out += parts if all(ROLE_WORDS.search(x) for x in parts) else [b]
    m = re.search(r"Inaugural ([^,]*?) Co-Chair", text)  # role given in plain text
    if m:
        out.append(f"Inaugural {m.group(1).strip('{} ')} Co-Chair")
    for long, short in ABBREV:
        out = [r.replace(long, short) for r in out]
    return out


def series_of(heading, text):
    key = plain(heading) if heading else text
    for rx, name in SERIES:
        if re.search(rx, key):
            return name
    sys.exit(f"conference_table.py: no series for item\n  {text[:150]}\n"
             "Add a (regex, name) pair to SERIES in scripts/conference_table.py")


def linked_years(years):
    """'2019, 2021' with each year linked to its event page (dict year -> url or None)."""
    return ", ".join(rf"\href{{{years[y]}}}{{{y}}}" if years[y] else str(y) for y in sorted(years))


def span(years):
    ys = sorted(set(years))
    runs, out = [[ys[0], ys[0]]], []
    for y in ys[1:]:
        if y == runs[-1][1] + 1:
            runs[-1][1] = y
        else:
            runs.append([y, y])
    for a, b in runs:
        out.append(str(a) if a == b else f"{a}--{b}")
    return ", ".join(out)


def main():
    table = OrderedDict()
    links = {}  # series -> (year, url) of its most recent linked event
    for heading, text, url in items():
        year = DATE.search(text)
        if not year:
            sys.exit(f"conference_table.py: no event date in\n  {text[:150]}")
        year = int(year.group(1))
        roles = roles_of(text)
        if not roles:
            sys.exit(f"conference_table.py: no role (bold Chair/Member/Reviewer/Organizer) in\n  {text[:150]}")
        series = series_of(heading, text)
        row = table.setdefault(series, OrderedDict())
        if url and (series not in links or year > links[series][0]):
            links[series] = (year, url)
        for r in roles:
            ys = row.setdefault(r, {})
            if not ys.get(year):
                ys[year] = url
    # most recent series first; within a row, roles ordered by seniority (chairs first), then recency
    def rank(role):
        return (0 if "Chair" in role or "Organizer" in role else 1)
    rows = sorted(table.items(), key=lambda kv: -max(y for ys in kv[1].values() for y in ys))
    out = ["% generated by scripts/conference_table.py from sections/service.tex -- do not edit.",
           "% Edit the conference list in sections/service.tex and re-run the script.",
           r"{\footnotesize",
           r"\begin{tabularx}{\linewidth}{@{}>{\raggedright\arraybackslash}p{0.30\linewidth}"
           r">{\raggedright\arraybackslash}X>{\raggedright\arraybackslash}p{0.13\linewidth}@{}}",
           r"\toprule",
           r"\textbf{Conference series} & \textbf{Role(s)} & \textbf{Years}\\",
           r"\midrule"]
    for name, roles in rows:
        rs = sorted(roles.items(), key=lambda kv: (rank(kv[0]), -max(kv[1])))
        cell = "; ".join(f"{r} ({linked_years(ys)})" for r, ys in rs)
        allyears = [y for ys in roles.values() for y in ys]
        label = rf"\href{{{links[name][1]}}}{{{name}}}" if name in links else name
        out.append(f"{label} & {cell} & {span(allyears)}\\\\")
    out += [r"\bottomrule", r"\end{tabularx}",
            r"\par\smallskip\noindent TPC = Technical Program Committee; LOC = Local Organizing Committee.}", ""]
    OUT.write_text("\n".join(out))
    print(f"Wrote {OUT.relative_to(ROOT)}: {len(rows)} conference series")
    for name, roles in rows:
        print(f"  {name}: " + "; ".join(f"{r} ({span(ys)})" for r, ys in roles.items()))


if __name__ == "__main__":
    main()
