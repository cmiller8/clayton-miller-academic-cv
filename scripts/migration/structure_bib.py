r"""One-off migration (Dec 2026): literal `venue` strings -> structured biblatex fields.

Kept for provenance; pubs.bib is the source of truth afterwards.

  * author: {Zhang W} and ... -> Zhang, W and ...   (family, initials; prefixes such as 'van'
    stay in front of the family name; 'Mast, M'-style comma typos of the legacy CV are fixed)
  * author+an: only `corresponding` is kept; Miller C is bolded by name in the preamble
  * @article: journaltitle (full name from Crossref), volume, pages (page range or article number)
  * @inproceedings: eventshort (e.g. ACM BuildSys '22), publisher, pages
  * @unpublished: howpublished (Preprint, SSRN), addendum (Under review)
  * @incollection: editor, booktitle, publisher
  * @misc (editorials): journal or conference fields, as above
Crossref records are read from a local cache (CACHE, one JSON file per DOI, fetched beforehand).
Every volume/page/journal value that differs from the legacy CV string is written to REPORT.
"""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BIB = ROOT / "pubs.bib"
CACHE = Path("/tmp/xref")
REPORT = ROOT / "scripts/migration/structure_bib_report.md"

# Comma typos in legacy author lists ("Mast, M" printed for "Mast M")
NAME_FIX = {"Mast, M": "Mast M", "Tran, N": "Tran N", "Çeliker, CE": "Çeliker CE", "Sartori, I": "Sartori I",
            "Bengtsson, G": "Bengtsson G"}
MULTI_FAMILY = {"Naveen Mani Kumar B": ("Naveen Mani Kumar", "B")}

# Journals without a DOI (full names as published)
NO_DOI_JOURNAL = {
    "Gunay2021-occupant": dict(journaltitle="ASHRAE Journal", volume="63", pages="30--32"),
    "Schlueter2016-realizing": dict(journaltitle="CTBUH Journal", volume="", pages="40--45"),
}
# Crossref container titles that need a fix
JOURNAL_FIX = {}

