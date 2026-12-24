r"""One-off migration (Dec 2026): build data/events.csv from the talk, guest-lecture
and examination lists that were split verbatim out of the legacy CV.tex.

data/events.csv is now the single source of truth for these lists; cv-full prints
the `cv_full_text` column verbatim (one CV item per `cv_item`), the polished CVs and
the map use the structured columns. Kept for provenance only.
"""
import csv
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

SECTIONS = [  # (file, heading, cv_section slug, default type)
    ("sections/talks.tex", "Highlighted Major Keynote Presentations", "keynotes", "keynote"),
    ("sections/talks.tex", "Externally-sponsored/Financially-supported Invited Research Talks", "sponsored_talks", "invited talk"),
    ("sections/talks.tex", "Invited Panel Participant/Moderator and Minor Keynote Talks", "panels", "panel"),
    ("sections/talks.tex", "Conference Seminar, Webinar, and Workshop Presentations/Posters (w/o Publication)", "seminars", "workshop"),
    ("sections/talks.tex", "Invited/Guest Research Talks/Visits at Universities/Organizations", "university_talks", "invited talk"),
    ("sections/teaching.tex", "Guest Teaching Lectures", "guest_lectures", "guest lecture"),
    ("sections/theses.tex", "Internal Ph.D./Master's Degree Qualifying Exam and Dissertation/Thesis Examiner", "exams_internal", "PhD examination"),
    ("sections/theses.tex", "External Ph.D./Master's Degree Examiner/Reviewer and/or Committee Member/Co-Advisor", "exams_external", "PhD examination"),
]

# city string as printed -> (city, country, lat, lon)
GEO = {
    "Aachen, Germany": ("Aachen", "Germany", 50.776, 6.084),
    "Aarhus, Denmark": ("Aarhus", "Denmark", 56.157, 10.211),
    "Adelaide, Australia": ("Adelaide", "Australia", -34.929, 138.601),
    "Auckland, New Zealand": ("Auckland", "New Zealand", -36.848, 174.763),
    "Austin, TX, USA": ("Austin, TX", "USA", 30.267, -97.743),
    "Banff, Canada": ("Banff", "Canada", 51.178, -115.571),
    "Barcelona, Spain": ("Barcelona", "Spain", 41.385, 2.173),
    "Beijing, China": ("Beijing", "China", 39.904, 116.407),
    "Berkeley, CA, USA": ("Berkeley, CA", "USA", 37.872, -122.273),
    "Boulder, CO, USA": ("Boulder, CO", "USA", 40.015, -105.271),
    "Cambridge, MA, USA": ("Cambridge, MA", "USA", 42.373, -71.110),
    "Charlottesville, VA, USA": ("Charlottesville, VA", "USA", 38.029, -78.477),
    "Chennai, India": ("Chennai", "India", 13.083, 80.271),
    "Delft, Netherlands": ("Delft", "Netherlands", 52.012, 4.357),
    "Doha, Qatar": ("Doha", "Qatar", 25.285, 51.531),
    "Eindhoven, Netherlands": ("Eindhoven", "Netherlands", 51.441, 5.470),
    "Espoo, Finland": ("Espoo", "Finland", 60.205, 24.652),
    "Florianopolis, Brazil": ("Florianopolis", "Brazil", -27.595, -48.548),
    "Fribourg, Switzerland": ("Fribourg", "Switzerland", 46.806, 7.162),
    "Ghent, Belgium": ("Ghent", "Belgium", 51.054, 3.717),
    "Gothenburg, Sweden": ("Gothenburg", "Sweden", 57.709, 11.975),
    "Helsinki, Finland": ("Helsinki", "Finland", 60.170, 24.938),
    "Hong Kong": ("Hong Kong", "Hong Kong SAR", 22.320, 114.170),
    "Hong Kong SAR": ("Hong Kong", "Hong Kong SAR", 22.320, 114.170),
    "Kansas City, MO, USA": ("Kansas City, MO", "USA", 39.100, -94.579),
    "Karlsruhe, Germany": ("Karlsruhe", "Germany", 49.007, 8.404),
    "Kharagpur, India": ("Kharagpur", "India", 22.346, 87.232),
    "Kuopio, Finland": ("Kuopio", "Finland", 62.892, 27.678),
    "Lausanne, Switzerland": ("Lausanne", "Switzerland", 46.520, 6.633),
    "Leuven, Belgium": ("Leuven", "Belgium", 50.880, 4.700),
    "London, UK": ("London", "UK", 51.507, -0.128),
    "Lyngby, Denmark": ("Lyngby", "Denmark", 55.770, 12.503),
    "Manama, Bahrain": ("Manama", "Bahrain", 26.229, 50.586),
    "Mumbai, India": ("Mumbai", "India", 19.076, 72.878),
    "Munich, Germany": ("Munich", "Germany", 48.137, 11.576),
    "Murdoch, WA, Australia": ("Murdoch, WA", "Australia", -32.067, 115.835),
    "New Haven, CT, USA": ("New Haven, CT", "USA", 41.308, -72.928),
    "New York City, NY, USA": ("New York City, NY", "USA", 40.713, -74.006),
    "Newark, DE, USA": ("Newark, DE", "USA", 39.684, -75.750),
    "Nicosia, Cyprus": ("Nicosia", "Cyprus", 35.186, 33.382),
    "Orlando, FL, USA": ("Orlando, FL", "USA", 28.538, -81.379),
    "Oslo, Norway": ("Oslo", "Norway", 59.914, 10.752),
    "Palo Alto, CA, USA": ("Palo Alto, CA", "USA", 37.441, -122.143),
    "Perugia, Italy": ("Perugia", "Italy", 43.111, 12.389),
    "Philadelphia, PA, USA": ("Philadelphia, PA", "USA", 39.953, -75.165),
    "Pittsburgh, PA, USA": ("Pittsburgh, PA", "USA", 40.441, -79.996),
    "Princeton, NJ, USA": ("Princeton, NJ", "USA", 40.357, -74.667),
    "Rotterdam, Netherlands": ("Rotterdam", "Netherlands", 51.924, 4.478),
    "Seoul, South Korea": ("Seoul", "South Korea", 37.567, 126.978),
    "Seville, Spain": ("Seville", "Spain", 37.389, -5.984),
    "Shanghai, China": ("Shanghai", "China", 31.230, 121.474),
    "Singapore": ("Singapore", "Singapore", 1.352, 103.820),
    "Sydney, Australia": ("Sydney", "Australia", -33.869, 151.209),
    "Trondheim, Norway": ("Trondheim", "Norway", 63.431, 10.395),
    "Turin, Italy": ("Turin", "Italy", 45.070, 7.687),
    "Vancouver, Canada": ("Vancouver", "Canada", 49.283, -123.121),
    "Zagreb, Croatia": ("Zagreb", "Croatia", 45.815, 15.982),
    "Zug, Switzerland": ("Zug", "Switzerland", 47.166, 8.516),
    "Zurich, Switzerland": ("Zurich", "Switzerland", 47.377, 8.542),
    'Z{\\"u}rich, Switzerland': ("Zurich", "Switzerland", 47.377, 8.542),
}

