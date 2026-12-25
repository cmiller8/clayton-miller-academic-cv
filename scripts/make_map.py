#!/usr/bin/env python3
"""Build every talk/examination asset from data/events.csv (the single source).

Outputs (all committed, so Overleaf needs no Python):
  figures/events_map.pdf            world map (+ Europe panel) of all events with coordinates;
                                    online talks and remote examinations are placed at the host's
                                    city; marker shape/colour = type, marker area = events per location
  generated/events_full_<section>.tex   cv-full lists, verbatim `cv_full_text`, legacy order
  generated/talks_long.tex / talks_short.tex   condensed talk lists for the polished CVs
  generated/exams_long.tex / exams_short.tex   condensed examination lists
  generated/events_stats.tex        counts used in the text and the "At a glance" box

data/events.csv columns
  event_id      running number (any unique integer)
  type          keynote | invited talk | panel | workshop | conference seminar |
                guest lecture | PhD examination
  institution   institution or event, LaTeX (as printed in bold in the CV)
  city, country, lat, lon      location of the event, or of the HOST for online talks and remote
                               examinations (leave lat/lon empty if unknown -> not mapped)
  year          year of the event
  mode          in-person | hybrid | online | written | unspecified
                (all modes are mapped at city/lat/lon; lists print 'Online' for online)
  title         talk title (LaTeX), empty for examinations
  candidate     examinations only
  role          examinations only (e.g. 'Ph.D. Dissertation Examiner')
  cv_section    which cv-full list the item belongs to (see SECTIONS below)
  cv_order      position within that list (1 = top, newest)
  cv_item       id shared by rows that come from ONE cv-full item (e.g. two exams of one candidate)
  cv_full_text  the item exactly as printed in cv-full (only on the first row of a cv_item)

Usage:  python3 scripts/make_map.py
"""
import csv
import re
from collections import Counter, OrderedDict, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EVENTS = ROOT / "data/events.csv"
BASEMAP = ROOT / "data/basemap/ne_110m_countries.geojson"
GEN = ROOT / "generated"
FIG = ROOT / "figures/events_map.pdf"

SECTIONS = ["keynotes", "sponsored_talks", "panels", "seminars", "university_talks",
            "guest_lectures", "exams_internal", "exams_external"]

# type -> (legend label, marker, colour); order = legend order
STYLE = OrderedDict([
    ("keynote", ("Keynote", "*", "#b2182b")),
    ("invited talk", ("Invited talk", "o", "#2166ac")),
    ("panel", ("Panel", "s", "#1b7837")),
    ("workshop", ("Workshop", "^", "#e08214")),
    ("conference seminar", ("Conference seminar", "v", "#8073ac")),
    ("guest lecture", ("Guest lecture", "D", "#35978f")),
    ("PhD examination", ("Ph.D./Master's examination", "P", "#4d4d4d")),
])
MAPPED_MODES = {"in-person", "hybrid"}          # "in person" for the talk-by-country list and stats
MAP_MODES = {"in-person", "hybrid", "online", "written", "unspecified"}  # all modes go on the map
TALK_TYPES = [t for t in STYLE if t not in ("keynote", "PhD examination")]


def read_events():
    rows = list(csv.DictReader(open(EVENTS, encoding="utf-8")))
    bad = [r["event_id"] for r in rows if r["type"] not in STYLE]
    if bad:
        raise SystemExit(f"data/events.csv: unknown type in rows {bad}")
    for r in rows:
        r["year"] = int(r["year"]) if r["year"] else 0
        r["cv_order"] = int(r["cv_order"]) if r["cv_order"] else 9999
    return rows


