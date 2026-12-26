#!/usr/bin/env python3
r"""Check every rendered author list against the ORIGINAL CV.tex (before the restructuring).

Source of truth: CV.tex at commit f74a6f5, the last single-file CV before the restructuring
(git show f74a6f5:CV.tex); if git or the commit is unavailable, the frozen copy
legacy/CV_2026-12.tex (same publication lists) is used.

For every publication of the original CV the script finds the entry in the compiled PDFs
(by its title) and reads the printed author list together with the font of every glyph:

  cv-full   (a) Miller C is bold, nobody else is
            (b) the * is on exactly the same people as in the original
            (c) the author order is identical (full list, no truncation)
  cv-long / cv-short (truncated lists, only the papers they print)
            the same three checks on the names that are shown, plus: the shown names keep the
            original order, Miller C and every starred author are shown, and a gap is marked
            with "..." or "et al"

Names are compared without spaces, hyphens and accents ("Mast, M" in the original = "Mast M").
Exit code 1 if any mismatch is found.

Usage:  python3 scripts/check_authors.py            (after building the three PDFs)
"""
import re
import subprocess
import sys
import unicodedata
from pathlib import Path

import fitz  # pymupdf

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts/migration"))
from cvtex_to_bib import parse_authors, parse_item, section_items, split_comment  # noqa: E402

SECTIONS = ["Peer-reviewed Publications in International Journals",
            "Peer-reviewed Publications in International Conferences",
            "Preprints and Manuscripts Under Review", "Book Chapters", "Editorials"]
PDFS = ["cv-full.pdf", "cv-long.pdf", "cv-short.pdf"]
ME = "millerc"
ORIGINAL = "f74a6f5"  # last commit with the single-file CV.tex (Content update for 2026 annual review)


def original_cv():
    try:
        return subprocess.run(["git", "show", f"{ORIGINAL}:CV.tex"], cwd=ROOT, capture_output=True, text=True,
                              check=True).stdout, f"{ORIGINAL}:CV.tex"
    except (subprocess.CalledProcessError, FileNotFoundError):
        return (ROOT / "legacy/CV_2026-12.tex").read_text(), "legacy/CV_2026-12.tex"


def norm(s):
    s = unicodedata.normalize("NFKD", s)
    return re.sub(r"[^a-z0-9]", "", s.lower())


def plain_title(t):
    t = re.sub(r"\\(texttt|textbf|emph|textit)\{([^}]*)\}", r"\2", t)
    t = re.sub(r"\\[a-zA-Z]+\s*", "", t)
    return t.replace("{", "").replace("}", "").replace("--", "–")


def original_entries():
    tex, src = original_cv()
    lines = tex.split("\n")
    out = []
    for sec in SECTIONS:
        for raw in section_items(lines, sec):
            body, _ = split_comment(raw)
            m = parse_item(body)
            names = parse_authors(m["authors"])
            out.append(dict(section=sec, title=plain_title(m["title"]),
                            names=[(n, me, corr) for n, me, corr in names]))
    return out, src


def pdf_stream(path):
    """Characters of the publication part of the PDF with a bold flag, lines joined by spaces."""
    doc = fitz.open(path)
    chars, bold = [], []
    for page in doc:
        for b in page.get_text("rawdict")["blocks"]:
            for ln in b.get("lines", []):
                for sp in ln["spans"]:
                    isb = "BX" in sp["font"] or "Bold" in sp["font"]
                    for ch in sp["chars"]:
                        chars.append(ch["c"])
                        bold.append(isb)
                chars.append("\n")
                bold.append(False)
    text = "".join(chars)
    m = re.search(r"\nResearch\n", text)  # the "Research" section heading (its own line)
    start = m.end() if m else 0
    end = text.find("Research Funding", start)
    return text[start:end].replace("\n", " "), bold[start:end]


def title_positions(text, title):
    """Start indices (in text) of every occurrence of the normalized title."""
    key = norm(title)[:60]
    idx, buf = [], []
    for i, c in enumerate(text):
        for ch in norm(c):
            buf.append(ch)
            idx.append(i)
    flat = "".join(buf)
    return [idx[m.start()] for m in re.finditer(re.escape(key), flat)]


ITEM_START = re.compile(r"(?<!\S)(?:\d{1,3}\.|•)\s*(?=[A-ZÀ-ÖØ-Þ])")