DATE = r"(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.?\s*((?:19|20)\d\d)"


def list_items(path, heading):
    lines = (ROOT / path).read_text().split("\n")
    i = next(k for k, l in enumerate(lines) if l.startswith("\\subsubsection*{" + heading))
    while not re.match(r"\s*\\begin\{(etaremune|itemize)\}", lines[i]):
        i += 1
    items, cur = [], None
    for l in lines[i + 1:]:
        if re.match(r"\s*\\end\{(etaremune|itemize)\}", l):
            break
        if l.lstrip().startswith("%"):
            continue
        if re.match(r"\s*\\item", l):
            if cur is not None:
                items.append(cur.strip())
            cur = re.sub(r"^\s*\\item\s*", "", l)
        elif cur is not None:
            cur += " " + l.strip()
    if cur is not None:
        items.append(cur.strip())
    return items


def brace_arg(s, start):
    depth, j = 0, start
    while True:
        c = s[j]
        depth += {"{": 1, "}": -1}.get(c, 0)
        j += 1
        if depth == 0:
            return s[start + 1:j - 1], j


def first_textbf(t):
    i = t.find("\\textbf{")
    if i < 0:
        return ""
    inner, _ = brace_arg(t, i + 7)
    m = re.match(r"\\href\{[^}]*\}", inner)
    if m:
        inner, _ = brace_arg(inner, m.end())
    return inner.strip().rstrip(",").strip()


def emph(t):
    i = t.find("\\emph{")
    if i < 0:
        return ""
    inner, _ = brace_arg(t, i + 5)
    m = re.match(r"\\href\{[^}]*\}", inner)
    return inner.strip()


def strip_braced(t, cmd):
    while True:
        i = t.find(cmd + "{")
        if i < 0:
            return t
        _, j = brace_arg(t, i + len(cmd))
        t = t[:i] + t[j:]


def location(t):
    s = strip_braced(strip_braced(re.split(r"(?<!\\)%", t)[0], "\\emph"), "\\textbf")
    for k in sorted(GEO, key=len, reverse=True):
        if k in s and not (k == "Singapore" and ("Online" in s.split(" - ")[1:2])):
            return k
    if re.search(r"\bOnline\b", s):
        return "Online"
    return ""


def mode_of(t, loc, section):
    if section == "exams_internal":
        return "in-person"
    if "Written Evaluation" in t:
        return "written"
    if "Online Oral Defense" in t:
        return "online"
    if "In-Person Attendance" in t:
        return "in-person"
    if loc == "Online":
        return "online"
    if "(Hybrid)" in t:
        return "hybrid"
    if section.startswith("exams"):
        return "unspecified"
    return "in-person"