# ----------------------------------------------------------------------------- map
def make_map(rows):
    import geopandas as gpd
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.lines import Line2D
    from pyproj import Transformer
    import numpy as np

    plt.rcParams.update({"font.family": "serif", "font.size": 7, "pdf.fonttype": 42})
    crs = "EPSG:8857"  # Equal Earth
    world = gpd.read_file(BASEMAP).to_crs(crs)
    tr = Transformer.from_crs("EPSG:4326", crs, always_xy=True)

    pts = Counter()
    for r in rows:
        if r["mode"] in MAP_MODES and r["lat"] and r["lon"]:
            pts[(r["city"], r["country"], float(r["lat"]), float(r["lon"]), r["type"])] += 1

    def size(n):
        return 9 + 11 * n

    fig = plt.figure(figsize=(6.4, 2.75))
    gs = fig.add_gridspec(1, 2, width_ratios=[2.35, 1], wspace=0.02)
    panels = [
        (fig.add_subplot(gs[0]), (-170, 180, -47, 72), 520e3),
        (fig.add_subplot(gs[1]), (-6, 30, 36, 64), 95e3),
    ]
    by_city = defaultdict(list)
    for (city, country, lat, lon, typ), n in pts.items():
        by_city[(city, lat, lon)].append((typ, n))
    for ax, (lon0, lon1, lat0, lat1), _ in panels:
        world.plot(ax=ax, color="#e6e6e6", edgecolor="white", linewidth=0.3)
        xs = [tr.transform(lo, la)[0] for lo in (lon0, lon1) for la in (lat0, lat1)]
        ax.set_xlim(min(xs), max(xs))
        ax.set_ylim(tr.transform(lon0, lat0)[1], tr.transform(lon1, lat1)[1])
        ax.set_axis_off()
        ax.apply_aspect()
        bb = ax.get_window_extent()
        per_pt = (ax.get_xlim()[1] - ax.get_xlim()[0]) / (bb.width * 72 / fig.dpi)  # data units per point
        for (city, lat, lon), lst in by_city.items():
            x, y = tr.transform(lon, lat)
            lst.sort(key=lambda t: list(STYLE).index(t[0]))
            k = len(lst)
            dmax = max(np.sqrt(size(n)) for _, n in lst)
            R = 0.0 if k == 1 else 0.5 * dmax / np.sin(np.pi / k) * 0.95 * per_pt
            for i, (typ, n) in enumerate(lst):
                a = 2 * np.pi * i / max(k, 1) + np.pi / 2
                _, mk, col = STYLE[typ]
                ax.scatter(x + R * np.cos(a), y + R * np.sin(a), s=size(n) * (1.6 if mk == "*" else 1), marker=mk,
                           c=col, edgecolors="white", linewidths=0.35, alpha=0.92, zorder=3)
        if ax is panels[0][0]:
            sx, sy = tr.transform(103.82, 1.35)
            ax.annotate("Singapore", (sx, sy), xytext=(0, -30), textcoords="offset points", ha="center",
                        fontsize=6, color="#444444")
    # Europe frame on the world panel
    wax, eax = panels[0][0], panels[1][0]
    ex0, ex1 = eax.get_xlim()
    ey0, ey1 = eax.get_ylim()
    wax.add_patch(plt.Rectangle((ex0, ey0), ex1 - ex0, ey1 - ey0, fill=False, lw=0.5, ec="#777777", zorder=4))
    for sp in ("top", "bottom", "left", "right"):
        eax.spines[sp].set_visible(True)
    eax.set_axis_on()
    eax.set_xticks([])
    eax.set_yticks([])
    for sp in eax.spines.values():
        sp.set_linewidth(0.5)
        sp.set_color("#777777")
    eax.set_title("Europe", fontsize=7, pad=2)

    used = [t for t in STYLE if any(k[4] == t for k in pts)]
    h_type = [Line2D([], [], ls="", marker=STYLE[t][1], color=STYLE[t][2], markeredgecolor="white",
                     markersize=6 if STYLE[t][1] != "*" else 8, label=STYLE[t][0]) for t in used]
    h_size = [plt.scatter([], [], s=size(n), marker="o", c="#bbbbbb", edgecolors="#777777", linewidths=0.4,
                          label=f"{n}") for n in (1, 5, 20)]
    fig.legend(handles=h_type, loc="lower left", ncol=4, frameon=False, fontsize=6.5,
               bbox_to_anchor=(0.01, -0.02), handletextpad=0.2, columnspacing=0.9)
    fig.legend(handles=h_size, loc="lower right", ncol=3, frameon=False, fontsize=6.5, title="Events per location",
               title_fontsize=6.5, bbox_to_anchor=(0.995, -0.02), handletextpad=0.1, columnspacing=0.6)
    fig.subplots_adjust(left=0.0, right=1.0, top=0.95, bottom=0.17)
    FIG.parent.mkdir(exist_ok=True)
    fig.savefig(FIG, bbox_inches="tight", pad_inches=0.02)
    plt.close(fig)
    return pts


# ----------------------------------------------------------------------------- helpers
def esc_amp(s):
    return re.sub(r"(?<!\\)&", r"\\&", s)


def norm_title(t):
    t = re.sub(r"\\[a-zA-Z]+|[{}]", "", t).lower()
    t = t.replace("–", "-").replace("—", "-").replace(":", " ").replace(" - ", " ")
    return re.sub(r"[^a-z0-9]+", " ", t).strip()


def place(r):
    return "Online" if r["mode"] == "online" else r["city"]


def years_str(years):
    ys = sorted(set(years), reverse=True)
    return ", ".join(str(y) for y in ys)


def header(name):
    return (f"% {name} -- generated by scripts/make_map.py from data/events.csv. Do not edit by hand;\n"
            f"% edit data/events.csv and re-run the script.\n")