# Conference papers: short name + year, publisher; pages None -> Crossref, "" -> none
CONF = {
    "Kim2026-mapping": ("IBPSA ASim 2026", "IBPSA", None),
    "Shamovich2026-crowdsourcing": ("IBPSA ASim 2026", "IBPSA", None),
    "Zhang2026-scalable": ("ACM Sustainability Week '26", "ACM", None),
    "Fu2026-zero": ("ACM Sustainability Week '26", "ACM", None),
    "Parkinson2026-uncovering": ("ACM Sustainability Week '26", "ACM", None),
    "You2026-evaluating": ("SBE25 Tokyo", "IOP", None),
    "Kashiwazaki2026-longitudinal": ("CLIMA 2025", "Springer", None),
    "Tolnai2026-advancing": ("EI.A 2025", "Springer", None),
    "Tolnai2026-lessons": ("EI.A 2025", "Springer", None),
    "Zhang2025-poster": ("ACM BuildSys '25", "ACM", None),
    "Demir2025-realistic": ("ACM BuildSys '25", "ACM", None),
    "Alva2025-framework": ("CISBAT 2025", "IOP", None),
    "Malakhatka2025-insights": ("CISBAT 2025", "IOP", None),
    "Gottkehaskamp2025-walking": ("CISBAT 2025", "IOP", None),
    "You2025-utci": ("CISBAT 2025", "IOP", None),
    "Miller2025-cool": ("CISBAT 2025", "IOP", None),
    "Miller2025-wrist": ("CISBAT 2025", "IOP", None),
    "Wang2025-enhancing": ("CISBAT 2025", "IOP", None),
    "Fan2025-bedroom": ("Healthy Buildings Europe 2025", "ISIAQ", "130--137"),
    "Chan2025-multi": ("SBE25 Zurich", "IOP", None),
    "Ignatius2025-campus": ("ICUC12 2025", "Copernicus", "ICUC12-867"),
    "MosteiroRomero2024-people": ("IBPSA ASim 2024", "IBPSA", "277--284"),
    "Zhang2024-mind": ("ACM BuildSys '24", "ACM", None),
    "Ignatius2024-digital": ("3D GeoInfo 2024", "ISPRS", None),
    "MosteiroRomero2024-converging": ("BuildSim Nordic 2024", "EDP Sciences", None),
    "Miller2024-science": ("BuildSim Nordic 2024", "EDP Sciences", None),
    "Fu2023-enhancing": ("ACM BuildSys '23", "ACM", None),
    "MosteiroRomero2023-personal": ("ACM BuildSys '23", "ACM", None),
    "Ramani2023-dynamic": ("ACM BuildSys '23", "ACM", None),
    "Miller2023-introducing": ("ACM BuildSys '23", "ACM", None),
    "Maisha2023-utilizing": ("CISBAT 2023", "IOP", None),
    "Jin2023-building": ("CISBAT 2023", "IOP", None),
    "Rysanek2023-good": ("CISBAT 2023", "IOP", None),
    "MosteiroRomero2023-leveraging": ("CISBAT 2023", "IOP", None),
    "Tartarini2023-cozie": ("CISBAT 2023", "IOP", None),
    "Miller2022-smartwatch": ("Indoor Air 2022", "ISIAQ", ""),
    "Miller2022-smartwatch2": ("ACM BuildSys '22", "ACM", None),
    "Fu2022-trimming": ("ACM BuildSys '22", "ACM", None),
    "Quintana2022-comfortlearn": ("ACM RLEM '22", "ACM", None),
    "Teo2022-dataset": ("ACM DATA '22", "ACM", None),
    "Leprince2022-grey": ("ACM DATA '22", "ACM", None),
    "Zhan2022-model": ("ACM BuildSys '22", "ACM", None),
    "Miller2022-gradient": ("ASHRAE Annual Conference 2022", "ASHRAE", ""),
    "Naveen2022-thermal": ("IRC-SET 2021", "Springer", None),
    "MosteiroRomero2022-occupant": ("PLEA 2022", "PLEA", ""),
    "Alva2022-digital": ("CAADRIA 2022", "CAADRIA", "525"),
    "Leprince2021-fifty": ("ACM BuildSys '21", "ACM", None),
    "Arjunan2021-operational": ("ACM BuildSys '21", "ACM", None),
    "Quintana2021-longitudinal": ("ACM SenSys '21", "ACM", None),
    "Miller2021-internet": ("CISBAT 2021", "IOP", None),
    "Quintana2020-balancing": ("ACM BuildSys '20", "ACM", None),
    "SaeZhang2020-differences": ("Indoor Air 2020", "ISIAQ", "166587"),
    "Abdelrahman2020-build": ("SimAUD 2020", "SimAUD", ""),
    "Jayathissa2019-your": ("CISBAT 2019", "IOP", None),
    "Sood2019-learning": ("CISBAT 2019", "IOP", None),
    "Quintana2019-class": ("ACM BuildSys '19", "ACM", None),
    "Miller2019-twenty": ("Building Simulation 2019", "IBPSA", None),
    "Park2019-driven": ("Building Simulation 2019", "IBPSA", None),
    "Miller2017-predicting": ("ACM BuildSys '17", "ACM", None),
    "Miller2017-building": ("CISBAT 2017", "Elsevier", None),
    "Miller2013-automation": ("Building Simulation 2013", "IBPSA", "210--217"),
    "Kalluri2019-cyber": ("CIB W78 2018", "Springer", None),
    "Luerssen2017-energy": ("ISES SWC/SHC 2017", "ISES", "1785--1795"),
    "Fonseca2017-unsupervised": ("CISBAT 2017", "Elsevier", None),
    "Rysanek2017-workflow": ("Building Simulation 2017", "IBPSA", ""),
    "Miller2015-forensically": ("SimAUD 2015", "SCS", "136--143"),
    "Rysanek2015-design": ("CISBAT 2015", "EPFL", "77--82"),
    "Miller2015-long": ("CISBAT 2015", "EPFL", "871--876"),
    "Miller2014-extracted": ("SimBuild 2014", "ASHRAE/IBPSA-USA", ""),
    "Miller2014-seed": ("Future Energy Business \\& Energy Informatics 2014", "Erasmus University", "1--2"),
    "Thomas2014-multiscale": ("BauSIM 2014", "IBPSA", "469--476"),
    "Miller2013-applicability": ("CLIMA 2013", "REHVA", ""),
    "Miller2010-development": ("IAQVEC 2010", "IAQVEC", ""),
    "Miller2010-modeling": ("SimBuild 2010", "IBPSA-USA", "201--206"),
    # editorials in conference proceedings
    "Miller2026-editorial": ("ACM BuildSys '26", "ACM", "iii--iv"),
    "Ardakanian2026-editorial": ("ACM Sustainability Week '26", "ACM", "iii--iv"),
    "Nagy2023-editorial": ("ACM BuildSys '23", "ACM", "iii--iv"),
}
# DOIs that were only printed inside the legacy venue string
EXTRA_DOI = {"Ignatius2025-campus": "10.5194/icuc12-867"}
PREPRINT = {"Miller2026-cooling": "Under review", "Miller2026-cozie": "Under review"}
CHAPTER = {"Gunay2023-design": dict(editor="O’Brien, W and Tahmasebi, F",
                                    booktitle="Occupant-Centric Simulation-Aided Building Design: Theory, "
                                              "Application, and Case Studies",
                                    publisher="Routledge")}


def xref(doi):
    f = CACHE / (doi.replace("/", "_") + ".json")
    return json.load(open(f))["message"] if doi and f.exists() else {}


