#!/usr/bin/env python3
"""Build every talk/examination asset from data/events.csv (the single source).

Outputs (all committed, so Overleaf needs no Python):
  figures/events_map.pdf            Equal Earth world map (45S-72N) above three insets (A. North America 30%,
                                    B. Europe 40%, C. East and Southeast Asia 30% of the row), 6.4 in wide =
                                    \textwidth, Computer Modern via LaTeX; the CV section heading is its title.
                                    Inset areas are shaded, lettered rectangles on the world map with no markers.
                                    Every event with coordinates is plotted at the host's city. Marker shape/colour =
                                    keynote or sponsored talk / other talk / examination; filled = in person or
                                    hybrid, hollow = online, remote, written or unspecified; area = events (square
                                    root, capped at SIZE_CAP, same scale in every panel). Clusters in NUMBERED get
                                    numbers (north to south per panel) and a key under the panel; all other cities
                                    get their name beside the marker or on a leader line. Singapore (home base) has
                                    a callout under inset C. The run checks every label at print size (distance to
                                    its marker or leader, overlaps, key numbers, font sizes >= MIN_PT) and does not
                                    write the figure if any check fails (MAP_DEBUG=x.png renders it anyway).
  generated/events_full_<section>.tex   cv-full lists, verbatim `cv_full_text`, legacy order
  generated/talks_long.tex / talks_short.tex   condensed talk lists for the polished CVs; they
                                    cover every talk NOT printed in the highlighted keynote and
                                    sponsored-talk lists, which cv-long and cv-short take verbatim
                                    from events_full_keynotes / events_full_sponsored_talks
  generated/exams_long.tex / exams_short.tex   condensed examination lists
  generated/events_stats.tex        counts used in the text and the map caption (\\cvevMapCaption)

data/events.csv columns
  event_id      running number (any unique integer)
  type          keynote | invited talk | panel | workshop | conference seminar |
                guest lecture | PhD examination
  institution   institution or event, LaTeX (as printed in bold in the CV)
  city, country, lat, lon      location of the event, or of the HOST for online talks and remote
                               examinations (leave lat/lon empty if unknown -> not mapped)
  year          year of the event
  mode          in-person | hybrid | online | remote | written | unspecified
                (all modes are mapped at city/lat/lon; lists print 'Online' for online;
                 the map fills in-person and hybrid markers, all other modes are hollow)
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
import os
import re
from collections import Counter, OrderedDict, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EVENTS = ROOT / "data/events.csv"
BASEMAP = ROOT / "data/basemap/ne_50m_countries.geojson"  # Natural Earth 1:50m, simplified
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
MAP_MODES = {"in-person", "hybrid", "online", "remote", "written", "unspecified"}  # all modes go on the map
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
# Three marker categories: Okabe-Ito colours + distinct shapes (readable in greyscale).
# `area` evens out the visual weight of the shapes at the same event count.
MAP_CATS = OrderedDict([
    ("keynote", dict(label="Keynote or sponsored talk", marker="*", color="#D55E00", area=2.0)),
    ("talk", dict(label="Other talk", marker="o", color="#0072B2", area=1.0)),
    ("exam", dict(label="Examination", marker="P", color="#009E73", area=0.85)),
])
IN_PERSON = {"in-person", "hybrid"}  # filled markers; online, remote, written and unspecified -> hollow
HOME = "Singapore"                   # one dark marker (size of SIZE_CAP) with a callout under inset C
WORLD_CRS = "+proj=eqearth +lon_0=0 +datum=WGS84"
WORLD_LAT = (-45, 72)
INSETS = [  # letter, title, lon range, lat range (widened to the panel aspect), share of the inset row width
    ("A", "North America", (-124, -69), (18, 52), 0.30),
    ("B", "Europe", (-9, 28), (36, 64), 0.40),
    ("C", "East and Southeast Asia", (99, 141), (-3, 42), 0.30),
]
# Dense clusters: numbered markers with a key under their panel ("World" = the world map), numbered
# north to south per panel. Every other location is labelled with its name (beside it or on a leader).
NUMBERED = OrderedDict([
    ("World", [["Al Khobar", "Manama", "Doha"]]),                                  # the Gulf
    ("A", [["Wakefield, MA", "Cambridge, MA", "New Haven, CT", "New York City, NY", "Princeton, NJ",
            "Philadelphia, PA", "Newark, DE", "Washington, DC", "Charlottesville, VA"],    # Boston-Washington
           ["Montreal", "Toronto", "Pittsburgh, PA"]]),                                    # Great Lakes, Quebec
    ("B", [["Delft", "Rotterdam", "Eindhoven", "Ghent", "Leuven", "Aachen"],       # Benelux, western Germany
           ["Karlsruhe", "Zurich", "Zug", "Fribourg", "Lausanne"],                 # Switzerland, Karlsruhe
           ["Oslo", "Gothenburg", "Aarhus", "Odense", "Lyngby", "Helsinki", "Espoo"]]),  # Scandinavia, Denmark
    ("C", []),
])
FIG_W = 6.4        # in = \textwidth of the CV; cv-long and cv-short include the PDF at \linewidth
INSET_H = 1.80     # in
INS_GAP = 0.12     # in, between insets
D1 = 3.8           # pt, marker diameter for one event (square-root scaling above that)
SIZE_CAP = 10      # counts above this get the size of SIZE_CAP
MARK_PAD = 0.8     # pt; marker rings of different cities closer than this are spread apart (reported)
LABEL_PT, NUM_PT, KEY_PT, TITLE_PT = 7, 7, 6.5, 7.5
MIN_PT = 6.5       # smallest text allowed anywhere in the figure
LABEL_SEP = 2.0    # pt; smallest gap between two labels, so that "1" and "Jaipur" never read as one label
DIRECT_MAX = 4.5   # pt; largest label-to-marker gap without a leader line (2 mm = 5.67 pt)
LAND, BORDER, FRAME, LEADER = "#dcdcdc", "white", "#555555", "#666666"


def map_category(r):
    """keynote = keynotes and externally sponsored invited talks (cv_section sponsored_talks)."""
    if r["type"] == "keynote" or r["cv_section"] == "sponsored_talks":
        return "keynote"
    return "exam" if r["type"] == "PhD examination" else "talk"


def city_label(city):
    name = city.split(",")[0].strip()
    return {"New York City": "New York"}.get(name, name)


def map_locations(rows):
    """city -> dict(lat, lon, country, n[(category, in_person)])"""
    locs = OrderedDict()
    for r in rows:
        if not (r["lat"] and r["lon"]):
            continue
        L = locs.setdefault(r["city"], dict(city=r["city"], country=r["country"], lat=float(r["lat"]),
                                            lon=float(r["lon"]), n=Counter()))
        L["n"][(map_category(r), r["mode"] in IN_PERSON)] += 1
    return locs


def diameter(n):
    return D1 * min(n, SIZE_CAP) ** 0.5


def numbering(locs):
    """city -> (panel, number); numbers run north to south within each panel."""
    num = {}
    for pname, clusters in NUMBERED.items():
        cities = [c for cl in clusters for c in cl]
        missing = [c for c in cities if c not in locs]
        if missing:
            raise SystemExit(f"NUMBERED: no mapped location {missing}")
        for n, c in enumerate(sorted(cities, key=lambda c: -locs[c]["lat"]), 1):
            num[c] = (pname, n)
    return num


# --- small geometry helpers (all in pt; display units = pt at dpi 72)
def _pt_box_dist(x, y, b):
    return ((x - min(max(x, b[0]), b[2])) ** 2 + (y - min(max(y, b[1]), b[3])) ** 2) ** 0.5


def _boxes_overlap(a, b, pad=0.0):
    return not (a[2] + pad <= b[0] or b[2] + pad <= a[0] or a[3] + pad <= b[1] or b[3] + pad <= a[1])


def _seg_pt_dist(p, q, x, y):
    import numpy as np
    p, q, c = np.asarray(p, float), np.asarray(q, float), np.array([x, y], float)
    v = q - p
    t = 0.0 if not v.any() else min(max(np.dot(c - p, v) / np.dot(v, v), 0), 1)
    return float(np.hypot(*(p + t * v - c)))


def _seg_hits_box(p, q, b, pad=0.0):
    for t in [i / 24 for i in range(25)]:
        x, y = p[0] + t * (q[0] - p[0]), p[1] + t * (q[1] - p[1])
        if b[0] - pad <= x <= b[2] + pad and b[1] - pad <= y <= b[3] + pad:
            return True
    return False


def _segs_cross(p, q, r, s):
    import numpy as np
    p, q, r, s = map(np.asarray, (p, q, r, s))
    cr = lambda a, b: a[0] * b[1] - a[1] * b[0]
    d1, d2 = cr(q - p, r - p), cr(q - p, s - p)
    d3, d4 = cr(s - r, p - r), cr(s - r, q - r)
    return d1 * d2 < 0 and d3 * d4 < 0


def make_map(rows):
    import geopandas as gpd
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import numpy as np
    from matplotlib.lines import Line2D
    from matplotlib.patches import Rectangle
    from pyproj import Transformer
    from shapely.geometry import Point, box
    from shapely.ops import unary_union
    from shapely.prepared import prep

    plt.rcParams.update({"text.usetex": True, "font.family": "serif", "font.size": LABEL_PT,
                         "pdf.fonttype": 42, "axes.linewidth": 0.5})
    locs = map_locations(rows)
    num = numbering(locs)
    land_ll = gpd.read_file(BASEMAP)[["geometry"]]

    # ---- text measurement at print size (scratch figure, same renderer settings)
    scratch = plt.figure(figsize=(FIG_W, 3), dpi=72)
    scratch.canvas.draw()
    rend0, cache = scratch.canvas.get_renderer(), {}

    def size_of(txt, fs):
        if (txt, fs) not in cache:
            t = scratch.text(0, 0, txt, fontsize=fs)
            bb = t.get_window_extent(rend0)
            cache[(txt, fs)] = (bb.width, bb.height)
            t.remove()
        return cache[(txt, fs)]

    SEP = " $\\cdot$ "

    def wrap(entries, width, fs):
        lines, cur = [], ""
        for e in entries:
            cand = cur + SEP + e if cur else e
            if cur and size_of(cand, fs)[0] > width:
                lines.append(cur)
                cur = e
            else:
                cur = cand
        return lines + ([cur] if cur else [])

    def key_entries(pname):
        return [f"\\textbf{{{n}}}\\,{city_label(c)}" for c, (p, n) in sorted(num.items(), key=lambda x: x[1][1])
                if p == pname]

    # ---- layout (inches); exact physical size, no tight bbox, so fonts print at their nominal size
    wx = Transformer.from_crs("EPSG:4326", WORLD_CRS, always_xy=True)
    x180 = wx.transform(180, 0)[0]
    y0, y1 = wx.transform(0, WORLD_LAT[0])[1], wx.transform(0, WORLD_LAT[1])[1]
    world_h = FIG_W * (y1 - y0) / (2 * x180)
    row_w = FIG_W - (len(INSETS) - 1) * INS_GAP
    ins_w = [s * row_w for *_, s in INSETS]
    line_h = KEY_PT * 1.18
    H = locs[HOME]
    hc = Counter()
    for (k, _), v in H["n"].items():
        hc[k] += v
    plural = lambda n, s: f"{n} {s}{'s' * (n != 1)}"
    callout = ["\\textbf{Singapore (home base)}", plural(hc["keynote"], "keynote or sponsored talk"),
               plural(hc["talk"], "other talk") + SEP + plural(hc["exam"], "examination")]
    keys = {}
    for (letter, *_), w in zip(INSETS, ins_w):
        keys[letter] = wrap(key_entries(letter), w * 72 - 2, KEY_PT)
    n_lines = [len(keys[L]) + (len(callout) if L == "C" else 0) for L, *_ in INSETS]
    key_h = (max(n_lines) * line_h + 7) / 72
    top, gap, title_h, legend_h = 0.02, 0.04, 0.17, 0.22
    fig_h = top + world_h + gap + title_h + INSET_H + key_h + legend_h
    plt.close(scratch)
    fig = plt.figure(figsize=(FIG_W, fig_h), dpi=72)  # dpi 72: display units = points
    ax_w = fig.add_axes([0, (legend_h + key_h + INSET_H + title_h + gap) / fig_h, 1, world_h / fig_h])
    ax_i, xpos = [], 0.0
    for w in ins_w:
        ax_i.append(fig.add_axes([xpos / FIG_W, (legend_h + key_h) / fig_h, w / FIG_W, INSET_H / fig_h]))
        xpos += w + INS_GAP

    # ---- panels
    panels = []
    world_land = land_ll.clip(box(-180, WORLD_LAT[0], 180, WORLD_LAT[1])).to_crs(WORLD_CRS)
    panels.append(dict(name="World", ax=ax_w, tr=wx, land=world_land, ext=(-x180, x180, y0, y1), title=None))
    for ax, w, (letter, title, (lo0, lo1), (la0, la1), _) in zip(ax_i, ins_w, INSETS):
        crs = f"+proj=laea +lat_0={(la0 + la1) / 2} +lon_0={(lo0 + lo1) / 2} +datum=WGS84"
        tr = Transformer.from_crs("EPSG:4326", crs, always_xy=True)
        # region = straight-sided rectangle on the world map around the lon/lat box; the inset covers all of it
        edge = [(lo, la0) for lo in np.linspace(lo0, lo1, 60)] + [(lo, la1) for lo in np.linspace(lo0, lo1, 60)] \
            + [(lo0, la) for la in np.linspace(la0, la1, 60)] + [(lo1, la) for la in np.linspace(la0, la1, 60)]
        wxy = np.array([wx.transform(*p) for p in edge])
        (rx0, ry0), (rx1, ry1) = wxy.min(axis=0), wxy.max(axis=0)
        rect_edge = [(x, ry0) for x in np.linspace(rx0, rx1, 80)] + [(x, ry1) for x in np.linspace(rx0, rx1, 80)] \
            + [(rx0, y) for y in np.linspace(ry0, ry1, 80)] + [(rx1, y) for y in np.linspace(ry0, ry1, 80)]
        xs, ys = zip(*[tr.transform(*wx.transform(x, y, direction="INVERSE")) for x, y in rect_edge])
        cx, cy, wd, ht = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2, max(xs) - min(xs), max(ys) - min(ys)
        aspect = w / INSET_H
        wd, ht = max(wd, ht * aspect), max(ht, wd / aspect)
        pad = 1 + 2 * 14 / (min(w, INSET_H) * 72)  # >= 7 pt margin keeps markers at the rectangle's edge inside
        wd, ht = wd * pad, ht * pad
        ext = (cx - wd / 2, cx + wd / 2, cy - ht / 2, cy + ht / 2)
        land = land_ll.clip(box(lo0 - 40, max(la0 - 30, -89), lo1 + 40, min(la1 + 30, 89))).to_crs(crs)
        panels.append(dict(name=letter, ax=ax, tr=tr, land=land, ext=ext, title=f"\\textbf{{{letter}.}} {title}",
                           wrect=(rx0, ry0, rx1, ry1)))

    for P in panels:
        ax = P["ax"]
        P["land"].plot(ax=ax, color=LAND, edgecolor=BORDER, linewidth=0.3)
        ax.set_xlim(P["ext"][0], P["ext"][1])
        ax.set_ylim(P["ext"][2], P["ext"][3])
        ax.set_aspect("auto")  # extents already have the panel's aspect; keeps the axes where they were put
        ax.set_xticks([])
        ax.set_yticks([])
        ax.set_position(ax.get_position(original=True))
        bb = ax.get_position(original=True).transformed(fig.transFigure)
        P["frame"] = (bb.x0, bb.y0, bb.x1, bb.y1)
        P["scale"] = bb.width / (P["ext"][1] - P["ext"][0])  # pt per map unit
        P["landprep"] = prep(unary_union(P["land"].geometry.make_valid().values))
        for sp in ax.spines.values():
            sp.set_visible(P["title"] is not None)
            sp.set_color(FRAME)
        if P["title"]:
            ax.set_title(P["title"], fontsize=TITLE_PT, pad=3, loc="left")

    def to_pt(P, x, y):
        e, s, f = P["ext"], P["scale"], P["frame"]
        return np.array([f[0] + (x - e[0]) * s, f[1] + (y - e[2]) * s])

    def to_data(P, p):
        e, s, f = P["ext"], P["scale"], P["frame"]
        return (e[0] + (p[0] - f[0]) / s, e[2] + (p[1] - f[1]) / s)

    # ---- inset regions on the world map: straight-sided rectangles (bounding box of the inset area)
    W = panels[0]
    W["fixed"] = []
    rects = []
    for P in panels[1:]:
        rx0, ry0, rx1, ry1 = P["wrect"]
        ax_w.add_patch(Rectangle((rx0, ry0), rx1 - rx0, ry1 - ry0, fc="#4a6a8a", alpha=0.10, ec="none", zorder=2))
        ax_w.add_patch(Rectangle((rx0, ry0), rx1 - rx0, ry1 - ry0, fc="none", ec=FRAME, lw=0.5, zorder=2.1))
        a, b = to_pt(W, rx0, ry0), to_pt(W, rx1, ry1)
        rects.append((P["name"], (a[0], a[1], b[0], b[1])))
        W["fixed"].append(("rect " + P["name"], (a[0], a[1], b[0], b[1])))
        t = ax_w.text(rx0, ry1, P["name"], fontsize=9, fontweight="bold", ha="left", va="top", zorder=3)
        t.set_text(f"\\textbf{{{P['name']}}}")
        t.set_position(to_data(W, (a[0] + 2.0, b[1] - 1.5)))
        P["letter"] = t

    # ---- which panel shows each location (inset if inside its rectangle on the world map, else world)
    def inside(P, L, margin):
        x, y = P["tr"].transform(L["lon"], L["lat"])
        p = to_pt(P, x, y)
        f = P["frame"]
        return f[0] + margin <= p[0] <= f[2] - margin and f[1] + margin <= p[1] <= f[3] - margin

    shown, errors = {}, []
    for L in locs.values():
        p = to_pt(W, *wx.transform(L["lon"], L["lat"]))
        hit = [k for k, (_, b) in enumerate(rects) if b[0] <= p[0] <= b[2] and b[1] <= p[1] <= b[3]]
        if hit:
            P = panels[1 + hit[0]]
            if not inside(P, L, 6.0):
                errors.append(f"{L['city']}: inside rectangle {P['name']} but not shown in inset {P['name']}")
            shown[L["city"]] = P["name"]
        else:
            shown[L["city"]] = "World"
    for c, (p, n) in num.items():
        if shown[c] != p:
            errors.append(f"NUMBERED: {c} is listed under {p} but shown on {shown[c]}")
    if shown.get(HOME) != "C":
        errors.append("Singapore must be shown in inset C")
    if errors:
        raise SystemExit("Map assignment errors:\n   " + "\n   ".join(errors))

    order = [(c, f) for c in MAP_CATS for f in (True, False)]
    shifts = []
    for P in panels:
        sc = P["scale"]
        P["markers"], P["items"], P["circles"] = [], [], []
        if "fixed" not in P:
            P["fixed"] = []
        here = [L for L in locs.values() if shown[L["city"]] == P["name"] and L["city"] != HOME]
        obst = []  # fixed marker obstacles (x, y, r)
        if P["name"] == "C":
            hp = to_pt(P, *P["tr"].transform(H["lon"], H["lat"]))
            hd = diameter(SIZE_CAP)
            P["home"] = (hp, hd)
            obst.append((hp[0], hp[1], hd / 2))
        # marker ring per city (one marker per category x in person/online present), at the true location
        G = []
        for L in here:
            c0 = to_pt(P, *P["tr"].transform(L["lon"], L["lat"]))
            items = [(k, L["n"][k]) for k in order if L["n"][k]]
            d = [diameter(v) * MAP_CATS[k[0]]["area"] ** 0.5 for k, v in items]
            m = len(items)
            if m == 1:
                offs = [np.zeros(2)]
            else:  # fixed ring; rotation chosen deterministically to keep the markers on land
                s_ = max(0.98 * (d[i] + d[(i + 1) % m]) / 2 for i in range(m))
                r = s_ / (2 * np.sin(np.pi / m))
                best = None
                for rot in (90, 60, 120, 30, 150, 0, 180, 210, 330, 240, 300, 270):
                    a_ = np.radians(rot) + 2 * np.pi * np.arange(m) / m
                    o = [np.array([r * np.cos(t), r * np.sin(t)]) for t in a_]
                    on = sum(P["landprep"].contains(Point(*to_data(P, c0 + oo))) for oo in o)
                    if best is None or on > best[0]:
                        best = (on, o)
                    if on == m:
                        break
                offs = best[1]
            foot = max(np.hypot(*oo) + dd / 2 for oo, dd in zip(offs, d))
            G.append(dict(L=L, c0=c0, c=c0.copy(), items=items, d=d, offs=offs, foot=foot))
        # spread rings that would overlap (only overlapping rings move; they stay inside the frame)
        f = P["frame"]
        for it in range(3000):
            worst = 0.0
            for i in range(len(G)):
                for j in range(i + 1, len(G)):
                    v = G[j]["c"] - G[i]["c"]
                    dist = np.hypot(*v)
                    ov = G[i]["foot"] + G[j]["foot"] + MARK_PAD - dist
                    if ov > 0.01:
                        u = v / dist if dist > 1e-6 else np.array([np.cos(i + j), np.sin(i + j)])
                        G[i]["c"] -= u * ov * 0.5
                        G[j]["c"] += u * ov * 0.5
                        worst = max(worst, ov)
                for ox, oy, orad in obst:
                    v = G[i]["c"] - np.array([ox, oy])
                    dist = np.hypot(*v)
                    ov = G[i]["foot"] + orad + MARK_PAD - dist
                    if ov > 0.01:
                        G[i]["c"] += v / max(dist, 1e-6) * ov
                        worst = max(worst, ov)
            for g in G:
                m_ = g["foot"] + 1.5
                g["c"] = np.clip(g["c"], [f[0] + m_, f[1] + m_], [f[2] - m_, f[3] - m_])
            if worst <= 0.01:
                break
        for g in G:
            sh = np.hypot(*(g["c"] - g["c0"]))
            if sh > 0.3:
                shifts.append((P["name"], city_label(g["L"]["city"]), sh))
            for (k, v), dd, oo in zip(g["items"], g["d"], g["offs"]):
                xy = g["c"] + oo
                P["markers"].append(dict(xy=xy, d=dd, cat=k[0], filled=k[1], n=v, city=g["L"]["city"]))
                P["circles"].append((xy[0], xy[1], dd / 2, g["L"]["city"]))
            city = g["L"]["city"]
            txt, fs, kind = ((f"\\textbf{{{num[city][1]}}}", NUM_PT, "num") if city in num
                             else (city_label(city), LABEL_PT, "name"))
            P["items"].append(dict(city=city, txt=txt, fs=fs, kind=kind, c=g["c"], r=g["foot"],
                                   size=size_of(txt, fs)))
        if "home" in P:
            P["circles"].append((P["home"][0][0], P["home"][0][1], P["home"][1] / 2, HOME))
        # draw: larger markers first so smaller ones sit on top
        ax = P["ax"]
        for z, M in enumerate(sorted(P["markers"], key=lambda M: -M["d"])):
            st = MAP_CATS[M["cat"]]
            kw = dict(s=M["d"] ** 2, marker=st["marker"], zorder=4 + z * 1e-3)
            xy = to_data(P, M["xy"])
            if M["filled"]:
                ax.scatter(*xy, c=st["color"], edgecolors="white", linewidths=0.45, **kw)
            else:
                ax.scatter(*xy, c="white", edgecolors="white", linewidths=1.9, **kw)
                ax.scatter(*xy, c="white", edgecolors=st["color"], linewidths=0.8, **kw)
        if "home" in P:
            ax.scatter(*to_data(P, P["home"][0]), s=P["home"][1] ** 2, marker="o", c="#333333",
                       edgecolors="white", linewidths=0.5, zorder=6)

    # ---- keys under the insets, Singapore callout under inset C, Gulf key on the world map
    P_by = {P["name"]: P for P in panels}
    for P in panels[1:]:
        f = P["frame"]
        lines = list(keys[P["name"]])
        P["keytexts"], y = [], f[1] - 3.5
        if P["name"] == "C":
            hp, hd = P["home"]
            wmax = max(size_of(l, KEY_PT)[0] for l in callout)
            x0 = min(max(hp[0] - 12, f[0]), f[2] - wmax)
            top_y = y
            for l in callout:
                y -= line_h
                P["keytexts"].append(fig.text(x0 / (FIG_W * 72), y / (fig_h * 72), l, fontsize=KEY_PT,
                                              ha="left", va="bottom"))
            fig.add_artist(Line2D([hp[0] / (FIG_W * 72)] * 2, [(hp[1] - hd / 2 - 0.4) / (fig_h * 72),
                                  (top_y - 0.6) / (fig_h * 72)], color=LEADER, lw=0.4, zorder=9))
            P["callout_leader"] = ((hp[0], hp[1] - hd / 2 - 0.4), (hp[0], top_y - 0.6))
            y -= 2.0
        for l in lines:
            y -= line_h
            P["keytexts"].append(fig.text(f[0] / (FIG_W * 72), y / (fig_h * 72), l, fontsize=KEY_PT,
                                          ha="left", va="bottom"))
    wl = wrap(key_entries("World"), 200, KEY_PT)
    if wl:
        wl[0] = "\\textit{Gulf:} " + wl[0]
    W["keytexts"] = []
    y = W["frame"][1] + 2 + line_h * len(wl)
    for l in wl:
        y -= line_h
        t = fig.text((W["frame"][0] + 2) / (FIG_W * 72), y / (fig_h * 72), l, fontsize=KEY_PT, ha="left",
                     va="bottom")
        W["keytexts"].append(t)
    fig.canvas.draw()
    rend = fig.canvas.get_renderer()
    for t in W["keytexts"]:
        bb = t.get_window_extent(rend)
        W["fixed"].append(("world key", (bb.x0, bb.y0, bb.x1, bb.y1)))
    for P in panels[1:]:
        bb = P["letter"].get_window_extent(rend)
        W["fixed"].append(("letter " + P["name"], (bb.x0, bb.y0, bb.x1, bb.y1)))

    # ---- labels: deterministic greedy placement at print size
    for P in panels:
        place_labels(P)
        for it in P["items"]:
            b = it["box"]
            t = P["ax"].text(*to_data(P, (b[0], b[1])), it["txt"], fontsize=it["fs"], ha="left", va="bottom",
                             zorder=8, color="#222222" if it["kind"] == "num" else "black")
            it["text"] = t
            if it["leader"]:
                p0, p1 = it["leader"]
                P["ax"].plot(*zip(to_data(P, p0), to_data(P, p1)), color=LEADER, lw=0.4, zorder=7.5,
                             solid_capstyle="butt")

    # ---- legend: one row (categories, filled/hollow, sizes), spread across the full width
    h_cat = [Line2D([], [], ls="", marker=st["marker"], markerfacecolor=st["color"], markeredgecolor="white",
                    markeredgewidth=0.45, markersize=diameter(1) * st["area"] ** 0.5 * 1.25, label=st["label"])
             for st in MAP_CATS.values()]
    h_att = [Line2D([], [], ls="", marker="o", markerfacecolor="#777777", markeredgecolor="white",
                    markeredgewidth=0.45, markersize=diameter(1) * 1.25, label="In person"),
             Line2D([], [], ls="", marker="o", markerfacecolor="white", markeredgecolor="#777777",
                    markeredgewidth=0.8, markersize=diameter(1) * 1.25, label="Online or remote")]
    h_size = [Line2D([], [], ls="", marker="o", markerfacecolor="#999999", markeredgecolor="white",
                     markeredgewidth=0.45, markersize=diameter(n), label=str(n)) for n in (1, 3, 10)]
    kw = dict(frameon=False, fontsize=LABEL_PT, handletextpad=0.3, borderaxespad=0, borderpad=0, loc="center left",
              handlelength=1.0)
    yl = 0.5 * legend_h / fig_h
    lgs = [fig.legend(handles=h_cat, ncol=3, columnspacing=0.9, bbox_to_anchor=(0, yl), **kw),
           fig.legend(handles=h_att, ncol=2, columnspacing=0.8, bbox_to_anchor=(0, yl), **kw),
           fig.legend(handles=h_size, ncol=3, columnspacing=0.5, bbox_to_anchor=(0, yl),
                      **{**kw, "handletextpad": 0.15})]
    ev = fig.text(0, yl, "Events:", fontsize=LABEL_PT, ha="left", va="center")
    fig.canvas.draw()
    ev_w = ev.get_window_extent(rend).width + 3
    ws = [lg.get_window_extent(rend).width for lg in lgs]
    ws[2] += ev_w
    space = (FIG_W * 72 - sum(ws)) / (len(lgs) - 1)
    x = 0.0
    for k, (lg, w) in enumerate(zip(lgs, ws)):
        if k == 2:
            ev.set_x(x / (FIG_W * 72))
            x += ev_w
            w -= ev_w
        lg.set_bbox_to_anchor((x / (FIG_W * 72), yl), transform=fig.transFigure)
        x += w + space
    fig.canvas.draw()
    lgs.append(ev)

    qa = map_qa(fig, panels, num, locs, shown, lgs)
    shifts_txt = [f"{p}: {c} spread {s:.1f} pt from its location" for p, c, s in sorted(shifts)]
    if os.environ.get("MAP_DEBUG"):  # MAP_DEBUG=/tmp/x.png renders even when the checks fail
        fig.savefig(os.environ["MAP_DEBUG"], dpi=300)
    if not qa:
        FIG.parent.mkdir(exist_ok=True)
        fig.savefig(FIG)  # exact FIG_W x fig_h inches
    plt.close(fig)
    report = {c: (p if c not in num else f"{p} #{num[c][1]}") for c, p in shown.items()}
    return locs, report, qa, shifts_txt, fig_h


ANGLES = (0, 180, 30, -30, 150, -150, 60, -60, 120, -120, 90, -90, 15, -15, 165, -165, 45, -45, 135, -135,
          75, -75, 105, -105)
DIRECT_GAPS = (0.8, 1.8, 3.0)
LEADER_DISTS = (7, 9, 11, 13.5, 16, 19, 22, 26, 30, 35, 40, 46, 52, 60, 70, 80, 90, 100)


def place_labels(P):
    """Put every label of a panel inside the frame, clear of markers, other labels and leader lines.

    Each label is first tried directly beside its marker ring (gap <= DIRECT_MAX and clearly closer to
    its own markers than to any other city's), then further out on a thin leader line. Labels that find
    no spot move to the front of the order and placement restarts (deterministic)."""
    import numpy as np
    items, circles, f = P["items"], P["circles"], P["frame"]
    fixed = [b for _, b in P.get("fixed", [])]
    if not items:
        return

    def own_other(it, b):
        own = min(_pt_box_dist(x, y, b) - r for x, y, r, c in circles if c == it["city"])
        other = min([_pt_box_dist(x, y, b) - r for x, y, r, c in circles if c != it["city"]] or [99])
        return own, other

    def free(b, boxes, segs):
        if b[0] < f[0] + 1 or b[2] > f[2] - 1 or b[1] < f[1] + 1 or b[3] > f[3] - 1:
            return False
        if any(_pt_box_dist(x, y, b) < r + 0.5 for x, y, r, _ in circles):
            return False
        if any(_boxes_overlap(b, a, LABEL_SEP + 0.4) for a in boxes) or any(_boxes_overlap(b, a, 0.8) for a in fixed):
            return False
        return not any(_seg_hits_box(p, q, b, 0.6) for p, q in segs)

    def leader_ok(it, p, q, boxes, segs):
        for x, y, r, c in circles:
            if c != it["city"] and _seg_pt_dist(p, q, x, y) < r + 0.6:
                return False
        if any(_seg_hits_box(p, q, a, 0.4) for a in boxes + fixed):
            return False
        return not any(_segs_cross(p, q, r_, s_) for r_, s_ in segs)

    def boxes_for(c, u, d, w, h):
        p = c + u * d
        xs = [p[0]] if u[0] > 0.35 else ([p[0] - w] if u[0] < -0.35 else [p[0] - w / 2])
        ys = [p[1]] if u[1] > 0.35 else ([p[1] - h] if u[1] < -0.35 else [p[1] - h / 2])
        xs += [x for x in (p[0] - w / 2, p[0], p[0] - w) if x not in xs]
        ys += [y for y in (p[1] - h / 2, p[1], p[1] - h) if y not in ys]
        for x0 in xs:
            for y0 in ys:
                b = (x0, y0, x0 + w, y0 + h)
                if _pt_box_dist(c[0], c[1], b) > 0.5:  # never on top of the location itself
                    yield b

    cen = [it["c"] for it in items]
    crowd = [sum(np.hypot(*(c - o)) < 30 for o in cen) for c in cen]
    order = sorted(range(len(items)), key=lambda i: (items[i]["kind"] != "num", -crowd[i], items[i]["city"]))

    def attempt(order):
        boxes, segs, placed, failed = [], [], {}, []
        for i in order:
            it = items[i]
            c, r = it["c"], it["r"]
            w, h = it["size"]
            own_c = [m_ for m_ in circles if m_[3] == it["city"]]
            choice = None
            for gap in DIRECT_GAPS:
                for ang in ANGLES:
                    u = np.array([np.cos(np.radians(ang)), np.sin(np.radians(ang))])
                    for b in boxes_for(c, u, r + gap, w, h):
                        own, other = own_other(it, b)
                        if own <= DIRECT_MAX and other >= own + 1.5 and free(b, boxes, segs):
                            choice = (b, None)
                            break
                    if choice:
                        break
                if choice:
                    break
            if choice is None:
                for d in LEADER_DISTS:
                    for ang in ANGLES:
                        u = np.array([np.cos(np.radians(ang)), np.sin(np.radians(ang))])
                        for b in boxes_for(c, u, r + d, w, h):
                            own, other = own_other(it, b)
                            if other < 2.0 or not free(b, boxes, segs):
                                continue
                            q = np.array([min(max(c[0], b[0]), b[2]), min(max(c[1], b[1]), b[3])])
                            # leader starts at the edge of the own marker nearest to the label
                            mx, my, mr, _ = min(own_c, key=lambda m_: np.hypot(q[0] - m_[0], q[1] - m_[1]) - m_[2])
                            v = q - np.array([mx, my])
                            if np.hypot(*v) < mr + 3:
                                continue
                            p = np.array([mx, my]) + v / np.hypot(*v) * (mr + 0.4)
                            if leader_ok(it, p, q, boxes, segs):
                                choice = (b, (p, q))
                                break
                        if choice:
                            break
                    if choice:
                        break
            if choice is None:
                failed.append(i)
                choice = ((c[0] + r + 1, c[1] - h / 2, c[0] + r + 1 + w, c[1] + h / 2), None)
            boxes.append(choice[0])
            if choice[1]:
                segs.append(choice[1])
            placed[i] = choice
        return placed, failed

    placed, failed = attempt(order)
    rng = np.random.default_rng(1)  # fixed seed: the layout is reproducible
    cur = failed
    for k in range(80):
        if not failed:
            break
        if k < 40:  # failed labels first, then the rest in the previous order
            order = cur + [i for i in order if i not in cur]
        else:       # seeded reshuffles of the non-failed labels
            rest = [i for i in order if i not in cur]
            rng.shuffle(rest)
            order = cur + rest
        p2, cur = attempt(order)
        if len(cur) < len(failed):
            placed, failed = p2, cur
        if not cur:
            break
    for i, (b, lead) in placed.items():
        items[i]["box"], items[i]["leader"] = b, lead


def map_qa(fig, panels, num, locs, shown, legends):
    """Print-size checks on the drawn figure; any failure blocks saving."""
    import numpy as np
    from matplotlib.text import Text
    r = fig.canvas.get_renderer()
    issues = []
    MM2 = 2 * 72 / 25.4
    all_boxes = []  # (owner, bbox) of every text, for cross-panel overlaps
    for P in panels:
        name = P["name"]
        f = P["frame"]
        segs = [it["leader"] for it in P["items"] if it["leader"]]
        if "callout_leader" in P:
            segs.append(P["callout_leader"])
        tb = []
        for it in P["items"]:
            bb = it["text"].get_window_extent(r)
            b = (bb.x0, bb.y0, bb.x1, bb.y1)
            tb.append((it, b))
            lab = it["text"].get_text()
            if "," in lab:
                issues.append(f"{name}: comma-joined label '{lab}'")
            own = min(_pt_box_dist(x, y, b) - rr for x, y, rr, c in P["circles"] if c == it["city"])
            other = min([_pt_box_dist(x, y, b) - rr for x, y, rr, c in P["circles"] if c != it["city"]] or [99])
            if it["leader"] is None:
                if own > MM2:
                    issues.append(f"{name}: '{lab}' floats {own:.1f} pt from its marker (no leader)")
                if other < own + 1.0:
                    issues.append(f"{name}: '{lab}' is as close to another city's marker as to its own")
            else:
                p, q = it["leader"]
                if _pt_box_dist(q[0], q[1], b) > 0.8 or min(np.hypot(p[0] - x, p[1] - y) - rr
                                                          for x, y, rr, c in P["circles"] if c == it["city"]) > 1.0:
                    issues.append(f"{name}: leader of '{lab}' does not join label and marker")
            if b[0] < f[0] - 0.3 or b[2] > f[2] + 0.3 or b[1] < f[1] - 0.3 or b[3] > f[3] + 0.3:
                issues.append(f"{name}: '{lab}' outside the panel")
            for x, y, rr, c in P["circles"]:
                if _pt_box_dist(x, y, b) < rr * 0.9:
                    issues.append(f"{name}: '{lab}' covers the marker of {city_label(c)}")
            for p, q in segs:
                if it["leader"] is not None and p is it["leader"][0]:
                    continue
                if _seg_hits_box(p, q, b, 0.0):
                    issues.append(f"{name}: '{lab}' sits on a leader line")
            for nm, fb in P.get("fixed", []):
                if _boxes_overlap(b, fb):
                    issues.append(f"{name}: '{lab}' overlaps {nm}")
        for i in range(len(tb)):
            for j in range(i + 1, len(tb)):
                if _boxes_overlap(tb[i][1], tb[j][1], LABEL_SEP):
                    issues.append(f"{name}: '{tb[i][0]['txt']}' is within {LABEL_SEP:g} pt of '{tb[j][0]['txt']}'")
        for i in range(len(segs)):
            for j in range(i + 1, len(segs)):
                if _segs_cross(*segs[i], *segs[j]):
                    issues.append(f"{name}: leader lines cross")
        cs = P["circles"]
        for i in range(len(cs)):
            for j in range(i + 1, len(cs)):
                if cs[i][3] != cs[j][3] and np.hypot(cs[i][0] - cs[j][0], cs[i][1] - cs[j][1]) < cs[i][2] + cs[j][2]:
                    issues.append(f"{name}: markers of {city_label(cs[i][3])} and {city_label(cs[j][3])} overlap")
        if name == "World":
            for x, y, rr, c in cs:
                for nm, fb in P["fixed"]:
                    if nm.startswith("rect") and _pt_box_dist(x, y, fb) < rr:
                        issues.append(f"World: marker of {city_label(c)} touches inset {nm}")
        # key <-> numbered markers
        drawn = {int(re.sub(r"\D", "", it["txt"])): it["city"] for it in P["items"] if it["kind"] == "num"}
        keyed = {}
        for t in P.get("keytexts", []):
            for e in t.get_text().replace("\\textit{Gulf:} ", "").split(" $\\cdot$ "):
                mm = re.fullmatch(r"\\textbf\{(\d+)\}\\,(.+)", e.strip())
                if mm:
                    if int(mm.group(1)) in keyed:
                        issues.append(f"{name}: number {mm.group(1)} appears twice in the key")
                    keyed[int(mm.group(1))] = mm.group(2)
        if set(drawn) != set(keyed):
            issues.append(f"{name}: key numbers {sorted(keyed)} != map numbers {sorted(drawn)}")
        for n, c in drawn.items():
            if keyed.get(n, "").strip() != city_label(c):
                issues.append(f"{name}: number {n} is {city_label(c)} on the map but '{keyed.get(n)}' in the key")
        for t in P.get("keytexts", []):
            bb = t.get_window_extent(r)
            all_boxes.append((f"{name} key '{t.get_text()[:25]}'", (bb.x0, bb.y0, bb.x1, bb.y1)))
        for it, b in tb:
            all_boxes.append((f"{name} '{it['txt']}'", b))
        if P["title"]:
            bb = P["ax"].title.get_window_extent(r)
            all_boxes.append((f"{name} title", (bb.x0, bb.y0, bb.x1, bb.y1)))
    lb = sorted((lg.get_window_extent(r) for lg in legends), key=lambda b: b.x0)
    for a, b in zip(lb, lb[1:]):
        if b.x0 - a.x1 < 2.0 and not (b.width < 40 or a.width < 40):  # "Events:" sits right beside its sizes
            issues.append(f"legend groups only {b.x0 - a.x1:.1f} pt apart")
    for k, lg in enumerate(legends):
        bb = lg.get_window_extent(r)
        all_boxes.append((f"legend{k + 1} part", (bb.x0, bb.y0, bb.x1, bb.y1)))
    for i in range(len(all_boxes)):
        for j in range(i + 1, len(all_boxes)):
            if all_boxes[i][0].split()[0] == all_boxes[j][0].split()[0] and "key" not in all_boxes[i][0] \
                    and "key" not in all_boxes[j][0]:
                continue  # same-panel label pairs are checked above
            if _boxes_overlap(all_boxes[i][1], all_boxes[j][1]):
                issues.append(f"{all_boxes[i][0]} overlaps {all_boxes[j][0]}")
    W, Hh = fig.bbox.width, fig.bbox.height
    for nm, b in all_boxes:
        if b[0] < -0.3 or b[2] > W + 0.3 or b[1] < -0.3 or b[3] > Hh + 0.3:
            issues.append(f"{nm} is cut off by the figure edge")
    for t in fig.findobj(Text):
        if t.get_visible() and t.get_text().strip() and t.get_fontsize() < MIN_PT - 1e-6:
            issues.append(f"text '{t.get_text()[:30]}' is {t.get_fontsize()} pt (< {MIN_PT})")
    for c in locs:
        if c not in shown:
            issues.append(f"{c} is not shown")
    return issues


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
    # figure caption: counts over the events that are on the map, in the map's three categories
    m = [r for r in rows if r["lat"] and r["lon"]]
    cat = Counter(map_category(r) for r in m)
    yrs = [r["year"] for r in m if r["year"]]
    n_loc = len({r["city"] for r in m})
    pl = lambda n, w: f"{n} {w}{'s' * (n != 1)}"
    out.append("\\newcommand*{\\cvevMapCaption}{"
               f"{pl(cat['keynote'], 'keynote or sponsored talk')}, "
               f"{pl(cat['talk'], 'other talk')} and {pl(cat['exam'], "Ph.D./Master's examination")} "
               f"at {n_loc} locations in {len({r['country'] for r in m})} countries ({min(yrs)}--{max(yrs)}); "
               "online talks and remote examinations are shown at the host's city. "
               f"Marker area grows with the number of events (capped at {SIZE_CAP}).}}")
    (GEN / "events_stats.tex").write_text("\n".join(out) + "\n")
    return s


# ----------------------------------------------------------------------------- polished talks
HIGHLIGHTED = ("keynotes", "sponsored_talks")  # printed in full in all three versions (sections/talks.tex)
CONDENSED_TYPES = ["keynote"] + TALK_TYPES      # keynotes left here are the cv-full "minor keynotes"


def condensed_talks(rows):
    """Talks not already printed in the highlighted keynote and sponsored-talk lists
    (rows sharing a cv_item, e.g. the Doha leg of the Manama/Doha item, count as printed)."""
    printed = {r["cv_item"] for r in rows if r["cv_section"] in HIGHLIGHTED and r["cv_full_text"]}
    return [r for r in rows if r["type"] in CONDENSED_TYPES and r["cv_item"] not in printed]


def talks_long(rows):
    out = [header("generated/talks_long.tex")]
    other = condensed_talks(rows)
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
    labels = {"keynote": "Minor Keynote Talks", "invited talk": "Invited Talks", "panel": "Panels",
              "workshop": "Workshops",
              "conference seminar": "Conference Seminars and Posters", "guest lecture": "Guest Lectures"}
    for t in CONDENSED_TYPES:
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
    other = [r for r in condensed_talks(rows) if r["mode"] in MAPPED_MODES]
    online = [r for r in condensed_talks(rows) if r["mode"] == "online"]
    by_country = defaultdict(lambda: defaultdict(list))
    for r in other:
        by_country[r["country"]][r["institution"].split(" - ")[0].strip()].append(r["year"])
    out += ["\\subsubsection*{Other Invited Talks, Panels and Seminars by Country}", "\\begin{cvbycountry}"]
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


def print_location_table(locs, report):
    """Every plotted location with counts per category, the in-person / online split and its panel."""
    hdr = f"{'Location':<22}{'Country':<14}{'Key/Spon':>9}{'Other':>9}{'Exam':>9}{'Total':>7}   panel (#key number)"
    print(hdr)
    print(f"{'':<36}{'in/onl':>9}{'in/onl':>9}{'in/onl':>9}")
    print("-" * len(hdr))
    tot = Counter()
    for L in sorted(locs.values(), key=lambda L: (L["country"], L["city"])):
        cells = []
        for c in MAP_CATS:
            a, b = L["n"][(c, True)], L["n"][(c, False)]
            tot[(c, True)] += a
            tot[(c, False)] += b
            cells.append(f"{a}/{b}" if a or b else "-")
        print(f"{city_label(L['city']):<22}{L['country']:<14}" + "".join(f"{x:>9}" for x in cells)
              + f"{sum(L['n'].values()):>7}   {report.get(L['city'], '')}")
    print("-" * len(hdr))
    print(f"{'TOTAL':<36}" + "".join(f"{tot[(c, True)]}/{tot[(c, False)]:<3}".rjust(9) for c in MAP_CATS)
          + f"{sum(tot.values()):>7}")


def main():
    rows = read_events()
    GEN.mkdir(exist_ok=True)
    locs, report, qa, shifts, fig_h = make_map(rows)
    write_full_lists(rows)
    s = stats(rows)
    talks_long(rows)
    talks_short(rows, s)
    exams_long(rows)
    exams_short(rows, s)
    print_location_table(locs, report)
    unm = [r for r in rows if not r["lat"]]
    if unm:
        print(f"\nNot mapped (no host coordinates in data/events.csv): {len(unm)}")
        for r in unm:
            print(f"   {r['event_id']:>4} {r['institution'][:80]}")
    n_map = sum(sum(L["n"].values()) for L in locs.values())
    print(f"\n{len(rows)} events; {n_map} mapped at {len(locs)} locations -> {FIG.relative_to(ROOT)} "
          f"({FIG_W} x {fig_h:.2f} in)")
    print("Label check at print size (distance to marker or leader, overlaps, key numbers, font sizes):",
          "passed" if not qa else f"{len(qa)} FAILURE(S); figure NOT written")
    for q in qa:
        print("   " + q)
    if shifts:
        print("Markers spread apart so that they do not overlap:")
        for q in shifts:
            print("   " + q)
    for k, v in s.items():
        print(f"  {k:<26} {v}")


if __name__ == "__main__":
    main()