def rendered_authors(text, bold, tstart):
    """Author run between the item label (number or bullet) and the title."""
    off = max(0, tstart - 2500)
    seg = text[off:tstart]
    starts = list(ITEM_START.finditer(seg))
    if not starts:
        return None
    a = starts[-1].end()
    run = seg[a:].rstrip()
    run_b = bold[off + a: off + a + len(run)]
    if run.endswith("."):
        run, run_b = run[:-1], run_b[:-1]
    # end-of-line hyphenation inside names ("Mosteiro- Romero")
    keep = [i for i in range(len(run)) if not (run[i] == " " and i > 0 and run[i - 1] == "-")]
    run, run_b = "".join(run[i] for i in keep), [run_b[i] for i in keep]
    names, cur, curb = [], "", []
    i = 0
    while i < len(run):
        if run[i] == "," and run[i + 1:i + 2] == " ":
            names.append((cur.strip(), curb))
            cur, curb = "", []
            i += 2
            continue
        cur += run[i]
        curb.append(run_b[i])
        i += 1
    names.append((cur.strip(), curb))
    out = []
    for n, b in names:
        if norm(n) in ("", "etal"):  # "\ldots" gap or "et al"
            out.append(("…", False, False))
            continue
        letters = [bb for ch, bb in zip(n, b) if ch.isalpha()]
        out.append((n.rstrip("*").strip(), bool(letters) and all(letters), n.endswith("*")))
    return out


def check_pdf(path, entries, full):
    text, bold = pdf_stream(ROOT / path)
    problems, n_checked = [], 0
    seen = {}
    for e in entries:
        # entries sharing a title (two editorials) are matched in order of appearance
        k = norm(e["title"])[:60]
        pos = title_positions(text, e["title"])
        dup = [x for x in entries if norm(x["title"])[:60] == k]
        i = seen.get(k, 0)
        seen[k] = i + 1
        t = pos[i] if len(pos) == len(dup) else (pos[-1] if pos and len(dup) == 1 else -1)
        if t < 0:
            if full:
                problems.append(f"{e['title'][:60]}: not found in {path}")
            continue
        got = rendered_authors(text, bold, t)
        if got is None:
            problems.append(f"{e['title'][:60]}: author list not found")
            continue
        n_checked += 1
        exp = [(norm(n), corr) for n, _, corr in e["names"]]
        shown = [(norm(n), b, c) for n, b, c in got if n != "…"]
        gaps = sum(1 for n, _, _ in got if n == "…")
        label = f"{e['title'][:55]}..."
        # (a) bold: Miller C bold, nobody else
        for n, b, _ in shown:
            if n == ME and not b:
                problems.append(f"{label} Miller C not bold")
            if n != ME and b:
                problems.append(f"{label} '{n}' bold")
        # (b) stars on the same people
        star_exp = {n for n, c in exp if c}
        star_got = {n for n, _, c in shown if c}
        if star_exp != star_got:
            problems.append(f"{label} * on {sorted(star_got)} but original has {sorted(star_exp)}")
        # (c) order
        exp_names = [n for n, _ in exp]
        got_names = [n for n, _, _ in shown]
        if full or gaps == 0:
            if got_names != exp_names:
                problems.append(f"{label} order/names differ:\n      original {exp_names}\n      printed  {got_names}")
        else:
            it = iter(exp_names)
            if not all(any(n == x for x in it) for n in got_names):
                problems.append(f"{label} shown names out of order: {got_names}")
            missing = ({ME} | star_exp) - set(got_names)
            if ME in exp_names and missing:
                problems.append(f"{label} truncated list hides {sorted(missing)}")
            if len(got_names) < len(exp_names) and gaps == 0:
                problems.append(f"{label} names dropped without '…' or 'et al'")
    return n_checked, problems


def main():
    entries, src = original_entries()
    print(f"Original: {src} -- {len(entries)} publications "
          f"({sum(any(c for _, _, c in e['names']) for e in entries)} with a starred author, "
          f"{sum(any(me and c for _, me, c in e['names']) for e in entries)} with Miller C*)")
    bad = 0
    newest_src = max((ROOT / f).stat().st_mtime for f in ("pubs.bib", "sections/preamble.tex", "cvdata.dbx"))
    for pdf in PDFS:
        if not (ROOT / pdf).exists():
            print(f"{pdf}: missing (build it first)")
            bad += 1
            continue
        if (ROOT / pdf).stat().st_mtime < newest_src:
            print(f"{pdf}: older than pubs.bib/preamble -- rebuild first (./build.sh)")
            bad += 1
            continue
        n, probs = check_pdf(pdf, entries, full=(pdf == "cv-full.pdf"))
        print(f"{pdf}: {n} author lists checked, {len(probs)} mismatch(es)")
        for p in probs:
            print("   " + p)
        bad += len(probs)
    print("RESULT:", "all author lists match the original" if not bad else f"{bad} mismatch(es)")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
