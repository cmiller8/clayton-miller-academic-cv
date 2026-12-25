#!/usr/bin/env python3
"""Check that cv-full contains everything the original (legacy) CV contained.

For every \\subsubsection* in the legacy CV it counts the list entries in
  1. legacy/CV_2026-12.tex   (uncommented \\item lines)
  2. cv-full.tex             (\\input files resolved; \\printbibliography[type=X]
                              replaced by the number of @X entries in pubs.bib)
  3. legacy/CV_2026-12.pdf and cv-full.pdf (numbered "N." / bullet items in the
                              extracted text between consecutive headings)
and compares the extracted PDF text of each section (word-level similarity).
Exit code 1 if any count differs.

Usage:  python3 scripts/check_counts.py [--legacy-tex PATH] [--legacy-pdf PATH]
"""
import argparse
import difflib
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

BIBTYPE = {"article": "article", "inproceedings": "inproceedings", "unpublished": "unpublished",
           "incollection": "incollection", "misc": "misc"}


# ----------------------------------------------------------------------------- tex side
def strip_comments(text):
    return "\n".join(re.split(r"(?<!\\)%", line, maxsplit=1)[0] for line in text.split("\n"))


def resolve_inputs(path, toggles):
    """Inline \\input / \\InputIfFileExists and evaluate \\iffullcv/\\iflongcv/\\ifshortcv/\\ifpolishedcv."""
    text = strip_comments(Path(path).read_text())

    def repl(m):
        name = m.group(1)
        p = ROOT / (name if name.endswith(".tex") else name + ".tex")
        return resolve_inputs(p, toggles) if p.exists() else ""

    text = re.sub(r"\\input\{([^}]*)\}", repl, text)
    text = re.sub(r"\\InputIfFileExists\{([^}]*)\}\{\}\{[^\n]*\}", repl, text)
    return eval_toggles(text, toggles)


def eval_toggles(text, toggles):
    out, stack = [], []
    tok = re.compile(r"\\if(fullcv|longcv|shortcv|polishedcv|cvshowfundingtotals)\b|\\else\b|\\fi\b")
    pos = 0
    for m in tok.finditer(text):
        active = all(stack)
        if active:
            out.append(text[pos:m.start()])
        if m.group(1):
            stack.append(toggles[m.group(1)])
        elif m.group(0) == "\\else":
            if stack:
                stack[-1] = not stack[-1]
            elif active:
                out.append(m.group(0))
        else:  # \fi
            if stack:
                stack.pop()
            elif active:
                out.append(m.group(0))
        pos = m.end()
    out.append(text[pos:])
    return "".join(out)


def bib_counts(bibfile):
    types = re.findall(r"^@(\w+)\{", Path(bibfile).read_text(), flags=re.M)
    return {t: types.count(t) for t in set(types)}


def tex_section_counts(text, bibc=None):
    parts = re.split(r"\\subsubsection\*\{([^}]*)\}", text)
    counts = {}
    for i in range(1, len(parts), 2):
        head, body = norm_head(parts[i]), parts[i + 1]
        body = re.split(r"\\subsection\*\{", body)[0]
        n = len(re.findall(r"\\item\b|\\cvgrantreview\b", body))
        if bibc is not None:
            for t in re.findall(r"\\printbibliography\[type=(\w+)", body):
                n += bibc.get(t, 0)
        counts[head] = counts.get(head, 0) + n
    return counts


def norm_head(h):
    return re.sub(r"\s+", " ", re.sub(r"\\[a-zA-Z]+|[{}]", "", h)).strip()


# ----------------------------------------------------------------------------- pdf side
def canon(s):
    import unicodedata
    s = unicodedata.normalize("NFKD", s).replace("’", "'").replace("‘", "'")
    return s


def pdf_text(path):
    import fitz  # PyMuPDF
    doc = fitz.open(path)
    lines = []
    for page in doc:
        lines += canon(page.get_text()).split("\n")
    return lines


def pdf_sections(lines, heads):
    """Split extracted PDF lines at the known headings (in order)."""
    idx = []
    start = 0
    for h in heads:
        key = canon(h)[:45]
        for k in range(start, len(lines)):
            if lines[k].strip().startswith(key):
                idx.append((h, k))
                start = k + 1
                break
    out = {}
    stops = [k for _, k in idx] + [len(lines)]
    major = re.compile(r"^(Research|Teaching|Theses and Dissertations|Service and Professional Duties)$")
    for (h, k), nxt in zip(idx, stops[1:]):
        body = lines[k + 1:nxt]
        for j, l in enumerate(body):
            if major.match(l.strip()):
                body = body[:j]
                break
        out[h] = body
    return out