def talk_type(t, default):
    s = strip_braced(t, "\\emph")
    if default in ("keynote", "guest lecture", "PhD examination"):
        return default
    if re.search(r"Keynote", s):
        return "keynote"
    if re.search(r"Panel", s):
        return "panel"
    if re.search(r"Workshop", s):
        return "workshop"
    if default == "workshop":  # conference seminar / webinar / poster section
        return "invited talk" if re.search(r"Invited", s) else "conference seminar"
    return default


# Items describing several events -> explicit rows (role, year, mode, city key)
SPLITS = {
    "Eikichi Ono": [("Ph.D. Qualifying Examiner", "2022", None, None), ("Ph.D. Dissertation Examiner", "2025", None, None)],
    "Tao Wang - \\textbf{NUS": [("Ph.D. Qualifying Examiner", "2023", None, None), ("Ph.D. Dissertation Examiner", "2024", None, None)],
    "Hanjing Zhu": [("Ph.D. Qualifying Examiner", "2022", None, None), ("Ph.D. Dissertation Examiner", "2024", None, None)],
    "Quinten Carton": [("Ph.D. Dissertation Examiner (internal examination)", "2025", "online", None),
                       ("Ph.D. Dissertation Examiner (public examination)", "2025", "in-person", None)],
    "Kingsley Nweye": [("Ph.D. Comprehensive Examiner", "2024", None, None), ("Ph.D. Dissertation Examiner", "2024", None, None)],
    "Arlinda Bresa": [("Ph.D. Committee Member", "2021", None, None), ("Ph.D. Dissertation Examiner", "2024", None, None)],
    "Maíra Afonso de André": [("Ph.D. Qualifying Examiner", "2021", None, None), ("Ph.D. Dissertation Examiner", "2023", None, None)],
    "ISHRAE TechCon 2025": [(None, None, None, "Manama, Bahrain"), (None, None, None, "Doha, Qatar")],
}


def exam_fields(t, section):
    cand = t.split(" - ")[0].split(" – ")[0].strip()
    inst = first_textbf(t)
    if section == "exams_internal":
        inst_full = "National University of Singapore (NUS)"
        role = ("Ph.D. " if "Ph.D." in inst else "MSc. ") + re.sub(r"\s*[-–].*$", "", t.split("}", 1)[1].strip())
        return cand, inst_full, role
    tail = strip_braced(t, "\\textbf")
    segs = [x.strip() for x in re.split(r"\s[-–]\s", tail)]
    role = next((x for x in segs if re.match(r"(Ph\.D\.|Master|MSc)", x)), "")
    return cand, inst, role


def main():
    rows, item_no = [], 0
    for path, head, slug, default in SECTIONS:
        for order, t in enumerate(list_items(path, head), 1):
            item_no += 1
            item_id = f"{slug}-{order:03d}"
            loc = location(t)
            years = re.findall(DATE, re.split(r"(?<!\\)%", strip_braced(t, "\\emph"))[0])
            base = dict(cv_item=item_id, cv_section=slug, cv_order=order, type=talk_type(t, default),
                        title=emph(t), candidate="", role="", mode=mode_of(t, loc, slug), year=max(years) if years else "")
            if slug.startswith("exams"):
                cand, inst, role = exam_fields(t, slug)
                base.update(candidate=cand, institution=inst, role=role, title="")
                if slug == "exams_internal":
                    loc = "Singapore"
            else:
                base["institution"] = first_textbf(t)
            key = next((k for k in SPLITS if t.startswith(k) or k in t[:60]), None)
            parts = SPLITS[key] if key else [(None, None, None, None)]
            for n, (role, yr, md, lockey) in enumerate(parts):
                r = dict(base)
                lk = lockey or loc
                city, country, lat, lon = GEO.get(lk, ("Online" if lk == "Online" else "", "", "", ""))
                r.update(city=city, country=country, lat=lat, lon=lon)
                if role:
                    r["role"] = role
                if yr:
                    r["year"] = yr
                if md:
                    r["mode"] = md
                r["cv_full_text"] = t if n == 0 else ""
                rows.append(r)
    cols = ["event_id", "type", "institution", "city", "country", "lat", "lon", "year", "mode",
            "title", "candidate", "role", "cv_section", "cv_order", "cv_item", "cv_full_text"]
    for i, r in enumerate(rows, 1):
        r["event_id"] = i
    with open(ROOT / "data/events.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        w.writerows(rows)
    print(f"{item_no} CV items -> {len(rows)} event rows")
    for r in rows:
        if not r["city"] or not r["year"] or (r["cv_section"].startswith("exams") and not r["role"]):
            print("CHECK", r["cv_item"], r["city"], r["year"], r["role"], "|", r["cv_full_text"][:110])


if __name__ == "__main__":
    main()