# ----------------------------------------------------------------------------- cv-full
def write_full_lists(rows):
    for sec in SECTIONS:
        items = sorted([r for r in rows if r["cv_section"] == sec and r["cv_full_text"]], key=lambda r: r["cv_order"])
        out = [header(f"generated/events_full_{sec}.tex"), "\\begin{etaremune}"]
        for r in items:
            out += ["\\item", r["cv_full_text"]]
        out.append("\\end{etaremune}")
        (GEN / f"events_full_{sec}.tex").write_text("\n".join(out) + "\n")


# ----------------------------------------------------------------------------- stats
def stats(rows):
    ex = [r for r in rows if r["type"] == "PhD examination"]
    ext = [r for r in ex if r["cv_section"] == "exams_external"]
    talks = [r for r in rows if r["type"] != "PhD examination"]
    cand = {(r["candidate"], r["institution"]) for r in ex}
    ext_cand = {(r["candidate"], r["institution"]) for r in ext}
    phd_cand = {(r["candidate"], r["institution"]) for r in ex if "Ph.D" in r["role"]}
    ex_countries = {r["country"] for r in ex if r["country"]}
    phd_countries = {r["country"] for r in ex if "Ph.D" in r["role"] and r["country"]}
    s = OrderedDict(
        ExamEvents=len(ex), ExamCandidates=len(cand), ExamPhDCandidates=len(phd_cand),
        ExamExternalCandidates=len(ext_cand), ExamExternalEvents=len(ext),
        ExamInternalEvents=len(ex) - len(ext),
        ExamInstitutions=len({r["institution"] for r in ex}),
        ExamExternalInstitutions=len({r["institution"] for r in ext}),
        ExamCountries=len(ex_countries), ExamPhDCountries=len(phd_countries),
        TalkEvents=len(talks),
        TalkKeynotes=sum(r["type"] == "keynote" for r in talks),
        TalkOnline=sum(r["mode"] == "online" for r in talks),
        TalkInPerson=sum(r["mode"] in MAPPED_MODES for r in talks),
        TalkCountries=len({r["country"] for r in talks if r["mode"] in MAPPED_MODES and r["country"]}),
        AllCountries=len({r["country"] for r in rows if r["country"]}),
        MappedEvents=sum(r["mode"] in MAP_MODES and bool(r["lat"]) for r in rows),
    )
    out = [header("generated/events_stats.tex")]
    out += [f"\\newcommand*{{\\cvev{k}}}{{{v}}}" for k, v in s.items()]
    (GEN / "events_stats.tex").write_text("\n".join(out) + "\n")
    return s


# ----------------------------------------------------------------------------- polished talks
def keynote_block(rows):
    keys = sorted([r for r in rows if r["type"] == "keynote" and r["cv_full_text"]],
                  key=lambda r: (-r["year"], SECTIONS.index(r["cv_section"]), r["cv_order"]))
    out = ["\\subsubsection*{Keynote Presentations}", "\\begin{etaremune}"]
    for r in keys:
        out += ["\\item", r["cv_full_text"]]
    out.append("\\end{etaremune}")
    return out


def keynote_block_short(rows):
    """cv-short: one line per keynote -- event, city (or Online), year, title."""
    keys = sorted([r for r in rows if r["type"] == "keynote"],
                  key=lambda r: (-r["year"], SECTIONS.index(r["cv_section"]), r["cv_order"]))
    out = ["\\subsubsection*{Keynote Presentations}", "\\begin{cvcountrylist}"]
    for r in keys:
        out.append(f"\\item \\textbf{{{esc_amp(r['institution'])}}}, {place(r)}, {r['year']} -- \\emph{{{r['title']}}}")
    out.append("\\end{cvcountrylist}")
    return out


def talks_long(rows):
    out = [header("generated/talks_long.tex")]
    out += keynote_block(rows)
    other = [r for r in rows if r["type"] in TALK_TYPES]
    groups = defaultdict(list)
    for r in other:
        if r["title"]:
            groups[norm_title(r["title"])].append(r)
    repeated = {k: v for k, v in groups.items() if len(v) > 1}
    in_rep = {id(r) for v in repeated.values() for r in v}
    if repeated:
        out += ["\\subsubsection*{Talks Given at Several Venues}", "\\begin{itemize}"]
        for k, v in sorted(repeated.items(), key=lambda kv: (-max(r["year"] for r in kv[1]), kv[0])):
            v.sort(key=lambda r: (-r["year"], r["cv_order"]))
            venues = "; ".join(f"{esc_amp(r['institution'])} ({place(r)}, {r['year']})" for r in v)
            out.append(f"\\item \\emph{{{v[0]['title']}}} -- {venues}")
        out.append("\\end{itemize}")
    labels = {"invited talk": "Invited Talks", "panel": "Panels", "workshop": "Workshops",
              "conference seminar": "Conference Seminars and Posters", "guest lecture": "Guest Lectures"}
    for t in TALK_TYPES:
        lst = sorted([r for r in other if r["type"] == t and id(r) not in in_rep],
                     key=lambda r: (-r["year"], SECTIONS.index(r["cv_section"]), r["cv_order"]))
        if not lst:
            continue
        out += [f"\\subsubsection*{{{labels[t]}}}", "\\begin{cvcompactlist}"]
        out += [f"\\item {esc_amp(r['institution'])}, {place(r)}, {r['year']}" for r in lst]
        out.append("\\end{cvcompactlist}")
    (GEN / "talks_long.tex").write_text("\n".join(out) + "\n")