def bib_name(n):
    n = NAME_FIX.get(n, n)
    if n in MULTI_FAMILY:
        fam, giv = MULTI_FAMILY[n]
        return "{" + fam + "}, " + giv
    *fam, giv = n.split(" ")
    return " ".join(fam) + ", " + giv


def pages_of(x):
    p = x.get("article-number") or x.get("page") or ""
    return p.replace("-", "--")


def render_journal(f):
    s = f["journaltitle"] + ". " + f["year"]
    if f.get("volume"):
        s += ";" + f["volume"]
    if f.get("pages"):
        s += ":" + f["pages"].replace("--", "–")
    return s + "."


def nums(s):
    return re.findall(r"[0-9]+", s)


def main():
    text = BIB.read_text()
    report = ["# pubs.bib restructuring report", "",
              "Legacy venue string → new rendering, for every journal entry whose journal name was not the",
              "full name already or whose numbers changed (Crossref by DOI). Conference/other entries follow.", ""]
    jr, cr = [], []

    def convert(m):
        etype, key, body = m.group(1), m.group(2), m.group(3)
        fields = dict(re.findall(r"^\s*([\w+]+)\s*=\s*\{(.*)\},?\s*$", body, flags=re.M))
        order = re.findall(r"^\s*([\w+]+)\s*=", body, flags=re.M)
        names = re.findall(r"\{([^{}]+)\}", fields["author"])
        new = {"author": " and ".join(bib_name(n) for n in names)}
        ann = []
        for part in fields.get("author+an", "").split(";"):
            if "=" in part:
                i, tags = part.split("=", 1)
                if "corresponding" in tags.replace(",", " ").split():
                    ann.append(f"{i.strip()}=corresponding")
        if ann:
            new["author+an"] = "; ".join(ann)
        new["title"] = fields["title"]
        venue = fields.get("venue", "")
        doi = fields.get("doi") or EXTRA_DOI.get(key, "")
        x = xref(doi)
        year = fields["year"]
        if etype == "article" or (etype == "misc" and key not in CONF):
            if key in NO_DOI_JOURNAL:
                j = NO_DOI_JOURNAL[key]
            else:
                ct = (x.get("container-title") or [""])[0]
                j = dict(journaltitle=JOURNAL_FIX.get(ct, ct), volume=x.get("volume", ""), pages=pages_of(x))
                if key == "Tartarini2022-personal" and not j["pages"]:
                    j["pages"] = "e13160"
            new.update({k: v for k, v in j.items() if v})
            new["year"] = year
            line = render_journal({**j, "year": year})
            old = venue
            if nums(old.replace(year, "", 1)) != nums(line.replace(year, "", 1)) or not old.startswith(j["journaltitle"]):
                jr.append(f"| `{key}` | {old} | {line} |")
        elif key in CONF:
            short, pub, pg = CONF[key]
            if pg is None:
                pg = pages_of(x)
            new["eventshort"] = short
            new["publisher"] = pub
            if pg:
                new["pages"] = pg
            new["year"] = year
            line = f"In: Proc. {short} ({pub}); {year}." + (f" pp. {pg.replace('--', '–')}." if pg else "")
            cr.append(f"| `{key}` | {venue} | {line} |")
        elif etype == "unpublished":
            new["howpublished"] = "Preprint, SSRN"
            new["addendum"] = PREPRINT[key]
            new["year"] = year
            cr.append(f"| `{key}` | {venue} | Preprint, SSRN; {year}. {PREPRINT[key]}. |")
        elif etype == "incollection":
            new.update(CHAPTER[key])
            new["year"] = year
            cr.append(f"| `{key}` | {venue} | In: O’Brien W, Tahmasebi F, editors. {CHAPTER[key]['booktitle']}. "
                      f"Routledge; {year}. |")
        else:
            raise SystemExit(f"no rule for {key}")
        if doi:
            new["doi"] = doi
        for k in ("url", "entrysubtype", "keywords", "annotation"):
            if k in fields:
                new[k] = fields[k]
        if key in EXTRA_DOI and "url" in new:
            del new["url"]
        out = ",\n".join(f"  {k:<12}= {{{v}}}" for k, v in new.items())
        return f"@{etype}{{{key},\n{out}\n}}"

    text = re.sub(r"^@(\w+)\{([^,]+),\n(.*?)\n\}", convert, text, flags=re.M | re.S)
    text = text.replace("% Order WITHIN each block", "% Fields: see README.md > 'Updating the CV'.\n% Order WITHIN each block")
    BIB.write_text(text)
    report += ["## Journal articles", "", "| Key | Legacy CV | New |", "|---|---|---|"] + jr
    report += ["", "## Conference papers, preprints, chapter, editorials", "", "| Key | Legacy CV | New |",
               "|---|---|---|"] + cr
    REPORT.write_text("\n".join(report) + "\n")
    print(f"journal rows changed: {len(jr)}; other rows: {len(cr)} -> {REPORT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
