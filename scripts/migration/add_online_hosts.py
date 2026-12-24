"""One-off (Dec 2026): give online talks the city of their host organisation so they
can be mapped (Clayton's decision). mode stays 'online'. Events whose host city is
unknown are left without coordinates (listed by make_map.py)."""
import csv
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
P = ROOT / "data/events.csv"
H = {  # event_id: (city, country, lat, lon)   -- host organisation / planned venue
    5: ("Vancouver", "Canada", 49.283, -123.121),           # eSim 2021 (UBC)
    6: ("Oslo", "Norway", 59.914, 10.752),                   # BuildSim Nordic 2020
    18: ("Beijing", "China", 39.904, 116.407),               # Tsinghua University
    34: ("Singapore", "Singapore", 1.352, 103.820),          # FOSSASIA Summit
    35: ("Cambridge, MA", "USA", 42.373, -71.110),           # edX
    36: ("Tokyo", "Japan", 35.676, 139.650),                 # Asian Development Bank Institute
    37: ("Bangkok", "Thailand", 13.756, 100.502),            # ICAE 2021
    38: ("Singapore", "Singapore", 1.352, 103.820),          # Norway-Singapore Science Week
    39: ("Singapore", "Singapore", 1.352, 103.820),          # Eden Strategy Institute / IMDA
    40: ("Split", "Croatia", 43.508, 16.440),                # SEB-21 (announced host city)
    41: ("Washington, DC", "USA", 38.907, -77.037),          # IEEE PES GM 2021
    42: ("Trondheim", "Norway", 63.431, 10.395),             # Annex 79 6th expert meeting (NTNU)
    43: ("Singapore", "Singapore", 1.352, 103.820),          # iFAME
    44: ("Singapore", "Singapore", 1.352, 103.820),          # Norway-Singapore Science Week
    53: ("La Rochelle", "France", 46.160, -1.151),           # MuSIC training week, May 2024
    55: ("Nanjing", "China", 32.060, 118.797),               # Nanjing University
    60: ("Singapore", "Singapore", 1.352, 103.820),          # IBPSA-Singapore / ASHRAE Singapore
    61: ("Johannesburg", "South Africa", -26.204, 28.047),   # University of the Witwatersrand
    64: ("Hanoi", "Vietnam", 21.028, 105.834),               # VEEBW 2021
    66: ("Dublin", "Ireland", 53.350, -6.260),               # ASHRAE Ireland Chapter
    67: ("Singapore", "Singapore", 1.352, 103.820),          # Singapore-IEA training programme
    69: ("Singapore", "Singapore", 1.352, 103.820),          # BCA-SIFMA
    70: ("Trondheim", "Norway", 63.431, 10.395),             # OB-21 (NTNU)
    71: ("Odense", "Denmark", 55.403, 10.402),               # OB-20 / 5th Annex 79 meeting (SDU)
    72: ("Manila", "Philippines", 14.599, 120.984),          # United Architects of the Philippines
    74: ("Austin, TX", "USA", 30.267, -97.743),              # ASHRAE 2020 Annual Meeting (planned venue)
    75: ("Austin, TX", "USA", 30.267, -97.743),
    76: ("Southampton", "UK", 50.910, -1.404),               # OB-20 / 4th Annex 79 meeting (Univ. Southampton)
    85: ("Lincoln, NE", "USA", 40.814, -96.703),             # UNL College of Business
    103: ("Toronto", "Canada", 43.653, -79.383),            # University of Toronto
    104: ("Washington, DC", "USA", 38.907, -77.037),        # US DOE BTO
    105: ("Montreal", "Canada", 45.502, -73.567),           # Concordia University
    106: ("Zurich", "Switzerland", 47.377, 8.542),          # ETH Zurich
    118: ("Jaipur", "India", 26.912, 75.787),               # HSB
    119: ("New York City, NY", "USA", 40.713, -74.006),     # Technion - Cornell Tech
    120: ("Mumbai", "India", 19.076, 72.878),               # IIT Bombay
    122: ("Al Khobar", "Saudi Arabia", 26.217, 50.197),     # Prince Mohammad Bin Fahd University
    123: ("Mexico City", "Mexico", 19.433, -99.133),        # UNAM
    124: ("Austin, TX", "USA", 30.267, -97.743),            # UT Austin
    125: ("Princeton, NJ", "USA", 40.357, -74.667),         # Princeton University
}
rows = list(csv.DictReader(open(P, encoding="utf-8")))
for r in rows:
    eid = int(r["event_id"])
    if eid in H:
        assert r["mode"] == "online" and r["city"] in ("Online", ""), (eid, r["city"])
        r["city"], r["country"], r["lat"], r["lon"] = H[eid]
w = csv.DictWriter(open(P, "w", newline="", encoding="utf-8"), fieldnames=rows[0].keys())
w.writeheader(); w.writerows(rows)
left = [(r["event_id"], r["institution"][:70]) for r in rows if not r["lat"]]
print("updated", len(H), "| still without coordinates:", len(left))
for l in left: print("  ", *l)