def talks_short(rows, s):
    out = [header("generated/talks_short.tex")]
    out += keynote_block_short(rows)
    other = [r for r in rows if r["type"] in TALK_TYPES and r["mode"] in MAPPED_MODES]
    online = [r for r in rows if r["type"] in TALK_TYPES and r["mode"] == "online"]
    by_country = defaultdict(lambda: defaultdict(list))
    for r in other:
        by_country[r["country"]][r["institution"].split(" - ")[0].strip()].append(r["year"])
    out += ["\\subsubsection*{Invited Talks, Panels and Seminars by Country}", "\\begin{cvbycountry}"]
    order = sorted(by_country, key=lambda c: (-sum(len(v) for v in by_country[c].values()), c))
    for c in order:
        out.append(f"\\cvcountry{{{c}}}")
        insts = sorted(by_country[c].items(), key=lambda kv: (-max(kv[1]), kv[0]))
        out += [f"\\item {esc_amp(i)} ({years_str(y)})" for i, y in insts]
    out.append("\\end{cvbycountry}")
    out.append(f"\\noindent Plus {len(online)} online invited talks, panels and webinars.")
    (GEN / "talks_short.tex").write_text("\n".join(out) + "\n")


# ----------------------------------------------------------------------------- polished exams
def exams_long(rows):
    ex = [r for r in rows if r["type"] == "PhD examination"]
    out = [header("generated/exams_long.tex")]
    for sec, head in (("exams_external", "External Examinations"), ("exams_internal", "Internal Examinations (NUS)")):
        per = OrderedDict()
        for r in sorted([r for r in ex if r["cv_section"] == sec], key=lambda r: (r["cv_order"], -r["year"])):
            k = (r["candidate"], r["institution"])
            per.setdefault(k, []).append(r["year"])
        out += [f"\\paragraph{{{head}}}", "\\begin{cvexamlist}"]
        for (c, inst), ys in per.items():
            inst_s = "NUS" if sec == "exams_internal" else esc_amp(inst)
            out.append(f"\\item {c} -- {inst_s} ({years_str(ys)})")
        out.append("\\end{cvexamlist}")
    (GEN / "exams_long.tex").write_text("\n".join(out) + "\n")


def exams_short(rows, s):
    ex = [r for r in rows if r["type"] == "PhD examination"]
    per = defaultdict(list)
    for r in ex:
        per[r["institution"]].append(r["year"])
    out = [header("generated/exams_short.tex")]
    out.append(f"Examiner in {s['ExamEvents']} Ph.D. and Master's examinations of {s['ExamCandidates']} candidates "
               f"at {s['ExamInstitutions']} universities in {s['ExamCountries']} countries "
               f"({s['ExamExternalEvents']} external, {s['ExamInternalEvents']} internal at NUS).")
    out.append("\\begin{cvexamlist}")
    for inst, ys in sorted(per.items(), key=lambda kv: (-max(kv[1]), kv[0])):
        out.append(f"\\item {esc_amp(inst)} ({years_str(ys)})")
    out.append("\\end{cvexamlist}")
    (GEN / "exams_short.tex").write_text("\n".join(out) + "\n")


def main():
    rows = read_events()
    GEN.mkdir(exist_ok=True)
    pts = make_map(rows)
    write_full_lists(rows)
    s = stats(rows)
    talks_long(rows)
    talks_short(rows, s)
    exams_long(rows)
    exams_short(rows, s)
    unm = [r for r in rows if not r["lat"]]
    if unm:
        print(f"Not mapped (no host coordinates): {len(unm)}")
        for r in unm:
            print(f"   {r['event_id']:>4} {r['institution'][:80]}")
    print(f"{len(rows)} events; {sum(pts.values())} mapped at {len({k[:4] for k in pts})} locations -> {FIG.relative_to(ROOT)}")
    for k, v in s.items():
        print(f"  {k:<26} {v}")


if __name__ == "__main__":
    main()