def pdf_count(body):
    found = {int(m.group(1)) for l in body if (m := re.match(r"^\s*(\d{1,3})\.(\s|$)", l))}
    nums = [k for k in range(1, 1000) if all(j in found for j in range(1, k + 1))][-1:]  # longest run 1..k
    bullets = sum(1 for l in body if re.match(r"^\s*[•◦∗·–]\s*", l) and not re.match(r"^\s*–\s*\w+\s*–", l))
    numbered = max(nums) if nums else 0
    return numbered + bullets


def words(body):
    t = " ".join(body)
    t = re.sub(r"-\s+", "", t)  # undo hyphenation at line breaks
    return re.findall(r"[A-Za-z0-9]+", t.lower())


# ----------------------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--legacy-tex", default=ROOT / "legacy/CV_2026-12.tex")
    ap.add_argument("--legacy-pdf", default=ROOT / "legacy/CV_2026-12.pdf")
    ap.add_argument("--full-tex", default=ROOT / "cv-full.tex")
    ap.add_argument("--full-pdf", default=ROOT / "cv-full.pdf")
    a = ap.parse_args()

    toggles = dict(fullcv=True, longcv=False, shortcv=False, polishedcv=False, cvshowfundingtotals=False)
    legacy = strip_comments(Path(a.legacy_tex).read_text())
    full = resolve_inputs(a.full_tex, toggles)
    bibc = bib_counts(ROOT / "pubs.bib")
    c_leg = tex_section_counts(legacy)
    c_full = tex_section_counts(full, bibc)

    heads = list(c_leg)
    p_leg = pdf_sections(pdf_text(a.legacy_pdf), heads)
    p_full = pdf_sections(pdf_text(a.full_pdf), heads)

    w = max(len(h) for h in heads)
    print("Entry counts per section: legacy CV vs cv-full (tex = list items / bib entries; pdf = rendered items)\n")
    print(f"{'Section':<{w}}  {'orig.tex':>8} {'full.tex':>8} {'orig.pdf':>8} {'full.pdf':>8}  {'text sim':>8}  status")
    print("-" * (w + 60))
    bad = 0
    tot = [0, 0, 0, 0]
    for h in heads:
        row = [c_leg.get(h, 0), c_full.get(h, 0), pdf_count(p_leg.get(h, [])), pdf_count(p_full.get(h, []))]
        sim = difflib.SequenceMatcher(None, words(p_leg.get(h, [])), words(p_full.get(h, [])), autojunk=False).ratio()
        ok = row[0] == row[1] and row[2] == row[3]   # tex vs tex, pdf vs pdf
        bad += not ok
        tot = [x + y for x, y in zip(tot, row)]
        print(f"{h:<{w}}  {row[0]:>8} {row[1]:>8} {row[2]:>8} {row[3]:>8}  {sim:>8.4f}  {'OK' if ok else 'MISMATCH'}")
    print("-" * (w + 60))
    print(f"{'TOTAL':<{w}}  {tot[0]:>8} {tot[1]:>8} {tot[2]:>8} {tot[3]:>8}")
    missing = [h for h in heads if h not in c_full]
    if missing:
        print("Sections missing from cv-full:", missing)
        bad += len(missing)

    # every legacy publication title must appear in cv-full.pdf
    squash = lambda x: re.sub(r"[^a-z0-9]", "", canon(x).lower())
    full_txt = squash(" ".join(pdf_text(a.full_pdf)))
    titles = re.findall(r"\\emph\{(.+?)\}[.?]", legacy)
    lost = [t for t in titles if squash(re.sub(r"\\[a-z]+", "", t)) not in full_txt]
    print(f"\nPublication titles from legacy CV found in cv-full.pdf: {len(titles) - len(lost)}/{len(titles)}")
    for t in lost:
        print("   NOT FOUND:", t[:100])
    print("\nRESULT:", "PASS - nothing lost" if not bad and not lost else f"FAIL ({bad} section mismatches, {len(lost)} titles)")
    sys.exit(1 if bad or lost else 0)


if __name__ == "__main__":
    main()
